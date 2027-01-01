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


async def storefront_categories(db):
    rows = await categories(db)
    by_key = {row.key: row for row in rows}

    def shown(row):
        while row:
            if not row.visible:
                return False
            row = by_key.get(row.parent)
        return True

    return [row for row in rows if shown(row)]
