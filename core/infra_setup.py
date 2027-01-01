"""Generate local infrastructure credentials without replacing existing settings."""
import os
from pathlib import Path
from secrets import token_hex
from tempfile import NamedTemporaryFile
from urllib.parse import quote

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]


def initialize(path: Path):
    if path.is_symlink():
        raise ValueError(".env является символьной ссылкой; настройте его вручную")
    before = path.read_bytes() if path.exists() else None
    existing = dotenv_values(path) if before is not None else {}
    new = {}

    def add(key, default):
        if key in existing:
            if not existing[key]:
                raise ValueError(f"В .env пустая строка {key}; удалите её или задайте значение")
            return existing[key]
        new[key] = default
        return default

    redis = add("REDIS_PASSWORD", token_hex(24))
    rabbit = add("RABBITMQ_PASSWORD", token_hex(24))
    add("POSTGRES_PASSWORD", token_hex(24))
    add("POSTGRES_PORT", "5433")
    add("REDIS_URL", f"redis://:{quote(redis, safe='')}@127.0.0.1:6379/0")
    add("AMQP_URL", f"amqp://antars:{quote(rabbit, safe='')}@127.0.0.1:5672/antars")
    add("EMAIL_VERIFICATION_SECRET", token_hex(32))
    add("EMAIL_ENABLED", "false")
    if not new:
        return 0
    content = (before or b"").rstrip(b"\n") + b"\n\n# Antars local infrastructure\n"
    content += ("\n".join(f"{key}={value}" for key, value in new.items()) + "\n").encode()
    temp = None
    try:
        # Temporary file is created mode 0600; rename on the same filesystem.
        with NamedTemporaryFile(dir=path.parent, delete=False) as handle:
            temp = Path(handle.name)
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        latest = path.read_bytes() if path.exists() else None
        if before != latest or path.is_symlink():
            raise ValueError(".env изменился во время подготовки; повторите команду")
        os.replace(temp, path)
        return len(new)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def run():
    try:
        n = initialize(ROOT / ".env")
    except (ValueError, OSError) as error:
        raise SystemExit(str(error)) from None
    print(f".env: добавлено параметров — {n}. Существующие параметры сохранены.")
    print("Почта автоматически не включается.")
    print("Если PostgreSQL уже запущен: uv run main.py db-init --port 5432 --admin-user shop_admin (укажите свой логин администратора).")
    print("Только для новой отдельной базы: docker compose --profile postgres up -d postgres")
