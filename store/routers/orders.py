from store.routers.account import Auth, identify

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from core.crud import orders, commerce
from core.schemas.order import Checkout, Quote
from core.database import get_session

router = APIRouter(prefix="/orders")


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
