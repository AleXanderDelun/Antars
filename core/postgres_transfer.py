"""One-way, verified transfer from SQLite to a new local PostgreSQL database.

The original SQLite database is never migrated or deleted. PostgreSQL schema,
data and validation run in one transaction on a previously empty public schema.
"""
import asyncio
from contextlib import contextmanager, closing
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sqlite3
from tempfile import NamedTemporaryFile, TemporaryDirectory, mkdtemp

from alembic import command
from alembic.config import Config
from dotenv import dotenv_values, set_key
from sqlalchemy import JSON, Integer, inspect, null, select, text, func, or_
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import create_async_engine

from core.config import ROOT, settings
from core.database import DatabaseDriver
from core.models import Base, Product
from core.models.product import Variant

BATCH = 250
MIGRATION_LOCK = 0x414E54415253


class TransferError(RuntimeError):
    """An expected, safe-to-display migration failure."""


def sqlite_path(url: str) -> Path:
    parsed = make_url(url)
    if parsed.drivername != "sqlite+aiosqlite":
        raise TransferError("Текущая DATABASE_URL должна указывать на SQLite (sqlite+aiosqlite).")
    if not parsed.database or parsed.database == ":memory:" or parsed.query:
        raise TransferError("Нужен обычный файловый путь к SQLite без параметров URI.")
    path = Path(parsed.database).resolve()
    if not path.is_file():
        raise TransferError("Файл SQLite не найден. Проверьте DATABASE_URL; пустая база не будет подставлена автоматически.")
    return path


def local_postgres_url(values: dict) -> URL:
    password = values.get("POSTGRES_PASSWORD")
    if not password:
        raise TransferError("В .env нет POSTGRES_PASSWORD. Сначала выполните uv run main.py infra-init.")
    port_string = values.get("POSTGRES_PORT", "5433")
    database = values.get("POSTGRES_DB", "antars")
    username = values.get("POSTGRES_USER", "antars")
    try:
        port = int(port_string)
        if not 1 <= port <= 65535:
            raise ValueError()
    except (ValueError, TypeError):
        raise TransferError("Проверьте POSTGRES_PORT в .env.") from None
    if not username or not username.strip():
        raise TransferError("Пустое имя POSTGRES_USER.")
    if not database or not database.strip():
        raise TransferError("Пустое имя POSTGRES_DB.")
    for key, value in (("POSTGRES_PASSWORD", password), ("POSTGRES_PORT", str(port)),
                       ("POSTGRES_DB", database), ("POSTGRES_USER", username)):
        if key in os.environ and os.environ[key] != value:
            raise TransferError(f"Переменная {key} в терминале отличается от .env. Уберите конфликт.")
    return URL.create("postgresql+asyncpg", username=username, password=password,
                      host="127.0.0.1", port=port, database=database)


@contextmanager
def lock_sqlite(path: Path):
    # Prevent writes while taking the snapshot and until the config switch.
    # A separate read-only connection does the backup, not the writer connection.
    with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=0,
                                 isolation_level=None)) as lock:
        try:
            lock.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError:
            raise TransferError("SQLite занята. Остановите магазин, админку и worker, затем повторите.") from None
        try:
            yield
        finally:
            lock.rollback()


def private_write(path: Path, content: bytes):
    fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "wb") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())


def backup_sqlite(source: Path, backup: Path):
    private_write(backup, b"")
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
        with closing(sqlite3.connect(backup)) as dst:
            # SQLite backup API includes committed WAL data, unlike copying .db only.
            src.backup(dst)
            if dst.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise TransferError("Резервная копия SQLite не прошла integrity_check.")
            if dst.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise TransferError("В исходной SQLite нарушены внешние ключи. Перенос остановлен.")


def upgrade(connection):
    config = Config(str(ROOT / "alembic.ini"))
    config.attributes["connection"] = connection
    command.upgrade(config, "head")


def check_schema(connection):
    schema = inspect(connection)
    expected = set(Base.metadata.tables) | {"alembic_version"}
    actual = set(schema.get_table_names())
    if actual != expected:
        # Do not silently drop tables added by the user or absent in the source.
        raise TransferError("Набор таблиц отличается от схемы Антарса. Перенос остановлен.")
    for table in Base.metadata.sorted_tables:
        columns = {column["name"] for column in schema.get_columns(table.name)}
        if columns != set(table.c.keys()):
            raise TransferError(f"Структура таблицы {table.name} отличается от модели.")


async def inventory_check(connection):
    product = Product.__table__
    variant = Variant.__table__
    for table in (product, variant):
        count = await connection.scalar(select(func.count()).select_from(table).where(or_(
            table.c.stock < 0, table.c.reserved < 0, table.c.reserved > table.c.stock)))
        if count:
            raise TransferError(f"Обнаружены некорректные остатки/резервы в {table.name}. Сначала исправьте данные.")
    totals = (select(variant.c.product_id.label("pid"), func.sum(variant.c.stock).label("stock"),
                     func.sum(variant.c.reserved).label("reserved")).group_by(variant.c.product_id).subquery())
    count = await connection.scalar(select(func.count()).select_from(
        product.join(totals, product.c.id == totals.c.pid)).where(or_(
            product.c.stock != totals.c.stock, product.c.reserved != totals.c.reserved)))
    if count:
        raise TransferError("Общие остатки/резервы товаров не совпадают с суммами вариантов.")


def query_rows(table):
    json_columns = [c for c in table.c if isinstance(c.type, JSON)]
    return select(*table.c, *(c.is_(None).label(f"_antars_null_{c.name}") for c in json_columns))


def unpack(table, row):
    values = {column.name: row[column.name] for column in table.c}
    sql_nulls = tuple(column.name for column in table.c
                      if isinstance(column.type, JSON) and row[f"_antars_null_{column.name}"])
    return values, sql_nulls


def row_hash(values, sql_nulls):
    # Canonical JSON is independent of database collation and JSON object key order.
    content = json.dumps([values, sql_nulls], ensure_ascii=False, sort_keys=True,
                         separators=(",", ":"), allow_nan=False).encode("utf-8")
    return sha256(content).digest()


def fingerprint(hashes):
    return len(hashes), sha256(b"".join(sorted(hashes))).hexdigest()


def parent_order(rows):
    pending = {values["key"]: (values, sql_nulls) for values, sql_nulls in rows}
    ordered = []
    inserted = set()
    while pending:
        ready = [key for key, (values, _) in pending.items()
                 if values["parent"] is None or values["parent"] in inserted]
        if not ready:
            raise TransferError("В категориях обнаружен цикл или отсутствующий родитель.")
        for key in ready:
            ordered.append(pending.pop(key))
            inserted.add(key)
    return ordered


async def write_batch(connection, table, rows):
    regular = [values for values, sql_nulls in rows if not sql_nulls]
    if regular:
        await connection.execute(table.insert(), regular)
    for values, sql_nulls in rows:
        if sql_nulls:
            # SQL NULL and JSON null have the same decoded Python value, but
            # distinct SQL semantics. Preserve both, even for nullable JSON.
            await connection.execute(table.insert().values(
                **{name: null() if name in sql_nulls else value for name, value in values.items()}))


async def copy_table(source, target, table):
    hashes = []
    async with source.stream(query_rows(table)) as result:
        if table.name == "categories":
            # Parent categories must precede children for immediate FK checks.
            rows = parent_order([unpack(table, row) async for row in result.mappings()])
            for offset in range(0, len(rows), BATCH):
                await write_batch(target, table, rows[offset:offset + BATCH])
            hashes = [row_hash(*row) for row in rows]
        else:
            async for partition in result.mappings().partitions(BATCH):
                rows = [unpack(table, row) for row in partition]
                await write_batch(target, table, rows)
                hashes.extend(row_hash(*row) for row in rows)
    return fingerprint(hashes)


async def table_fingerprint(connection, table):
    hashes = []
    async with connection.stream(query_rows(table)) as result:
        async for row in result.mappings():
            hashes.append(row_hash(*unpack(table, row)))
    return fingerprint(hashes)


async def copy_and_verify(source, target):
    await inventory_check(source)
    # Caller must have proved that target schema was just created by Alembic.
    # Remove only its migration seeds; never issue this against an existing DB.
    tables = Base.metadata.sorted_tables
    for table in reversed(tables):
        await target.execute(table.delete())
    counts = {}
    for table in tables:
        expected = await copy_table(source, target, table)
        actual = await table_fingerprint(target, table)
        if expected != actual:
            raise TransferError(f"Проверка содержимого таблицы {table.name} не прошла.")
        counts[table.name] = expected[0]
    await inventory_check(target)
    return counts


async def reset_sequences(connection):
    for table in Base.metadata.sorted_tables:
        primary = list(table.primary_key.columns)
        if len(primary) != 1 or not isinstance(primary[0].type, Integer):
            continue
        column = primary[0]
        sequence = await connection.scalar(text("SELECT pg_get_serial_sequence(:table, :column)"),
                                           {"table": f"public.{table.name}", "column": column.name})
        if sequence:
            maximum = await connection.scalar(select(func.max(column)))
            value = max(1, maximum or 0)
            await connection.execute(text("SELECT setval(CAST(:sequence AS regclass), :value, :called)"),
                                     {"sequence": sequence, "value": value,
                                      "called": maximum is not None and maximum >= 1})


async def transfer(backup: Path, target_url: URL):
    with TemporaryDirectory(prefix="antars-sqlite-") as workdir:
        working = Path(workdir) / "working.db"
        shutil.copyfile(backup, working)
        source = DatabaseDriver(URL.create("sqlite+aiosqlite", database=str(working)))
        try:
            async with source.engine.begin() as conn:
                await conn.run_sync(upgrade)
                await conn.run_sync(check_schema)
            target = create_async_engine(target_url, hide_parameters=True, pool_pre_ping=True,
                                         connect_args={"timeout": 5})
            try:
                async with source.engine.connect() as src, target.begin() as dest:
                    if await dest.scalar(text("SELECT current_schema()")) != "public":
                        raise TransferError("Схема подключения PostgreSQL должна быть public.")
                    await dest.execute(text("SET LOCAL search_path TO public"))
                    await dest.execute(text("SET LOCAL lock_timeout TO '5s'"))
                    if not await dest.scalar(text("SELECT pg_try_advisory_xact_lock(:key)"),
                                             {"key": MIGRATION_LOCK}):
                        raise TransferError("Другой перенос уже выполняется.")
                    objects = await dest.scalar(text(
                        "SELECT count(*) FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n "
                        "ON n.oid=c.relnamespace WHERE n.nspname NOT LIKE 'pg_%' "
                        "AND n.nspname <> 'information_schema' AND c.relkind IN ('r','p','v','m','S','f')"))
                    if objects:
                        raise TransferError("Целевая PostgreSQL уже содержит объекты. Ничего не удалено. "
                                            "Используйте новую пустую базу.")
                    await dest.run_sync(upgrade)
                    await dest.run_sync(check_schema)
                    counts = await copy_and_verify(src, dest)
                    await reset_sequences(dest)
                # PostgreSQL transaction committed only after all checks passed.
                return counts
            finally:
                await target.dispose()
        finally:
            await source.dispose()


def switch_env(path: Path, before: bytes, url: URL):
    temporary = None
    try:
        # dotenv.set_key preserves unrelated lines and escapes quoted values.
        with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(before)
        value = url.render_as_string(hide_password=False)
        set_key(str(temporary), "DATABASE_URL", value, quote_mode="always")
        temporary.chmod(0o600)
        if dotenv_values(temporary).get("DATABASE_URL") != value:
            raise TransferError("Не удалось подготовить корректный DATABASE_URL.")
        if path.is_symlink() or path.read_bytes() != before:
            raise TransferError(".env изменился во время переноса; PostgreSQL заполнена, но подключение не переключено.")
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def run(confirmed: bool, copy_only: bool = False):
    if not confirmed:
        raise SystemExit("Остановите магазин, админку и worker. Затем: uv run main.py to-postgres --confirm-stopped")
    if any(key.upper() == "DATABASE_URL" for key in os.environ):
        raise SystemExit("Уберите DATABASE_URL из окружения терминала/PyCharm; перенос использует .env.")
    try:
        env = ROOT / ".env"
        if env.is_symlink() or not env.is_file():
            raise TransferError("Сначала выполните uv run main.py infra-init.")
        before = env.read_bytes()
        target_url = local_postgres_url(dotenv_values(env))
        original = sqlite_path(settings.database_url.get_secret_value())
        root = ROOT / "backups"
        root.mkdir(mode=0o700, exist_ok=True)
        if root.is_symlink():
            raise TransferError("Папка backups не должна быть символьной ссылкой.")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%SZ")
        folder = Path(mkdtemp(prefix=f"postgres-{stamp}-", dir=root))
        backup = folder / "antars-before.db"
        with lock_sqlite(original):
            backup_sqlite(original, backup)
            private_write(folder / ".env.before", before)
            print(f"Резервная копия: {backup.relative_to(ROOT)}", flush=True)
            counts = asyncio.run(transfer(backup, target_url))
            print("PostgreSQL: перенос завершён, содержимое таблиц сверено.", flush=True)
            for name, count in sorted(counts.items()):
                print(f"  {name}: {count}")
            if copy_only:
                print(".env не изменён (--copy-only).")
            else:
                try:
                    switch_env(env, before, target_url)
                except OSError:
                    raise TransferError("PostgreSQL заполнена, но не удалось записать .env. "
                                        "SQLite остаётся активной; не запускайте обе базы одновременно.") from None
                print("DATABASE_URL переключён на PostgreSQL. SQLite и media не изменялись.")
                print("Перезапустите магазин и админку; выполните uv run main.py check.")
    except TransferError as error:
        raise SystemExit(f"Перенос остановлен: {error}") from None
    except Exception as error:
        # SQLAlchemy errors can contain private values or connection strings.
        raise SystemExit(f"Перенос остановлен ({type(error).__name__}). Проверьте контейнер, настройки и резервную копию. "
                         "Исходная SQLite не изменена; .env переключается только после проверки.") from None
