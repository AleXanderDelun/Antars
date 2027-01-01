"""SQLite backup and copy tests; opt-in PostgreSQL test uses a new disposable database."""
import asyncio
from contextlib import closing
import os
import sqlite3
from pathlib import Path
from uuid import uuid4

import pytest
from dotenv import dotenv_values
from sqlalchemy import insert, select, text, func
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from core.database import DatabaseAssistant
from core.models import Administrator, Base, BusinessRequest, Category, Customer, Order, Product
from core.models.product import Variant
from core.postgres_transfer import (
    TransferError, backup_sqlite, check_schema, copy_and_verify, lock_sqlite,
    local_postgres_url, sqlite_path, switch_env, table_fingerprint, transfer, upgrade,
)


def test_existing_postgres_connection_settings(monkeypatch):
    for key in ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_PORT", "POSTGRES_DB"):
        monkeypatch.delenv(key, raising=False)
    values = {"POSTGRES_USER": "shop_role", "POSTGRES_PASSWORD": "safe?%#@/!",
              "POSTGRES_PORT": "5432", "POSTGRES_DB": "shop_db"}
    url = local_postgres_url(values)
    assert url.drivername == "postgresql+asyncpg"
    assert (url.username, url.password, url.host, url.port, url.database) == (
        "shop_role", "safe?%#@/!", "127.0.0.1", 5432, "shop_db")
    assert make_url(url.render_as_string(hide_password=False)) == url
    default = local_postgres_url({"POSTGRES_PASSWORD": "secret"})
    assert (default.username, default.port, default.database) == ("antars", 5433, "antars")
    with pytest.raises(TransferError, match="POSTGRES_USER"):
        local_postgres_url({**values, "POSTGRES_USER": ""})
    monkeypatch.setenv("POSTGRES_USER", "different")
    with pytest.raises(TransferError, match="POSTGRES_USER"):
        local_postgres_url(values)


def test_locked_sqlite_backup_includes_wal(tmp_path):
    path = tmp_path / "source.db"
    with closing(sqlite3.connect(path)) as writer:
        writer.execute("PRAGMA journal_mode=WAL")
        writer.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY, title TEXT)")
        writer.execute("INSERT INTO sample VALUES (1, 'Товар')")
        writer.commit()
        assert Path(str(path) + "-wal").exists()
        with lock_sqlite(path):
            with pytest.raises(sqlite3.OperationalError):
                with closing(sqlite3.connect(path, timeout=0)) as other:
                    other.execute("INSERT INTO sample VALUES (2, 'blocked')")
            copied = tmp_path / "backup.db"
            backup_sqlite(path, copied)
            assert copied.stat().st_mode & 0o777 == 0o600
            with closing(sqlite3.connect(copied)) as db:
                assert db.execute("SELECT * FROM sample").fetchall() == [(1, "Товар")]
    assert sqlite_path(f"sqlite+aiosqlite:///{path}") == path
    with pytest.raises(TransferError):
        sqlite_path("sqlite+aiosqlite:///:memory:")


def test_switch_env_only_after_success(tmp_path):
    path = tmp_path / ".env"
    before = b"# keep comments\nDATABASE_URL=sqlite+aiosqlite:///antars.db\nEMAIL_ENABLED=false\n"
    path.write_bytes(before)
    url = URL.create("postgresql+asyncpg", username="antars", password="secret?%#@/!",
                     host="127.0.0.1", port=5433, database="antars")
    switch_env(path, before, url)
    content = dotenv_values(path)
    assert make_url(content["DATABASE_URL"]) == url
    assert content["EMAIL_ENABLED"] == "false" and path.read_text().startswith("# keep comments")
    assert path.stat().st_mode & 0o777 == 0o600
    after = path.read_bytes()
    with pytest.raises(TransferError):
        switch_env(path, before, url)
    assert path.read_bytes() == after


async def seed(path: Path):
    # Build via real migration history, not metadata.create_all.
    driver = DatabaseAssistant(URL.create("sqlite+aiosqlite", database=str(path)))
    try:
        async with driver.engine.begin() as conn:
            await conn.run_sync(upgrade)
            await conn.run_sync(check_schema)
            await conn.execute(insert(Administrator.__table__), [
                dict(id=1, username="admin", role="owner", password_hash="owner-hash", enabled=True),
                dict(id=15, username="staff", role="catalog", password_hash="staff-hash", enabled=True),
            ])
            await conn.execute(insert(Category.__table__), [
                dict(key="z-parent", name="Рабочая одежда", parent=None, position=100, visible=True),
                dict(key="a-child", name="Дочерняя", parent="z-parent", position=101, visible=True),
            ])
            await conn.execute(insert(Product.__table__).values(
                id=42, sku="ANT-42", name="Куртка", description="Описание", price_kopecks=1250000,
                stock=8, reserved=3, published=True, photos=["a" * 32, "b" * 32],
                attributes=[{"name":"Ткань", "value":"Хлопок"}],
                color_photos={"синий":"a" * 32}, size_guide=[{"name":"48","value":"Грудь 96 см"}],
            ))
            await conn.execute(insert(Variant.__table__).values(
                key="c"*32, product_id=42, size="48", color="синий", height="176",
                stock=8, reserved=3, position=0,
            ))
            categories = Base.metadata.tables["product_categories"]
            await conn.execute(insert(categories).values(product_id=42, category_key="a-child"))
            await conn.execute(insert(Customer.__table__).values(
                id=21, email="buyer@example.org", password_hash="buyer-hash", recovery="recovery-hash",
                name="Покупатель", addresses=["Тестовый адрес"], cart={"42":2}, favorites=[42],
            ))
            await conn.execute(insert(Order.__table__).values(
                id=99, request_key="d"*32, created=1234, status="confirmed", customer="Покупатель",
                phone="000", method="pickup", address="", comment="", total=3750000,
                lines=[{"product_id":42,"variant":"c"*32,"quantity":3,"price":1250000}],
                version=2,
            ))
            await conn.execute(insert(Base.metadata.tables["customer_orders"]).values(order_id=99, customer_id=21))
            from sqlalchemy import JSON, null
            for number, offer in ((1, null()), (2, JSON.NULL)):
                await conn.execute(insert(BusinessRequest.__table__).values(
                    id=number, customer_id=21, created=1234, status="new", organization={"name":"ООО"},
                    organization_version=1, lines=[], method="pickup", address="", comment="",
                    offer=offer, version=1,
                ))
    finally:
        await driver.dispose()


def test_copy_and_verify_sqlite(tmp_path):
    async def test():
        source_path = tmp_path / "source.db"
        await seed(source_path)
        source = DatabaseAssistant(URL.create("sqlite+aiosqlite", database=str(source_path)))
        target = DatabaseAssistant(URL.create("sqlite+aiosqlite", database=str(tmp_path/"target.db")))
        try:
            async with target.engine.begin() as conn:
                await conn.run_sync(upgrade)
                async with source.engine.connect() as src:
                    counts = await copy_and_verify(src, conn)
                    assert counts["products"] == 1 and counts["orders"] == 1
                    assert counts["administrators"] == 2 and counts["business_requests"] == 2
                    assert await table_fingerprint(src, BusinessRequest.__table__) == await table_fingerprint(conn, BusinessRequest.__table__)
                    assert await conn.scalar(select(Category.parent).where(Category.key=="a-child")) == "z-parent"
                    assert await conn.scalar(select(Product.reserved).where(Product.id==42)) == 3
        finally:
            await source.dispose()
            await target.dispose()
    asyncio.run(test())


@pytest.mark.skipif(not os.getenv("ANTARS_TEST_POSTGRES_URL"), reason="requires explicitly configured PostgreSQL")
def test_real_postgres_transfer(tmp_path):
    """Creates and drops ONLY a uniquely named temporary database, not the configured one."""
    async def test():
        base = make_url(os.environ["ANTARS_TEST_POSTGRES_URL"])
        assert base.drivername == "postgresql+asyncpg"
        database = "antars_test_" + uuid4().hex
        admin = create_async_engine(base, isolation_level="AUTOCOMMIT", hide_parameters=True)
        url = base.set(database=database)
        target = None
        created = False
        path = tmp_path / "source.db"
        try:
            async with admin.connect() as conn:
                await conn.execute(text(f'CREATE DATABASE "{database}"'))
            created = True
            await seed(path)
            # Exercise auto-upgrade of an older backup without touching its revision.
            from alembic import command
            from alembic.config import Config
            from core.config import ROOT
            driver = DatabaseAssistant(URL.create("sqlite+aiosqlite", database=str(path)))
            def downgrade(connection):
                config = Config(str(ROOT / "alembic.ini"))
                config.attributes["connection"] = connection
                command.downgrade(config, "015_backoffice")
            try:
                async with driver.engine.begin() as conn:
                    await conn.run_sync(downgrade)
            finally:
                await driver.dispose()
            target = create_async_engine(url, hide_parameters=True)
            # SQLite allows overlong VARCHAR values; PostgreSQL rejects them.
            # Prove failure leaves the fresh destination empty, not half-migrated.
            with closing(sqlite3.connect(path)) as source:
                source.execute("UPDATE products SET name=? WHERE id=42", ("x"*161,))
                source.commit()
            with pytest.raises(DBAPIError) as failure:
                await transfer(path, url)
            assert failure.value.orig.sqlstate == "22001"
            async with target.connect() as conn:
                assert await conn.scalar(text("SELECT count(*) FROM pg_tables WHERE schemaname='public'")) == 0
            with closing(sqlite3.connect(path)) as source:
                source.execute("UPDATE products SET name='Куртка' WHERE id=42")
                source.commit()
            counts = await transfer(path, url)
            with closing(sqlite3.connect(path)) as original:
                assert original.execute("SELECT version_num FROM alembic_version").fetchone()==("015_backoffice",)
            assert counts["products"] == counts["orders"] == 1
            assert counts["administrators"] == 2
            async with target.begin() as conn:
                assert await conn.scalar(select(Product.name).where(Product.id==42)) == "Куртка"
                assert await conn.scalar(select(Product.reserved).where(Product.id==42)) == 3
                assert await conn.scalar(select(Order.total).where(Order.id==99)) == 3750000
                assert await conn.scalar(select(Product.photos).where(Product.id==42)) == ["a"*32,"b"*32]
                # All automatic IDs must advance beyond imported maximum.
                staff_id = await conn.scalar(insert(Administrator.__table__).values(
                    username="new-staff", role="catalog", password_hash="hash", enabled=True,
                ).returning(Administrator.id))
                assert staff_id > 15
                product_id = await conn.scalar(insert(Product.__table__).values(
                    sku="NEXT", name="Новый товар", price_kopecks=1, stock=0,
                ).returning(Product.id))
                assert product_id > 42
                assert await conn.scalar(select(BusinessRequest.offer.is_(None)).where(BusinessRequest.id==1))
                assert not await conn.scalar(select(BusinessRequest.offer.is_(None)).where(BusinessRequest.id==2))
            with pytest.raises(TransferError, match="уже содержит"):
                await transfer(path, url)
            async with target.connect() as conn:
                assert await conn.scalar(select(func.count()).select_from(Product.__table__)) == 2
        finally:
            if target:
                await target.dispose()
            if created:
                async with admin.connect() as conn:
                    await conn.execute(text(f'DROP DATABASE "{database}"'))
            await admin.dispose()
    asyncio.run(test())
