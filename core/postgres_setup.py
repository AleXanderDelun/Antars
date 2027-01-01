"""One-time PostgreSQL provisioning; never import this from a web application."""

import asyncio
import base64
import hashlib
import hmac
import os
import sys
from getpass import getpass
from pathlib import Path
from secrets import token_bytes
from tempfile import NamedTemporaryFile

from dotenv import dotenv_values, set_key
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, model_validator
from sqlalchemy import text
from sqlalchemy.engine import URL, make_url

from core.config import ROOT
from core.database import DatabaseAssistant

# Server-wide initialization lock. A separate lock is used by the transfer.
SETUP_LOCK = 0x414E544442


class SetupError(RuntimeError):
    """Expected, safe-to-display provisioning failure."""


class PostgresTarget(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True, frozen=True)

    user: str = Field(default="antars", pattern=r"^[a-z][a-z0-9_]{0,62}$")
    database: str = Field(default="antars", pattern=r"^[a-z][a-z0-9_]{0,62}$")
    port: int = Field(default=5432, ge=1, le=65535)
    password: SecretStr

    @model_validator(mode="after")
    def check_target(self):
        if (self.user in {"postgres", "template0", "template1"} or self.user.startswith("pg_")
                or self.database in {"postgres", "template0", "template1"}
                or self.database.startswith("pg_") or not self.password.get_secret_value()):
            raise ValueError("Недопустимая роль, база или пароль PostgreSQL")
        return self

    def url(self) -> URL:
        return URL.create("postgresql+asyncpg", username=self.user,
                          password=self.password.get_secret_value(),
                          host="127.0.0.1", port=self.port, database=self.database)

    def env_values(self) -> dict[str, str]:
        return {"POSTGRES_USER": self.user, "POSTGRES_DB": self.database,
                "POSTGRES_PORT": str(self.port)}


def read_target(values: dict, port: int | None) -> PostgresTarget:
    """The CLI port can override .env; shell overrides must agree."""
    try:
        target = PostgresTarget(user=values.get("POSTGRES_USER", "antars"),
                                database=values.get("POSTGRES_DB", "antars"),
                                port=port if port is not None else values.get("POSTGRES_PORT", "5432"),
                                password=values.get("POSTGRES_PASSWORD"))
    except ValidationError:
        raise SetupError("Проверьте POSTGRES_USER, POSTGRES_DB, POSTGRES_PORT и POSTGRES_PASSWORD в .env.") from None
    for key, value in {**target.env_values(), "POSTGRES_PASSWORD": target.password.get_secret_value()}.items():
        if key in os.environ and os.environ[key] != value:
            raise SetupError(f"Переменная {key} терминала отличается от выбранной настройки.")
    return target


def admin_url(values: dict, target: PostgresTarget, username: str | None,
              ask_password: bool) -> URL:
    """Reuse the previous local admin URL if available; otherwise prompt once."""
    configured = None
    if raw := os.environ.get("ADMIN_DATABASE_URL") or values.get("ADMIN_DATABASE_URL"):
        try:
            url = make_url(raw)
            if (url.get_backend_name() in {"postgres", "postgresql"} and
                    url.host in {"localhost", "127.0.0.1"} and
                    (url.port or 5432) == target.port and not url.query and url.username):
                configured = url
        except Exception:
            pass  # Never include the admin URL or its password in diagnostics.
    user = username or (configured.username if configured else "postgres")
    if user == target.user:
        raise SetupError("Для подготовки нужен отдельный администратор PostgreSQL, не роль магазина.")
    password = None
    if not ask_password and configured is not None and configured.username == user:
        password = configured.password
    if not password:
        if not sys.stdin.isatty():
            raise SetupError("Запустите db-init в интерактивном терминале для скрытого ввода пароля.")
        password = getpass(f"Пароль администратора PostgreSQL ({user}): ")
    if not password:
        raise SetupError("Пароль администратора PostgreSQL пуст.")
    return URL.create("postgresql+asyncpg", username=user, password=password,
                      host="127.0.0.1", port=target.port, database="postgres")


def scram_verifier(password: SecretStr) -> str:
    """Generate a PostgreSQL-compatible SCRAM verifier without placing the
    cleartext in CREATE ROLE or SQL logs. infra-init generates ASCII hex.
    """
    value = password.get_secret_value()
    if len(value) < 24 or not value.isascii() or not all(33 <= ord(c) <= 126 for c in value):
        raise SetupError("Для новой роли нужен длинный ASCII-пароль в POSTGRES_PASSWORD (infra-init генерирует hex).")
    salt = token_bytes(16)
    iterations = 4096
    salted = hashlib.pbkdf2_hmac("sha256", value.encode("ascii"), salt, iterations)
    client = hmac.digest(salted, b"Client Key", "sha256")
    stored = hashlib.sha256(client).digest()
    server = hmac.digest(salted, b"Server Key", "sha256")
    b64 = lambda data: base64.b64encode(data).decode("ascii")
    return f"SCRAM-SHA-256${iterations}:{b64(salt)}${b64(stored)}:{b64(server)}"


class StoreLoginError(SetupError):
    """No passwords or SQLAlchemy exception payloads appear in diagnostics."""

    def __init__(self, state: str | None, category: str):
        self.state = state
        self.category = category
        label = f"{state or category}"
        if state == "28P01":
            reason = "PostgreSQL отклонил пароль роли магазина."
        elif state == "28000":
            reason = "PostgreSQL отклонил аутентификацию роли магазина (проверьте правила pg_hba.conf)."
        elif state == "42501":
            reason = "У роли магазина недостаточно прав на подключение или проверку базы."
        elif state == "3D000":
            reason = "Целевая база данных не найдена."
        elif category in {"TimeoutError", "ConnectionRefusedError", "OSError"}:
            reason = "Не удалось установить сетевое соединение с PostgreSQL."
        else:
            reason = "Ошибка при подключении или проверке роли магазина."
        super().__init__(f"{reason} ({label}).")


def connection_error(exc: Exception) -> StoreLoginError:
    # SQLAlchemy may wrap asyncpg errors. Read only the SQLSTATE, never str(exc),
    # which can include a connection string or SQL/application data.
    pending = [exc]
    seen = set()
    while pending:
        error = pending.pop()
        if error is None or id(error) in seen:
            continue
        seen.add(id(error))
        state = getattr(error, "sqlstate", None) or getattr(error, "pgcode", None)
        if isinstance(state, str) and len(state) == 5 and state.isalnum():
            return StoreLoginError(state, type(error).__name__)
        pending.extend((getattr(error, "orig", None), getattr(error, "__cause__", None),
                        getattr(error, "__context__", None)))
    return StoreLoginError(None, type(exc).__name__)


async def verify_empty_database(conn):
    """Refuse even non-table user objects before provisioning or password repair."""
    if await conn.scalar(text(
        "SELECT EXISTS(SELECT 1 FROM pg_catalog.pg_class c "
        "JOIN pg_catalog.pg_namespace n ON n.oid=c.relnamespace "
        "WHERE n.nspname NOT LIKE 'pg_%' AND n.nspname <> 'information_schema') "
        "OR EXISTS(SELECT 1 FROM pg_catalog.pg_namespace "
        "WHERE nspname NOT IN ('public','information_schema') AND nspname NOT LIKE 'pg_%') "
        "OR EXISTS(SELECT 1 FROM pg_catalog.pg_proc p JOIN pg_catalog.pg_namespace n "
        "ON p.pronamespace=n.oid WHERE n.nspname='public') "
        "OR EXISTS(SELECT 1 FROM pg_catalog.pg_type t JOIN pg_catalog.pg_namespace n "
        "ON t.typnamespace=n.oid WHERE n.nspname='public') "
        "OR EXISTS(SELECT 1 FROM pg_catalog.pg_extension WHERE extname <> 'plpgsql')"
    )):
        raise SetupError("База уже содержит объекты; ничего не удалено. Для переноса нужна пустая база.")


async def verify_login(url: URL, check_empty: bool = False):
    """Connect as the store role, never as the cluster administrator."""
    try:
        async with DatabaseAssistant(url, transient=True, connect_timeout=5) as assistant:
            async with assistant.engine.connect() as conn:
                row = (await conn.execute(text("SELECT current_user, current_database(), current_schema()"))).one()
                if row[0] != url.username or row[1] != url.database:
                    raise SetupError("Проверка имени пользователя или базы не пройдена.")
                if check_empty:
                    if row[2] != "public":
                        raise SetupError("Ожидается стандартная схема public.")
                    await verify_empty_database(conn)
    except SetupError:
        raise
    except Exception as exc:
        raise connection_error(exc) from None


class PostgresProvisioner:
    """One-time, local infrastructure service. Default is non-destructive.

    Password recovery is explicit, limited to a non-privileged store role,
    and is allowed only after an actual authentication failure and safety checks.
    """

    def __init__(self, admin: URL, target: PostgresTarget, *, reset_store_password: bool = False):
        if (admin.username == target.user or admin.host != "127.0.0.1"
                or admin.port != target.port):
            raise SetupError("Администратор должен отличаться от роли магазина и использовать тот же локальный порт.")
        self.admin = admin
        self.target = target
        self.allow_reset = reset_store_password
        self.password_reset = False
        # Identifiers validated by PostgresTarget and quoted here.
        self.role = f'"{target.user}"'
        self.database = f'"{target.database}"'

    async def reset_password(self, conn, owner: str | None):
        target = self.target
        if await conn.scalar(text(
            "SELECT EXISTS(SELECT 1 FROM pg_database "
            "WHERE pg_get_userbyid(datdba)=:name AND datname<>:database)"
        ), {"name": target.user, "database": target.database}):
            raise SetupError("Роль владеет другой базой. Пароль не изменён.")
        if await conn.scalar(text(
            "SELECT EXISTS(SELECT 1 FROM pg_stat_activity WHERE usename=:name)"
        ), {"name": target.user}):
            raise SetupError("У роли магазина есть активные подключения. Остановите приложения; пароль не изменён.")
        if owner is not None:
            # Authentication of the store role has failed. Verify emptiness
            # with a separate, temporary superuser connection before altering it.
            async with DatabaseAssistant(self.admin.set(database=target.database),
                                         transient=True, connect_timeout=5) as assistant:
                async with assistant.engine.connect() as check:
                    await verify_empty_database(check)
        verifier = scram_verifier(target.password)
        await conn.exec_driver_sql(f"ALTER ROLE {self.role} PASSWORD '{verifier}'")
        self.password_reset = True

    async def verify_or_repair(self, conn, url: URL, owner: str | None, *, check_empty: bool):
        try:
            await verify_login(url, check_empty=check_empty)
        except StoreLoginError as exc:
            if exc.state != "28P01":
                raise
            if not self.allow_reset:
                raise SetupError(
                    f"{exc} Пароль не изменён. Если это отдельная пустая база Антарса, "
                    "повторите db-init с --reset-store-password для установки POSTGRES_PASSWORD из .env."
                ) from None
            if self.password_reset:
                raise SetupError(f"{exc} Пароль уже установлен из .env, но проверка не прошла.") from None
            await self.reset_password(conn, owner)
            try:
                await verify_login(url, check_empty=check_empty)
            except StoreLoginError as retry:
                raise SetupError(
                    f"{retry} Пароль роли был обновлён из .env; DATABASE_URL не переключён."
                ) from None

    async def prepare(self):
        target = self.target
        result = {"role_created": False, "database_created": False}
        # CREATE DATABASE cannot run inside a transaction. NullPool ensures
        # the session lock and privileged connection are released on exit.
        async with DatabaseAssistant(self.admin, autocommit=True, transient=True, connect_timeout=5) as assistant:
            async with assistant.engine.connect() as conn:
                if not await conn.scalar(text("SELECT rolsuper FROM pg_roles WHERE rolname=current_user")):
                    raise SetupError("Для разовой подготовки требуется администратор PostgreSQL.")
                if not await conn.scalar(text("SELECT pg_try_advisory_lock(:lock)"), {"lock": SETUP_LOCK}):
                    raise SetupError("Другая инициализация уже выполняется.")
                existing = (await conn.execute(text(
                    "SELECT rolcanlogin, rolsuper, rolcreatedb, rolcreaterole, "
                    "rolreplication, rolbypassrls, EXISTS(SELECT 1 FROM pg_auth_members m "
                    "WHERE m.member=r.oid) AS has_memberships FROM pg_roles r WHERE rolname=:name"
                ), {"name": target.user})).mappings().one_or_none()
                owner = await conn.scalar(text(
                    "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname=:name"
                ), {"name": target.database})
                if owner is not None and (owner != target.user or existing is None):
                    raise SetupError("База уже принадлежит другой роли. Не изменена.")
                if existing is not None:
                    if not existing["rolcanlogin"] or any(existing[key] for key in (
                        "rolsuper", "rolcreatedb", "rolcreaterole", "rolreplication",
                        "rolbypassrls", "has_memberships"
                    )):
                        raise SetupError("Существующая роль имеет неподходящие права. Не изменена.")
                    if owner is None:
                        await self.verify_or_repair(conn, target.url().set(database="postgres"),
                                                    owner, check_empty=False)
                else:
                    verifier = scram_verifier(target.password)
                    await conn.exec_driver_sql(
                        f"CREATE ROLE {self.role} LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
                        f"NOREPLICATION NOBYPASSRLS PASSWORD '{verifier}'"
                    )
                    result["role_created"] = True
                if owner is None:
                    await conn.exec_driver_sql(f"CREATE DATABASE {self.database} OWNER {self.role} TEMPLATE template0")
                    result["database_created"] = True
                    await conn.exec_driver_sql(f"REVOKE CONNECT ON DATABASE {self.database} FROM PUBLIC")
                await self.verify_or_repair(conn, target.url(), target.user, check_empty=True)
                if not result["database_created"]:
                    await conn.exec_driver_sql(f"REVOKE CONNECT ON DATABASE {self.database} FROM PUBLIC")
        if self.password_reset:
            result["password_reset"] = True
        return result


async def prepare_postgres(admin: URL, target: PostgresTarget, *, reset_store_password: bool = False):
    return await PostgresProvisioner(admin, target, reset_store_password=reset_store_password).prepare()


def update_env(path: Path, before: bytes, values: dict[str, str]):
    """Set only validated connection fields; do not activate DATABASE_URL."""
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(before)
        for key, value in values.items():
            set_key(str(temporary), key, value, quote_mode="always")
        temporary.chmod(0o600)
        written = dotenv_values(temporary)
        if any(written.get(key) != value for key, value in values.items()):
            raise SetupError("Не удалось подготовить корректный .env.")
        if path.is_symlink() or path.read_bytes() != before:
            raise SetupError(".env изменился во время подготовки. Повторите db-init.")
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def run(port: int | None, username: str | None, ask_password: bool, reset_store_password: bool = False):
    try:
        path = ROOT / ".env"
        if path.is_symlink():
            raise SetupError(".env не должен быть символьной ссылкой.")
        from core.infra_setup import initialize
        initialize(path)
        before = path.read_bytes()
        values = dotenv_values(path)
        target = read_target(values, port)
        admin = admin_url(values, target, username, ask_password)
        print(f"PostgreSQL: роль {target.user}, база {target.database}, порт {target.port}.", flush=True)
        result = asyncio.run(prepare_postgres(admin, target, reset_store_password=reset_store_password))
        update_env(path, before, target.env_values())
        if result.get("password_reset"):
            print("Пароль роли магазина обновлён из .env; административный пароль не изменён.")
        print(f"Роль {target.user}: {'создана' if result['role_created'] else 'проверена'}.")
        print(f"База {target.database}: {'создана' if result['database_created'] else 'проверена'}; подключение OK.")
        print(f".env: порт {target.port}, имя роли и базы настроены. DATABASE_URL не изменён.")
        print("Перенос: uv run main.py to-postgres --confirm-stopped")
    except (SetupError, ValueError, OSError) as exc:
        # The only ValueError and OSError strings here may be from libraries;
        # avoid including unknown exception messages or secret configuration.
        reason = str(exc) if isinstance(exc, SetupError) else type(exc).__name__
        raise SystemExit(f"Подготовка остановлена: {reason}") from None
    except Exception as exc:
        raise SystemExit(f"Подготовка остановлена ({type(exc).__name__}). Проверьте порт "
                         "и пароль администратора. Для повторного ввода используйте --ask-password. "
                         "Существующие базы и роли не удалялись.") from None
