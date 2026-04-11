"""Filesystem-safe paths for tailored resume markdown."""

from __future__ import annotations

import re
from pathlib import Path

from app.config import Settings


def _slug(s: str, max_len: int = 48) -> str:
    s = s.strip().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    s = re.sub(r"-{2,}", "-", s).strip("-")
    if not s:
        s = "unknown"
    return s[:max_len]


def tailored_resume_path(settings: Settings, company: str, job_id: int, title: str) -> Path:
    """Return absolute path under tailored_dir: <companySlug>_<jobId>_<titleSlug>.md"""
    root = settings.repo_root.resolve()
    base = (root / settings.tailored_dir).resolve()
    name = f"{_slug(company)}_{job_id}_{_slug(title, max_len=40)}.md"
    path = (base / name).resolve()
    path.relative_to(base)
    return path


def ensure_tailored_dir(settings: Settings) -> Path:
    root = settings.repo_root.resolve()
    d = (root / settings.tailored_dir).resolve()
    d.mkdir(parents=True, exist_ok=True)
    return d
