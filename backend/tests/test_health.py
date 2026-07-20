from fastapi.testclient import TestClient

from app.main import app


def test_health_returns_ok_envelope():
    client = TestClient(app)
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json() == {"success": True, "data": {"status": "ok"}, "error": None}
