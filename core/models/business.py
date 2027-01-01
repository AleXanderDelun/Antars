from sqlalchemy import BigInteger, ForeignKey, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, IdMixin


class Organization(Base):
    __tablename__ = "organizations"
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), primary_key=True)
    details: Mapped[dict] = mapped_column(JSON)
    verified: Mapped[bool] = mapped_column(default=False)
    version: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": version, "version_id_generator": False}


class Seller(Base):
    __tablename__ = "seller_details"
    id: Mapped[int] = mapped_column(primary_key=True)
    details: Mapped[dict] = mapped_column(JSON)


class BusinessRequest(IdMixin, Base):
    __tablename__ = "business_requests"
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    created: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(20), index=True)
    organization: Mapped[dict] = mapped_column(JSON)
    organization_version: Mapped[int]
    lines: Mapped[list[dict]] = mapped_column(JSON)
    method: Mapped[str] = mapped_column(String(16))
    address: Mapped[str] = mapped_column(String(500))
    comment: Mapped[str] = mapped_column(String(1000))
    offer: Mapped[dict | None] = mapped_column(JSON)
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), unique=True)
    version: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": version, "version_id_generator": False}
