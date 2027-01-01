from sqlalchemy import Column, ForeignKey, String, Table
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class Category(Base):
    __tablename__ = "categories"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(90))
    parent: Mapped[str | None] = mapped_column(ForeignKey("categories.key"))
    position: Mapped[int]
    visible: Mapped[bool] = mapped_column(default=True)
    photo: Mapped[str | None] = mapped_column(String(32))
    banner_label: Mapped[str | None] = mapped_column(String(24))


product_categories = Table(
    "product_categories", Base.metadata,
    Column("product_id", ForeignKey("products.id", ondelete="CASCADE"), primary_key=True),
    Column("category_key", ForeignKey("categories.key"), primary_key=True),
)
