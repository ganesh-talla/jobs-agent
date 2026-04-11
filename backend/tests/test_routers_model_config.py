"""Tests for /api/model-config endpoints."""

from __future__ import annotations

from unittest.mock import patch

from app.config import Settings


def _env_settings(**kwargs):
    """Return Settings with openai_base_url=None so it resolves as 'openai' provider."""
    return Settings(
        openai_api_key="env-key", openai_model="gpt-4o-mini", openai_base_url=None, **kwargs
    )


def test_get_config_falls_back_to_env(client):
    """No DB row → source is 'env', returns .env values."""
    with patch("app.routers.model_config.get_settings", return_value=_env_settings()):
        resp = client.get("/api/model-config")

    assert resp.status_code == 200
    data = resp.json()
    assert data["source"] == "env"
    assert data["provider"] == "openai"
    assert data["model_name"] == "gpt-4o-mini"


def test_save_config_openai(client):
    resp = client.post(
        "/api/model-config",
        json={
            "provider": "openai",
            "api_key": "sk-test1234567890",
            "model_name": "gpt-4o",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["provider"] == "openai"
    assert data["model_name"] == "gpt-4o"
    assert data["api_key_set"] is True
    assert data["api_key_preview"] == "sk-test1…"  # _mask() takes first 8 chars
    assert data["source"] == "db"


def test_save_config_anthropic(client):
    resp = client.post(
        "/api/model-config",
        json={
            "provider": "anthropic",
            "api_key": "sk-ant-test",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["provider"] == "anthropic"
    # Should use provider default model
    assert "claude" in data["model_name"]


def test_save_config_ollama(client):
    resp = client.post(
        "/api/model-config",
        json={
            "provider": "ollama",
            "base_url": "http://127.0.0.1:11434/v1",
            "model_name": "llama3",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["provider"] == "ollama"
    assert data["base_url"] == "http://127.0.0.1:11434/v1"
    assert data["api_key_set"] is False


def test_save_config_invalid_provider(client):
    resp = client.post("/api/model-config", json={"provider": "groq"})
    assert resp.status_code == 400
    assert "provider" in resp.json()["detail"]


def test_get_config_returns_db_row_after_save(client):
    """After a save, GET should return the DB row (source='db')."""
    client.post(
        "/api/model-config",
        json={
            "provider": "openai",
            "api_key": "sk-newkey1234",
            "model_name": "gpt-4o-mini",
        },
    )

    resp = client.get("/api/model-config")
    assert resp.status_code == 200
    data = resp.json()
    assert data["source"] == "db"
    assert data["provider"] == "openai"


def test_save_config_update_idempotent(client):
    """Saving twice with the same provider should update the existing row."""
    client.post("/api/model-config", json={"provider": "openai", "api_key": "sk-first12"})
    resp = client.post(
        "/api/model-config",
        json={"provider": "openai", "api_key": "sk-second2", "model_name": "gpt-4o"},
    )
    assert resp.status_code == 200
    assert resp.json()["model_name"] == "gpt-4o"

    # Still only one row in DB
    resp2 = client.get("/api/model-config")
    assert resp2.json()["source"] == "db"


def test_save_config_no_api_key(client):
    """api_key omitted → api_key_set False."""
    resp = client.post(
        "/api/model-config",
        json={
            "provider": "ollama",
            "base_url": "http://localhost:11434/v1",
        },
    )
    assert resp.status_code == 200
    assert resp.json()["api_key_set"] is False
