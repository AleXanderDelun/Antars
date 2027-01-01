import asyncio
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from admin.dependencies import DB, require_access
from admin.schemas import ProductView
from admin.services import products
from admin.services.photos import process
from core.media import SIZES, photo_path

router = APIRouter(prefix="/products/{item_id}/photos", dependencies=[Depends(require_access("products"))])


@router.get("/{key}")
async def preview(item_id: int, key: UUID, db: DB):
    item = await products.read(db, item_id)
    if key.hex not in item.photos:
        raise HTTPException(404)
    return FileResponse(photo_path(item_id, key, "thumbnail"), headers={"Cache-Control": "no-store"})


@router.post("", status_code=201)
async def upload(item_id: int, version: int, request: Request, db: DB) -> ProductView:
    item = await products.read(db, item_id, version)
    if item.archived or len(item.photos) >= 10:
        raise HTTPException(409, "Проверьте статус товара и лимит в 10 фотографий")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 8 * 1024 * 1024:
            raise HTTPException(413, "Размер файла превышает 8 МБ")
        raw.extend(chunk)
    key = uuid4()
    db.info["on_failure"] = [photo_path(item_id, key, s) for s in (*SIZES, "original")]
    await asyncio.to_thread(process, raw, item_id, key)
    item.photos = [*item.photos, key.hex]
    return await products.persist(db, item)


class Order(BaseModel):
    version: int
    photos: list[UUID]


@router.put("")
async def reorder(item_id: int, data: Order, db: DB) -> ProductView:
    item = await products.read(db, item_id, data.version)
    keys = [key.hex for key in data.photos]
    if item.archived or len(set(keys)) != len(keys) or not set(keys).issubset(item.photos):
        raise HTTPException(422, "Недопустимый список фото")
    db.info["on_success"] = [
        photo_path(item_id, UUID(key), size)
        for key in set(item.photos) - set(keys) for size in (*SIZES, "original")
    ]
    item.color_photos = {c: k for c, k in item.color_photos.items() if k in keys}
    item.photos = keys
    return await products.persist(db, item)
