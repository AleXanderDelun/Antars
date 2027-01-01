import hashlib
import secrets
from time import time

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.models import AdminSession, Administrator


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def password_hash(db: AsyncSession, admin_id: int):
    return await db.scalar(select(Administrator.password_hash).where(Administrator.id == admin_id))


async def issue(db: AsyncSession, admin_id: int, lifetime: int) -> str:
    now = int(time())
    await db.execute(delete(AdminSession).where(AdminSession.expires_at <= now))
    token = secrets.token_urlsafe(32)
    db.add(AdminSession(token_hash=digest(token), admin_id=admin_id, expires_at=now + lifetime))
    return token


async def active(db: AsyncSession, token: str) -> bool:
    row = await db.get(AdminSession, digest(token))
    return row is not None and row.expires_at > time()


async def revoke(db: AsyncSession, token: str):
    await db.execute(delete(AdminSession).where(AdminSession.token_hash == digest(token)))
