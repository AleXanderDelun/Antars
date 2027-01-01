import asyncio
from dataclasses import asdict
from time import time
from uuid import uuid4

import pytest
from pamqp.commands import Basic
from pydantic import SecretStr, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from core.broker import Message
from core.broker.rabbitmq import RabbitPublisher, decode
from core.cache.redis import RedisCache
from core.config import Settings, settings
from core.models import Base, Customer, EmailDelivery
from core.notifications import delivery, mail
from core.notifications.verification import verification_code
from worker import main as worker


class FakeRedis:
    def __init__(self):
        self.data = {}
        self.failed = False
        self.reads = 0

    async def get(self, key):
        self.reads += 1
        if self.failed:
            raise ConnectionError()
        return self.data.get(key)

    async def set(self, key, value, *, ex):
        assert ex == 60
        if self.failed:
            raise ConnectionError()
        self.data[key] = value

    async def aclose(self):
        pass


def test_redis_shared_cache_and_fallback():
    async def test():
        server = FakeRedis()
        a, b = RedisCache(server), RedisCache(server)
        await a.set("catalog:revision1", b"one", 60)
        assert await b.get("catalog:revision1") == b"one"
        server.failed = True
        assert await a.get("catalog:revision1") == b"one"
        assert await a.get("catalog:revision2") is None
        await a.set("catalog:revision2", b"two", 60)
        count = server.reads
        assert await a.get("catalog:revision2") == b"two"
        assert server.reads == count  # circuit-breaker avoids a connection storm
        await a.close()
    asyncio.run(test())


def test_amqp_payload_and_confirmations():
    class Exchange:
        result = Basic.Ack(delivery_tag=1)

        async def publish(self, message, **kwargs):
            from aio_pika import DeliveryMode
            assert message.delivery_mode == DeliveryMode.PERSISTENT
            assert kwargs["mandatory"] is True
            assert decode(message.body, message.message_id) == event
            assert "email" not in asdict(decode(message.body, message.message_id))
            return self.result

    event = Message(uuid4().hex, "order.new", 1, 2, int(time()))

    async def test():
        exchange = Exchange()
        publisher = RabbitPublisher(exchange)
        await publisher.publish(event)
        exchange.result = Basic.Nack(delivery_tag=1)
        with pytest.raises(RuntimeError):
            await publisher.publish(event)
    asyncio.run(test())
    with pytest.raises(ValueError):
        decode(b'{}', None)
    with pytest.raises(ValueError):
        decode(b'x' * 4097, event.id)


@pytest.fixture
def live_email(monkeypatch):
    monkeypatch.setattr(settings, "email_enabled", True)
    monkeypatch.setattr(settings, "email_not_before", int(time()) - 100)
    monkeypatch.setattr(settings, "email_verification_secret", SecretStr("test-verification-secret-" * 3))
    monkeypatch.setattr(settings, "email_from", "shop@example.org")


def test_delivery_retry_deduplicate_and_expired_events(tmp_path, monkeypatch, live_email):
    class Mailer:
        sent = []
        fail = True

        async def send(self, message):
            if self.fail:
                raise RuntimeError("private SMTP response")
            self.sent.append(message)

    async def test():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path/'delivery.db'}")
        factory = async_sessionmaker(engine, expire_on_commit=False)
        now = int(time())
        clock = [now]
        monkeypatch.setattr(delivery, "time", lambda: clock[0])
        monkeypatch.setattr(mail, "time", lambda: clock[0])
        event = Message(uuid4().hex, "email.verify", 1, None, now)
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
            async with factory.begin() as db:
                db.add(Customer(id=1, email="client@example.org", recovery="abc", password_hash="hash",
                                email_verification_id=event.id, email_verification_requested=now))
            sender = Mailer()
            first = await delivery.process(factory, sender, event)
            assert first.state == "retry"
            async with factory() as db:
                row = await db.get(EmailDelivery, event.id)
                assert row.attempts == 1 and row.error == "RuntimeError"
                assert "private" not in row.error
            assert (await delivery.process(factory, sender, event)).state == "wait"
            sender.fail = False
            clock[0] += first.wait
            assert (await delivery.process(factory, sender, event)).state == "sent"
            assert (await delivery.process(factory, sender, event)).state == "sent"
            assert len(sender.sent) == 1
            assert verification_code(1, "client@example.org", event.id) in sender.sent[0].body

            # Ordinary email is skipped until verification; obsolete messages never send.
            event2 = Message(uuid4().hex, "customer.password_changed", 1, None, now)
            assert (await delivery.process(factory, sender, event2)).state == "skipped"
            async with factory.begin() as db:
                customer = await db.get(Customer, 1)
                customer.email_verified_at = clock[0]
                customer.email_verification_id = None
            event3 = Message(uuid4().hex, "customer.email_verified", 1, None, clock[0])
            assert (await delivery.process(factory, sender, event3)).state == "sent"
            assert len(sender.sent) == 2

            # Concurrent claims cannot send the same message twice.
            class Slow:
                count = 0
                async def send(self, message):
                    self.count += 1
                    await asyncio.sleep(.05)
            slow = Slow()
            event4 = Message(uuid4().hex, "customer.password_changed", 1, None, clock[0])
            outcomes = await asyncio.gather(delivery.process(factory, slow, event4),
                                            delivery.process(factory, slow, event4))
            assert slow.count == 1
            assert any(r.state == "sent" for r in outcomes)
            assert all(r.state in ("sent", "wait") for r in outcomes)

            # A permanently failing message stops retrying after five claims.
            sender.fail = True
            event5 = Message(uuid4().hex, "customer.password_changed", 1, None, clock[0])
            for i in range(delivery.MAX_ATTEMPTS):
                result = await delivery.process(factory, sender, event5)
                assert result.state == ("failed" if i == delivery.MAX_ATTEMPTS - 1 else "retry")
                clock[0] += result.wait
            assert (await delivery.process(factory, sender, event5)).state == "failed"
            async with factory() as db:
                assert (await db.get(EmailDelivery, event5.id)).attempts == delivery.MAX_ATTEMPTS
            # Fail-safe: a stale event and a blocked recipient cannot trigger mail.
            stale = Message(uuid4().hex, "customer.password_changed", 1, None, now-10000)
            assert (await delivery.process(factory, sender, stale)).state == "skipped"
            async with factory.begin() as db:
                (await db.get(Customer, 1)).blocked = True
            blocked = Message(uuid4().hex, "customer.password_changed", 1, None, clock[0])
            assert (await delivery.process(factory, sender, blocked)).state == "skipped"
        finally:
            await engine.dispose()
    asyncio.run(test())


def test_smtp_tls_and_config(monkeypatch, live_email):
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.org")
    monkeypatch.setattr(settings, "smtp_username", SecretStr("test-user"))
    monkeypatch.setattr(settings, "smtp_password", SecretStr("test-password"))
    monkeypatch.setattr(settings, "smtp_security", "starttls")
    ids = []

    async def fake_send(message, **kwargs):
        assert kwargs["start_tls"] and not kwargs["use_tls"] and kwargs["validate_certs"]
        assert kwargs["password"] == "test-password"
        assert str(message["To"]) == "recipient@example.org"
        ids.append(str(message["Message-ID"]))
        return {}, "accepted"

    monkeypatch.setattr(mail.aiosmtplib, "send", fake_send)
    async def test():
        message = mail.Mail(uuid4().hex, "recipient@example.org", "Тест", "Текст")
        await mail.SMTPMailer().send(message)
        await mail.SMTPMailer().send(message)
        assert len(ids) == 2 and ids[0] == ids[1]
    asyncio.run(test())
    with pytest.raises(ValidationError):
        Settings(_env_file=None, email_enabled=True)
    assert not Settings(_env_file=None, redis_url="", amqp_url="").redis_url


def test_consumer_ack_and_dead_letter(monkeypatch):
    import json
    from core.notifications.delivery import Claim
    event = Message(uuid4().hex, "customer.email_verified", 1, None, int(time()))

    class Incoming:
        message_id = event.id
        body = json.dumps(asdict(event)).encode()
        decision = None
        async def ack(self):
            self.decision = "ack"
        async def reject(self, requeue):
            self.decision = "requeue" if requeue else "dead"

    async def test():
        for state, expected in (("sent", "ack"), ("skipped", "ack"), ("failed", "dead"), ("retry", "requeue")):
            async def process(*args):
                return Claim(state, wait=1)
            monkeypatch.setattr(worker, "process", process)
            item = Incoming()
            await worker.consume_message(None, None, item)
            assert item.decision == expected
        bad = Incoming()
        bad.message_id = "other"
        await worker.consume_message(None, None, bad)
        assert bad.decision == "dead"
    asyncio.run(test())


def test_local_infra_init_preserves_settings(tmp_path):
    from core.infra_setup import initialize
    from dotenv import dotenv_values

    path = tmp_path / ".env"
    before = b"DATABASE_URL=sqlite+aiosqlite:///existing.db\nSHOW_DEMO_PRODUCTS=false\n"
    path.write_bytes(before)
    assert initialize(path) == 8
    values = dotenv_values(path)
    assert values["DATABASE_URL"].endswith("existing.db")
    assert values["SHOW_DEMO_PRODUCTS"] == "false"
    assert values["EMAIL_ENABLED"] == "false"
    assert values["REDIS_PASSWORD"] in values["REDIS_URL"]
    assert values["RABBITMQ_PASSWORD"] in values["AMQP_URL"]
    assert values["REDIS_PASSWORD"] != values["RABBITMQ_PASSWORD"]
    assert len(values["EMAIL_VERIFICATION_SECRET"]) >= 32
    assert path.stat().st_mode & 0o777 == 0o600
    assert initialize(path) == 0
    assert dotenv_values(path) == values
