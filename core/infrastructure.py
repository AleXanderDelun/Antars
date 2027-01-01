"""Connectivity checks without sending email or modifying application records."""
import asyncio
import logging
from contextlib import suppress

from sqlalchemy import text

from core.config import settings
from core.database import db_assist


async def database_ready():
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    from core.config import ROOT

    expected = ScriptDirectory.from_config(Config(str(ROOT / "alembic.ini"))).get_current_head()
    async with db_assist.engine.connect() as conn:
        version = await conn.scalar(text("SELECT version_num FROM alembic_version"))
    if version != expected:
        raise RuntimeError("Database migrations required")


async def check():
    async def probe(label, action):
        try:
            async with asyncio.timeout(8):
                await action()
            print(f"{label}: OK")
            return True
        except Exception as error:
            print(f"{label}: недоступен ({type(error).__name__})")
            return False

    async def redis():
        from redis.asyncio import Redis

        client = Redis.from_url(settings.redis_url.get_secret_value(), socket_connect_timeout=1, socket_timeout=1)
        try:
            if not await client.ping():
                raise RuntimeError("Redis ping failed")
        finally:
            await client.aclose()

    async def rabbit():
        from core.broker.rabbitmq import connect

        connection = await connect(settings.amqp_url.get_secret_value())
        try:
            channel = await connection.channel()
            await channel.close()
        finally:
            await connection.close()

    async def smtp():
        from aiosmtplib import SMTP
        client = SMTP(hostname=settings.smtp_host, port=settings.smtp_port,
                      use_tls=settings.smtp_security=="tls", start_tls=settings.smtp_security=="starttls",
                      validate_certs=True, timeout=5)
        try:
            await client.connect()
            if settings.smtp_username:
                await client.login(settings.smtp_username.get_secret_value(),
                                   settings.smtp_password.get_secret_value())
            await client.quit()
        finally:
            client.close()

    ok = True
    try:
        ok &= await probe(f"База данных ({db_assist.engine.dialect.name}) и миграции", database_ready)
        for label, configured, action in (
            ("Redis", settings.redis_url, redis), ("RabbitMQ", settings.amqp_url, rabbit),
        ):
            if configured:
                ok &= await probe(label, action)
            else:
                print(f"{label}: не настроен")
        if settings.email_enabled:
            ok &= await probe("SMTP (без отправки писем)", smtp)
        else:
            print("Email: выключен")
    finally:
        with suppress(Exception):
            await db_assist.dispose()
    return ok


def run():
    for name in ("aio_pika", "aiormq", "redis", "aiosmtplib"):
        logging.getLogger(name).setLevel(logging.CRITICAL + 1)
    if not asyncio.run(check()):
        raise SystemExit(1)


def migrate():
    from alembic import command
    from alembic.config import Config
    from core.config import ROOT

    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
    print("Миграции применены")
