from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.exc import StaleDataError

from admin.schemas import ProductInput, ProductUpdate
from core.crud import products
from core.models import Product

CONFLICT = "Товар уже изменён. Обновите список и повторите действие."


async def read(db: AsyncSession, item_id: int, version: int | None = None):
    item = await products.get(db, item_id)
    if item is None:
        raise HTTPException(404, "Товар не найден")
    if version is not None and version != item.version:
        raise HTTPException(409, CONFLICT)
    return item


async def persist(db: AsyncSession, item: Product):
    try:
        return await products.save(db, item)
    except StaleDataError:
        raise HTTPException(409, CONFLICT) from None
    except IntegrityError as error:
        if ("UNIQUE constraint failed: products.sku" in str(error.orig)
                or getattr(error.orig, "sqlstate", None) == "23505"):
            raise HTTPException(409, "Этот артикул уже занят") from None
        raise


async def create(db: AsyncSession, data: ProductInput):
    return await persist(db, Product(**data.model_dump()))


async def update(db: AsyncSession, item_id: int, data: ProductUpdate):
    item = await read(db, item_id, data.version)
    if item.archived:
        raise HTTPException(409, "Сначала восстановите товар")
    item.name, item.sku = data.name, data.sku
    item.price_kopecks, item.stock = data.price_kopecks, data.stock
    return await persist(db, item)


async def set_archived(db: AsyncSession, item_id: int, version: int, archived: bool):
    item = await read(db, item_id, version)
    item.archived = archived
    return await persist(db, item)
