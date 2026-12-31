from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from admin.dependencies import DB, require_token
from core.crud.catalog import categories
from core.models import Category
from core.models.category import product_categories

router = APIRouter(prefix="/categories", dependencies=[Depends(require_token)])


class Section(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=90)
    parent: str | None = None


@router.get("")
async def listing(db: DB):
    return await categories(db)


async def write(db, data, item=None):
    rows = await categories(db)
    if data.parent and not any(c.key == data.parent and not c.parent and
                               c.key not in ("work", "military") for c in rows):
        raise HTTPException(422, "Выберите основной раздел")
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
    return await write(db, data)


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
