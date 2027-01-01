"""Asynchronous public catalog cache."""
from time import monotonic
from typing import Protocol


class Cache(Protocol):
    async def get(self, key: str) -> bytes | None: ...
    async def set(self, key: str, data: bytes, ttl: int) -> None: ...


class MemoryCache:
    """Bound memory to the latest public catalog snapshot per process."""

    def __init__(self):
        self.entry: tuple[str, bytes, float] | None = None

    async def get(self, key: str) -> bytes | None:
        entry = self.entry
        if entry and entry[0] == key and entry[2] > monotonic():
            return entry[1]
        return None

    async def set(self, key: str, data: bytes, ttl: int) -> None:
        if len(data) <= 8 * 1024 * 1024:
            self.entry = (key, data, monotonic() + ttl)


catalog_cache = MemoryCache()


_redis_cache = None


async def open_cache():
    global _redis_cache
    from core.config import settings

    if settings.redis_url and _redis_cache is None:
        from redis.asyncio import Redis
        from core.cache.redis import RedisCache
        client = Redis.from_url(settings.redis_url.get_secret_value(), decode_responses=False,
                                socket_connect_timeout=0.3, socket_timeout=0.3,
                                max_connections=16)
        _redis_cache = RedisCache(client, catalog_cache)


async def close_cache():
    global _redis_cache
    adapter, _redis_cache = _redis_cache, None
    if adapter:
        await adapter.close()


def get_cache() -> Cache:
    return _redis_cache if _redis_cache is not None else catalog_cache
