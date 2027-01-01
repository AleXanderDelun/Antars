from time import time

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm.exc import StaleDataError

from core.broker import enqueue
from core.crud import commerce
from core.models import Order, Product, CustomerOrder

NEXT = {
    "new": ["confirmed", "cancelled"],
    "confirmed": ["ready", "cancelled"],
    "ready": ["completed", "cancelled"],
    "cancelled": [],
    "completed": [],
}


def conflict(message="Остатки или статус изменились. Обновите страницу."):
    raise HTTPException(409, message)


async def inventory(db, ids):
    query = select(Product).where(Product.id.in_(ids)).order_by(Product.id).with_for_update()
    return {p.id: p for p in await db.scalars(query)}


def targets(item, key):
    if not item:
        conflict()
    if not item.variants and key is None:
        return [item]
    variant = next((v for v in item.variants if v.key == key), None)
    if not variant:
        conflict("Вариант недоступен. Обновите страницу.")
    return [item, variant]


async def flush(db):
    try:
        await db.flush()
    except StaleDataError:
        conflict()


async def by_key(db, key):
    return await db.scalar(select(Order).where(Order.request_key == key))


def receipt(order, data):
    fields = ("customer", "phone", "method", "address", "comment", "promo_code")
    if any(getattr(order, k) != getattr(data, k) for k in fields) or [
        {k: line[k] for k in ("product_id", "variant", "quantity", "price")}
        for line in order.lines
    ] != [line.model_dump() for line in data.lines]:
        conflict("Номер запроса уже использован")
    if data.expected_total is not None and (data.expected_total != order.total or
                                            data.expected_delivery != order.delivery_fee):
        conflict("Сумма заказа изменилась")
    return {"number": order.id, "status": order.status, **commerce.totals(order)}


async def existing_receipt(db, order, data, customer_id):
    owner = await commerce.owner(db, order.id)
    if owner is not None and owner != customer_id:
        conflict("Номер запроса уже использован")
    return receipt(order, data)


async def quote(db, data):
    items = await inventory(db, {line.product_id for line in data.lines})
    subtotal = 0
    for line in data.lines:
        item = items.get(line.product_id)
        if not item or item.archived or not item.published or item.selling_price != line.price:
            conflict("Товар или цена изменились. Обновите корзину.")
        if any(row.stock - row.reserved < line.quantity for row in targets(item, line.variant)):
            conflict("Недостаточно товара на складе")
        subtotal += item.selling_price * line.quantity
    # Several variants of the same product also share its overall stock.
    for item in items.values():
        if sum(l.quantity for l in data.lines if l.product_id == item.id) > item.stock - item.reserved:
            conflict("Недостаточно товара на складе")
    return await commerce.estimate(db, subtotal, data.method, data.promo_code)


async def place(db, data, customer_id=None, *, wholesale_fee=None):
    existing = await by_key(db, data.request_key)
    if existing:
        return await existing_receipt(db, existing, data, customer_id)
    # Insert first so SQLite serializes writers before they read stock.
    order = Order(version=1, **data.model_dump(exclude={"lines", "expected_total", "expected_delivery"}), lines=[], total=0,
                  status="new", created=int(time()))
    db.add(order)
    await flush(db)
    if customer_id:
        db.add(CustomerOrder(order_id=order.id, customer_id=customer_id))
    items = await inventory(db, {line.product_id for line in data.lines})
    snapshot = []
    for line in data.lines:
        item = items.get(line.product_id)
        if not item or item.archived or not item.published:
            conflict("Товар больше не продаётся")
        if wholesale_fee is None and item.selling_price != line.price:
            conflict("Цена изменилась. Обновите корзину.")
        rows = targets(item, line.variant)
        for row in rows:
            if row.stock - row.reserved < line.quantity:
                conflict("Недостаточно товара на складе. Обновите корзину.")
            row.reserved += line.quantity
        option = rows[-1]
        snapshot.append(dict(**line.model_dump(), name=item.name, sku=item.sku,
                             size=getattr(option, "size", ""), height=getattr(option, "height", ""),
                             color=getattr(option, "color", "")))
        order.total += line.price * line.quantity
    if wholesale_fee is None:
        quote = await commerce.estimate(db, order.total, data.method, data.promo_code, lock=True)
    else:
        # Only the accepted, stored corporate offer can supply these values.
        quote = dict(subtotal=order.total, promo_discount=0, delivery_fee=wholesale_fee,
                     total=order.total + wholesale_fee)
    if data.expected_total is not None and (data.expected_total != quote["total"] or
                                            data.expected_delivery != quote["delivery_fee"]):
        conflict("Стоимость изменилась. Пересчитайте заказ.")
    for key, value in quote.items():
        setattr(order, key, value)
    order.lines = snapshot
    if customer_id:
        enqueue(db, "order.new", customer_id, order.id)
    await flush(db)
    return receipt(order, data)


async def transition(db, number, status, version):
    order = await db.get(Order, number, with_for_update=True)
    if not order:
        raise HTTPException(404, "Заказ не найден")
    if order.version != version or status not in NEXT[order.status]:
        conflict()
    if status == "cancelled" and order.shipment_status in ("in_transit", "delivered"):
        conflict("Заказ уже отправлен. Сначала согласуйте возврат.")
    if status == "completed" and order.shipment_status == "in_transit":
        conflict("Сначала отметьте получение отправления")
    order.status = status
    order.version += 1
    await flush(db)
    if status in ("completed", "cancelled"):
        items = await inventory(db, {line["product_id"] for line in order.lines})
        for line in order.lines:
            for row in targets(items.get(line["product_id"]), line["variant"]):
                qty = line["quantity"]
                if row.reserved < qty or row.stock < row.reserved:
                    conflict()
                row.reserved -= qty
                if status == "completed":
                    row.stock -= qty
        await flush(db)
    customer_id = await db.scalar(select(CustomerOrder.customer_id).where(CustomerOrder.order_id == number))
    if customer_id:
        enqueue(db, f"order.{status}", customer_id, number)
    return order
