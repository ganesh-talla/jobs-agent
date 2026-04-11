"""Shared pytest fixtures for Jobs Agent backend tests."""

from __future__ import annotations

from collections.abc import Generator
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401 — registers all ORM classes with Base.metadata
from app.database import Base, get_db

# ── In-memory DB ──────────────────────────────────────────────────────────────


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Fresh in-memory SQLite session per test — no Alembic needed."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


# ── Test client ───────────────────────────────────────────────────────────────


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """TestClient with DB overridden and Alembic migrations patched out."""
    from app.main import app

    def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db

    with patch("app.main._run_migrations"):
        with TestClient(app, raise_server_exceptions=True) as tc:
            yield tc

    app.dependency_overrides.pop(get_db, None)


# ── Settings mock ─────────────────────────────────────────────────────────────


@pytest.fixture()
def test_settings(tmp_path: Path):
    """Settings-like object with repo_root pointing at a temp directory."""
    from unittest.mock import MagicMock

    m = MagicMock()
    m.repo_root = tmp_path
    m.tailored_dir = "data/tailored"
    m.base_resume_path = "data/samples/base_resume_8y.md"
    m.api_token = None
    m.openai_api_key = "test-key"
    m.openai_model = "gpt-4o-mini"

    # Pre-create directories that services rely on
    (tmp_path / "data" / "tailored").mkdir(parents=True)
    (tmp_path / "data" / "resumes").mkdir(parents=True)
    (tmp_path / "data" / "samples").mkdir(parents=True)
    (tmp_path / "data" / "samples" / "base_resume_8y.md").write_text(
        "# John Doe\n\n## Summary\n\nExperienced engineer.\n"
    )
    return m


# ── Sample data ───────────────────────────────────────────────────────────────


@pytest.fixture()
def job_payload() -> dict:
    return {
        "company": "Acme Corp",
        "title": "Senior Software Engineer",
        "jd_text": "We are looking for a Python expert with FastAPI experience.",
        "location": "Remote",
        "source": "LinkedIn",
        "source_url": "https://linkedin.com/jobs/123",
        "job_family": "engineering",
    }


@pytest.fixture()
def created_job(client, job_payload) -> dict:
    """A job already inserted via the API."""
    resp = client.post("/api/jobs", json=job_payload)
    assert resp.status_code == 200
    return resp.json()


@pytest.fixture()
def scored_job(client, created_job) -> dict:
    """A job that has been scored (LLM mocked)."""
    mock_llm_cfg = _mock_llm_config()
    with (
        patch("app.routers.jobs.get_llm_config", return_value=mock_llm_cfg),
        patch("app.routers.jobs.read_base_resume_text", return_value="# Resume"),
        patch("app.routers.jobs.llm_service.score_match", return_value=MOCK_SCORE_RESULT),
    ):
        resp = client.post(f"/api/jobs/{created_job['id']}/score", json={})
        assert resp.status_code == 200
        return resp.json()


# ── LLM mocks ─────────────────────────────────────────────────────────────────

MOCK_SCORE_RESULT = (
    {
        "tier": 2,
        "rationale": "Good overall match with minor gaps.",
        "gaps": ["Kubernetes"],
        "signals": ["Python", "FastAPI"],
    },
    "gpt-4o-mini",
    "abc123def456",
    {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
)

MOCK_TAILOR_RESULT = (
    "# John Doe\n\n## Summary\n\nExperienced software engineer.\n\n## Skills\n\nPython, FastAPI\n",
    "gpt-4o-mini",
    "def456abc789",
    {"prompt_tokens": 200, "completion_tokens": 300, "total_tokens": 500},
)


def _mock_llm_config():
    from app.services.llm import LLMConfig

    return LLMConfig(provider="openai", api_key="test-key", base_url=None, model="gpt-4o-mini")


# ── PDF helper ────────────────────────────────────────────────────────────────


def make_test_pdf(text: str = "John Doe\nSoftware Engineer\nPython | FastAPI") -> bytes:
    """Generate a minimal valid PDF using reportlab (already a project dep)."""
    from reportlab.pdfgen import canvas

    buf = BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(72, 720, text)
    c.save()
    return buf.getvalue()
