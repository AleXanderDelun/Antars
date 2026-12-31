from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.models import Category, Product


async def categories(db: AsyncSession, keys=None):
    stmt = select(Category).order_by(Category.position, Category.key)
    if keys is not None:
        stmt = stmt.where(Category.key.in_(keys))
    return list(await db.scalars(stmt))


async def visible(db: AsyncSession):
    stmt = select(Product).where(Product.published, ~Product.archived).order_by(Product.id.desc())
    return list(await db.scalars(stmt))
