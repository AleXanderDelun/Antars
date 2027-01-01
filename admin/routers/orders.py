from typing import Literal

from fastapi import APIRouter, Depends, Query, Response, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from admin.dependencies import DB, audit_details, require_access
from core.crud import orders, commerce
from core.broker import enqueue
from core.models import Order

router = APIRouter(prefix="/orders", dependencies=[Depends(require_access("orders"))])


class Change(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    status: str
    version: int = Field(ge=1)


def view(order):
    result = {k: getattr(order, k) for k in (
        "id", "status", "version", "created", "customer", "phone", "method",
        "address", "comment", "lines", "total"
    )}
    actions = [a for a in orders.NEXT[order.status]
               if not (a == "cancelled" and order.shipment_status in ("in_transit", "delivered"))
               and not (a == "completed" and order.shipment_status == "in_transit")]
    return dict(result, **commerce.shipment(order), subtotal=commerce.totals(order)["subtotal"],
                promo_code=order.promo_code, promo_discount=order.promo_discount,
                delivery_fee=order.delivery_fee, actions=actions)


@router.get("")
async def listing(db: DB, response: Response, status: str = "", before: int | None = Query(None, ge=1)):
    response.headers["Cache-Control"] = "no-store"
    stmt = select(Order).order_by(Order.id.desc()).limit(50)
    if status:
        stmt = stmt.where(Order.status == status)
    if before:
        stmt = stmt.where(Order.id < before)
    return [view(row) for row in await db.scalars(stmt)]


@router.patch("/{number}")
async def change(number: int, data: Change, db: DB, response: Response):
    response.headers["Cache-Control"] = "no-store"
    order = await orders.transition(db, number, data.status, data.version)
    audit_details(db, {"order_id": number, "status": order.status})
    return view(order)

class Tracking(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)
    version: int = Field(ge=1)
    carrier: str = Field(max_length=90)
    tracking_number: str = Field(max_length=120)
    shipment_status: Literal["", "in_transit", "delivered"]


@router.patch("/{number}/tracking")
async def tracking(number: int, data: Tracking, db: DB):
    order = await db.get(Order, number, with_for_update=True)
    if not order:
        raise HTTPException(404, "Заказ не найден")
    if order.version != data.version or order.method != "delivery" or order.status not in ("ready", "completed"):
        orders.conflict("Трекинг доступен для собранных заказов с доставкой")
    if data.shipment_status and not (data.carrier and data.tracking_number):
        raise HTTPException(422, "Укажите службу доставки и номер отправления")
    if (order.shipment_status == "delivered" and data.shipment_status != "delivered" or
            order.shipment_status == "in_transit" and not data.shipment_status):
        orders.conflict("Нельзя вернуть отправление к предыдущему статусу")
    previous = order.shipment_status
    for key in ("carrier", "tracking_number", "shipment_status"):
        setattr(order, key, getattr(data, key))
    order.version += 1
    await orders.flush(db)
    customer_id = await commerce.owner(db, number)
    if customer_id and previous != order.shipment_status:
        enqueue(db, "shipment." + order.shipment_status, customer_id, number)
    audit_details(db, {"order_id": number, "shipment_status": order.shipment_status})
    return view(order)
