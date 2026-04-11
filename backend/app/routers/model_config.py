from __future__ import annotations

import datetime as dt
from typing import Any, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import ModelConfig
from app.services.llm import LLMConfig, get_llm_config

router = APIRouter(prefix="/model-config", tags=["model-config"])

PROVIDER_DEFAULTS = {
    "openai":    "gpt-4o-mini",
    "anthropic": "claude-3-5-haiku-20241022",
    "ollama":    "gemma4:e2b",
}


class ModelConfigOut(BaseModel):
    provider: str
    api_key_set: bool
    api_key_preview: Optional[str]   # first 8 chars + "…" if set
    base_url: Optional[str]
    model_name: str
    updated_at: Optional[dt.datetime]
    source: str   # "db" | "env"


class ModelConfigIn(BaseModel):
    provider: str
    api_key: Optional[str] = None
    base_url: Optional[str] = None
    model_name: Optional[str] = None


def _mask(key: Optional[str]) -> Optional[str]:
    if not key:
        return None
    return key[:8] + "…" if len(key) > 8 else key


@router.get("", response_model=ModelConfigOut)
def get_model_config(db: Session = Depends(get_db)) -> Any:
    settings = get_settings()
    row = db.scalars(select(ModelConfig).where(ModelConfig.id == 1)).first()

    if row:
        return ModelConfigOut(
            provider=row.provider,
            api_key_set=bool(row.api_key),
            api_key_preview=_mask(row.api_key),
            base_url=row.base_url,
            model_name=row.model_name,
            updated_at=row.updated_at,
            source="db",
        )

    # Return effective .env config so the UI can show current state
    cfg = get_llm_config(settings, db)
    return ModelConfigOut(
        provider=cfg.provider,
        api_key_set=bool(cfg.api_key),
        api_key_preview=_mask(cfg.api_key),
        base_url=cfg.base_url,
        model_name=cfg.model,
        updated_at=None,
        source="env",
    )


@router.post("", response_model=ModelConfigOut)
def save_model_config(payload: ModelConfigIn, db: Session = Depends(get_db)) -> Any:
    if payload.provider not in ("openai", "anthropic", "ollama"):
        from fastapi import HTTPException
        raise HTTPException(status_code=400, detail="provider must be openai, anthropic, or ollama")

    model_name = payload.model_name or PROVIDER_DEFAULTS.get(payload.provider, "gpt-4o-mini")

    row = db.scalars(select(ModelConfig).where(ModelConfig.id == 1)).first()
    if row:
        row.provider = payload.provider
        if payload.api_key is not None:
            row.api_key = payload.api_key or None
        row.base_url = payload.base_url or None
        row.model_name = model_name
    else:
        row = ModelConfig(
            id=1,
            provider=payload.provider,
            api_key=payload.api_key or None,
            base_url=payload.base_url or None,
            model_name=model_name,
        )
        db.add(row)

    db.commit()
    db.refresh(row)

    return ModelConfigOut(
        provider=row.provider,
        api_key_set=bool(row.api_key),
        api_key_preview=_mask(row.api_key),
        base_url=row.base_url,
        model_name=row.model_name,
        updated_at=row.updated_at,
        source="db",
    )
