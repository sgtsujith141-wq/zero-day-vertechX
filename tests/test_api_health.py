from fastapi.testclient import TestClient

from backend.schemas.common import SCHEMA_VERSION


def test_health(tmp_path, monkeypatch):
    monkeypatch.setenv("GHOST_DATABASE_PATH", str(tmp_path / "t.sqlite3"))
    monkeypatch.setenv("GHOST_DATA_DIR", str(tmp_path / "data"))
    from backend.core.config import get_settings

    get_settings.cache_clear()
    from backend.api.main import app

    with TestClient(app) as client:
        r = client.get("/health")
        assert r.status_code == 200
        body = r.json()
        assert body["status"] == "ok"
        assert body["database"] == "ok"
        assert body["schema_version"] == SCHEMA_VERSION

        r = client.get("/api/v1/schemas")
        assert "ReleaseToken" in r.json()["schemas"]
        assert client.get("/api/v1/schemas/Question").status_code == 200
        assert client.get("/api/v1/schemas/Nope").status_code == 404
    assert (tmp_path / "t.sqlite3").exists()
    get_settings.cache_clear()


def test_init_db_idempotent(tmp_path):
    from backend.core.database import connect, init_db

    conn = connect(tmp_path / "x.sqlite3")
    assert init_db(conn) == init_db(conn) == 5
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"schema_meta", "audit_events", "_migrations", "assignment_roots", "selections", "accounts", "auth_sessions",
            "setter_questions", "roster", "trustee_keys"} <= tables
