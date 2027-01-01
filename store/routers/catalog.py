import logging
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.cache import Cache, get_cache
from core.models import CatalogRevision
from core.crud import catalog, products
from core.database import get_session
from core.config import settings
from core.media import photo_path, category_path

router = APIRouter(prefix="/catalog")
DB = Annotated[AsyncSession, Depends(get_session)]


@router.get("")
async def listing(db: DB, cache: Annotated[Cache, Depends(get_cache)]):
    ttl = settings.catalog_cache_seconds
    revision = await db.scalar(select(CatalogRevision.value).where(CatalogRevision.id == 1)) if ttl else None
    key = f"antars:catalog:v1:{revision}:{int(settings.show_demo_products)}"
    if revision:
        try:
            cached = await cache.get(key)
            if cached is not None:
                return Response(cached, media_type="application/json")
        except Exception:
            logging.exception("Catalog cache read failed")
    data = {
        "show_demo_products": settings.show_demo_products,
        "categories": await catalog.storefront_categories(db),
        "products": [
            dict(id=p.id, name=p.name, sku=p.sku, description=p.description, price_kopecks=p.selling_price, tags=p.tags,
                 discount_percent=p.discount_percent, old_price_kopecks=p.price_kopecks if p.discount_percent else None,
                 stock=p.stock - p.reserved, audience=p.audience, photos=p.photos, attributes=p.attributes,
                 size_guide=p.size_guide, color_photos=p.color_photos,
                 variants=[dict(key=v.key, size=v.size, height=v.height, color=v.color, stock=v.stock - v.reserved)
                           for v in p.variants])
            for p in await catalog.visible(db)
        ],
    }
    response = JSONResponse(jsonable_encoder(data))
    if revision:
        try:
            await cache.set(key, response.body, ttl)
        except Exception:
            logging.exception("Catalog cache write failed")
    return response


@router.get("/{item_id}/{key}/{size}")
async def photo(item_id: int, key: UUID, size: Literal["thumbnail", "medium", "large"], db: DB):
    item = await products.get(db, item_id)
    if not item or item.archived or not item.published or key.hex not in item.photos:
        raise HTTPException(404)
    return FileResponse(photo_path(item_id, key, size), headers={"Cache-Control": "no-cache"})


@router.get("/categories/{key}/cover/{photo}")
async def category_cover(key: str, photo: UUID, db: DB):
    rows = await catalog.storefront_categories(db)
    if not any(row.key == key and row.photo == photo.hex for row in rows):
        raise HTTPException(404)
    return FileResponse(category_path(key, photo), headers={"Cache-Control": "no-cache"})
