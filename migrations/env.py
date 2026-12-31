import asyncio

from alembic import context

from core.database import db_assist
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


asyncio.run(run())
