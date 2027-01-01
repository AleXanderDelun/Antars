from sqlalchemy import BigInteger, String, event
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class DeliverySettings(Base):
    __tablename__ = "delivery_settings"
    id: Mapped[int] = mapped_column(primary_key=True)
    pickup_enabled: Mapped[bool] = mapped_column(default=True)
    delivery_enabled: Mapped[bool] = mapped_column(default=True)
    delivery_fee: Mapped[int | None] = mapped_column(BigInteger)
    free_from: Mapped[int | None] = mapped_column(BigInteger)
    pickup_details: Mapped[str] = mapped_column(String(500), default="")
    delivery_details: Mapped[str] = mapped_column(String(500), default="")


@event.listens_for(DeliverySettings.__table__, "after_create")
def seed(table, connection, **kwargs):
    connection.execute(table.insert().values(id=1, pickup_enabled=True, delivery_enabled=True,
                                            pickup_details="", delivery_details=""))


class PromoCode(Base):
    __tablename__ = "promo_codes"
    code: Mapped[str] = mapped_column(String(32), primary_key=True)
    percent: Mapped[int]
    minimum: Mapped[int] = mapped_column(BigInteger)
    enabled: Mapped[bool]
    expires: Mapped[int | None] = mapped_column(BigInteger)
