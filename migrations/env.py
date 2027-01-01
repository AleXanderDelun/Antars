import asyncio

from alembic import context

from core.database import db_assist
from core.config import settings
from core.models import Base


def migrate(connection):
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run():
    try:
        async with db_assist.engine.connect() as connection:
            await connection.run_sync(migrate)
    finally:
        await db_assist.dispose()


if context.config.attributes.get("connection") is not None:
    migrate(context.config.attributes["connection"])
elif context.is_offline_mode():
    context.configure(url=settings.database_url.get_secret_value(), target_metadata=Base.metadata,
                      literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()
else:
    asyncio.run(run())
