from typing import Annotated

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from admin.dependencies import DB, require_access
from core.crud.commerce import delivery_settings
from core.models import PromoCode

router = APIRouter(prefix="/commerce", dependencies=[Depends(require_access("commerce"))])
Code = Annotated[str, Path(pattern=r"^[A-Z0-9_-]{1,32}$")]
Amount = Annotated[int, Field(ge=0, le=999999999999)]


class Input(BaseModel):
    model_config = ConfigDict(strict=True, str_strip_whitespace=True, extra="forbid")


class Delivery(Input):
    pickup_enabled: bool
    delivery_enabled: bool
    delivery_fee: Amount | None
    free_from: Amount | None
    pickup_details: str = Field(max_length=500)
    delivery_details: str = Field(max_length=500)


class Coupon(Input):
    percent: int = Field(ge=1, le=99)
    minimum: Amount
    enabled: bool
    expires: int | None = Field(ge=0, le=253402300799)


@router.get("")
async def listing(db: DB):
    return {"delivery": await delivery_settings(db), "promos": list(await db.scalars(
        select(PromoCode).order_by(PromoCode.code)))}


@router.put("/delivery")
async def configure(data: Delivery, db: DB):
    config = await delivery_settings(db, lock=True)
    for name, value in data.model_dump().items():
        setattr(config, name, value)
    return config


@router.put("/promos/{code}")
async def coupon(code: Code, data: Coupon, db: DB):
    row = await db.get(PromoCode, code, with_for_update=True)
    if row is None:
        row = PromoCode(code=code)
        db.add(row)
    for name, value in data.model_dump().items():
        setattr(row, name, value)
    return row
