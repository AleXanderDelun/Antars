"""Derive a single-use verification code without storing it in the outbox."""
import hmac
from hashlib import sha256

from core.config import settings

VERIFY_INTERVAL = 300
VERIFY_TTL = 900


def verification_code(number: int, address: str, event_id: str) -> str:
    secret = settings.email_verification_secret
    if not secret:
        raise RuntimeError("Email verification not configured")
    return hmac.new(secret.get_secret_value().encode(),
                    f"antars:verify:v1:{number}:{address}:{event_id}".encode(), sha256).hexdigest()[:20]
