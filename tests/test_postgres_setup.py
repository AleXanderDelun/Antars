"""Provisioning safety and central asynchronous DatabaseAssistant lifecycle."""

import asyncio
import base64
import hashlib
import hmac
import os
from contextlib import asynccontextmanager
from uuid import uuid4

import pytest
from dotenv import dotenv_values
from pydantic import SecretStr, ValidationError
from sqlalchemy import text
from sqlalchemy.engine import URL, make_url

from core.database import DatabaseAssistant
from core import postgres_setup as setup


PASSWORD = "aB" * 24


def target(**kwargs):
    return setup.PostgresTarget(password=PASSWORD, **kwargs)


def administrator(port=5432):
    return URL.create("postgresql+asyncpg", username="shop_admin", password="admin-password",
                      host="127.0.0.1", port=port, database="postgres")


def test_database_assistant_transactions(tmp_path):
    async def run():
        async with DatabaseAssistant(URL.create("sqlite+aiosqlite", database=str(tmp_path / "test.db"))) as db:
            async with db.engine.begin() as conn:
                await conn.execute(text("CREATE TABLE sample (id INTEGER PRIMARY KEY)"))
            async with db.transaction() as session:
                await session.execute(text("INSERT INTO sample VALUES (1)"))
            with pytest.raises(RuntimeError):
                async with db.transaction() as session:
                    await session.execute(text("INSERT INTO sample VALUES (2)"))
                    raise RuntimeError("rollback")
            async with db.session() as session:
                assert (await session.execute(text("SELECT id FROM sample"))).scalars().all() == [1]
    asyncio.run(run())


def test_settings_security_and_atomic_env(tmp_path, monkeypatch):
    for key in ("POSTGRES_USER", "POSTGRES_DB", "POSTGRES_PASSWORD", "POSTGRES_PORT", "ADMIN_DATABASE_URL"):
        monkeypatch.delenv(key, raising=False)
    path = tmp_path / ".env"
    before = ("DATABASE_URL=sqlite+aiosqlite:///current.db\n"
              f"POSTGRES_PASSWORD={PASSWORD}\nPOSTGRES_PORT=5433\nEMAIL_ENABLED=false\n"
              "ADMIN_DATABASE_URL=postgresql+psycopg://shop_admin:admin%40secret@127.0.0.1:5432/shop\n").encode()
    path.write_bytes(before)
    values = dotenv_values(path)
    config = setup.read_target(values, 5432)
    assert config.url().port == 5432
    assert config.url().username == "antars"
    admin = setup.admin_url(values, config, "shop_admin", False)
    assert admin.username == "shop_admin" and admin.password == "admin@secret"
    assert admin.database == "postgres" and admin.drivername == "postgresql+asyncpg"
    setup.update_env(path, before, config.env_values())
    after = dotenv_values(path)
    assert after["DATABASE_URL"] == values["DATABASE_URL"]
    assert after["ADMIN_DATABASE_URL"] == values["ADMIN_DATABASE_URL"]
    assert after["EMAIL_ENABLED"] == "false" and after["POSTGRES_PASSWORD"] == PASSWORD
    assert after["POSTGRES_PORT"] == "5432" and after["POSTGRES_DB"] == "antars"
    assert path.stat().st_mode & 0o777 == 0o600
    with pytest.raises(setup.SetupError, match="изменился"):
        setup.update_env(path, before, config.env_values())
    with pytest.raises(ValidationError):
        target(user='antars"; DROP ROLE shop_admin; --')
    with pytest.raises(ValidationError):
        target(database="postgres")
    monkeypatch.setenv("POSTGRES_PORT", "5433")
    with pytest.raises(setup.SetupError, match="POSTGRES_PORT"):
        setup.read_target(after, 5432)


def test_scram_verifier_uses_salted_credentials():
    first = setup.scram_verifier(SecretStr(PASSWORD))
    second = setup.scram_verifier(SecretStr(PASSWORD))
    assert first != second and PASSWORD not in first
    algorithm, salt_spec, key_spec = first.split("$")
    rounds, salt = salt_spec.split(":")
    stored, server = map(base64.b64decode, key_spec.split(":"))
    salted = hashlib.pbkdf2_hmac("sha256", PASSWORD.encode(), base64.b64decode(salt), int(rounds))
    assert algorithm == "SCRAM-SHA-256"
    assert stored == hashlib.sha256(hmac.digest(salted, b"Client Key", "sha256")).digest()
    assert server == hmac.digest(salted, b"Server Key", "sha256")
    with pytest.raises(setup.SetupError):
        setup.scram_verifier(SecretStr("weak"))


class FakeConnection:
    def __init__(self, *, role=None, owner=None, admin=True):
        self.role = role
        self.owner = owner
        self.admin = admin
        self.commands = []

    async def scalar(self, query, params=None):
        sql = str(query)
        if "rolsuper FROM" in sql:
            return self.admin
        if "pg_try_advisory_lock" in sql:
            return True
        if "pg_database" in sql:
            return self.owner
        raise AssertionError(sql)

    async def execute(self, query, params=None):
        assert "pg_auth_members" in str(query)
        return self

    def mappings(self):
        return self

    def one_or_none(self):
        return self.role

    async def exec_driver_sql(self, sql):
        self.commands.append(sql)


def stub_database(monkeypatch, conn, *, verify_error=False):
    logins = []

    @asynccontextmanager
    async def connection():
        yield conn

    class Assistant:
        def __init__(self, url, **kwargs):
            assert url == administrator()
            assert kwargs["autocommit"] and kwargs["transient"]

        @property
        def engine(self):
            return self

        def connect(self):
            return connection()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

    async def login(url, check_empty=False):
        logins.append((url.database, check_empty))
        if verify_error:
            raise setup.SetupError("password mismatch")

    monkeypatch.setattr(setup, "DatabaseAssistant", Assistant)
    monkeypatch.setattr(setup, "verify_login", login)
    return logins


def safe_role(**kwargs):
    return dict(rolcanlogin=True, rolsuper=False, rolcreatedb=False, rolcreaterole=False,
                rolreplication=False, rolbypassrls=False, has_memberships=False) | kwargs


def test_new_role_and_database(monkeypatch):
    conn = FakeConnection()
    logins = stub_database(monkeypatch, conn)
    assert asyncio.run(setup.prepare_postgres(administrator(), target())) == {
        "role_created": True, "database_created": True}
    assert conn.commands[0].startswith('CREATE ROLE "antars" LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE')
    assert "SCRAM-SHA-256" in conn.commands[0] and PASSWORD not in conn.commands[0]
    assert conn.commands[1] == 'CREATE DATABASE "antars" OWNER "antars" TEMPLATE template0'
    assert conn.commands[2] == 'REVOKE CONNECT ON DATABASE "antars" FROM PUBLIC'
    assert logins == [("antars", True)]


def test_existing_healthy_database_reused_without_altering_password(monkeypatch):
    conn = FakeConnection(role=safe_role(), owner="antars")
    logins = stub_database(monkeypatch, conn)
    assert asyncio.run(setup.prepare_postgres(administrator(), target())) == {
        "role_created": False, "database_created": False}
    assert conn.commands == ['REVOKE CONNECT ON DATABASE "antars" FROM PUBLIC']
    assert logins == [("antars", True)]


def test_resume_if_role_created_before_database(monkeypatch):
    conn = FakeConnection(role=safe_role(), owner=None)
    logins = stub_database(monkeypatch, conn)
    assert asyncio.run(setup.prepare_postgres(administrator(), target())) == {
        "role_created": False, "database_created": True}
    assert conn.commands == [
        'CREATE DATABASE "antars" OWNER "antars" TEMPLATE template0',
        'REVOKE CONNECT ON DATABASE "antars" FROM PUBLIC',
    ]
    assert logins == [("postgres", False), ("antars", True)]


def test_cli_updates_config_only_after_verification(tmp_path, monkeypatch):
    from core.infra_setup import initialize
    path = tmp_path / ".env"
    path.write_text("DATABASE_URL=sqlite+aiosqlite:///current.db\n"
                    "ADMIN_DATABASE_URL=postgresql+psycopg://shop_admin:secret@127.0.0.1:5432/shop\n")
    initialize(path)
    before = path.read_bytes()
    monkeypatch.setattr(setup, "ROOT", tmp_path)

    async def fail(admin, config):
        assert config.port == 5432
        raise setup.SetupError("verification failed")

    monkeypatch.setattr(setup, "prepare_postgres", fail)
    with pytest.raises(SystemExit, match="verification failed"):
        setup.run(5432, "shop_admin", False)
    assert path.read_bytes() == before

    async def succeed(admin, config):
        assert admin.username == "shop_admin"
        assert config.port == 5432
        return {"role_created": True, "database_created": True}

    monkeypatch.setattr(setup, "prepare_postgres", succeed)
    setup.run(5432, "shop_admin", False)
    assert dotenv_values(path)["POSTGRES_PORT"] == "5432"
    assert dotenv_values(path)["POSTGRES_USER"] == "antars"
    assert dotenv_values(path)["DATABASE_URL"] == "sqlite+aiosqlite:///current.db"


@pytest.mark.parametrize("role, owner", [(safe_role(), "shop_admin"),
                                         (safe_role(rolsuper=True), None),
                                         (safe_role(has_memberships=True), "antars")])
def test_conflicting_existing_objects_untouched(monkeypatch, role, owner):
    conn = FakeConnection(role=role, owner=owner)
    stub_database(monkeypatch, conn)
    with pytest.raises(setup.SetupError):
        asyncio.run(setup.prepare_postgres(administrator(), target()))
    assert not conn.commands


@pytest.mark.parametrize("owner", [None, "antars"])
def test_existing_role_wrong_password_or_nonempty_database_untouched(monkeypatch, owner):
    conn = FakeConnection(role=safe_role(), owner=owner)
    stub_database(monkeypatch, conn, verify_error=True)
    with pytest.raises(setup.SetupError):
        asyncio.run(setup.prepare_postgres(administrator(), target()))
    assert not conn.commands


@pytest.mark.skipif(not os.getenv("ANTARS_TEST_POSTGRES_URL"), reason="requires real local PostgreSQL")
def test_live_postgres_role_and_database():
    """Only creates/deletes a unique test role and database on a local test instance."""
    async def run():
        base = make_url(os.environ["ANTARS_TEST_POSTGRES_URL"])
        if base.host != "127.0.0.1" or not base.port:
            pytest.skip("local PostgreSQL URL with explicit port required")
        admin = base.set(drivername="postgresql+asyncpg", database="postgres")
        name = "antars_test_" + uuid4().hex
        config = target(user=name, database=name, port=admin.port)
        async with DatabaseAssistant(admin, autocommit=True, transient=True) as db:
            async with db.engine.connect() as conn:
                if not await conn.scalar(text("SELECT rolsuper FROM pg_roles WHERE rolname=current_user")):
                    pytest.skip("role provisioning requires a test superuser")
                try:
                    assert (await setup.prepare_postgres(admin, config))["database_created"]
                    assert not (await setup.prepare_postgres(admin, config))["role_created"]
                    async with DatabaseAssistant(config.url(), transient=True) as store:
                        async with store.engine.begin() as dest:
                            await dest.execute(text("CREATE TABLE test_row (id INTEGER PRIMARY KEY)"))
                            await dest.execute(text("INSERT INTO test_row VALUES (42)"))
                    with pytest.raises(setup.SetupError, match="объекты"):
                        await setup.prepare_postgres(admin, config)
                    async with DatabaseAssistant(config.url(), transient=True) as store:
                        async with store.engine.connect() as dest:
                            assert await dest.scalar(text("SELECT id FROM test_row")) == 42
                finally:
                    await conn.exec_driver_sql(f'DROP DATABASE IF EXISTS "{name}"')
                    await conn.exec_driver_sql(f'DROP ROLE IF EXISTS "{name}"')
    asyncio.run(run())
