import asyncio
from datetime import datetime, timezone
from time import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import or_, select

from admin.dependencies import DB, CurrentAdmin, audit_details, record, require_access
from admin.services import excel
from core.models import Order, Product

router=APIRouter(prefix="/excel")


def download(body, name):
    return Response(body, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition":f'attachment; filename="{name}.xlsx"', "Cache-Control":"no-store"})


@router.get("/products",dependencies=[Depends(require_access("products"))])
async def export_products(db: DB,search: str=Query("",max_length=120)):
    stmt=select(Product).where(~Product.archived).order_by(Product.id).limit(excel.MAX_PRODUCTS+1)
    if search.strip():
        stmt=stmt.where(or_(Product.name.icontains(search.strip(),autoescape=True),
                            Product.sku.icontains(search.strip(),autoescape=True)))
    items=list(await db.scalars(stmt))
    if len(items)>excel.MAX_PRODUCTS or sum(len(p.variants) for p in items)>excel.MAX_VARIANTS:
        raise HTTPException(422,"Сузьте выборку поиском")
    rows=[(p.sku,p.version,p.name,p.price_kopecks,p.discount_percent,p.stock,int(p.published)) for p in items]
    variants=[(p.sku,v.key,v.size,v.height,v.color,v.stock) for p in items for v in p.variants]
    body=await asyncio.to_thread(excel.workbook,[("Товары",excel.PRODUCT_HEADERS,rows),
                                                 ("Варианты",excel.VARIANT_HEADERS,variants)])
    return download(body,"antars-products")


@router.post("/products",dependencies=[Depends(require_access("products"))])
async def import_products(request: Request,db: DB):
    raw=bytearray()
    async for chunk in request.stream():
        if len(raw)+len(chunk)>5*1024*1024:
            raise HTTPException(413,"Файл больше 5 МБ")
        raw.extend(chunk)
    parsed=await asyncio.to_thread(excel.parse,bytes(raw))
    result=await excel.apply(db,parsed)
    audit_details(db,result)
    return result


@router.get("/orders",dependencies=[Depends(require_access("orders"))])
async def export_orders(db: DB,admin: CurrentAdmin,days: int=Query(30,ge=1,le=90)):
    rows=list(await db.scalars(select(Order).where(Order.created>=int(time())-days*86400)
                              .order_by(Order.id.desc()).limit(2001)))
    if len(rows)>2000 or sum(len(o.lines) for o in rows)>20000:
        raise HTTPException(422,"Выберите более короткий период")
    summary=[(o.id,datetime.fromtimestamp(o.created,timezone.utc).isoformat(),o.status,o.customer,o.phone,o.method,
             o.subtotal if o.subtotal is not None else o.total,o.promo_discount,o.delivery_fee,o.total) for o in rows]
    lines=[(o.id,l["sku"],l["name"],l["size"],l["height"],l["color"],l["quantity"],l["price"]) for o in rows for l in o.lines]
    body=await asyncio.to_thread(excel.workbook,[
        ("Заказы",("Номер","Дата UTC","Статус","Покупатель","Телефон","Получение","Товары, коп.","Скидка, коп.","Доставка, коп.","Итого, коп."),summary),
        ("Позиции",("Номер","Артикул","Название","Размер","Рост","Цвет","Количество","Цена, коп."),lines)])
    record(db,admin,"EXPORT","/api/excel/orders")
    audit_details(db,{"days":days,"orders":len(rows)})
    return download(body,"antars-orders")
