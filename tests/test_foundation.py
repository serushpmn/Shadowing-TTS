from fastapi.testclient import TestClient

from backend.db import Base, engine
from backend.main import app

client = TestClient(app, base_url="http://127.0.0.1")


def test_database():
    with engine.connect() as c:
        assert len(Base.metadata.tables) == 10
        assert "app_settings" in Base.metadata.tables
        assert c.exec_driver_sql("pragma foreign_keys").scalar() == 1
        assert c.exec_driver_sql("pragma foreign_key_check").all() == []
        assert c.exec_driver_sql("pragma integrity_check").scalar() == "ok"
    assert client.get("/api/v1/health").json() == {
        "state": "ready",
        "storageReady": True,
    }


def test_guard():
    assert (
        client.get(
            "/api/v1/session", headers={"origin": "https://example.org"}
        ).status_code
        == 403
    )
    assert client.post("/api/v1/projects", json={}).status_code == 403
    assert client.get("/api/v1/session").json()["csrfToken"] == client.cookies["echo"]
