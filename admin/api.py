from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.middleware.trustedhost import TrustedHostMiddleware

from admin.auth import require_token, router
from core.database import get_session, lifespan
from core.models import Product

app = FastAPI(lifespan=lifespan, openapi_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
app.include_router(router, prefix="/api")
catalog = APIRouter(prefix="/api/products", dependencies=[Depends(require_token)])
DB = Annotated[AsyncSession, Depends(get_session)]


class ProductInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid", strict=True)
    sku: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=160)
    price_kopecks: int = Field(ge=0, le=999_999_999_999)
    stock: int = Field(ge=0, le=999_999_999)

    @field_validator("sku", mode="before")
    @classmethod
    def normalize(cls, value):
        return value.upper() if isinstance(value, str) else value


class ProductView(ProductInput):
    model_config = ConfigDict(from_attributes=True)
    id: int


@catalog.get("")
async def products(db: DB) -> list[ProductView]:
    return list(await db.scalars(select(Product).order_by(Product.id.desc())))


async def save(db: AsyncSession, item: Product):
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "Этот артикул уже занят") from None
    return item


@catalog.post("", status_code=201)
async def create(data: ProductInput, db: DB) -> ProductView:
    item = Product(**data.model_dump())
    db.add(item)
    return await save(db, item)


@catalog.put("/{item_id}")
async def edit(item_id: int, data: ProductInput, db: DB) -> ProductView:
    item = await db.get(Product, item_id)
    if item is None:
        raise HTTPException(404, "Товар не найден")
    for field, value in data.model_dump().items():
        setattr(item, field, value)
    return await save(db, item)


app.include_router(catalog)
dist = Path(__file__).resolve().parent / "dist"
app.mount("/", StaticFiles(directory=dist, html=True, check_dir=False))
