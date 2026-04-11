from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass
from typing import Any

import instructor
from openai import OpenAI
from pydantic import BaseModel, Field

from app.config import Settings

logger = logging.getLogger(__name__)


@dataclass
class LLMConfig:
    provider: str  # "openai" | "anthropic" | "ollama"
    api_key: str
    base_url: str | None
    model: str


class ScoreResult(BaseModel):
    tier: int = Field(..., ge=1, le=4, description="Match tier: 1=strongest, 4=weakest")
    rationale: str
    gaps: list[str] = Field(default_factory=list)
    signals: list[str] = Field(default_factory=list)


# ── Config helpers ────────────────────────────────────────────────────────────


def llm_config_from_settings(settings: Settings) -> LLMConfig:
    """Build LLMConfig from .env settings (fallback when no DB row exists)."""
    if settings.openai_base_url:
        return LLMConfig(
            provider="ollama",
            api_key=settings.openai_api_key or "not-needed",
            base_url=settings.openai_base_url,
            model=settings.openai_model,
        )
    return LLMConfig(
        provider="openai",
        api_key=settings.openai_api_key or "",
        base_url=None,
        model=settings.openai_model,
    )


def get_llm_config(settings: Settings, db: Any) -> LLMConfig:
    """Return DB config (row id=1) if present, else fall back to .env settings."""
    from sqlalchemy import select

    from app.models import ModelConfig

    row = db.scalars(select(ModelConfig).where(ModelConfig.id == 1)).first()
    if row and row.provider:
        return LLMConfig(
            provider=row.provider,
            api_key=row.api_key or "",
            base_url=row.base_url,
            model=row.model_name,
        )
    return llm_config_from_settings(settings)


# ── Client builders ───────────────────────────────────────────────────────────


def _openai_raw(config: LLMConfig) -> OpenAI:
    key = config.api_key or "not-needed"
    base = (config.base_url or "").strip().rstrip("/")
    if base:
        return OpenAI(api_key=key, base_url=base)
    return OpenAI(api_key=key)


# ── Token extraction ──────────────────────────────────────────────────────────


def _extract_tokens(resp: object, provider: str) -> dict[str, int | None]:
    usage = getattr(resp, "usage", None)
    if usage is None:
        return {"prompt_tokens": None, "completion_tokens": None, "total_tokens": None}
    if provider == "anthropic":
        pt = getattr(usage, "input_tokens", None)
        ct = getattr(usage, "output_tokens", None)
    else:
        pt = getattr(usage, "prompt_tokens", None)
        ct = getattr(usage, "completion_tokens", None)
    tt = (pt or 0) + (ct or 0) if (pt is not None or ct is not None) else None
    return {"prompt_tokens": pt, "completion_tokens": ct, "total_tokens": tt}


def _log_usage(operation: str, model: str, tokens: dict[str, int | None]) -> None:
    logger.info(
        "llm_usage | op=%s | model=%s | prompt_tokens=%s | completion_tokens=%s | total_tokens=%s",
        operation,
        model,
        tokens["prompt_tokens"],
        tokens["completion_tokens"],
        tokens["total_tokens"],
    )


# ── Misc ──────────────────────────────────────────────────────────────────────


def _hash_text(*parts: str) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(p.encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()


def _finish_reason(resp: object) -> str | None:
    choices = getattr(resp, "choices", None) or []
    if not choices:
        return None
    return getattr(choices[0], "finish_reason", None)


def _validate_config(config: LLMConfig) -> None:
    if config.provider in ("openai", "anthropic") and not config.api_key:
        raise ValueError(
            f"API key is not set for provider '{config.provider}'. Configure it in the Dashboard."
        )


# ── LLM calls ─────────────────────────────────────────────────────────────────


def score_match(
    config: LLMConfig,
    *,
    base_resume_markdown: str,
    job_description: str,
    job_title: str,
    company: str,
    note: str | None = None,
) -> tuple[dict[str, Any], str, str, dict[str, int | None]]:
    """Return (score_json, model_id, prompt_hash, token_counts)."""
    _validate_config(config)

    system = (
        "Expert technical recruiter for software engineering IC roles. "
        "Tier 1–4: 1=strongest match, 2=good, 3=partial/stretch, 4=weak mismatch. "
        "Only use skills and experience present in the resume."
    )
    user = (
        f"Job: {job_title} at {company}\n\n"
        f"Job description:\n{job_description}\n\n"
        f"Resume:\n{base_resume_markdown}"
    )
    if note:
        user += f"\n\nAdditional evaluation focus requested by the candidate:\n{note}"
    prompt_hash = _hash_text(system, user, config.model, config.provider)
    logger.info(
        "llm_score_request | provider=%s | model=%s | prompt_hash=%s | jd_chars=%s | resume_chars=%s",
        config.provider,
        config.model,
        prompt_hash[:12],
        len(job_description),
        len(base_resume_markdown),
    )

    if config.provider == "anthropic":
        import anthropic as anthropic_sdk

        raw = anthropic_sdk.Anthropic(api_key=config.api_key)
        client = instructor.from_anthropic(raw)
        result, resp = client.messages.create_with_completion(
            model=config.model,
            max_tokens=1024,
            response_model=ScoreResult,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        model_id = config.model
    else:
        # Ollama / local models: use JSON mode — tool-calling is not reliably supported.
        # Cloud OpenAI: tool-calling mode (default) gives better structured output.
        mode = instructor.Mode.JSON if config.provider == "ollama" else instructor.Mode.TOOLS
        client = instructor.from_openai(_openai_raw(config), mode=mode)
        result, resp = client.chat.completions.create_with_completion(
            model=config.model,
            response_model=ScoreResult,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=0.2,
        )
        model_id = getattr(resp, "model", None) or config.model

    tokens = _extract_tokens(resp, config.provider)
    _log_usage("score_match", model_id, tokens)
    logger.info("llm_score_parsed | tier=%s | gaps_count=%s", result.tier, len(result.gaps))
    return (
        {
            "tier": result.tier,
            "rationale": result.rationale,
            "gaps": result.gaps,
            "signals": result.signals,
        },
        model_id,
        prompt_hash,
        tokens,
    )


def tailor_resume_markdown(
    config: LLMConfig,
    *,
    base_resume_markdown: str,
    job_description: str,
    job_title: str,
    company: str,
    tier: int,
    tier_rationale: str,
    note: str | None = None,
) -> tuple[str, str, str, dict[str, int | None]]:
    """Return (markdown, model_id, prompt_hash, token_counts)."""
    _validate_config(config)

    system = (
        "Rewrite the resume for a software engineering candidate. "
        "Single-page ATS-friendly Markdown, 400–600 words total. "
        "H1 name only; contact as plain lines; "
        "sections: ## Summary, ## Skills, ## Experience, ## Projects, ## Education, ## Honors and Awards. "
        "Each role: ### Title — Company then Location | Start–End. ASCII hyphen bullets. "
        "Every bullet must be action-oriented: lead with a strong verb and quantify impact where possible "
        "(e.g. 'Reduced p99 latency 40% by migrating batch jobs to Kafka streams'). "
        "Align keywords to the JD; never invent employers, dates, degrees, or skills."
    )
    user = (
        f"Target: {job_title} at {company} (tier {tier} match)\n"
        f"Notes: {tier_rationale}\n\n"
        f"Job description:\n{job_description}\n\n"
        f"Base resume:\n{base_resume_markdown}"
    )
    if note:
        user += f"\n\nRevision instructions from the candidate:\n{note}"
    prompt_hash = _hash_text(system, user, config.model, config.provider, "tailor")
    logger.info(
        "llm_tailor_request | provider=%s | model=%s | prompt_hash=%s | tier=%s | jd_chars=%s | resume_chars=%s",
        config.provider,
        config.model,
        prompt_hash[:12],
        tier,
        len(job_description),
        len(base_resume_markdown),
    )

    if config.provider == "anthropic":
        import anthropic as anthropic_sdk

        raw = anthropic_sdk.Anthropic(api_key=config.api_key)
        resp = raw.messages.create(
            model=config.model,
            max_tokens=4096,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        model_id = config.model
        text = (resp.content[0].text if resp.content else "").strip()
    else:
        raw_client = _openai_raw(config)
        resp = raw_client.chat.completions.create(
            model=config.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=0.3,
        )
        model_id = getattr(resp, "model", None) or config.model
        text = (resp.choices[0].message.content or "").strip()

    tokens = _extract_tokens(resp, config.provider)
    _log_usage("tailor_resume", model_id, tokens)
    text = re.sub(r"^```(?:markdown)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    preview = text[:500].replace("\n", " ")
    if len(text) > 500:
        preview += "…"
    logger.info("llm_tailor_output | chars=%s | preview=%s", len(text), preview)
    return text, model_id, prompt_hash, tokens


def content_hash(markdown: str) -> str:
    return hashlib.sha256(markdown.encode("utf-8")).hexdigest()
