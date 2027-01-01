"""RabbitMQ topology and confirmed publishing for the database outbox."""
import json
from dataclasses import asdict

import aio_pika
from pamqp.commands import Basic
from pydantic import BaseModel, ConfigDict, Field

from core.broker import Message

EXCHANGE = "antars.notifications.v1"
QUEUE = "antars.notifications.email.v1"
DEAD_EXCHANGE = "antars.notifications.dead.v1"
DEAD_QUEUE = "antars.notifications.email.dead.v1"
ROUTING = "email"


class Envelope(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    topic: str = Field(pattern=r"^[a-z][a-z_.]{1,47}$")
    customer_id: int = Field(gt=0)
    order_id: int | None = Field(default=None, gt=0)
    created: int = Field(gt=0)


def decode(body: bytes, message_id: str | None) -> Message:
    if len(body) > 4096:
        raise ValueError("Oversized notification")
    event = Envelope.model_validate_json(body)
    if event.id != message_id:
        raise ValueError("Message ID mismatch")
    return Message(**event.model_dump())


class RabbitPublisher:
    def __init__(self, exchange):
        self.exchange = exchange

    async def publish(self, event: Message):
        message = aio_pika.Message(
            json.dumps(asdict(event), separators=(",", ":")).encode(),
            content_type="application/json", message_id=event.id,
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
        )
        result = await self.exchange.publish(message, routing_key=ROUTING, mandatory=True, timeout=10)
        if not isinstance(result, Basic.Ack):
            raise RuntimeError("RabbitMQ did not confirm publish")


async def connect(url: str):
    return await aio_pika.connect_robust(url, timeout=5, reconnect_interval=3)


async def topology(connection):
    # Separate publishing / consuming channels; confirmed publishing mandatory.
    publish = await connection.channel(publisher_confirms=True, on_return_raises=True)
    consume = await connection.channel()
    exchange = await publish.declare_exchange(EXCHANGE, aio_pika.ExchangeType.DIRECT, durable=True)
    dead = await consume.declare_exchange(DEAD_EXCHANGE, aio_pika.ExchangeType.DIRECT, durable=True)
    dead_queue = await consume.declare_queue(DEAD_QUEUE, durable=True, arguments={"x-queue-type": "quorum"})
    await dead_queue.bind(dead, ROUTING)
    queue = await consume.declare_queue(QUEUE, durable=True, arguments={
        "x-queue-type": "quorum",
        "x-dead-letter-exchange": DEAD_EXCHANGE,
        "x-dead-letter-routing-key": ROUTING,
        "x-dead-letter-strategy": "at-least-once",
        "x-overflow": "reject-publish",
        # Database owns attempt limits; RabbitMQ must not exhaust them on lease contention.
        "x-delivery-limit": -1,
    })
    await queue.bind(EXCHANGE, ROUTING)
    await consume.set_qos(prefetch_count=1)
    return RabbitPublisher(exchange), queue
