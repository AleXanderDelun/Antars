import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from admin.routers import auth
from admin.main import app
from core.database import get_session
from core.models import Administrator, Base

PASSWORD = "temporary-test-password"
ITEM = {"name": "Куртка", "sku": "ан-01", "stock": 5, "price_kopecks": 159900}


@pytest.fixture
def client(tmp_path):
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")
    session = async_sessionmaker(engine, expire_on_commit=False)

    async def prepare():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        async with session() as db:
            db.add(Administrator(id=1, password_hash=auth.hasher.hash(PASSWORD)))
            await db.commit()
        await engine.dispose()

    async def override_session():
        async with session() as db:
            yield db

    asyncio.run(prepare())
    app.dependency_overrides[get_session] = override_session
    try:
        with TestClient(app, base_url="http://127.0.0.1:8001") as client:
            yield client
    finally:
        app.dependency_overrides.clear()
        auth.attempts.clear()
        auth.sessions.clear()
        asyncio.run(engine.dispose())


def login(client):
    res = client.post("/api/login", json={"password": PASSWORD})
    client.headers["Authorization"] = "Bearer " + res.json()["token"]


def test_access(client):
    assert client.get("/api/products").status_code == 401
    assert client.post("/api/products", json=ITEM).status_code == 401
    assert client.post("/api/login", json={"password": "wrong"}).status_code == 401
    login(client)
    assert client.get("/api/products").json() == []
    assert client.post("/api/logout").status_code == 204
    assert client.get("/api/products").status_code == 401


def test_products(client):
    login(client)
    res = client.post("/api/products", json=ITEM)
    assert res.status_code == 201
    assert res.json()["sku"] == "АН-01"
    assert client.post("/api/products", json={**ITEM, "sku": "АН-01"}).status_code == 409
    url = f"/api/products/{res.json()['id']}"
    assert client.put(url, json={**ITEM, "stock": -1}).status_code == 422
    assert client.put(url, json={**ITEM, "stock": 0}).status_code == 200
    assert client.get("/api/products").json()[0]["stock"] == 0
