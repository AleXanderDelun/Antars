from sqlalchemy import BigInteger, ForeignKey, JSON, String, false
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, IdMixin


class Customer(IdMixin, Base):
    __tablename__ = "customers"
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    recovery: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(120), default="")
    phone: Mapped[str] = mapped_column(String(32), default="")
    addresses: Mapped[list] = mapped_column(JSON, default=list)
    cart: Mapped[dict] = mapped_column(JSON, default=dict)
    favorites: Mapped[list] = mapped_column(JSON, default=list)
    revision: Mapped[int] = mapped_column(default=1)
    blocked: Mapped[bool] = mapped_column(default=False, server_default=false())
    email_verified_at: Mapped[int | None] = mapped_column(BigInteger)
    email_verification_id: Mapped[str | None] = mapped_column(String(32))
    email_verification_requested: Mapped[int | None] = mapped_column(BigInteger)


class CustomerSession(Base):
    __tablename__ = "customer_sessions"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    expires: Mapped[int] = mapped_column(BigInteger)


class CustomerOrder(Base):
    __tablename__ = "customer_orders"
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
