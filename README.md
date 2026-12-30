# Антарс

React + Vite и асинхронный API магазина спецодежды на FastAPI, Pydantic 2 и SQLAlchemy.

## Запуск

Для Python используем uv. Для сборки React нужен Node.js 22.12+ с npm.
Версия Python указана в .python-version. Из корня проекта выполните

```bash
uv sync --locked
uv run main.py
```

uv создаёт .venv автоматически. В PyCharm на Linux выберите .venv/bin/python.
При первом запуске и после изменения package-lock.json устанавливаются зависимости React. Интерфейс собирается при каждом старте.

- Магазин — http://127.0.0.1:8000/
- Проверка API — http://127.0.0.1:8000/api/health
- Документация — http://127.0.0.1:8000/docs

По умолчанию используется SQLite в antars.db. Для изменения подключения задайте переменную окружения DATABASE_URL.

## Обновление

```bash
git pull --ff-only
uv sync --locked
uv run main.py
```

## Зависимости Python

Используйте `uv add`, `uv add --dev` и `uv remove`. Сохраняйте pyproject.toml и uv.lock в одном коммите.
