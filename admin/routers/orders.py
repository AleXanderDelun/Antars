from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from admin.dependencies import DB, require_token
from core.crud import orders
from core.models import Order

router = APIRouter(prefix="/orders", dependencies=[Depends(require_token)])


class Change(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    status: str
    version: int = Field(ge=1)


def view(order):
    result = {k: getattr(order, k) for k in (
        "id", "status", "version", "created", "customer", "phone", "method",
        "address", "comment", "lines", "total"
    )}
    return dict(result, actions=orders.NEXT[order.status])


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
    return view(await orders.transition(db, number, data.status, data.version))
