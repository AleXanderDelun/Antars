from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.models import Product


async def page(db: AsyncSession, archived: bool, before: int | None, limit: int):
    query = select(Product).where(Product.archived == archived)
    if before is not None:
        query = query.where(Product.id < before)
    return list(await db.scalars(query.order_by(Product.id.desc()).limit(limit)))


async def get(db: AsyncSession, item_id: int):
    return await db.get(Product, item_id)


async def save(db: AsyncSession, item: Product):
    db.add(item)
    await db.flush()
    return item
