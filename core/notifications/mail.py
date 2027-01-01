"""Select safe transactional content and deliver over authenticated TLS SMTP."""
import asyncio
from dataclasses import dataclass
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formatdate
from time import time
from typing import Protocol

import aiosmtplib
from sqlalchemy import select

from core.broker import Message
from core.config import settings
from core.models import BusinessRequest, Customer, CustomerOrder, Order
from core.notifications.verification import VERIFY_TTL, verification_code


@dataclass(frozen=True)
class Mail:
    event_id: str
    address: str
    subject: str
    body: str


class Mailer(Protocol):
    async def send(self, message: Mail) -> None: ...


def address(value):
    try:
        # Only a single bare email address, not a header or recipient list.
        result = Address(addr_spec=value)
        if not result.username or not result.domain:
            return None
        return str(result.addr_spec)
    except Exception:
        return None


ORDER_SUBJECTS = {
    "new": "Заказ оформлен",
    "confirmed": "Заказ подтверждён",
    "ready": "Заказ собран",
    "completed": "Заказ завершён",
    "cancelled": "Заказ отменён",
}
SHIPMENT_SUBJECTS = {"in_transit": "Заказ отправлен", "delivered": "Заказ доставлен"}


async def prepare(db, event: Message) -> Mail | None:
    """Resolve the recipient at send time, dropping obsolete or unsafe events."""
    now = int(time())
    if (not settings.email_enabled or event.created < settings.email_not_before
            or event.created < now - settings.email_max_age_seconds or event.created > now + 60):
        return None
    customer = await db.get(Customer, event.customer_id)
    if not customer or customer.blocked or not address(customer.email):
        return None
    topic = event.topic
    if topic == "email.verify":
        if (customer.email_verified_at is not None or customer.email_verification_id != event.id
                or not customer.email_verification_requested
                or now >= customer.email_verification_requested + VERIFY_TTL):
            return None
        code = verification_code(customer.id, customer.email, event.id)
        subject = "Подтверждение электронной почты"
        body = (f"Код подтверждения почты в магазине «Антарс»: {code}\n\n"
                "Введите его в личном кабинете. Код действует 15 минут с момента запроса.\n"
                "Если вы не запрашивали подтверждение, проигнорируйте письмо.")
    elif customer.email_verified_at is None or event.created < customer.email_verified_at:
        return None
    elif topic == "customer.email_verified":
        subject = "Почта подтверждена"
        body = "Ваш адрес подтверждён. Теперь вы можете получать уведомления о заказах."
    elif topic == "customer.password_changed":
        subject = "Пароль изменён"
        body = "Пароль личного кабинета изменён. Если это сделали не вы, обратитесь в службу поддержки магазина."
    elif topic.startswith(("order.", "shipment.")):
        if not event.order_id:
            return None
        order = await db.scalar(select(Order).join(CustomerOrder).where(
            Order.id == event.order_id, CustomerOrder.customer_id == customer.id))
        if not order:
            return None
        kind, state = topic.split(".", 1)
        subjects = ORDER_SUBJECTS if kind == "order" else SHIPMENT_SUBJECTS
        current = order.status if kind == "order" else order.shipment_status
        if state != current or state not in subjects or (kind == "shipment" and order.status == "cancelled"):
            return None
        subject = f"{subjects[state]} №{order.id}"
        body = f"{subject}. Подробности и актуальный статус доступны в личном кабинете магазина «Антарс»."
    elif topic == "business.offered":
        exists = await db.scalar(select(BusinessRequest.id).where(
            BusinessRequest.customer_id == customer.id, BusinessRequest.status == "offered").limit(1))
        if not exists:
            return None
        subject = "Коммерческое предложение"
        body = "В личном кабинете магазина «Антарс» доступно коммерческое предложение."
    else:
        return None
    return Mail(event.id, address(customer.email), f"Антарс — {subject}", body)


class SMTPMailer:
    async def send(self, message: Mail):
        sender = address(settings.email_from)
        if not sender or not settings.email_enabled:
            raise RuntimeError("SMTP disabled")
        mail = EmailMessage()
        mail["From"] = Address(display_name="Антарс", addr_spec=sender)
        mail["To"] = Address(addr_spec=message.address)
        mail["Subject"] = message.subject
        mail["Date"] = formatdate(localtime=False)
        # Stable across retries; SMTP itself does not provide exactly-once semantics.
        domain = Address(addr_spec=sender).domain
        mail["Message-ID"] = f"<antars-{message.event_id}@{domain}>"
        mail.set_content(message.body)
        async with asyncio.timeout(30):
            refused, _ = await aiosmtplib.send(
                mail, hostname=settings.smtp_host, port=settings.smtp_port,
                username=settings.smtp_username.get_secret_value() if settings.smtp_username else None,
                password=settings.smtp_password.get_secret_value() if settings.smtp_password else None,
                use_tls=settings.smtp_security == "tls",
                start_tls=settings.smtp_security == "starttls",
                validate_certs=True, timeout=10,
            )
        if refused:
            raise RuntimeError("SMTP rejected recipient")
