import asyncio
import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from admin.routers import auth
from admin.main import app
from core.database import get_session
from core.models import Administrator, Base

PASSWORD = "temporary-test-password"
ITEM = {"name": "Куртка", "sku": "ан-01", "stock": 5, "price_kopecks": 159900}


@pytest.fixture
def client(tmp_path):
    # By default isolated SQLite files. Opt-in PostgreSQL creates a new
    # temporary database per test; the supplied database is never modified.
    pg_url = os.getenv("ANTARS_TEST_POSTGRES_URL")
    admin_engine = None
    database = None
    if pg_url:
        base = make_url(pg_url)
        if base.drivername != "postgresql+asyncpg":
            pytest.fail("ANTARS_TEST_POSTGRES_URL must use postgresql+asyncpg")
        database = "antars_api_" + uuid4().hex
        admin_engine = create_async_engine(base, isolation_level="AUTOCOMMIT", poolclass=NullPool,
                                           hide_parameters=True)
        async def create_database():
            async with admin_engine.connect() as conn:
                await conn.execute(text(f'CREATE DATABASE "{database}"'))
        asyncio.run(create_database())
        url = base.set(database=database)
    else:
        url = f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"
    # TestClient admin/store run in distinct loops. Production runs each app
    # in its own process; NullPool keeps the test fixture loop-independent.
    engine = create_async_engine(url, poolclass=NullPool, hide_parameters=True)
    session = async_sessionmaker(engine, expire_on_commit=False)

    async def prepare():
        async with engine.begin() as conn:
            from core.postgres_transfer import upgrade
            await conn.run_sync(upgrade)
        async with session() as db:
            db.add(Administrator(id=1, username="admin", role="owner", password_hash=auth.hasher.hash(PASSWORD)))
            await db.flush()
            if pg_url:
                await db.execute(text("SELECT setval(pg_get_serial_sequence('administrators','id'),1)"))
            await db.commit()
        await engine.dispose()

    async def override_session():
        async with session() as db:
            yield db

    try:
        asyncio.run(prepare())
        app.dependency_overrides[get_session] = override_session
        with TestClient(app, base_url="http://127.0.0.1:8001") as client:
            client.test_session_factory = session
            yield client
    finally:
        app.dependency_overrides.clear()
        auth.attempts.clear()
        asyncio.run(engine.dispose())
        if admin_engine:
            async def drop_database():
                try:
                    async with admin_engine.connect() as conn:
                        await conn.execute(text(f'DROP DATABASE "{database}"'))
                finally:
                    await admin_engine.dispose()
            asyncio.run(drop_database())


def db_rows(client, stmt):
    async def read():
        async with client.test_session_factory() as session:
            return (await session.execute(stmt)).all()
    return asyncio.run(read())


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
    assert client.put(url, json={**ITEM, "version": 1, "stock": -1}).status_code == 422
    assert client.put(url, json={**ITEM, "version": 1, "stock": 0}).status_code == 200
    assert client.get("/api/products").json()[0]["stock"] == 0


def test_archive_and_conflicts(client):
    login(client)
    item = client.post("/api/products", json=ITEM).json()
    path = f"/api/products/{item['id']}"
    assert client.get(path).json() == item
    update = {**ITEM, "stock": 1, "version": item["version"]}
    assert client.put(path, json=update).json()["version"] == 2
    assert client.put(path, json=update).status_code == 409
    assert client.delete(path + "?version=1").status_code == 409
    assert client.delete(path + "?version=2").json()["archived"]
    assert client.get("/api/products").json() == []
    assert client.get("/api/products?archived=true").json()[0]["version"] == 3
    assert not client.post(path + "/restore?version=3").json()["archived"]
    assert client.get(path).json()["stock"] == 1
    assert client.get("/api/products/999").status_code == 404


def test_rejected_fields_and_paging(client):
    login(client)
    for field in ("id", "archived", "version", "admin_id"):
        assert client.post("/api/products", json={**ITEM, field: 1}).status_code == 422
    for sku in ("sku1", "sku2"):
        assert client.post("/api/products", json={**ITEM, "sku": sku}).status_code == 201
    newest = client.get("/api/products?limit=1").json()[0]
    assert newest["sku"] == "SKU2"
    assert client.get(f"/api/products?before={newest['id']}").json()[0]["sku"] == "SKU1"
    assert client.get("/api/products?limit=101").status_code == 422


def test_expiration(client, monkeypatch):
    from core.crud import sessions

    login(client)
    monkeypatch.setattr(sessions, "time", lambda: 10**11)
    assert client.get("/api/products").status_code == 401
    assert client.delete("/api/products/1?version=1").status_code == 401


def test_password_not_echoed_and_session_hashed(client, tmp_path):
    from core.models import AdminSession
    from core.crud.sessions import digest

    invalid = "sensitive" * 20
    result = client.post("/api/login", json={"password": invalid})
    assert result.status_code == 422 and invalid not in result.text
    login(client)
    token = client.headers["Authorization"].split()[1]
    assert db_rows(client, select(AdminSession.token_hash)) == [(digest(token),)]
    assert client.post("/api/logout").status_code == 204
    assert db_rows(client, select(func.count()).select_from(AdminSession)) == [(0,)]


def test_rolls_back_after_flush(client, monkeypatch):
    from fastapi import HTTPException
    from core.crud import products

    login(client)
    save = products.save

    async def fail_after_write(db, item):
        await save(db, item)
        raise HTTPException(409, "Test rollback")

    monkeypatch.setattr(products, "save", fail_after_write)
    assert client.post("/api/products", json=ITEM).status_code == 409
    assert client.get("/api/products").json() == []


def test_catalog_media(client, tmp_path, monkeypatch):
    from io import BytesIO
    from PIL import Image
    from core.config import settings
    from store.main import app as store

    monkeypatch.setattr(settings, "media_root", tmp_path / "media")
    store.dependency_overrides[get_session] = app.dependency_overrides[get_session]
    try:
        with TestClient(store) as buyer:
            assert client.get("/api/categories").status_code == 401
            login(client)
            category = client.post("/api/categories", json={"name": "Куртки"}).json()
            body = {**ITEM, "tags": [category["key"]]}
            item = client.post("/api/products", json=body).json()
            assert buyer.get("/api/catalog").json()["products"] == []
            path = f"/api/products/{item['id']}"
            assert client.delete("/api/categories/" + category["key"]).status_code == 409
            url = path + "/photos?version=1"
            assert client.post(url, content=b"bad").status_code == 422
            image = BytesIO()
            Image.new("RGB", (410, 280)).save(image, "PNG")
            item = client.post(url, content=image.getvalue()).json()
            assert item["version"] == 2
            key = item["photos"][0]
            photo = f"/api/catalog/{item['id']}/{key}/thumbnail"
            assert buyer.get(photo).status_code == 404
            res = client.put(path, json={**body, "version": 2, "published": True})
            assert res.status_code == 200
            assert buyer.get("/api/catalog").json()["products"][0]["tags"] == body["tags"]
            with Image.open(BytesIO(buyer.get(photo).content)) as thumb:
                assert thumb.format == "WEBP" and thumb.width == 300
            assert client.delete(path + "?version=3").status_code == 200
            assert buyer.get(photo).status_code == 404
            assert client.post(path + "/restore?version=4").status_code == 200
            assert client.put(path + "/photos", json={"version": 5, "photos": []}).status_code == 200
            assert not list(settings.media_root.rglob("*.webp"))
    finally:
        store.dependency_overrides.clear()


def test_variants(client):
    login(client)
    a = {"size": "44", "height": "170", "color": "Синий", "stock": 2}
    b = {**a, "size": "46", "stock": 3}
    body = {**ITEM, "variants": [a, b], "attributes": [{"name": "Состав", "value": "Хлопок"}]}
    item = client.post("/api/products", json=body).json()
    assert item["stock"] == 5 and item["attributes"] == body["attributes"]
    path = f"/api/products/{item['id']}"
    for invalid in [[a, {**a, "color": " синий "}], [{"stock": 2}], [{**a, "stock": -1}]]:
        assert client.put(path, json={**body, "version": 1, "variants": invalid}).status_code == 422
    assert client.put(path, json={**ITEM, "version": 1}).status_code == 409
    updated = {**body, "version": 1, "variants": [{**a, "stock": 0}, {**b, "stock": 5}]}
    result = client.put(path, json=updated).json()
    assert result["stock"] == 5 and result["version"] == 2
    assert client.put(path, json=updated).status_code == 409
    assert client.get(path).json()["variants"] == updated["variants"]
    result = client.put(path, json={**body, "variants": [], "version": 2, "stock": 7}).json()
    assert result["stock"] == 7 and result["variants"] == []


def test_promotion(client):
    from store.main import app as store

    login(client)
    store.dependency_overrides[get_session] = app.dependency_overrides[get_session]
    try:
        with TestClient(store) as buyer:
            body = {**ITEM, "price_kopecks": 10005, "discount_percent": 10, "published": True}
            for invalid in (-1, 100, 1.5):
                assert client.post("/api/products", json={**body, "discount_percent": invalid}).status_code == 422
            item = client.post("/api/products", json=body).json()
            assert item["price_kopecks"] == 10005
            public = buyer.get("/api/catalog").json()["products"][0]
            assert public["price_kopecks"] == 9005
            assert public["old_price_kopecks"] == 10005
            assert client.put(f"/api/products/{item['id']}", json={
                **body, "version": item["version"], "discount_percent": 0
            }).status_code == 200
            public = buyer.get("/api/catalog").json()["products"][0]
            assert public["price_kopecks"] == 10005 and public["old_price_kopecks"] is None
    finally:
        store.dependency_overrides.clear()


@pytest.fixture
def buyer(client):
    from store.main import app as store

    store.dependency_overrides[get_session] = app.dependency_overrides[get_session]
    try:
        with TestClient(store) as buyer:
            yield buyer
    finally:
        store.dependency_overrides.clear()


def checkout_body(product, qty=1):
    from uuid import uuid4

    return dict(customer="Тест", phone="+7 000 000 00 00", method="pickup", request_key=uuid4().hex,
                lines=[dict(product_id=product["id"], quantity=qty, price=product["price_kopecks"],
                            variant=product["variants"][0]["key"] if product["variants"] else None)])


def test_order_lifecycle(client, buyer):
    assert client.get("/api/orders").status_code == 401
    login(client)
    body = {**ITEM, "published": True, "discount_percent": 20,
            "variants": [{"size": "44", "stock": 2}, {"size": "48", "stock": 3}]}
    product = client.post("/api/products", json=body).json()
    public = buyer.get("/api/catalog").json()["products"][0]
    order = checkout_body(public, 2)
    assert buyer.post("/api/orders", json={**order, "method": "delivery"}).status_code == 422
    response = buyer.post("/api/orders", json=order)
    assert response.status_code == 201 and response.json()["total"] == 2 * 127920
    assert buyer.post("/api/orders", json=order).json() == response.json()
    assert buyer.post("/api/orders", json=checkout_body(public)).status_code == 409
    assert buyer.get("/api/catalog").json()["products"][0]["variants"][0]["stock"] == 0
    assert client.put(f"/api/products/{product['id']}", json={
        **body, "version": 2, "variants": []
    }).status_code == 409
    rows = client.get("/api/orders").json()
    assert len(rows) == 1 and "request_key" not in rows[0]
    path = "/api/orders/" + str(rows[0]["id"])
    assert client.patch(path, json={"status": "completed", "version": 1}).status_code == 409
    for version, status in enumerate(["confirmed", "ready", "completed"], 1):
        assert client.patch(path, json={"status": status, "version": version}).status_code == 200
    assert client.patch(path, json={"status": "completed", "version": 3}).status_code == 409
    after = client.get("/api/products").json()[0]
    assert (after["stock"], after["reserved"], after["variants"][0]["stock"]) == (3, 0, 0)


def test_parallel_reservations_and_cancel(client, buyer):
    from concurrent.futures import ThreadPoolExecutor

    login(client)
    product = client.post("/api/products", json={**ITEM, "stock": 1, "published": True}).json()
    def submit(_):
        return buyer.post("/api/orders", json=checkout_body(product)).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(submit, range(2))) == [201, 409]
    order = client.get("/api/orders").json()[0]
    assert buyer.get("/api/catalog").json()["products"][0]["stock"] == 0
    path = f"/api/orders/{order['id']}"
    assert client.patch(path, json=dict(status="cancelled", version=1)).status_code == 200
    assert buyer.get("/api/catalog").json()["products"][0]["stock"] == 1


def test_reject_stale_price_and_rollback(client, buyer):
    login(client)
    product = client.post("/api/products", json={**ITEM, "published": True}).json()
    body = checkout_body(product)
    body["lines"][0]["price"] = 1
    assert buyer.post("/api/orders", json=body).status_code == 409
    body = checkout_body(product)
    body["lines"].append(dict(product_id=991, quantity=1, price=5))
    assert buyer.post("/api/orders", json=body).status_code == 409
    assert client.get("/api/products").json()[0]["reserved"] == 0
    assert client.get("/api/orders").json() == []


def test_banner_buttons(client):
    url = "/api/categories"
    assert client.patch(url + "/work/banner", json={"label": None}).status_code == 401
    login(client)
    initial = client.get(url).json()
    for row in initial:
        if row.get("banner_label") is not None:
            assert client.patch(url + "/" + row["key"] + "/banner", json={"label": None}).is_success
    keys = [client.post(url, json={"name": name}).json()["key"] for name in ("А", "Б", "В")]

    def set_label(i, label):
        return client.patch(f"{url}/{keys[i]}/banner", json={"label": label})

    assert set_label(0, " ").status_code == 422
    assert set_label(0, " Куртки ").json()["banner_label"] == "Куртки"
    assert set_label(1, "Обувь").status_code == 200
    assert set_label(2, "СИЗ").status_code == 409
    assert set_label(0, None).json()["banner_label"] is None
    assert set_label(2, "СИЗ").status_code == 200
    assert len(client.get(url).json()) == len(initial) + 3


def test_category_tree(client, tmp_path, monkeypatch):
    from io import BytesIO
    from PIL import Image
    from core.config import settings
    from store.main import app as store

    monkeypatch.setattr(settings, "media_root", tmp_path / "media")
    store.dependency_overrides[get_session] = app.dependency_overrides[get_session]
    url = "/api/categories/"
    login(client)

    def create(name, parent=None):
        return client.post(url.rstrip("/"), json={"name": name, "parent": parent})

    try:
        with TestClient(store) as buyer:
            root = create("Тестовая спецодежда").json()["key"]
            child = create("Женщины", root).json()["key"]
            leaf = create("Куртки", child).json()["key"]
            assert create("Летние", leaf).status_code == 422
            other = create("Брюки", child).json()["key"]
            assert client.patch(url + other + "/display", json={"move": -1}).is_success
            rows = buyer.get("/api/catalog").json()["categories"]
            assert [r["key"] for r in rows if r["parent"] == child] == [other, leaf]
            path = url + leaf + "/cover"
            assert client.post(path, content=b"bad").status_code == 422
            image = BytesIO()
            Image.new("RGB", (410, 280)).save(image, "PNG")
            photo = client.post(path, content=image.getvalue()).json()["photo"]
            src = "/api/catalog/categories/" + leaf + "/cover/" + photo
            assert buyer.get(src).headers["content-type"] == "image/webp"
            assert client.patch(url + root + "/display", json={"visible": False}).is_success
            assert not {root, child, leaf, other}.intersection(r["key"] for r in buyer.get("/api/catalog").json()["categories"])
            assert buyer.get(src).status_code == 404
            assert client.get(path).is_success
            assert client.delete(path).status_code == 204
            assert not list(settings.media_root.rglob("*.webp"))
    finally:
        store.dependency_overrides.pop(get_session)


def test_product_details(client, tmp_path, monkeypatch):
    from io import BytesIO
    from PIL import Image
    from core.config import settings
    from store.main import app as store

    monkeypatch.setattr(settings, "media_root", tmp_path)
    login(client)
    guide = [{"name": "M", "value": "Грудь 96 см"}]
    body = {**ITEM, "size_guide": guide, "published": True,
            "variants": [{"color": "Синий", "size": "M", "stock": 2}]}
    assert client.post("/api/products", json={**body, "size_guide": guide * 2}).status_code == 422
    item = client.post("/api/products", json=body).json()
    assert item["variant_reserves"] == [0]
    path = f"/api/products/{item['id']}"
    image = BytesIO()
    Image.new("RGB", (20, 20)).save(image, "PNG")
    photo = client.post(path + "/photos?version=1", content=image.getvalue()).json()["photos"][0]
    update = {**body, "version": 2}
    for invalid in ({"Белый": photo}, {"Синий": "unknown"}):
        assert client.put(path, json={**update, "color_photos": invalid}).status_code == 422
    mapping = {"Синий": photo}
    assert client.put(path, json={**update, "color_photos": mapping}).is_success
    assert client.put(path, json=update).status_code == 409
    store.dependency_overrides[get_session] = app.dependency_overrides[get_session]
    try:
        with TestClient(store) as buyer:
            product = buyer.get("/api/catalog").json()["products"][0]
            assert product["size_guide"] == guide and product["color_photos"] == mapping
            assert "variant_reserves" not in product
    finally:
        store.dependency_overrides.pop(get_session)
    assert client.put(path + "/photos", json={"version": 3, "photos": []}).json()["color_photos"] == {}


def test_customer_account(client, buyer):
    from store.routers.account import attempts
    attempts.clear()
    url = "/api/account"
    creds = {"email": "User@example.org", "password": "test-password-123"}
    assert buyer.get(url).status_code == 401
    first = buyer.post(url + "/register", json=creds).json()
    auth = {"Authorization": "Bearer " + first["token"]}
    assert buyer.post(url + "/register", json=creds).status_code == 409
    assert buyer.post(url + "/login", json=creds).is_success
    assert buyer.put(url + "/profile", headers=auth, json={
        "name": "Иван", "phone": "+79000000000", "addresses": ["Москва, дом 1"]}).is_success
    cart = {"cart": {"1": 1}, "favorites": [1], "revision": 1}
    assert buyer.put(url + "/shopping", headers=auth, json=cart).is_success
    assert buyer.put(url + "/shopping", headers=auth, json=cart).status_code == 409
    profile = buyer.get(url, headers=auth).json()
    assert profile["name"] == "Иван" and profile["cart"] == {"1": 1}
    assert not {"recovery", "password_hash", "code"}.intersection(profile)
    login(client)
    client.post("/api/products", json={**ITEM, "published": True})
    product = buyer.get("/api/catalog").json()["products"][0]
    guest = checkout_body(product)
    assert buyer.post("/api/orders", json=guest).is_success
    assert buyer.post("/api/orders", json=guest, headers=auth).is_success
    assert buyer.get(url + "/orders", headers=auth).json() == []
    assert buyer.post("/api/orders", json=checkout_body(product), headers=auth).is_success
    assert len(buyer.get(url + "/orders", headers=auth).json()) == 1
    other = buyer.post(url + "/register", json={**creds, "email": "other@example.org"}).json()
    assert buyer.get(url + "/orders", headers={"Authorization": "Bearer " + other["token"]}).json() == []
    reset = {**creds, "password": "another-secret", "code": first["code"]}
    new = buyer.post(url + "/recover", json=reset).json()
    assert new["code"] != first["code"]
    assert buyer.post(url + "/recover", json=reset).status_code == 400
    assert buyer.get(url, headers=auth).status_code == 401
    assert buyer.post(url + "/login", json=creds).status_code == 401
    fresh = {"Authorization": "Bearer " + new["token"]}
    assert buyer.post(url + "/logout", headers=fresh).is_success
    assert buyer.get(url, headers=fresh).status_code == 401
    attempts.clear()


def test_catalog_cache(client, buyer, monkeypatch):
    from core.crud import catalog
    from core.cache import catalog_cache
    from core.config import settings

    login(client)
    calls = []
    original = catalog.visible

    async def counted(db):
        calls.append(1)
        return await original(db)

    monkeypatch.setattr(catalog, "visible", counted)
    monkeypatch.setattr(settings, "catalog_cache_seconds", 60)
    url = "/api/catalog"
    assert buyer.get(url).json() == buyer.get(url).json()
    assert len(calls) == 1
    assert client.post("/api/products", json={**ITEM, "published": True}).is_success
    product = buyer.get(url).json()["products"][0]
    assert len(calls) == 2
    assert buyer.post("/api/orders", json=checkout_body(product)).is_success
    assert buyer.get(url).json()["products"][0]["stock"] == ITEM["stock"] - 1
    assert len(calls) == 3

    async def unavailable(*args):
        raise ConnectionError

    monkeypatch.setattr(catalog_cache, "get", unavailable)
    monkeypatch.setattr(catalog_cache, "set", unavailable)
    assert buyer.get(url).is_success
    assert len(calls) == 4
    monkeypatch.setattr(settings, "catalog_cache_seconds", 0)
    assert buyer.get(url).is_success
    assert len(calls) == 5


def test_outbox_transactions_and_retry(tmp_path, monkeypatch):
    from sqlalchemy import select
    from core import broker
    from core.models import Notification

    sent = []

    class Adapter:
        async def publish(self, message):
            sent.append(message)
            if len(sent) == 1:
                raise ConnectionError

    async def run():
        engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'events.db'}")
        factory = async_sessionmaker(engine)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        adapter = Adapter()
        async with factory() as db:
            broker.enqueue(db, "order.new", 1, 9)
            await db.flush()
            await db.rollback()
        assert not await broker.dispatch_one(factory, adapter)
        monkeypatch.setattr(broker, "time", lambda: 100)
        async with factory.begin() as db:
            broker.enqueue(db, "order.new", 1, 10)
        with pytest.raises(ConnectionError):
            await broker.dispatch_one(factory, adapter)
        assert not await broker.dispatch_one(factory, adapter)
        monkeypatch.setattr(broker, "time", lambda: 106)
        assert await broker.dispatch_one(factory, adapter)
        assert sent[0] == sent[1] and sent[0].order_id == 10
        async with factory() as db:
            assert await db.scalar(select(Notification)) is None
        await engine.dispose()

    asyncio.run(run())


def test_order_events(client, buyer):
    from sqlalchemy import select
    from core.models import Notification
    from store.routers.account import attempts

    attempts.clear()
    login(client)
    client.post("/api/products", json={**ITEM, "published": True})
    product = buyer.get("/api/catalog").json()["products"][0]
    user = buyer.post("/api/account/register", json={
        "email": "buyer@example.org", "password": "test-outbox-password"}).json()
    headers = {"Authorization": "Bearer " + user["token"]}
    order = checkout_body(product)
    for _ in range(2):
        result = buyer.post("/api/orders", headers=headers, json=order)
        assert result.status_code == 201
    number = result.json()["number"]
    assert client.patch(f"/api/orders/{number}", json={"version": 1, "status": "cancelled"}).is_success
    assert buyer.get("/api/catalog").json()["products"][0]["stock"] == ITEM["stock"]
    assert buyer.post("/api/orders", json=checkout_body(product, 50), headers=headers).status_code == 409
    assert buyer.post("/api/orders", json=checkout_body(product)).is_success

    async def events():
        async for db in app.dependency_overrides[get_session]():
            rows = await db.scalars(select(Notification))
            return sorted((r.topic, r.order_id) for r in rows)

    assert asyncio.run(events()) == [
        ("customer.registered", None), ("order.cancelled", number), ("order.new", number)]
    attempts.clear()


def test_checkout_pricing(client, buyer):
    login(client)
    client.post("/api/products", json={**ITEM, "published": True})
    product = buyer.get("/api/catalog").json()["products"][0]
    settings = dict(pickup_enabled=True, delivery_enabled=True, delivery_fee=25000,
                    free_from=250000, pickup_details="Склад", delivery_details="Курьер")
    path = "/api/commerce"
    assert client.put(path + "/delivery", json=settings).is_success
    promo = dict(percent=10, minimum=100000, enabled=True, expires=None)
    assert client.put(path + "/promos/SAVE10", json=promo).is_success
    assert buyer.get("/api/orders/methods").json() == settings
    data = {**checkout_body(product, 2), "method": "delivery", "address": "Москва, дом 1", "promo_code": "save10"}
    quote = {k: data[k] for k in ("method", "promo_code", "lines")}
    estimate = buyer.post("/api/orders/quote", json=quote).json()
    assert estimate == {"subtotal": 319800, "promo_discount": 31980, "delivery_fee": 0, "total": 287820}
    assert buyer.post("/api/orders/quote", json={**quote, "promo_code": "wrong"}).status_code == 422
    assert buyer.get("/api/catalog").json()["products"][0]["stock"] == 5
    # A changed tariff cannot silently change the confirmed amount.
    assert client.put(path + "/delivery", json={**settings, "free_from": 300000}).is_success
    data.update(expected_total=estimate["total"], expected_delivery=estimate["delivery_fee"])
    assert buyer.post("/api/orders", json=data).status_code == 409
    assert buyer.get("/api/catalog").json()["products"][0]["stock"] == 5
    estimate = buyer.post("/api/orders/quote", json=quote).json()
    assert estimate["delivery_fee"] == 25000 and estimate["total"] == 312820
    data.update(expected_total=estimate["total"], expected_delivery=estimate["delivery_fee"])
    result = buyer.post("/api/orders", json=data)
    assert result.status_code == 201
    assert result.json()["promo_code"] == "SAVE10" and result.json()["total"] == estimate["total"]
    assert client.put(path + "/promos/SAVE10", json={**promo, "enabled": False}).is_success
    assert buyer.post("/api/orders", json=data).json() == result.json()
    assert buyer.post("/api/orders/quote", json=quote).status_code == 422
    assert client.put(path + "/delivery", json={**settings, "delivery_enabled": False}).is_success
    assert buyer.post("/api/orders/quote", json={**quote, "promo_code": ""}).status_code == 409


def test_checkout_tracking_and_cancel(client, buyer):
    from store.routers.account import attempts
    attempts.clear()
    login(client)
    client.post("/api/products", json={**ITEM, "published": True})
    product = buyer.get("/api/catalog").json()["products"][0]

    def register(email):
        token = buyer.post("/api/account/register", json={"email": email, "password": "test-checkout-password"}).json()["token"]
        return {"Authorization": "Bearer " + token}

    user = register("buyer@example.org")
    other = register("other@example.org")
    data = {**checkout_body(product), "method": "delivery", "address": "Москва, дом 1"}
    first = buyer.post("/api/orders", headers=user, json=data).json()["number"]
    cancel = f"/api/account/orders/{first}/cancel"
    assert buyer.post(cancel, headers=other, json={"version": 1}).status_code == 404
    assert buyer.post("/api/orders", headers=other, json=data).status_code == 409
    assert buyer.post(cancel, headers=user, json={"version": 2}).status_code == 409
    assert buyer.post(cancel, headers=user, json={"version": 1}).is_success
    assert buyer.get("/api/catalog").json()["products"][0]["stock"] == 5
    data = {**checkout_body(product), "method": "delivery", "address": "Москва, дом 1"}
    number = buyer.post("/api/orders", headers=user, json=data).json()["number"]
    path = f"/api/orders/{number}"
    track = dict(version=1, carrier="Тестовая служба", tracking_number="ABC-1", shipment_status="in_transit")
    assert client.patch(path + "/tracking", json=track).status_code == 409
    for version, status in enumerate(["confirmed", "ready"], 1):
        assert client.patch(path, json={"version": version, "status": status}).is_success
    assert buyer.post(f"/api/account/orders/{number}/cancel", headers=user, json={"version": 3}).status_code == 409
    assert client.patch(path + "/tracking", json={**track, "version": 3}).is_success
    history = buyer.get("/api/account/orders", headers=user).json()
    assert history[0]["tracking_number"] == "ABC-1" and history[0]["shipment_status"] == "in_transit"
    assert buyer.get("/api/account/orders", headers=other).json() == []
    assert client.patch(path, json={"version": 4, "status": "cancelled"}).status_code == 409
    assert client.patch(path, json={"version": 4, "status": "completed"}).status_code == 409
    assert client.patch(path + "/tracking", json={**track,"version":4,"shipment_status":"delivered"}).is_success
    assert client.patch(path, json={"version":5,"status":"completed"}).is_success
    attempts.clear()


def test_business_flow(client, buyer):
    from store.routers.account import attempts
    attempts.clear()
    login(client)
    client.post("/api/products", json={**ITEM, "published": True, "stock": 300})
    product = buyer.get("/api/catalog").json()["products"][0]
    def register(email):
        token = buyer.post("/api/account/register", json={"email":email,"password":"business-test-pass"}).json()["token"]
        return {"Authorization":"Bearer "+token}
    auth = register("corp@example.org")
    other = register("other@example.org")
    root = "/api/business"
    assert buyer.get(root).status_code == 401
    organization = dict(name="ООО Тест",inn="1234567890",kpp="123456789",ogrn="",address="Москва, дом 1",
                        contact="Иван",phone="+79001234567")
    request = dict(method="pickup",lines=[dict(product_id=product["id"],quantity=120)])
    assert buyer.post(root+"/requests",headers=auth,json=request).status_code == 422
    assert buyer.put(root+"/organization",headers=auth,json=organization).is_success
    row = buyer.post(root+"/requests",headers=auth,json=request).json()
    path = root+"/requests/"+str(row["id"])
    offer = dict(version=1, prices=[120000], delivery_fee=0, valid_days=5, terms="Оптовый заказ")
    assert client.put(path+"/offer",json=offer).status_code == 409
    org = client.get(root).json()["organizations"][0]
    assert client.patch(root+"/organizations/"+str(org["customer_id"]),json={"version":org["version"],"verified":True}).is_success
    seller = dict(name="ООО Поставщик",inn="1234567890",kpp="",ogrn="",address="Москва, дом 2",
                  bank="Тестовый банк",bik="123456789",account="12345678901234567890",
                  correspondent="12345678901234567890",tax_note="Тестовые условия")
    assert client.put(root+"/seller",json=seller).is_success
    offered = client.put(path+"/offer",json=offer).json()
    assert offered["offer"]["total"] == 14400000
    quote = buyer.get(path+"/offer.pdf",headers=auth)
    assert quote.status_code == 200 and quote.content.startswith(b"%PDF")
    assert buyer.get(path+"/offer.pdf",headers=other).status_code == 404
    assert buyer.get(path+"/invoice.pdf",headers=auth).status_code == 409
    assert buyer.post(path+"/accept",headers=other,json={"version":2}).status_code == 404
    assert buyer.post(path+"/accept",headers=auth,json={"version":1}).status_code == 409
    assert buyer.get("/api/catalog").json()["products"][0]["stock"] == 300
    accepted = buyer.post(path+"/accept",headers=auth,json={"version":2}).json()
    assert accepted["status"] == "accepted"
    assert buyer.post(path+"/accept",headers=auth,json={"version":2}).json()["order_id"] == accepted["order_id"]
    assert buyer.get("/api/catalog").json()["products"][0]["stock"] == 180
    assert buyer.get(path+"/invoice.pdf",headers=auth).content.startswith(b"%PDF")
    assert buyer.get(path+"/invoice.pdf",headers=other).status_code == 404
    assert buyer.get("/api/account/orders",headers=auth).json()[0]["total"] == 14400000
    assert buyer.post(path+"/repeat",headers=auth).json()["lines"][0]["quantity"] == 120
    assert buyer.post(f"/api/account/orders/{accepted['order_id']}/cancel",headers=auth,json={"version":1}).is_success
    assert buyer.get("/api/catalog").json()["products"][0]["stock"] == 300
    assert buyer.get(path+"/invoice.pdf",headers=auth).status_code == 409
    too_large = buyer.post(root+"/requests", headers=auth, json={
        "method":"pickup","lines":[{"product_id":product["id"],"quantity":400}]}).json()
    large_path = root+"/requests/"+str(too_large["id"])
    assert client.put(large_path+"/offer",json=offer).is_success
    assert buyer.post(large_path+"/accept",headers=auth,json={"version":2}).status_code == 409
    latest = buyer.get(root,headers=auth).json()["requests"][0]
    assert latest["status"] == "offered" and latest["order_id"] is None
    assert buyer.get("/api/catalog").json()["products"][0]["stock"] == 300
    attempts.clear()


def test_backoffice_roles_and_audit(client):
    login(client)
    owner = client.get("/api/me").json()
    assert owner["username"] == "admin" and owner["role"] == "owner"
    role_tokens = {}
    created = {}
    for role in ("catalog", "sales", "analyst"):
        data = {"username": role, "password": PASSWORD, "role": role}
        response = client.post("/api/staff", json=data)
        assert response.status_code == 201, response.text
        created[role] = response.json()["id"]
        assert client.post("/api/staff", json=data).status_code == 409
        role_tokens[role] = {"Authorization": "Bearer " + client.post(
            "/api/login", json={"username": role, "password": PASSWORD}).json()["token"]}
    assert client.post("/api/staff", json={"username":"evil","password":PASSWORD,"role":"owner"}).status_code == 422
    for role, allowed in {"catalog":["products","categories","warehouse"],"sales":["orders","customers"],"analyst":["dashboard"]}.items():
        headers = role_tokens[role]
        assert client.get("/api/me", headers=headers).json()["role"] == role
        for path in ["products","categories","warehouse","orders","customers","dashboard","staff","audit"]:
            assert client.get("/api/"+path, headers=headers).status_code == (200 if path in allowed else 403), (role,path)
    assert client.post("/api/products",json=ITEM,headers=role_tokens["analyst"]).status_code == 403
    assert client.post("/api/products",json=ITEM,headers=role_tokens["catalog"]).status_code == 201
    assert client.get("/api/excel/orders",headers=role_tokens["catalog"]).status_code == 403
    assert client.get("/api/excel/orders",headers=role_tokens["sales"]).status_code == 200
    assert client.patch("/api/staff/1",json={"role":"catalog","enabled":False}).status_code == 409
    assert client.patch(f"/api/staff/{created['catalog']}",json={"role":"sales","enabled":False}).status_code == 200
    assert client.get("/api/me",headers=role_tokens["catalog"]).status_code == 401
    assert client.post("/api/login",json={"username":"catalog","password":PASSWORD}).status_code == 401
    audit = client.get("/api/audit").json()
    assert any(r["username"]=="catalog" and r["action"]=="POST" and r["path"]=="/api/products" for r in audit)
    assert not any(r["username"]=="analyst" and r["path"]=="/api/products" for r in audit)
    assert any(r["action"]=="EXPORT" for r in audit)
    assert PASSWORD not in str(audit)


def test_backoffice_inventory_dashboard_excel(client,buyer):
    from io import BytesIO
    from openpyxl import load_workbook

    def export():
        response=client.get("/api/excel/products")
        assert response.status_code == 200
        return load_workbook(BytesIO(response.content))

    def upload(wb):
        output=BytesIO()
        wb.save(output)
        return client.post("/api/excel/products",content=output.getvalue())

    login(client)
    item=client.post("/api/products",json={**ITEM,"published":True,"description":"Описание",
        "variants":[{"size":"44","stock":3},{"size":"46","stock":2}]}).json()
    public=buyer.get("/api/catalog").json()["products"][0]
    response=buyer.post("/api/orders",json=checkout_body(public,2))
    assert response.status_code == 201
    warehouse=client.get("/api/warehouse").json()["rows"]
    row=next(r for r in warehouse if r["size"]=="44")
    assert (row["stock"],row["reserved"],row["free"]) == (3,2,1)
    path=f"/api/warehouse/{item['id']}"
    data={"version":row["version"],"variant":row["variant"],"stock":1,"reason":"Инвентаризация"}
    assert client.patch(path,json=data).status_code == 409
    assert client.patch(path,json={**data,"stock":4}).status_code == 200
    assert client.patch(path,json={**data,"stock":5}).status_code == 409
    wb=export()
    assert wb["Товары"]["D2"].value == ITEM["price_kopecks"]
    wb["Товары"]["C2"]="=Это текст"
    wb["Товары"]["C2"].data_type="s"
    wb["Варианты"]["F2"]=5
    response=upload(wb)
    assert response.status_code == 200,response.text
    assert response.json()=={"created":0,"updated":1}
    assert upload(wb).status_code == 409
    assert client.get("/api/products").json()[0]["description"]=="Описание"
    fresh=export()
    assert fresh["Товары"]["C2"].data_type=="s"
    assert fresh["Товары"]["C2"].value=="=Это текст"
    fresh["Товары"]["C2"]="Другая куртка"
    fresh["Товары"].append(["bad",None,"Bad",-1,0,1,1])
    assert upload(fresh).status_code == 422
    assert client.get("/api/products").json()[0]["name"]=="=Это текст"
    fresh["Товары"].delete_rows(3)
    fresh["Товары"]["D2"]="=1+1"
    assert upload(fresh).status_code==422
    new=export()
    new["Товары"].append(["SIMPLE",None,"Новый",10000,0,4,0])
    assert upload(new).json()=={"created":1,"updated":1}
    order=client.get("/api/orders").json()[0]
    for version,status in enumerate(["confirmed","ready","completed"],1):
        assert client.patch(f"/api/orders/{order['id']}",json={"version":version,"status":status}).status_code == 200
    dash=client.get("/api/dashboard?days=7").json()
    assert dash["revenue"]==dash["average"]==ITEM["price_kopecks"]*2
    assert dash["counts"]["completed"]==1 and dash["top"][0]["quantity"]==2
    order_wb=load_workbook(BytesIO(client.get("/api/excel/orders").content))
    assert order_wb["Заказы"]["J2"].value==dash["revenue"]
    assert order_wb["Позиции"]["G2"].value==2
    audit=client.get("/api/audit").json()
    adjustments=[r for r in audit if r["path"]==path]
    assert len(adjustments)==1 and adjustments[0]["details"]["reason"]=="Инвентаризация"


def test_backoffice_customer_blocking(client,buyer):
    from store.routers.account import attempts
    attempts.clear()
    login(client)
    data={"email":"blocking@example.org","password":PASSWORD}
    user=buyer.post("/api/account/register",json=data).json()
    headers={"Authorization":"Bearer "+user["token"]}
    customers=client.get("/api/customers?search=blocking").json()
    assert len(customers)==1 and not customers[0]["blocked"]
    assert "password_hash" not in customers[0] and "recovery" not in customers[0]
    path="/api/customers/"+str(customers[0]["id"])
    assert client.patch(path,json={"blocked":True}).status_code==200
    assert buyer.get("/api/account",headers=headers).status_code==401
    assert buyer.post("/api/account/login",json=data).status_code==401
    assert buyer.post("/api/account/recover",json={**data,"code":user["code"]}).status_code==400
    assert client.patch(path,json={"blocked":False}).status_code==200
    assert buyer.post("/api/account/login",json=data).status_code==200
    attempts.clear()


def test_email_verification_and_admin_status(client,buyer,tmp_path,monkeypatch):
    from core.models import Customer, Notification
    from time import time
    from pydantic import SecretStr
    from core.config import settings
    from core.notifications.verification import verification_code
    from store.routers.account import attempts
    attempts.clear()
    login(client)
    customer = buyer.post("/api/account/register",json={"email":"verify@example.org","password":PASSWORD}).json()
    headers = {"Authorization":"Bearer "+customer["token"]}
    assert not customer["profile"]["email_verified"]
    assert buyer.post("/api/account/email/request",headers=headers).status_code==503
    monkeypatch.setattr(settings,"email_enabled",True)
    monkeypatch.setattr(settings,"email_not_before",int(time())-1)
    monkeypatch.setattr(settings,"email_verification_secret",SecretStr("test-email-secret-"*3))
    assert buyer.post("/api/account/email/request",headers=headers).status_code==202
    assert buyer.post("/api/account/email/request",headers=headers).status_code==429
    id,eventid,addr=db_rows(client,select(Customer.id,Customer.email_verification_id,Customer.email))[0]
    assert db_rows(client,select(func.count()).select_from(Notification).where(Notification.topic=="email.verify"))==[(1,)]
    code=verification_code(id,addr,eventid)
    assert buyer.post("/api/account/email/confirm",headers=headers,json={"code":"Я"*20}).status_code==400
    assert buyer.post("/api/account/email/confirm",headers=headers,json={"code":"0"*20}).status_code==400
    assert buyer.post("/api/account/email/confirm",headers=headers,json={"code":code}).status_code==200
    assert buyer.get("/api/account",headers=headers).json()["email_verified"]
    assert buyer.post("/api/account/email/request",headers=headers).status_code==409
    summary=client.get("/api/notifications").json()
    assert summary["outbox_pending"]==3 and summary["email_enabled"] and summary["recent"]==[]
    assert "verify@example.org" not in str(summary) and code not in str(summary)
    assert client.post("/api/staff",json={"username":"sales2","password":PASSWORD,"role":"sales"}).status_code==201
    token=client.post("/api/login",json={"username":"sales2","password":PASSWORD}).json()["token"]
    assert client.get("/api/notifications",headers={"Authorization":"Bearer "+token}).status_code==403
    attempts.clear()
