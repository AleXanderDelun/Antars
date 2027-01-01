from uuid import uuid4

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, JSON, String, Text, UniqueConstraint, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .category import Category, product_categories
from .base import Base, IdMixin


class Product(IdMixin, Base):
    __tablename__ = "products"

    sku: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    price_kopecks: Mapped[int] = mapped_column(BigInteger)
    discount_percent: Mapped[int] = mapped_column(default=0, server_default="0")

    @property
    def selling_price(self) -> int:
        return (self.price_kopecks * (100 - self.discount_percent) + 50) // 100

    stock: Mapped[int]
    reserved: Mapped[int] = mapped_column(default=0, server_default="0")
    archived: Mapped[bool] = mapped_column(server_default=false(), default=False)
    version: Mapped[int] = mapped_column(server_default="1", default=1)
    __mapper_args__ = {"version_id_col": version}

    published: Mapped[bool] = mapped_column(default=False, server_default=false())
    audience: Mapped[int] = mapped_column(default=0, server_default="0")
    photos: Mapped[list[str]] = mapped_column(JSON, default=list, server_default="[]")
    categories: Mapped[list[Category]] = relationship(secondary=product_categories, lazy="selectin")

    attributes: Mapped[list[dict]] = mapped_column(JSON, default=list, server_default="[]")
    @property
    def variant_reserves(self) -> list[int]:
        return [v.reserved for v in self.variants]

    size_guide: Mapped[list[dict]] = mapped_column(JSON, default=list, server_default="[]")
    color_photos: Mapped[dict] = mapped_column(JSON, default=dict, server_default="{}")
    variants: Mapped[list["Variant"]] = relationship(
        cascade="all, delete-orphan", order_by="Variant.position", lazy="selectin"
    )

    @property
    def tags(self) -> list[str]:
        return sorted(category.key for category in self.categories)


class Variant(Base):
    __tablename__ = "product_variants"
    __table_args__ = (
        CheckConstraint("stock >= 0", name="ck_variant_stock"),
        UniqueConstraint("product_id", "size", "height", "color", name="uq_product_option"),
    )

    key: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid4().hex)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    size: Mapped[str] = mapped_column(String(32))
    height: Mapped[str] = mapped_column(String(32))
    color: Mapped[str] = mapped_column(String(64))
    stock: Mapped[int]
    reserved: Mapped[int] = mapped_column(default=0, server_default="0")
    position: Mapped[int]
