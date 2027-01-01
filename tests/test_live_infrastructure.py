"""Opt-in real service smoke tests. Isolated keys and temporary queues."""
import asyncio
import os
from time import time
from uuid import uuid4

import pytest

from core.config import settings

pytestmark = pytest.mark.skipif(os.getenv("ANTARS_LIVE_INFRA") != "1", reason="requires explicitly enabled local services")


def test_live_redis():
    from redis.asyncio import Redis
    if not settings.redis_url:
        pytest.fail("REDIS_URL is required")

    async def test():
        client = Redis.from_url(settings.redis_url.get_secret_value(), socket_connect_timeout=3, socket_timeout=3)
        key = f"antars:smoke:{uuid4().hex}"
        try:
            assert await client.ping()
            await client.set(key, b"smoke", ex=10)
            assert await client.get(key) == b"smoke"
        finally:
            try:
                await client.delete(key)
            finally:
                await client.aclose()
    asyncio.run(test())


def test_live_rabbitmq():
    import aio_pika
    from core.broker import Message
    from core.broker.rabbitmq import RabbitPublisher, ROUTING, connect, decode
    if not settings.amqp_url:
        pytest.fail("AMQP_URL is required")

    async def test():
        connection = await connect(settings.amqp_url.get_secret_value())
        async with connection:
            channel = await connection.channel(publisher_confirms=True, on_return_raises=True)
            name = f"antars.smoke.{uuid4().hex}"
            exchange = await channel.declare_exchange(name, aio_pika.ExchangeType.DIRECT, auto_delete=True)
            queue = await channel.declare_queue(name, auto_delete=True, exclusive=True)
            await queue.bind(exchange, ROUTING)
            event = Message(uuid4().hex, "smoke.test", 1, None, int(time()))
            try:
                await RabbitPublisher(exchange).publish(event)
                received = await queue.get(timeout=5)
                assert decode(received.body, received.message_id) == event
                await received.ack()
            finally:
                await queue.delete(if_unused=False, if_empty=False)
    asyncio.run(test())
