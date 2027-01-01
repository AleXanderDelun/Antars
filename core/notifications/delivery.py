"""Persistent deduplication, bounded retries and leases for AMQP deliveries."""
from dataclasses import dataclass
from time import time
from uuid import uuid4

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from core.broker import Message
from core.models import EmailDelivery
from core.notifications.mail import Mailer, prepare

MAX_ATTEMPTS = 5
LEASE_SECONDS = 120
FINAL = {"sent", "skipped", "failed"}


@dataclass(frozen=True)
class Claim:
    state: str
    wait: int = 0
    lease: str | None = None
    attempts: int = 0


async def claim(factory, event: Message) -> Claim:
    now = int(time())
    lease = uuid4().hex
    async with factory.begin() as db:
        dialect = db.get_bind().dialect.name
        insert = {"sqlite": sqlite_insert, "postgresql": pg_insert}[dialect]
        await db.execute(insert(EmailDelivery).values(
            id=event.id, topic=event.topic, state="pending", attempts=0,
            available=now, updated=now, error="").on_conflict_do_nothing(index_elements=["id"]))
        row = await db.scalar(update(EmailDelivery).where(
            EmailDelivery.id == event.id, EmailDelivery.state.in_(("pending", "retry", "sending")),
            EmailDelivery.available <= now, EmailDelivery.attempts < MAX_ATTEMPTS,
        ).values(state="sending", attempts=EmailDelivery.attempts + 1,
                 available=now + LEASE_SECONDS, lease=lease, updated=now)
          .returning(EmailDelivery).execution_options(synchronize_session=False))
        if row:
            return Claim("sending", lease=lease, attempts=row.attempts)
        await db.execute(update(EmailDelivery).where(
            EmailDelivery.id == event.id, EmailDelivery.state.in_(("pending", "retry", "sending")),
            EmailDelivery.available <= now, EmailDelivery.attempts >= MAX_ATTEMPTS,
        ).values(state="failed", lease=None, updated=now, error="lease_expired"))
        row = await db.get(EmailDelivery, event.id)
        return Claim(row.state if row.state in FINAL else "wait", max(1, row.available - now))


async def finish(factory, event: Message, lease: str, state: str, delay=0, error=""):
    now = int(time())
    async with factory.begin() as db:
        result = await db.execute(update(EmailDelivery).where(
            EmailDelivery.id == event.id, EmailDelivery.lease == lease, EmailDelivery.state == "sending",
        ).values(state=state, lease=None, available=now + delay, updated=now, error=error))
        if result.rowcount != 1:
            raise RuntimeError("Email delivery lease lost")


async def process(factory, mailer: Mailer, event: Message) -> Claim:
    acquired = await claim(factory, event)
    if acquired.state != "sending":
        return acquired
    async with factory() as db:
        mail = await prepare(db, event)
    if mail is None:
        await finish(factory, event, acquired.lease, "skipped")
        return Claim("skipped")
    try:
        await mailer.send(mail)
    except Exception as error:
        # Store only an exception class, never recipient, SMTP response, or credentials.
        final = acquired.attempts >= MAX_ATTEMPTS
        delay = min(300, 10 * 2 ** (acquired.attempts - 1))
        state = "failed" if final else "retry"
        await finish(factory, event, acquired.lease, state, delay=0 if final else delay,
                     error=type(error).__name__[:64])
        return Claim(state, wait=0 if final else delay)
    await finish(factory, event, acquired.lease, "sent")
    return Claim("sent")
