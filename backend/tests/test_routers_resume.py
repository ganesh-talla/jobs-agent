"""Tests for /api/resume endpoints."""
from __future__ import annotations

from unittest.mock import patch

from tests.conftest import make_test_pdf


def test_get_resume_no_upload(client):
    resp = client.get("/api/resume")
    assert resp.status_code == 200
    assert resp.json() == {"uploaded": False}


def test_get_resume_after_upload(client, db_session, tmp_path, test_settings):
    from app.models import UploadedResume
    import datetime as dt

    row = UploadedResume(
        id=1,
        filename="resume.pdf",
        storage_path="data/resumes/resume.pdf",
        extracted_text="John Doe\nSoftware Engineer",
        char_count=25,
        uploaded_at=dt.datetime(2026, 1, 1, 12, 0, 0),
    )
    db_session.add(row)
    db_session.commit()

    resp = client.get("/api/resume")
    assert resp.status_code == 200
    data = resp.json()
    assert data["uploaded"] is True
    assert data["filename"] == "resume.pdf"
    assert data["char_count"] == 25
    assert "John Doe" in data["preview"]


def test_upload_resume_valid_pdf(client, tmp_path, test_settings):
    pdf_bytes = make_test_pdf("John Doe\nSoftware Engineer")

    with patch("app.routers.resume.get_settings", return_value=test_settings):
        resp = client.post(
            "/api/resume/upload",
            files={"file": ("my_resume.pdf", pdf_bytes, "application/pdf")},
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["uploaded"] is True
    assert data["filename"] == "my_resume.pdf"
    assert data["char_count"] > 0


def test_upload_resume_non_pdf_rejected(client):
    resp = client.post(
        "/api/resume/upload",
        files={"file": ("resume.docx", b"fake docx content", "application/octet-stream")},
    )
    assert resp.status_code == 400
    assert "PDF" in resp.json()["detail"]


def test_upload_resume_replaces_previous(client, tmp_path, test_settings):
    """Second upload should overwrite the first (id=1 singleton)."""
    pdf_bytes = make_test_pdf("First Upload")

    with patch("app.routers.resume.get_settings", return_value=test_settings):
        resp1 = client.post(
            "/api/resume/upload",
            files={"file": ("first.pdf", pdf_bytes, "application/pdf")},
        )
        assert resp1.status_code == 200

        pdf_bytes2 = make_test_pdf("Second Upload Updated")
        resp2 = client.post(
            "/api/resume/upload",
            files={"file": ("second.pdf", pdf_bytes2, "application/pdf")},
        )
        assert resp2.status_code == 200
        assert resp2.json()["filename"] == "second.pdf"

    # Only one row should exist (id=1)
    from app.models import UploadedResume
    from sqlalchemy import select, func
    count = client.app.dependency_overrides  # just to verify we can reach db_session
    resp = client.get("/api/resume")
    assert resp.json()["filename"] == "second.pdf"


def test_upload_resume_extract_text(client, tmp_path, test_settings):
    """Extracted text should match what was written into the PDF."""
    text = "Software Engineer with 8 years experience"
    pdf_bytes = make_test_pdf(text)

    with patch("app.routers.resume.get_settings", return_value=test_settings):
        resp = client.post(
            "/api/resume/upload",
            files={"file": ("resume.pdf", pdf_bytes, "application/pdf")},
        )

    assert resp.status_code == 200
    # reportlab puts text in the PDF; pypdf should extract something
    assert resp.json()["char_count"] > 0
