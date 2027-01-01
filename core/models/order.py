from sqlalchemy import BigInteger, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, IdMixin


class Order(IdMixin, Base):
    __tablename__ = "orders"
    request_key: Mapped[str] = mapped_column(String(32), unique=True)
    created: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(20), index=True)
    customer: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str] = mapped_column(String(32))
    method: Mapped[str] = mapped_column(String(16))
    address: Mapped[str] = mapped_column(String(500))
    comment: Mapped[str] = mapped_column(String(500))
    total: Mapped[int] = mapped_column(BigInteger)
    subtotal: Mapped[int | None] = mapped_column(BigInteger)
    promo_code: Mapped[str] = mapped_column(String(32), default="", server_default="")
    promo_discount: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    delivery_fee: Mapped[int | None] = mapped_column(BigInteger)
    carrier: Mapped[str] = mapped_column(String(90), default="", server_default="")
    tracking_number: Mapped[str] = mapped_column(String(120), default="", server_default="")
    shipment_status: Mapped[str] = mapped_column(String(20), default="", server_default="")
    lines: Mapped[list[dict]] = mapped_column(JSON)
    version: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": version, "version_id_generator": False}
