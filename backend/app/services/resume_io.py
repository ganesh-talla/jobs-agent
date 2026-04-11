from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from app.config import Settings, get_settings


def read_base_resume_text(settings: Optional[Settings] = None, db: Any = None) -> str:
    """Return the active base resume text.

    Priority:
    1. Row id=1 in ``uploaded_resumes`` (user-uploaded PDF, text already extracted).
    2. ``BASE_RESUME_PATH`` file on disk (default sample resume).
    """
    if db is not None:
        try:
            from sqlalchemy import select
            from app.models import UploadedResume
            row = db.scalars(select(UploadedResume).where(UploadedResume.id == 1)).first()
            if row and row.extracted_text:
                return row.extracted_text
        except Exception:
            pass  # fall through to file-based fallback

    s = settings or get_settings()
    path = (s.repo_root / s.base_resume_path).resolve()
    root = s.repo_root.resolve()
    if root not in path.parents and path != root:
        raise ValueError("Base resume path escapes repo root")
    if not path.is_file():
        raise FileNotFoundError(f"Base resume not found: {path}")
    return path.read_text(encoding="utf-8")
