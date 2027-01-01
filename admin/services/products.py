from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm.exc import StaleDataError

from admin.schemas import ProductInput, ProductUpdate
from core.crud import products, catalog
from core.models import Product
from core.models.product import Variant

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


def inventory(item, data):
    if item.id and item.variants and "variants" not in data.model_fields_set:
        raise HTTPException(409, "Обновите форму, чтобы сохранить варианты")
    if not item.id or "attributes" in data.model_fields_set:
        item.attributes = [a.model_dump() for a in data.attributes]
    previous = {(v.size, v.height, v.color): v for v in item.variants}
    variants = []
    for pos, option in enumerate(data.variants):
        key = (option.size, option.height, option.color)
        variant = previous.get(key) or Variant(**option.model_dump())
        variant.position = pos
        variant.stock = option.stock
        variants.append(variant)
    if item.reserved and (not previous and variants or (not previous and data.stock < item.reserved) or
                          any(v.reserved and (v not in variants or v.stock < v.reserved) for v in previous.values())):
        raise HTTPException(409, "Нельзя менять зарезервированные варианты или уменьшать запас ниже резерва")
    item.variants = variants
    item.stock = sum(v.stock for v in variants) if variants else data.stock


async def assign(db, item, data):
    keys = set(data.tags)
    rows = await catalog.categories(db, keys)
    inventory(item, data)
    if len(rows) != len(keys):
        raise HTTPException(422, "Неизвестный раздел каталога")
    if item.id:
        item.version += 1
    item.categories = rows
    item.audience = data.audience
    item.published = data.published


async def create(db: AsyncSession, data: ProductInput):
    item = Product(**data.model_dump(exclude={"tags", "attributes", "variants"}))
    await assign(db, item, data)
    return await persist(db, item)


async def update(db: AsyncSession, item_id: int, data: ProductUpdate):
    item = await read(db, item_id, data.version)
    if item.archived:
        raise HTTPException(409, "Сначала восстановите товар")
    await assign(db, item, data)
    if "size_guide" in data.model_fields_set:
        item.size_guide = [row.model_dump() for row in data.size_guide]
    colors = {v.color for v in item.variants if v.color}
    if "color_photos" in data.model_fields_set:
        if any(c not in colors or photo not in item.photos for c, photo in data.color_photos.items()):
            raise HTTPException(422, "Выберите фотографию и цвет этого товара")
        item.color_photos = data.color_photos
    else:
        item.color_photos = {c: k for c, k in item.color_photos.items() if c in colors}
    item.name, item.sku = data.name, data.sku
    if "description" in data.model_fields_set:
        item.description = data.description
    item.price_kopecks = data.price_kopecks
    if "discount_percent" in data.model_fields_set:
        item.discount_percent = data.discount_percent
    elif item.discount_percent and not 0 < item.selling_price < item.price_kopecks:
        raise HTTPException(422, "Проверьте цену со скидкой")
    return await persist(db, item)


async def set_archived(db: AsyncSession, item_id: int, version: int, archived: bool):
    item = await read(db, item_id, version)
    item.archived = archived
    return await persist(db, item)
