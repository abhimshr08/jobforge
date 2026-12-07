import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from jobforge.api import app  # noqa: E402


def test_health_and_stats():
    client = TestClient(app)
    assert client.get("/").status_code == 200
    stats = client.get("/api/stats")
    assert stats.status_code == 200
    assert "stats" in stats.json()
    assert client.get("/api/jobs").status_code == 200
