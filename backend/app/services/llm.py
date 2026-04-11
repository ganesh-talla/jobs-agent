from __future__ import annotations

import hashlib
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

import instructor
from openai import OpenAI
from pydantic import BaseModel, Field

from app.config import Settings

logger = logging.getLogger(__name__)


class ScoreResult(BaseModel):
    tier: int = Field(..., ge=1, le=4, description="Match tier: 1=strongest, 4=weakest")
    rationale: str
    gaps: List[str] = Field(default_factory=list)
    signals: List[str] = Field(default_factory=list)


def _require_llm_settings(settings: Settings) -> None:
    if settings.openai_base_url:
        return
    if not settings.openai_api_key:
        raise ValueError(
            "OPENAI_API_KEY is not set. For local OpenAI-compatible servers, set OPENAI_BASE_URL "
            "(and use OPENAI_API_KEY=not-needed or any placeholder if your server ignores it)."
        )


def _openai_client(settings: Settings) -> OpenAI:
    """OpenAI cloud or any OpenAI-compatible HTTP API (Ollama / LM Studio / vLLM)."""
    key = settings.openai_api_key or "not-needed"
    base = (settings.openai_base_url or "").strip().rstrip("/")
    if base:
        return OpenAI(api_key=key, base_url=base)
    return OpenAI(api_key=key)


def _log_usage(operation: str, model: str, resp: object) -> None:
    usage = getattr(resp, "usage", None)
    if usage is None:
        logger.info("openai_usage | op=%s | model=%s | tokens=unknown", operation, model)
        return
    pt = getattr(usage, "prompt_tokens", None)
    ct = getattr(usage, "completion_tokens", None)
    tt = getattr(usage, "total_tokens", None)
    logger.info(
        "openai_usage | op=%s | model=%s | prompt_tokens=%s | completion_tokens=%s | total_tokens=%s",
        operation,
        model,
        pt,
        ct,
        tt,
    )


def _finish_reason(resp: object) -> Optional[str]:
    choices = getattr(resp, "choices", None) or []
    if not choices:
        return None
    return getattr(choices[0], "finish_reason", None)


def _hash_text(*parts: str) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(p.encode("utf-8"))
        h.update(b"\n")
    return h.hexdigest()


def score_match(
    settings: Settings,
    *,
    base_resume_markdown: str,
    job_description: str,
    job_title: str,
    company: str,
) -> Tuple[Dict[str, Any], str, str]:
    """Return (score_json, model_id, prompt_hash)."""
    _require_llm_settings(settings)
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
    prompt_hash = _hash_text(system, user, settings.openai_model)
    logger.info(
        "llm_score_request | model=%s | prompt_hash=%s | jd_chars=%s | resume_chars=%s",
        settings.openai_model,
        prompt_hash[:12],
        len(job_description),
        len(base_resume_markdown),
    )
    client = instructor.from_openai(_openai_client(settings))
    result, resp = client.chat.completions.create_with_completion(
        model=settings.openai_model,
        response_model=ScoreResult,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=0.2,
    )
    model_id = resp.model or settings.openai_model
    _log_usage("score_match", model_id, resp)
    logger.info("llm_score_response | finish_reason=%s", _finish_reason(resp))
    out: Dict[str, Any] = {
        "tier": result.tier,
        "rationale": result.rationale,
        "gaps": result.gaps,
        "signals": result.signals,
    }
    logger.info("llm_score_parsed | tier=%s | gaps_count=%s", out["tier"], len(out["gaps"]))
    return out, model_id, prompt_hash


def tailor_resume_markdown(
    settings: Settings,
    *,
    base_resume_markdown: str,
    job_description: str,
    job_title: str,
    company: str,
    tier: int,
    tier_rationale: str,
) -> Tuple[str, str, str]:
    """Return (markdown, model_id, prompt_hash)."""
    _require_llm_settings(settings)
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
    prompt_hash = _hash_text(system, user, settings.openai_model, "tailor")
    logger.info(
        "llm_tailor_request | model=%s | prompt_hash=%s | tier=%s | jd_chars=%s | resume_chars=%s",
        settings.openai_model,
        prompt_hash[:12],
        tier,
        len(job_description),
        len(base_resume_markdown),
    )
    client = _openai_client(settings)
    resp = client.chat.completions.create(
        model=settings.openai_model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=0.3,
    )
    model_id = resp.model or settings.openai_model
    _log_usage("tailor_resume", model_id, resp)
    logger.info("llm_tailor_response | finish_reason=%s", _finish_reason(resp))
    text = (resp.choices[0].message.content or "").strip()
    text = re.sub(r"^```(?:markdown)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    preview = text[:500].replace("\n", " ")
    if len(text) > 500:
        preview += "…"
    logger.info("llm_tailor_output | chars=%s | preview=%s", len(text), preview)
    return text, model_id, prompt_hash


def content_hash(markdown: str) -> str:
    return hashlib.sha256(markdown.encode("utf-8")).hexdigest()
