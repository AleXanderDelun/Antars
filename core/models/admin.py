from sqlalchemy import BigInteger, ForeignKey, String, JSON, true
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, IdMixin


class Administrator(IdMixin, Base):
    __tablename__ = "administrators"
    password_hash: Mapped[str] = mapped_column(String(255))
    username: Mapped[str] = mapped_column(String(40), unique=True, index=True, default="admin", server_default="admin")
    role: Mapped[str] = mapped_column(String(20), default="catalog", server_default="catalog")
    enabled: Mapped[bool] = mapped_column(default=True, server_default=true())


class AdminSession(Base):
    __tablename__ = "admin_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    admin_id: Mapped[int] = mapped_column(ForeignKey("administrators.id", ondelete="CASCADE"))
    expires_at: Mapped[int] = mapped_column(BigInteger, index=True)


class AuditEvent(IdMixin, Base):
    __tablename__ = "admin_audit"
    admin_id: Mapped[int]
    username: Mapped[str] = mapped_column(String(40))
    created: Mapped[int] = mapped_column(BigInteger, index=True)
    action: Mapped[str] = mapped_column(String(12))
    path: Mapped[str] = mapped_column(String(300))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
