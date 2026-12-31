from fastapi import APIRouter, Depends, Query

from admin.dependencies import DB, require_token
from admin.schemas import ProductInput, ProductUpdate, ProductView
from admin.services import products
from core.crud.products import page

router = APIRouter(prefix="/products", dependencies=[Depends(require_token)])


@router.get("")
async def listing(db: DB, archived: bool = False, before: int | None = Query(None, ge=1),
                  limit: int = Query(100, ge=1, le=100)) -> list[ProductView]:
    return await page(db, archived, before, limit)


@router.get("/{item_id}")
async def read(item_id: int, db: DB) -> ProductView:
    return await products.read(db, item_id)


@router.post("", status_code=201)
async def create(data: ProductInput, db: DB) -> ProductView:
    return await products.create(db, data)


@router.put("/{item_id}")
async def edit(item_id: int, data: ProductUpdate, db: DB) -> ProductView:
    return await products.update(db, item_id, data)


@router.delete("/{item_id}")
async def archive(item_id: int, db: DB, version: int = Query(ge=1)) -> ProductView:
    return await products.set_archived(db, item_id, version, True)


@router.post("/{item_id}/restore")
async def restore(item_id: int, db: DB, version: int = Query(ge=1)) -> ProductView:
    return await products.set_archived(db, item_id, version, False)
