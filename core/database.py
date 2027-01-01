from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI
from sqlalchemy import event, update
from sqlalchemy.engine import URL, make_url
from sqlalchemy.pool import NullPool
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Session

from core.config import settings
from core.models import CatalogRevision, Category, Product
from core.models.product import Variant


class DatabaseAssistant:
    """Shared asynchronous SQLAlchemy connection and session lifecycle.

    Admin/provisioning connections are short-lived and are never reused by
    the web apps. Business transactions remain the responsibility of services,
    not CRUD functions.
    """

    def __init__(self, url: str | URL, *, autocommit: bool = False,
                 transient: bool = False, connect_timeout: int | None = None):
        options = {"hide_parameters": True, "pool_pre_ping": True}
        if autocommit:
            options["isolation_level"] = "AUTOCOMMIT"
        if transient:
            options["poolclass"] = NullPool
        if connect_timeout is not None and make_url(url).drivername == "postgresql+asyncpg":
            options["connect_args"] = {"timeout": connect_timeout}
        self.engine = create_async_engine(url, **options)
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
        async with self.session() as session:
            yield session

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        async with self.session_factory() as session:
            yield session

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[AsyncSession]:
        async with self.session_factory.begin() as session:
            yield session

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        await self.dispose()

    async def dispose(self):
        await self.engine.dispose()


db_assist = DatabaseAssistant(settings.database_url.get_secret_value())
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
