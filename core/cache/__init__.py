"""Asynchronous byte cache. A Redis adapter can implement this same protocol."""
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
        self.entry = (key, data, monotonic() + ttl)


catalog_cache = MemoryCache()


def get_cache() -> Cache:
    return catalog_cache
