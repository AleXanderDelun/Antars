from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from admin.routers.auth import require_token
from admin.schemas import ProductInput, ProductView
from core.database import get_session
from core.models import Product

router = APIRouter(prefix="/products", dependencies=[Depends(require_token)])
DB = Annotated[AsyncSession, Depends(get_session)]


@router.get("")
async def products(db: DB) -> list[ProductView]:
    return list(await db.scalars(select(Product).order_by(Product.id.desc())))


async def save(db: AsyncSession, item: Product):
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Этот артикул уже занят") from None
    return item


@router.post("", status_code=201)
async def create(data: ProductInput, db: DB) -> ProductView:
    item = Product(**data.model_dump())
    db.add(item)
    return await save(db, item)


@router.put("/{item_id}")
async def edit(item_id: int, data: ProductInput, db: DB) -> ProductView:
    item = await db.get(Product, item_id)
    if item is None:
        raise HTTPException(404, "Товар не найден")
    for field, value in data.model_dump().items():
        setattr(item, field, value)
    return await save(db, item)
