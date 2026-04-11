"""Tests for the /health endpoint and basic app wiring."""


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_unknown_route_404(client):
    resp = client.get("/api/does-not-exist")
    assert resp.status_code == 404


def test_api_token_rejected_when_set(db_session, tmp_path):
    """When API_TOKEN is configured, requests without it are rejected."""
    from unittest.mock import patch

    from fastapi.testclient import TestClient

    from app.config import Settings
    from app.database import get_db
    from app.main import app

    settings = Settings(api_token="secret-token")

    def _override_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_db
    with patch("app.main._run_migrations"), patch("app.deps.get_settings", return_value=settings):
        with TestClient(app) as tc:
            resp = tc.get("/api/jobs")
            assert resp.status_code == 401

            resp = tc.get("/api/jobs", headers={"Authorization": "Bearer secret-token"})
            assert resp.status_code == 200

    app.dependency_overrides.pop(get_db, None)
