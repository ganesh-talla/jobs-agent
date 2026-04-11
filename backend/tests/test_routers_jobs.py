"""Tests for /api/jobs/* endpoints."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from tests.conftest import (
    MOCK_SCORE_RESULT,
    MOCK_TAILOR_RESULT,
    _mock_llm_config,
)

# ── Helpers ───────────────────────────────────────────────────────────────────

SCORE_PATCHES = (
    "app.routers.jobs.get_llm_config",
    "app.routers.jobs.read_base_resume_text",
    "app.routers.jobs.llm_service.score_match",
)


def _score_patches():
    return (
        patch("app.routers.jobs.get_llm_config", return_value=_mock_llm_config()),
        patch("app.routers.jobs.read_base_resume_text", return_value="# Resume"),
        patch("app.routers.jobs.llm_service.score_match", return_value=MOCK_SCORE_RESULT),
    )


# ── Create / Read ─────────────────────────────────────────────────────────────


def test_create_job(client, job_payload):
    resp = client.post("/api/jobs", json=job_payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["company"] == "Acme Corp"
    assert data["title"] == "Senior Software Engineer"
    assert data["status"] == "new"
    assert data["latest_score"] is None
    assert data["latest_tailored"] is None
    assert data["id"] is not None


def test_create_job_minimal_fields(client):
    """Only required fields — optional ones default to None."""
    resp = client.post(
        "/api/jobs",
        json={
            "company": "Beta Inc",
            "title": "Engineer",
            "jd_text": "Some JD",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["location"] is None
    assert data["source"] == "manual"  # schema default


def test_create_job_missing_required_fields(client):
    resp = client.post("/api/jobs", json={"company": "Acme"})
    assert resp.status_code == 422


def test_bulk_create_jobs(client, job_payload):
    second = {**job_payload, "company": "Beta Corp", "title": "Staff Engineer"}
    resp = client.post("/api/jobs/bulk", json={"jobs": [job_payload, second]})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 2
    companies = {j["company"] for j in data}
    assert companies == {"Acme Corp", "Beta Corp"}


def test_list_jobs_empty(client):
    resp = client.get("/api/jobs")
    assert resp.status_code == 200
    assert resp.json() == {"items": [], "total": 0}


def test_list_jobs_returns_created(client, created_job):
    resp = client.get("/api/jobs")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"] == 1
    assert data["items"][0]["id"] == created_job["id"]


def test_list_jobs_filter_status(client, created_job):
    resp = client.get("/api/jobs?status=new")
    assert resp.json()["total"] == 1

    resp = client.get("/api/jobs?status=applied")
    assert resp.json()["total"] == 0


def test_list_jobs_filter_tier(client, scored_job):
    tier = scored_job["latest_score"]["tier"]
    resp = client.get(f"/api/jobs?tier={tier}")
    assert resp.json()["total"] == 1

    resp = client.get("/api/jobs?tier=4")
    assert resp.json()["total"] == 0


def test_get_job(client, created_job):
    resp = client.get(f"/api/jobs/{created_job['id']}")
    assert resp.status_code == 200
    assert resp.json()["id"] == created_job["id"]


def test_get_job_not_found(client):
    resp = client.get("/api/jobs/99999")
    assert resp.status_code == 404


# ── Update ────────────────────────────────────────────────────────────────────


def test_update_job_status(client, created_job):
    resp = client.patch(f"/api/jobs/{created_job['id']}", json={"status": "applied"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "applied"


def test_update_job_notes(client, created_job):
    resp = client.patch(f"/api/jobs/{created_job['id']}", json={"notes": "Referral via Alice"})
    assert resp.status_code == 200
    assert resp.json()["notes"] == "Referral via Alice"


def test_update_job_not_found(client):
    resp = client.patch("/api/jobs/99999", json={"status": "applied"})
    assert resp.status_code == 404


# ── Score ─────────────────────────────────────────────────────────────────────


def test_score_job(client, created_job):
    with (
        patch("app.routers.jobs.get_llm_config", return_value=_mock_llm_config()),
        patch("app.routers.jobs.read_base_resume_text", return_value="# Resume"),
        patch("app.routers.jobs.llm_service.score_match", return_value=MOCK_SCORE_RESULT),
    ):
        resp = client.post(f"/api/jobs/{created_job['id']}/score", json={})

    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "tiered"
    assert data["latest_score"]["tier"] == 2
    assert data["latest_score"]["score_json"]["rationale"] == "Good overall match with minor gaps."
    assert "Python" in data["latest_score"]["score_json"]["signals"]


def test_score_job_with_note(client, created_job):
    with (
        patch("app.routers.jobs.get_llm_config", return_value=_mock_llm_config()),
        patch("app.routers.jobs.read_base_resume_text", return_value="# Resume"),
        patch(
            "app.routers.jobs.llm_service.score_match", return_value=MOCK_SCORE_RESULT
        ) as mock_score,
    ):
        resp = client.post(
            f"/api/jobs/{created_job['id']}/score",
            json={"note": "Focus on distributed systems experience"},
        )

    assert resp.status_code == 200
    # Verify note was passed through to the LLM call
    _, kwargs = mock_score.call_args
    assert kwargs.get("note") == "Focus on distributed systems experience"


def test_score_job_not_found(client):
    resp = client.post("/api/jobs/99999/score", json={})
    assert resp.status_code == 404


def test_score_job_llm_error_raises_502(client, created_job):
    with (
        patch("app.routers.jobs.get_llm_config", return_value=_mock_llm_config()),
        patch("app.routers.jobs.read_base_resume_text", return_value="# Resume"),
        patch("app.routers.jobs.llm_service.score_match", side_effect=RuntimeError("LLM timeout")),
    ):
        resp = client.post(f"/api/jobs/{created_job['id']}/score", json={})

    assert resp.status_code == 502
    assert "LLM provider error" in resp.json()["detail"]


def test_score_job_missing_api_key_raises_400(client, created_job):
    with (
        patch("app.routers.jobs.get_llm_config", return_value=_mock_llm_config()),
        patch("app.routers.jobs.read_base_resume_text", return_value="# Resume"),
        patch(
            "app.routers.jobs.llm_service.score_match", side_effect=ValueError("API key is not set")
        ),
    ):
        resp = client.post(f"/api/jobs/{created_job['id']}/score", json={})

    assert resp.status_code == 400


# ── Tailor ────────────────────────────────────────────────────────────────────


def test_tailor_job(client, scored_job, test_settings):
    with (
        patch("app.routers.jobs.get_settings", return_value=test_settings),
        patch("app.routers.jobs.get_llm_config", return_value=_mock_llm_config()),
        patch("app.routers.jobs.read_base_resume_text", return_value="# Resume"),
        patch(
            "app.routers.jobs.llm_service.tailor_resume_markdown", return_value=MOCK_TAILOR_RESULT
        ),
    ):
        resp = client.post(f"/api/jobs/{scored_job['id']}/tailor", json={})

    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "tailored"
    assert data["latest_tailored"] is not None
    assert data["latest_tailored"]["kind"] == "tailored"


def test_tailor_job_with_note(client, scored_job, test_settings):
    with (
        patch("app.routers.jobs.get_settings", return_value=test_settings),
        patch("app.routers.jobs.get_llm_config", return_value=_mock_llm_config()),
        patch("app.routers.jobs.read_base_resume_text", return_value="# Resume"),
        patch(
            "app.routers.jobs.llm_service.tailor_resume_markdown", return_value=MOCK_TAILOR_RESULT
        ) as mock_tailor,
    ):
        resp = client.post(
            f"/api/jobs/{scored_job['id']}/tailor",
            json={"note": "Emphasize leadership experience"},
        )

    assert resp.status_code == 200
    _, kwargs = mock_tailor.call_args
    assert kwargs.get("note") == "Emphasize leadership experience"


def test_tailor_job_requires_prior_score(client, created_job, test_settings):
    resp = client.post(f"/api/jobs/{created_job['id']}/tailor", json={})
    assert resp.status_code == 400
    assert "Score the job first" in resp.json()["detail"]


def test_tailor_job_not_found(client):
    resp = client.post("/api/jobs/99999/tailor", json={})
    assert resp.status_code == 404


def test_tailor_job_llm_error_raises_502(client, scored_job, test_settings):
    with (
        patch("app.routers.jobs.get_settings", return_value=test_settings),
        patch("app.routers.jobs.get_llm_config", return_value=_mock_llm_config()),
        patch("app.routers.jobs.read_base_resume_text", return_value="# Resume"),
        patch(
            "app.routers.jobs.llm_service.tailor_resume_markdown",
            side_effect=RuntimeError("timeout"),
        ),
    ):
        resp = client.post(f"/api/jobs/{scored_job['id']}/tailor", json={})

    assert resp.status_code == 502


# ── Downloads ─────────────────────────────────────────────────────────────────


def _insert_tailored_resume(db_session, job_id: int, md_path: Path, md_text: str) -> None:
    """Insert a ResumeVersion row and write the .md file to disk."""
    from app.models import ResumeVersion

    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(md_text, encoding="utf-8")
    rv = ResumeVersion(
        job_id=job_id,
        kind="tailored",
        storage_path=str(md_path),  # use absolute for test isolation
        content_hash="abc",
        model_id="gpt-4o-mini",
        prompt_hash="xyz",
    )
    db_session.add(rv)
    db_session.commit()


def test_download_tailored_markdown(client, db_session, scored_job, tmp_path, test_settings):
    md_text = "# John Doe\n\n## Summary\n\nEngineer.\n"
    md_path = tmp_path / "data" / "tailored" / "acme_1_sse.md"
    _insert_tailored_resume(db_session, scored_job["id"], md_path, md_text)

    with patch("app.routers.jobs.get_settings", return_value=test_settings):
        # storage_path stored as absolute path; endpoint resolves relative to repo_root
        # Patch path resolution instead
        from sqlalchemy import select

        from app.models import ResumeVersion

        rv = db_session.scalars(select(ResumeVersion)).first()
        rv.storage_path = str(md_path.relative_to(tmp_path))
        db_session.commit()

        resp = client.get(f"/api/jobs/{scored_job['id']}/tailored-download")

    assert resp.status_code == 200
    assert b"John Doe" in resp.content


def test_download_tailored_no_resume_404(client, scored_job):
    resp = client.get(f"/api/jobs/{scored_job['id']}/tailored-download")
    assert resp.status_code == 404


def test_download_pdf(client, db_session, scored_job, tmp_path, test_settings):
    md_text = "# John Doe\n\n## Summary\n\nEngineer.\n"
    md_path = tmp_path / "data" / "tailored" / "acme_1_sse.md"
    _insert_tailored_resume(db_session, scored_job["id"], md_path, md_text)

    from sqlalchemy import select

    from app.models import ResumeVersion

    rv = db_session.scalars(select(ResumeVersion)).first()
    rv.storage_path = str(md_path.relative_to(tmp_path))
    db_session.commit()

    with patch("app.routers.jobs.get_settings", return_value=test_settings):
        resp = client.get(f"/api/jobs/{scored_job['id']}/tailored-pdf")

    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert resp.content[:4] == b"%PDF"


def test_download_docx(client, db_session, scored_job, tmp_path, test_settings):
    md_text = "# John Doe\n\n## Summary\n\nEngineer.\n"
    md_path = tmp_path / "data" / "tailored" / "acme_1_sse.md"
    _insert_tailored_resume(db_session, scored_job["id"], md_path, md_text)

    from sqlalchemy import select

    from app.models import ResumeVersion

    rv = db_session.scalars(select(ResumeVersion)).first()
    rv.storage_path = str(md_path.relative_to(tmp_path))
    db_session.commit()

    with patch("app.routers.jobs.get_settings", return_value=test_settings):
        resp = client.get(f"/api/jobs/{scored_job['id']}/tailored-docx")

    assert resp.status_code == 200
    assert "wordprocessingml" in resp.headers["content-type"]
    # DOCX files start with PK (zip header)
    assert resp.content[:2] == b"PK"
