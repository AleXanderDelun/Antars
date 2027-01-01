import asyncio
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from admin.dependencies import DB, audit_details, require_access
from admin.services.photos import cover
from core.crud.catalog import categories
from core.media import category_path
from core.models import Category
from core.models.category import product_categories

router = APIRouter(prefix="/categories", dependencies=[Depends(require_access("categories"))])


class Section(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=90)
    parent: str | None = None


@router.get("")
async def listing(db: DB):
    return await categories(db)


async def write(db, data, item=None):
    rows = await categories(db)
    if data.parent:
        by_key = {row.key: row for row in rows}
        parent = by_key.get(data.parent)
        if not parent or parent.key in ("work", "military"):
            raise HTTPException(422, "Выберите раздел")
        if parent.parent and by_key[parent.parent].parent:
            raise HTTPException(422, "В каталоге доступно три уровня")
    if item and item.parent != data.parent:
        raise HTTPException(409, "Нельзя менять уровень раздела")
    if any(c is not item and c.parent == data.parent and c.name.casefold() == data.name.casefold()
           for c in rows):
        raise HTTPException(409, "Такое название уже есть в этом разделе")
    if not item:
        item = Category(key="cat-" + uuid4().hex, parent=data.parent,
                        position=max((c.position for c in rows), default=0) + 1)
        db.add(item)
    item.name = data.name
    await db.flush()
    return item


@router.post("", status_code=201)
async def create(data: Section, db: DB):
    if data.parent == "":
        raise HTTPException(422, "Не выбран раздел")
    item = await write(db, data)
    audit_details(db, {"category_key": item.key})
    return item


@router.put("/{key}")
async def rename(key: str, data: Section, db: DB):
    item = await db.get(Category, key)
    if not item or key in ("work", "military"):
        raise HTTPException(404, "Раздел недоступен")
    return await write(db, data, item)


@router.delete("/{key}", status_code=204)
async def remove(key: str, db: DB):
    item = await db.get(Category, key)
    if not item or not key.startswith("cat-"):
        raise HTTPException(409, "Основной раздел защищён от удаления")
    used = await db.scalar(select(product_categories.c.product_id).where(product_categories.c.category_key == key))
    if used or await db.scalar(select(Category.key).where(Category.parent == key)):
        raise HTTPException(409, "Сначала перенесите товары и удалите подразделы")
    discard_cover(db, item)
    await db.delete(item)


class BannerButton(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    label: str | None = Field(min_length=1, max_length=24)


@router.patch("/{key}/banner")
async def configure_banner(key: str, data: BannerButton, db: DB):
    item = await db.get(Category, key)
    if not item:
        raise HTTPException(404, "Раздел не найден")
    if data.label and not item.banner_label:
        active = await db.scalars(select(Category).where(Category.banner_label.is_not(None)))
        if len(active.all()) >= 2:
            raise HTTPException(409, "На баннере уже есть две кнопки")
    item.banner_label = data.label
    await db.flush()
    return item


async def section(db, key):
    item = await db.get(Category, key)
    if not item:
        raise HTTPException(404, "Раздел не найден")
    return item


class Display(BaseModel):
    visible: bool | None = None
    move: int | None = Field(default=None, ge=-1, le=1)


@router.patch("/{key}/display")
async def display(key: str, data: Display, db: DB):
    item = await section(db, key)
    if data.visible is not None:
        item.visible = data.visible
    if data.move:
        siblings = [c for c in await categories(db) if c.parent == item.parent]
        i = siblings.index(item)
        j = i + data.move
        if 0 <= j < len(siblings):
            siblings[i], siblings[j] = siblings[j], siblings[i]
            for index, row in enumerate(siblings):
                row.position = index
    await db.flush()
    return item


def discard_cover(db, item):
    if item.photo:
        db.info["on_success"] = [category_path(item.key, UUID(item.photo))]
        item.photo = None


@router.get("/{key}/cover")
async def preview(key: str, db: DB):
    item = await section(db, key)
    if not item.photo:
        raise HTTPException(404)
    return FileResponse(category_path(key, UUID(item.photo)), headers={"Cache-Control": "no-store"})


@router.post("/{key}/cover")
async def upload_cover(key: str, request: Request, db: DB):
    item = await section(db, key)
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 8 * 1024 * 1024:
            raise HTTPException(413, "Размер файла превышает 8 МБ")
        raw.extend(chunk)
    photo = uuid4()
    path = category_path(key, photo)
    db.info["on_failure"] = [path]
    await asyncio.to_thread(cover, raw, path)
    discard_cover(db, item)
    item.photo = photo.hex
    return item


@router.delete("/{key}/cover", status_code=204)
async def delete_cover(key: str, db: DB):
    discard_cover(db, await section(db, key))
