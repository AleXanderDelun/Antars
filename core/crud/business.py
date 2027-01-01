from time import time
from uuid import uuid4

from fastapi import HTTPException

from core.broker import enqueue
from core.crud import orders
from core.models import BusinessRequest, Organization, Seller, Order
from core.schemas.business import WholesaleCheckout


def organization_view(row):
    return dict(details=row.details, verified=row.verified, version=row.version) if row else None


async def request_view(db, row):
    order = await db.get(Order, row.order_id) if row.order_id else None
    status = row.status
    if status == "offered" and row.offer["expires"] <= int(time()):
        status = "expired"
    return dict(id=row.id, customer_id=row.customer_id, created=row.created, status=status,
                organization=row.organization, lines=row.lines, method=row.method, address=row.address,
                comment=row.comment, offer=row.offer, order_id=row.order_id,
                order_status=order.status if order else None, order_created=order.created if order else None, version=row.version)


async def get_request(db, number, customer_id=None, lock=False):
    row = await db.get(BusinessRequest, number, with_for_update=lock)
    if not row or (customer_id is not None and row.customer_id != customer_id):
        raise HTTPException(404, "Заявка не найдена")
    return row


async def create(db, customer, data):
    org = await db.get(Organization, customer.id)
    if not org:
        raise HTTPException(422, "Заполните реквизиты организации")
    items = await orders.inventory(db, {l.product_id for l in data.lines})
    lines = []
    for line in data.lines:
        item = items.get(line.product_id)
        if not item or item.archived or not item.published:
            orders.conflict("Товар недоступен")
        target = orders.targets(item, line.variant)[-1]
        lines.append(dict(**line.model_dump(), name=item.name, sku=item.sku,
                          size=getattr(target,"size",""), color=getattr(target,"color",""),
                          height=getattr(target,"height",""), retail_price=item.selling_price))
    row = BusinessRequest(customer_id=customer.id, organization={**org.details, "email":customer.email},
                          organization_version=org.version, lines=lines, created=int(time()), status="new",
                          method=data.method, address=data.address, comment=data.comment)
    db.add(row)
    await orders.flush(db)
    return row


async def verified(db, row):
    org = await db.get(Organization, row.customer_id, with_for_update=True)
    snapshot = {k:v for k,v in row.organization.items() if k != "email"}
    if not org or not org.verified or org.details != snapshot:
        orders.conflict("Проверьте реквизиты организации или создайте новую заявку")


async def offer(db, row, data):
    if row.version != data.version or row.status not in ("new", "offered"):
        orders.conflict()
    await verified(db, row)
    seller = await db.get(Seller, 1)
    if not seller:
        raise HTTPException(422, "Сначала заполните реквизиты продавца")
    if len(data.prices) != len(row.lines) or (row.method == "pickup" and data.delivery_fee):
        raise HTTPException(422, "Проверьте цены и стоимость получения")
    lines = [{**line, "price":price} for line,price in zip(row.lines,data.prices)]
    subtotal = sum(l["price"] * l["quantity"] for l in lines)
    total = subtotal + data.delivery_fee
    if not 0 < total <= 999999999999999:
        raise HTTPException(422, "Проверьте итоговую стоимость")
    now = int(time())
    row.offer = dict(lines=lines, subtotal=subtotal, delivery_fee=data.delivery_fee,
                     total=total, terms=data.terms, seller=seller.details,
                     issued=now, expires=now + data.valid_days * 86400)
    row.status = "offered"
    row.version += 1
    await orders.flush(db)
    enqueue(db, "business.offered", row.customer_id)
    return row


async def accept(db, row, version):
    if row.status == "accepted" and row.order_id:
        return row
    if row.version != version or row.status != "offered" or row.offer["expires"] <= int(time()):
        orders.conflict("Предложение изменилось или истекло")
    await verified(db, row)
    # Update the version before creating the order, guarding concurrent acceptance.
    row.version += 1
    row.status = "accepted"
    await orders.flush(db)
    offer = row.offer
    data = WholesaleCheckout(
        request_key=uuid4().hex, customer=row.organization["contact"], phone=row.organization["phone"],
        method=row.method, address=row.address, comment=f"Корпоративная заявка №{row.id}",
        expected_total=offer["total"], expected_delivery=offer["delivery_fee"],
        lines=[{k:l[k] for k in ("product_id","variant","quantity","price")} for l in offer["lines"]]
    )
    receipt = await orders.place(db, data, row.customer_id, wholesale_fee=offer["delivery_fee"])
    row.order_id = receipt["number"]
    await orders.flush(db)
    return row


async def reject(db, row, version):
    if row.version != version or row.status not in ("new","offered"):
        orders.conflict()
    row.status = "declined"
    row.version += 1
    await orders.flush(db)
    return row
