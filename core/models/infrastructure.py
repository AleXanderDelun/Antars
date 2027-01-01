from uuid import uuid4

from sqlalchemy import BigInteger, String, event
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class CatalogRevision(Base):
    __tablename__ = "catalog_revision"
    id: Mapped[int] = mapped_column(primary_key=True)
    value: Mapped[str] = mapped_column(String(32))


@event.listens_for(CatalogRevision.__table__, "after_create")
def seed_revision(table, connection, **kwargs):
    connection.execute(table.insert().values(id=1, value=uuid4().hex))


class Notification(Base):
    __tablename__ = "notification_outbox"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    topic: Mapped[str] = mapped_column(String(48))
    customer_id: Mapped[int]
    order_id: Mapped[int | None]
    created: Mapped[int] = mapped_column(BigInteger)
    available: Mapped[int] = mapped_column(BigInteger, index=True)
    attempts: Mapped[int] = mapped_column(default=0)
    lease: Mapped[str | None] = mapped_column(String(32))


class EmailDelivery(Base):
    """Deduplication and retry state, without addresses, codes or email content."""
    __tablename__ = "email_deliveries"
    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    topic: Mapped[str] = mapped_column(String(48))
    state: Mapped[str] = mapped_column(String(16), index=True)
    attempts: Mapped[int]
    available: Mapped[int] = mapped_column(BigInteger)
    lease: Mapped[str | None] = mapped_column(String(32))
    updated: Mapped[int] = mapped_column(BigInteger, index=True)
    error: Mapped[str] = mapped_column(String(64), default="", server_default="")
