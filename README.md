# Антарс

React + Vite и асинхронный API магазина спецодежды. FastAPI, Pydantic 2 и SQLAlchemy.

## Запуск на Linux

Установите Python 3.12 и Node.js 22.12+ с npm. Из корня проекта выполните

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

При первом запуске и после изменения package-lock.json устанавливаются зависимости React. Интерфейс собирается при каждом старте. Откройте http://127.0.0.1:8000/ . Проверка API — GET /api/health. Документация доступна по http://127.0.0.1:8000/docs.
По умолчанию используется SQLite в antars.db. Для изменения подключения задайте переменную окружения DATABASE_URL.

## Обновление

В ветке main с активированной виртуальной средой выполните:

```bash
git pull --ff-only
python -m pip install -r requirements.txt
python main.py
```
