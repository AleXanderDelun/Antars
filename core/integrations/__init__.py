"""Contracts for future delivery and payment providers."""
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class PaymentRequest:
    order_id: int
    amount_kopecks: int
    idempotency_key: str


@dataclass(frozen=True)
class PaymentSession:
    provider_id: str
    confirmation_url: str


class PaymentProvider(Protocol):
    async def create(self, request: PaymentRequest) -> PaymentSession: ...


@dataclass(frozen=True)
class DeliveryQuote:
    amount_kopecks: int
    business_days_min: int
    business_days_max: int


class DeliveryProvider(Protocol):
    async def quote(self, destination: str, weight_grams: int) -> DeliveryQuote: ...
