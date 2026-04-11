from __future__ import annotations

from fastapi import Header, HTTPException

from app.config import get_settings


def verify_optional_api_token(authorization: str | None = Header(None)) -> None:
    settings = get_settings()
    if not settings.api_token:
        return
    expected = f"Bearer {settings.api_token}"
    if (authorization or "").strip() != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing API token")
