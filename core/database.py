from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI
from sqlalchemy import event, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session

from core.config import settings
from core.models import CatalogRevision, Category, Product
from core.models.product import Variant


class DatabaseDriver:
    def __init__(self, url: str):
        self.engine = create_async_engine(url, hide_parameters=True, pool_pre_ping=True)
        if self.engine.dialect.name == "sqlite":
            event.listen(self.engine.sync_engine, "connect", self._configure_sqlite)
        self.session_factory = async_sessionmaker(
            self.engine, autoflush=False, expire_on_commit=False
        )

    @staticmethod
    def _configure_sqlite(connection, _record):
        cursor = connection.cursor()
        try:
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=5000")
        finally:
            cursor.close()

    async def session_getter(self) -> AsyncIterator[AsyncSession]:
        async with self.session_factory() as session:
            yield session

    async def dispose(self):
        await self.engine.dispose()


db_assist = DatabaseDriver(settings.database_url.get_secret_value())
get_session = db_assist.session_getter


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        yield
    finally:
        await db_assist.dispose()


@event.listens_for(Session, "after_flush")
def invalidate_catalog(session, flush_context):
    """Change the shared cache key in the same transaction as the catalog write."""
    for collection in (session.new, session.dirty, session.deleted):
        if any(isinstance(row, (Product, Variant, Category)) for row in collection):
            session.connection().execute(
                update(CatalogRevision).where(CatalogRevision.id == 1).values(value=uuid4().hex)
            )
            break
