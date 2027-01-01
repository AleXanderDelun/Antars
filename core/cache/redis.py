"""Redis catalog cache with a bounded local fallback and short failure backoff."""
import asyncio
import logging
from time import monotonic

from redis.asyncio import Redis

from core.cache import MemoryCache

logger = logging.getLogger(__name__)


class RedisCache:
    def __init__(self, client: Redis, fallback: MemoryCache | None = None):
        self.client = client
        self.fallback = fallback or MemoryCache()
        self.retry_after = 0.0

    def unavailable(self, error):
        if self.retry_after <= monotonic():
            logger.warning("Redis cache unavailable (%s); using local cache", type(error).__name__)
        self.retry_after = monotonic() + 5

    async def get(self, key: str) -> bytes | None:
        if monotonic() >= self.retry_after:
            try:
                async with asyncio.timeout(0.5):
                    value = await self.client.get(key)
                if value is not None:
                    return value
            except Exception as error:
                self.unavailable(error)
        return await self.fallback.get(key)

    async def set(self, key: str, data: bytes, ttl: int) -> None:
        await self.fallback.set(key, data, ttl)
        if len(data) > 8 * 1024 * 1024 or monotonic() < self.retry_after:
            return
        try:
            async with asyncio.timeout(0.5):
                await self.client.set(key, data, ex=ttl)
        except Exception as error:
            self.unavailable(error)

    async def close(self):
        await self.client.aclose()
