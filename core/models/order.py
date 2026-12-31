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
    lines: Mapped[list[dict]] = mapped_column(JSON)
    version: Mapped[int] = mapped_column(default=1)
    __mapper_args__ = {"version_id_col": version, "version_id_generator": False}
