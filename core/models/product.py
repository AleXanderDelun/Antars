from sqlalchemy import JSON
from sqlalchemy.orm import relationship
from .category import Category, product_categories
from sqlalchemy import BigInteger, String, false
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, IdMixin


class Product(IdMixin, Base):
    __tablename__ = "products"

    sku: Mapped[str] = mapped_column(String(64), unique=True)
    name: Mapped[str] = mapped_column(String(160))
    price_kopecks: Mapped[int] = mapped_column(BigInteger)
    stock: Mapped[int]
    archived: Mapped[bool] = mapped_column(server_default=false(), default=False)
    version: Mapped[int] = mapped_column(server_default="1", default=1)
    __mapper_args__ = {"version_id_col": version}

    published: Mapped[bool] = mapped_column(default=False, server_default=false())
    audience: Mapped[int] = mapped_column(default=0, server_default="0")
    photos: Mapped[list[str]] = mapped_column(JSON, default=list, server_default="[]")
    categories: Mapped[list[Category]] = relationship(secondary=product_categories, lazy="selectin")

    @property
    def tags(self) -> list[str]:
        return sorted(category.key for category in self.categories)
