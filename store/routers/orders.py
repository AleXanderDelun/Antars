from store.routers.account import Auth, identify
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from core.crud import orders, commerce
from core.database import get_session

router = APIRouter(prefix="/orders")


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Line(Input):
    product_id: int = Field(gt=0, le=2147483647)
    variant: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    quantity: int = Field(ge=1, le=100)
    price: int = Field(ge=0, le=999999999999)


class Quote(Input):
    method: Literal["pickup", "delivery"]
    promo_code: str = Field(default="", max_length=32, pattern=r"^[a-zA-Z0-9_-]*$")
    lines: list[Line] = Field(min_length=1, max_length=50)

    @field_validator("promo_code")
    @classmethod
    def normalize(cls, value):
        return value.upper()

    @model_validator(mode="after")
    def unique_lines(self):
        if len({(line.product_id, line.variant) for line in self.lines}) != len(self.lines):
            raise ValueError("Повтор позиции")
        return self


class Checkout(Quote):
    expected_total: int | None = Field(default=None, ge=0)
    expected_delivery: int | None = Field(default=None, ge=0)
    request_key: str = Field(pattern=r"^[a-f0-9]{32}$")
    customer: str = Field(min_length=2, max_length=120)
    phone: str = Field(max_length=32, pattern=r"^\+?[0-9 ()-]+$")
    address: str = Field(default="", max_length=500)
    comment: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def validate_order(self):
        if not 10 <= sum(c.isdigit() for c in self.phone) <= 15:
            raise ValueError("Проверьте телефон")
        if self.method == "delivery" and len(self.address) < 5:
            raise ValueError("Укажите адрес доставки")
        if self.method == "pickup":
            self.address = ""
        return self


@router.post("", status_code=201)
async def checkout(data: Checkout, auth: Auth = None, db: AsyncSession = Depends(get_session)):
    customer_id = None
    try:
        async with db.begin():
            user = await identify(db, auth) if auth is not None else None
            customer_id = user.id if user else None
            return await orders.place(db, data, customer_id)
    except IntegrityError:
        existing = await orders.by_key(db, data.request_key)
        if existing:
            return await orders.existing_receipt(db, existing, data, customer_id)
        raise HTTPException(409, "Не удалось создать заказ. Проверьте корзину.") from None


@router.get("/methods")
async def methods(db: AsyncSession = Depends(get_session)):
    config = await commerce.delivery_settings(db)
    return {key: getattr(config, key) for key in ("pickup_enabled", "delivery_enabled",
        "delivery_fee", "free_from", "pickup_details", "delivery_details")}


@router.post("/quote")
async def quote(data: Quote, db: AsyncSession = Depends(get_session)):
    return await orders.quote(db, data)
