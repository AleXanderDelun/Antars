"""Separate async process: dispatch committed outbox events and consume emails."""
import asyncio
import logging
import signal
from contextlib import suppress

from pydantic import ValidationError

from core.broker import dispatch_one
from core.broker.rabbitmq import connect, decode, topology
from core.config import settings
from core.database import db_assist
from core.infrastructure import database_ready
from core.notifications.delivery import process
from core.notifications.mail import SMTPMailer

logger = logging.getLogger("antars.worker")


async def publish_loop(factory, publisher):
    while True:
        try:
            if not await dispatch_one(factory, publisher):
                await asyncio.sleep(1)
        except Exception as error:
            logger.warning("Outbox dispatch failed (%s); retrying", type(error).__name__)
            await asyncio.sleep(3)


async def consume_message(factory, mailer, incoming):
    try:
        event = decode(incoming.body, incoming.message_id)
    except (ValueError, ValidationError):
        logger.warning("Invalid notification sent to dead-letter queue")
        await incoming.reject(requeue=False)
        return
    try:
        outcome = await process(factory, mailer, event)
    except Exception as error:
        logger.warning("Email processing failed (%s); retrying", type(error).__name__)
        await asyncio.sleep(5)
        await incoming.reject(requeue=True)
        return
    if outcome.state in ("sent", "skipped"):
        await incoming.ack()
    elif outcome.state == "failed":
        logger.warning("Email retry limit reached: %s", event.id)
        await incoming.reject(requeue=False)
    else:
        # Keep the original durable message unacked while waiting; no re-publish/ack gap.
        # If the process crashes, RabbitMQ redelivers it; DB lease prevents double claims.
        await asyncio.sleep(min(30, max(1, outcome.wait)))
        await incoming.reject(requeue=True)


async def consume_loop(factory, queue):
    mailer = SMTPMailer()
    async with queue.iterator() as iterator:
        async for message in iterator:
            await consume_message(factory, mailer, message)
    raise ConnectionError("RabbitMQ consumer stopped")


async def serve():
    factory = db_assist.session_factory
    while True:
        connection = None
        try:
            connection = await connect(settings.amqp_url.get_secret_value())
            publisher, queue = await topology(connection)
            logger.info("Email worker connected")
            # A failed consumer tears down both loops; robust connection can reconnect.
            async with asyncio.TaskGroup() as group:
                group.create_task(publish_loop(factory, publisher))
                group.create_task(consume_loop(factory, queue))
                # If iterator ends normally (queue cancelled), restart rather than orphan publisher.
                async def monitor():
                    await connection.closed()
                    raise ConnectionError("RabbitMQ connection closed")
                group.create_task(monitor())
        except Exception as error:
            logger.warning("RabbitMQ worker unavailable (%s); reconnecting", type(error).__name__)
        finally:
            if connection:
                with suppress(Exception):
                    await connection.close()
        await asyncio.sleep(5)


def run():
    if not settings.email_enabled:
        raise SystemExit("Отправка писем выключена. Настройте SMTP, AMQP_URL и EMAIL_ENABLED=true. "
                         "Накопленные события остаются в БД.")
    # Do not log protocol debug information (addresses, credentials and message bodies).
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    for name in ("aio_pika", "aiormq", "aiosmtplib"):
        logging.getLogger(name).setLevel(logging.CRITICAL + 1)

    async def main():
        task = asyncio.current_task()
        loop = asyncio.get_running_loop()
        with suppress(NotImplementedError):
            loop.add_signal_handler(signal.SIGTERM, task.cancel)
        try:
            try:
                await database_ready()
            except Exception:
                raise SystemExit("База недоступна или требует миграций: uv run main.py migrate") from None
            await serve()
        finally:
            await db_assist.dispose()

    try:
        asyncio.run(main())
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
