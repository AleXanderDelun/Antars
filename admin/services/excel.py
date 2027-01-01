"""Bounded XLSX import/export, with explicit version and stock checks."""
from io import BytesIO
from zipfile import ZipFile

from fastapi import HTTPException
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from pydantic import ValidationError
from sqlalchemy import select

from admin.schemas import ProductInput, ProductUpdate
from admin.services import products
from core.models import Product

PRODUCT_HEADERS = ("Артикул","Версия","Название","Цена, коп.","Скидка, %","Остаток","Публикация")
VARIANT_HEADERS = ("Артикул","Ключ варианта","Размер","Рост","Цвет","Остаток")
MAX_PRODUCTS = 1000
MAX_VARIANTS = 5000


def workbook(sheets):
    wb=Workbook()
    wb.remove(wb.active)
    for title, headers, rows in sheets:
        ws=wb.create_sheet(title)
        ws.append(headers)
        for c in ws[1]:
            c.font=Font(bold=True,color="FFFFFF")
            c.fill=PatternFill("solid",fgColor="202421")
        for i,row in enumerate(rows,2):
            ws.append(row)
            # Treat imported strings as literal text, never as Excel formulas.
            for c in ws[i]:
                if isinstance(c.value,str):
                    c.data_type="s"
        ws.freeze_panes="A2"
        ws.auto_filter.ref=ws.dimensions
        for i,name in enumerate(headers,1):
            ws.column_dimensions[get_column_letter(i)].width=max(16,min(48,len(name)+7))
    output=BytesIO()
    wb.save(output)
    return output.getvalue()


def invalid(message):
    raise HTTPException(422,message)


def read_sheet(ws, headers, limit):
    if ws.max_row and ws.max_row > limit+1 or ws.max_column and ws.max_column > len(headers):
        invalid(f"Слишком много строк или столбцов в листе «{ws.title}»")
    iterator=ws.iter_rows(max_col=len(headers))
    if tuple(c.value for c in next(iterator,()))!=headers:
        invalid(f"Неверные заголовки листа «{ws.title}»")
    rows=[]
    for i,cells in enumerate(iterator,2):
        if i>limit+1:
            invalid("Превышен лимит строк")
        if any(c.data_type=="f" for c in cells):
            invalid(f"Формулы запрещены (лист «{ws.title}», строка {i})")
        values=tuple(c.value for c in cells)
        if any(v is not None for v in values):
            rows.append((i,values))
    return rows


def parse(raw):
    try:
        with ZipFile(BytesIO(raw)) as archive:
            entries=archive.infolist()
            if len(entries)>100 or sum(e.file_size for e in entries)>25*1024*1024:
                invalid("Слишком большой XLSX")
        wb=load_workbook(BytesIO(raw),read_only=True,data_only=False,keep_links=False)
        try:
            if "Товары" not in wb.sheetnames or set(wb.sheetnames)-{"Товары","Варианты"}:
                invalid("Используйте шаблон «Товары» и «Варианты»")
            return (read_sheet(wb["Товары"],PRODUCT_HEADERS,MAX_PRODUCTS),
                    read_sheet(wb["Варианты"],VARIANT_HEADERS,MAX_VARIANTS) if "Варианты" in wb.sheetnames else [])
        finally:
            wb.close()
    except HTTPException:
        raise
    except Exception:
        invalid("Файл не является корректной таблицей XLSX")


def text(value, maximum, optional=False):
    if value is None and optional:
        return ""
    if not isinstance(value,str) or len(value.strip())>maximum or not value.strip() and not optional:
        invalid("Недопустимый текст")
    return value.strip()


def integer(value, minimum, maximum):
    if type(value) is not int or not minimum<=value<=maximum:
        invalid("Ожидается целое число в допустимом диапазоне")
    return value


async def apply(db, parsed):
    rows, variants=parsed
    if not rows:
        invalid("Нет строк товаров")
    variant_map={}
    for i,(sku,key,size,height,color,stock) in variants:
        try:
            sku=text(sku,64).upper()
            key=text(key,32)
            variant_map.setdefault(sku,{})
            if key in variant_map[sku]:
                invalid("Повтор варианта")
            variant_map[sku][key]=(text(size,32,True),text(height,32,True),text(color,64,True),integer(stock,0,999999999))
        except HTTPException as e:
            invalid(f"Варианты, строка {i}: {e.detail}")
    seen=set()
    counts={"created":0,"updated":0}
    for i,(sku,version,name,price,discount,stock,published) in rows:
        try:
            sku=text(sku,64).upper()
            if sku in seen:
                invalid("Повтор артикула")
            seen.add(sku)
            if type(published) is bool:
                visibility=published
            elif type(published) is int and published in (0,1):
                visibility=bool(published)
            else:
                invalid("Публикация должна быть 0 или 1")
            values=dict(sku=sku,name=text(name,160),price_kopecks=integer(price,0,999999999999),
                        discount_percent=integer(discount,0,99),stock=integer(stock,0,999999999),published=visibility)
            item=await db.scalar(select(Product).where(Product.sku==sku).with_for_update())
            options=variant_map.pop(sku,{})
            if item is None:
                if version not in (None,0) or options:
                    invalid("Для нового товара оставьте версию пустой и добавьте варианты через админку")
                await products.create(db,ProductInput(**values))
                counts["created"]+=1
                continue
            if type(version) is not int or version!=item.version or item.archived:
                raise HTTPException(409,"Версия изменилась или товар в архиве. Скачайте свежий файл")
            if item.variants:
                if set(options) != {v.key for v in item.variants}:
                    invalid("Для товара с вариантами сохраните все его строки на листе «Варианты»")
                selected=[]
                for v in item.variants:
                    size,height,color,amount=options[v.key]
                    if (size,height,color)!=(v.size,v.height,v.color):
                        invalid("Ключ и характеристики варианта нельзя менять в Excel")
                    selected.append(dict(size=size,height=height,color=color,stock=amount))
                values["variants"]=selected
                values["stock"]=sum(v["stock"] for v in selected)
            elif options:
                invalid("Нельзя добавлять новые варианты через Excel")
            else:
                values["variants"]=[]
            data=ProductUpdate(**values,version=version,description=item.description,tags=item.tags,
                audience=item.audience,attributes=item.attributes,size_guide=item.size_guide,color_photos=item.color_photos)
            await products.update(db,item.id,data)
            counts["updated"]+=1
        except ValidationError:
            invalid(f"Товары, строка {i}: Проверьте цену, характеристики и остаток")
        except HTTPException as e:
            raise HTTPException(e.status_code,f"Товары, строка {i}: {e.detail}") from None
    if variant_map:
        invalid("Указаны варианты без соответствующего товара")
    return counts
