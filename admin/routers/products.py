from fastapi import APIRouter, Depends, Query

from admin.dependencies import DB, audit_details, require_access
from admin.schemas import ProductInput, ProductUpdate, ProductView
from admin.services import products
from core.crud.products import page

router = APIRouter(prefix="/products", dependencies=[Depends(require_access("products"))])


@router.get("")
async def listing(db: DB, archived: bool = False, before: int | None = Query(None, ge=1),
                  limit: int = Query(100, ge=1, le=100)) -> list[ProductView]:
    return await page(db, archived, before, limit)


@router.get("/{item_id}")
async def read(item_id: int, db: DB) -> ProductView:
    return await products.read(db, item_id)


@router.post("", status_code=201)
async def create(data: ProductInput, db: DB) -> ProductView:
    item = await products.create(db, data)
    audit_details(db, {"product_id": item.id, "version": item.version})
    return item


@router.put("/{item_id}")
async def edit(item_id: int, data: ProductUpdate, db: DB) -> ProductView:
    item = await products.update(db, item_id, data)
    audit_details(db, {"product_id": item.id, "version": item.version})
    return item


@router.delete("/{item_id}")
async def archive(item_id: int, db: DB, version: int = Query(ge=1)) -> ProductView:
    item = await products.set_archived(db, item_id, version, True)
    audit_details(db, {"product_id": item.id, "archived": True})
    return item


@router.post("/{item_id}/restore")
async def restore(item_id: int, db: DB, version: int = Query(ge=1)) -> ProductView:
    item = await products.set_archived(db, item_id, version, False)
    audit_details(db, {"product_id": item.id, "archived": False})
    return item
