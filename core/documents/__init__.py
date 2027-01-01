"""Generate printable Russian-language corporate documents from stored snapshots."""
from io import BytesIO
from pathlib import Path
from datetime import datetime, timezone
from xml.sax.saxutils import escape

from fastapi import HTTPException, Response
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

pdfmetrics.registerFont(TTFont("AntarsSans", str(Path(__file__).with_name("DejaVuSans.ttf"))))


def money(value):
    return f"{value // 100:,}".replace(",", " ") + f",{value % 100:02d} ₽"


def date(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%d.%m.%Y")


def build(row, kind):
    offer = row["offer"]
    seller = offer["seller"]
    buyer = row["organization"]
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, rightMargin=16*mm, leftMargin=16*mm,
                            topMargin=17*mm, bottomMargin=17*mm)
    normal = ParagraphStyle("normal", fontName="AntarsSans", fontSize=9, leading=13, splitLongWords=True)
    heading = ParagraphStyle("heading", parent=normal, fontSize=16, leading=21, spaceAfter=12, textColor=colors.HexColor("#17191e"))
    small = ParagraphStyle("small", parent=normal, fontSize=8, leading=11)
    def p(value, style=normal):
        return Paragraph(escape(str(value)).replace("\n","<br/>"),style)
    title = f"Счёт на оплату № {row['order_id']}" if kind == "invoice" else f"Коммерческое предложение № {row['id']}"
    story = [p("АНТАРС", heading), p(title, heading), p("Дата: " + date(row["order_created"] if kind == "invoice" else offer["issued"])),
             Spacer(1,8)]
    def details(label, entity):
        text = f"{label}: {entity['name']} · ИНН {entity['inn']}"
        for key, name in (("kpp","КПП"),("ogrn","ОГРН")):
            if entity.get(key):
                text += f" · {name} {entity[key]}"
        return [p(text), p("Адрес: " + entity["address"]), Spacer(1,5)]
    story += details("Поставщик",seller)
    if kind == "invoice":
        story += [p(f"Банк: {seller['bank']} · БИК {seller['bik']}"),
                  p("Расчётный счёт: "+seller["account"]), p("Корр. счёт: "+seller["correspondent"]), Spacer(1,6)]
    story += details("Покупатель",buyer)
    story += [p("Действует до: "+date(offer["expires"])+" (UTC)") if kind=="offer" else p(f"Заказ № {row['order_id']}, заявка № {row['id']}"), Spacer(1,10)]
    rows = [[p(v,small) for v in ("№","Товар / вариант","Кол-во","Цена","Сумма")]]
    for i,line in enumerate(offer["lines"],1):
        name = " · ".join(str(line[k]) for k in ("sku","name","size","height","color") if line.get(k))
        rows.append([p(i,small),p(name,small),p(line["quantity"],small),p(money(line["price"]),small),
                     p(money(line["price"]*line["quantity"]),small)])
    widths=[10,78,17,35,38]
    table=Table(rows,colWidths=[w*mm for w in widths],repeatRows=1,hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND",(0,0),(-1,0),colors.HexColor("#e9e9eb")),
        ("VALIGN",(0,0),(-1,-1),"TOP"),("LINEBELOW",(0,0),(-1,-1),0.4,colors.HexColor("#d9d9db")),
        ("TOPPADDING",(0,0),(-1,-1),6),("BOTTOMPADDING",(0,0),(-1,-1),6)]))
    story += [table, Spacer(1,12), p("Товары: "+money(offer["subtotal"])),
              p("Доставка: "+money(offer["delivery_fee"])), p("Итого: "+money(offer["total"]), heading),
              p("Налоговые условия: "+seller["tax_note"]),
              p("Получение: "+("Самовывоз" if row["method"]=="pickup" else row["address"]))]
    if offer["terms"]:
        story.append(p("Условия: "+offer["terms"]))
    if kind == "invoice":
        story.append(p("Назначение платежа: оплата заказа № "+str(row["order_id"])))
    doc.build(story)
    return buf.getvalue()


async def document(db, row, kind):
    import asyncio
    from core.crud.business import request_view
    data = await request_view(db,row)
    if not row.offer:
        raise HTTPException(404, "Предложение ещё не подготовлено")
    if kind == "invoice" and (row.status != "accepted" or data["order_status"] == "cancelled"):
        raise HTTPException(409, "Счёт доступен по принятому действующему заказу")
    body = await asyncio.to_thread(build, data, kind)
    return Response(body, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="antars-{kind}-{row.id}.pdf"', "Cache-Control":"no-store"})
