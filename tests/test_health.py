"""Phase 1 acceptance: app starts, /health returns ok, config loads & validates."""

from fastapi.testclient import TestClient

from jobhunt.core.config import get_config
from jobhunt.main import create_app


def test_health_ok():
    client = TestClient(create_app())
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "version" in body


def test_config_loads_and_validates():
    config = get_config()
    # at least one search configured; bucket thresholds are ordered. (dry_run is user state.)
    assert len(config.searches) >= 1
    b = config.scoring.buckets
    assert b.excellent > b.good > b.review
