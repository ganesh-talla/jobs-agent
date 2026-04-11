from pathlib import Path
from typing import Optional

from app.config import Settings, get_settings


def read_base_resume_text(settings: Optional[Settings] = None) -> str:
    s = settings or get_settings()
    path = (s.repo_root / s.base_resume_path).resolve()
    root = s.repo_root.resolve()
    if root not in path.parents and path != root:
        raise ValueError("Base resume path escapes repo root")
    if not path.is_file():
        raise FileNotFoundError(f"Base resume not found: {path}")
    return path.read_text(encoding="utf-8")
