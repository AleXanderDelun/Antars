"""Transactional notification outbox. No network calls from request handlers."""
from dataclasses import dataclass
from time import time
from typing import Protocol
from uuid import uuid4

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from core.models import Notification


@dataclass(frozen=True)
class Message:
    id: str
    topic: str
    customer_id: int
    order_id: int | None
    created: int


class Publisher(Protocol):
    async def publish(self, message: Message) -> None:
        """Return only after broker confirmation. Consumers deduplicate by message.id."""
        ...


def enqueue(db: AsyncSession, topic: str, customer_id: int, order_id: int | None = None):
    now = int(time())
    row = Notification(id=uuid4().hex, topic=topic, customer_id=customer_id,
                       order_id=order_id, created=now, available=now)
    db.add(row)
    return row.id


async def dispatch_one(factory: async_sessionmaker[AsyncSession], publisher: Publisher) -> bool:
    """Claim one event atomically, then publish outside the database transaction."""
    now = int(time())
    lease = uuid4().hex
    candidate = (select(Notification.id).where(Notification.available <= now)
                 .order_by(Notification.available, Notification.created, Notification.id)
                 .limit(1).scalar_subquery())
    async with factory.begin() as db:
        row = await db.scalar(update(Notification).where(
            Notification.id == candidate, Notification.available <= now
        ).values(lease=lease, available=now + 90, attempts=Notification.attempts + 1)
          .returning(Notification).execution_options(synchronize_session=False))
        if row is None:
            return False
        message = Message(row.id, row.topic, row.customer_id, row.order_id, row.created)
        delay = min(3600, 5 * 2 ** min(row.attempts - 1, 10))

    owned = (Notification.id == message.id, Notification.lease == lease)
    try:
        await publisher.publish(message)
    except Exception:
        async with factory.begin() as db:
            await db.execute(update(Notification).where(*owned).values(
                available=int(time()) + delay, lease=None))
        raise
    async with factory.begin() as db:
        await db.execute(delete(Notification).where(*owned))
    return True
