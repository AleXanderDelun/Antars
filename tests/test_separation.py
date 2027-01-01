from fastapi.testclient import TestClient

from admin.main import app as panel
from store.main import app as store


def test_separate_apis():
    public_paths = store.openapi()["paths"]
    assert "/api/health" in public_paths
    assert not {"/api/login", "/api/logout", "/api/products", "/api/products/{item_id}"} & public_paths.keys()
    with TestClient(store) as client:
        assert client.get("/api/health").json() == {"status": "ok"}
    with TestClient(panel, base_url="http://127.0.0.1:8001") as client:
        assert client.get("/api/products").status_code == 401
