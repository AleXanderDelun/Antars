from time import time

from fastapi import HTTPException
from sqlalchemy import select

from core.models import DeliverySettings, PromoCode, CustomerOrder


async def delivery_settings(db, lock=False):
    return await db.get(DeliverySettings, 1, with_for_update=lock)


async def estimate(db, subtotal, method, code, lock=False):
    config = await delivery_settings(db, lock)
    if not getattr(config, method + "_enabled"):
        raise HTTPException(409, "Этот способ получения сейчас недоступен")
    discount = 0
    if code:
        promo = await db.get(PromoCode, code, with_for_update=lock)
        if not promo or not promo.enabled or (promo.expires is not None and promo.expires <= time()):
            raise HTTPException(422, "Промокод недействителен")
        if subtotal < promo.minimum:
            raise HTTPException(422, "Сумма заказа недостаточна для промокода")
        discount = min(subtotal, (subtotal * promo.percent + 50) // 100)
    net = subtotal - discount
    delivery_fee = 0 if method == "pickup" else config.delivery_fee
    if method == "delivery" and config.free_from is not None and net >= config.free_from:
        delivery_fee = 0
    return dict(subtotal=subtotal, promo_discount=discount, delivery_fee=delivery_fee,
                total=net + (delivery_fee or 0))


def totals(order):
    return dict(subtotal=order.subtotal if order.subtotal is not None else order.total,
                promo_discount=order.promo_discount, promo_code=order.promo_code,
                delivery_fee=order.delivery_fee, total=order.total)


def shipment(order):
    return dict(carrier=order.carrier, tracking_number=order.tracking_number,
                shipment_status=order.shipment_status)


async def owner(db, number):
    return await db.scalar(select(CustomerOrder.customer_id).where(CustomerOrder.order_id == number))
