"""Tests for PDF and DOCX render services."""
from __future__ import annotations

import pytest

from app.services.pdf_render import markdown_to_pdf
from app.services.word_render import markdown_to_docx

SAMPLE_RESUME = """\
# Jane Smith

jane@example.com | https://github.com/jsmith | New York, NY

## Summary

Experienced software engineer specialising in distributed systems and Python.

## Skills

Python, Go, Kubernetes, PostgreSQL, FastAPI, React

## Experience

### Staff Engineer — Beta Corp

New York, NY | 2022–Present

- Led migration of monolith to microservices, reducing deploy time by 60%
- Designed event-driven pipeline processing 2M events/day with Kafka

### Software Engineer — Gamma Inc

Remote | 2018–2022

- Built internal API gateway serving 50k RPM with 99.9% uptime

## Projects

### Open Source Scheduler

Lightweight cron replacement in Go; 1.2k GitHub stars

## Education

### B.S. Computer Science — State University

2018

## Honors and Awards

- Dean's List 2016–2018
"""


# ── PDF ───────────────────────────────────────────────────────────────────────

def test_pdf_returns_bytes():
    result = markdown_to_pdf("# John Doe\n\nEngineer.\n")
    assert isinstance(result, bytes)
    assert len(result) > 0


def test_pdf_starts_with_pdf_header():
    result = markdown_to_pdf("# John Doe\n")
    assert result[:4] == b"%PDF"


def test_pdf_full_resume():
    result = markdown_to_pdf(SAMPLE_RESUME)
    assert isinstance(result, bytes)
    assert result[:4] == b"%PDF"
    assert len(result) > 1000  # should be a non-trivial file


def test_pdf_empty_string():
    result = markdown_to_pdf("")
    assert isinstance(result, bytes)


def test_pdf_with_inline_markup():
    md = "# John Doe\n\n## Summary\n\n**Bold** and *italic* and `code`.\n"
    result = markdown_to_pdf(md)
    assert result[:4] == b"%PDF"


def test_pdf_with_bullet_list():
    md = "# John\n\n## Skills\n\n- Python\n- Go\n- Rust\n"
    result = markdown_to_pdf(md)
    assert result[:4] == b"%PDF"


def test_pdf_with_numbered_list():
    md = "# John\n\n## Steps\n\n1. First thing\n2. Second thing\n"
    result = markdown_to_pdf(md)
    assert result[:4] == b"%PDF"


def test_pdf_special_characters():
    """XML-special characters must not break the PDF renderer."""
    md = "# John & Jane <Doe>\n\n## Summary\n\nBuilt a 'great' system.\n"
    result = markdown_to_pdf(md)
    assert result[:4] == b"%PDF"


# ── DOCX ──────────────────────────────────────────────────────────────────────

def test_docx_returns_bytes():
    result = markdown_to_docx("# John Doe\n\nEngineer.\n")
    assert isinstance(result, bytes)
    assert len(result) > 0


def test_docx_starts_with_zip_header():
    """DOCX is a ZIP file; must start with PK magic bytes."""
    result = markdown_to_docx("# Jane Smith\n")
    assert result[:2] == b"PK"


def test_docx_full_resume():
    result = markdown_to_docx(SAMPLE_RESUME)
    assert isinstance(result, bytes)
    assert result[:2] == b"PK"
    assert len(result) > 2000


def test_docx_empty_string():
    result = markdown_to_docx("")
    assert isinstance(result, bytes)


def test_docx_with_inline_markup():
    md = "# Jane Doe\n\n## Summary\n\n**Python** expert with *10 years* of `FastAPI`.\n"
    result = markdown_to_docx(md)
    assert result[:2] == b"PK"


def test_docx_readable_by_python_docx():
    """Verify the output is a valid docx that python-docx can open."""
    from io import BytesIO
    from docx import Document

    result = markdown_to_docx(SAMPLE_RESUME)
    doc = Document(BytesIO(result))
    paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
    assert any("Jane Smith" in p for p in paragraphs)
