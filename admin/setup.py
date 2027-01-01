from getpass import getpass

from argon2 import PasswordHasher
from sqlalchemy import text

from core.database import db_assist
from core.models import Administrator


async def setup():
    try:
        async with db_assist.session_factory() as db:
            if await db.get(Administrator, 1):
                return
            password = getpass("Задайте пароль администратора (12–128 символов): ")
            if not 12 <= len(password) <= 128 or not password.strip():
                raise SystemExit("Пароль должен содержать от 12 до 128 символов.")
            if password != getpass("Повторите пароль: "):
                raise SystemExit("Пароли не совпадают.")
            db.add(Administrator(id=1, username="admin", role="owner", password_hash=PasswordHasher().hash(password)))
            await db.flush()
            if db.get_bind().dialect.name == "postgresql":
                await db.execute(text("SELECT setval(pg_get_serial_sequence('administrators','id'), "
                                      "(SELECT max(id) FROM administrators))"))
            await db.commit()
    finally:
        await db_assist.dispose()
