# Антарс

Асинхронный API магазина спецодежды. FastAPI, Pydantic 2 и SQLAlchemy.

## Запуск на Linux

Из корня проекта в Python 3.12:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn main:app --reload
```

Документация доступна по http://127.0.0.1:8000/docs.
По умолчанию используется SQLite в antars.db. Для изменения подключения задайте переменную окружения DATABASE_URL.

## Обновление

В ветке main с активированной виртуальной средой выполните:

```bash
git pull --ff-only
python -m pip install -r requirements.txt
```
