from __future__ import annotations

import hashlib
import json
import logging
import re
from typing import Any, Dict, Optional, Tuple

from openai import OpenAI

from app.config import Settings

logger = logging.getLogger(__name__)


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
        "You are an expert technical recruiter for software engineering IC roles. "
        "Given a candidate base resume (Markdown) and a job description, assign tier 1-4: "
        "1 = strongest match, 2 = good match, 3 = partial or stretch match, 4 = weak mismatch. "
        "Do not invent employers, degrees, or skills the candidate does not have. "
        "You MUST respond with a raw JSON object and nothing else. "
        "Start your response with { and end with }. No prose before or after. No markdown fences. "
        "Here is the exact format to follow:\n"
        '{"tier": 2, "rationale": "Brief explanation of the match.", '
        '"gaps": ["Missing skill or experience 1", "Missing skill or experience 2"], '
        '"signals": ["Strong match signal 1", "Strong match signal 2"]}'
    )
    user = (
        f"Job title: {job_title}\nCompany: {company}\n\n"
        f"Job description:\n{job_description}\n\n"
        f"Candidate base resume (Markdown):\n{base_resume_markdown}\n\n"
        "Respond with a JSON object only, starting with { and ending with }."
    )
    prompt_hash = _hash_text(system, user, settings.openai_model)
    logger.info(
        "llm_score_request | model=%s | prompt_hash=%s | jd_chars=%s | resume_chars=%s",
        settings.openai_model,
        prompt_hash[:12],
        len(job_description),
        len(base_resume_markdown),
    )
    client = _openai_client(settings)
    create_kwargs: Dict[str, Any] = {
        "model": settings.openai_model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": 0.2,
    }
    if settings.openai_use_json_object:
        create_kwargs["response_format"] = {"type": "json_object"}
    resp = client.chat.completions.create(**create_kwargs)
    model_id = resp.model or settings.openai_model
    _log_usage("score_match", model_id, resp)
    logger.info("llm_score_response | finish_reason=%s", _finish_reason(resp))
    raw_content = resp.choices[0].message.content or "{}"
    logger.info("llm_score_raw_preview | %s", raw_content[:800].replace("\n", " "))
    # Strip markdown code fences that some local models add despite the prompt
    content = re.sub(r"^```(?:json)?\s*", "", raw_content.strip())
    content = re.sub(r"\s*```$", "", content)
    # Try to extract a JSON object if the model wrapped it in prose
    json_match = re.search(r"\{.*\}", content, re.DOTALL)
    if json_match:
        content = json_match.group(0)
    try:
        data = json.loads(content)
    except (json.JSONDecodeError, ValueError):
        # Fallback: parse the plain-text "key: value" format some local models emit
        logger.warning("llm_score_json_parse_failed — attempting plain-text fallback")
        tier_m = re.search(r"\btier\s*:?\s*([1-4])\b", raw_content, re.IGNORECASE)
        rationale_m = re.search(r"rationale\s*:?\s*(.+?)(?=\bgaps?\b|\bsignals?\b|$)", raw_content, re.IGNORECASE | re.DOTALL)
        gaps = re.findall(r"[-*]\s+(.+)", re.search(r"gaps?\s*:?\s*(.*?)(?=\bsignals?\b|$)", raw_content, re.IGNORECASE | re.DOTALL).group(1) if re.search(r"gaps?\s*:?\s*(.*?)(?=\bsignals?\b|$)", raw_content, re.IGNORECASE | re.DOTALL) else "")
        signals = re.findall(r"[-*]\s+(.+)", re.search(r"signals?\s*:?\s*(.*)", raw_content, re.IGNORECASE | re.DOTALL).group(1) if re.search(r"signals?\s*:?\s*(.*)", raw_content, re.IGNORECASE | re.DOTALL) else "")
        data = {
            "tier": int(tier_m.group(1)) if tier_m else 3,
            "rationale": rationale_m.group(1).strip() if rationale_m else raw_content[:300],
            "gaps": [g.strip() for g in gaps],
            "signals": [s.strip() for s in signals],
        }
    tier = int(data.get("tier", 3))
    if tier < 1:
        tier = 1
    if tier > 4:
        tier = 4
    out: Dict[str, Any] = {
        "tier": tier,
        "rationale": str(data.get("rationale", "")),
        "gaps": list(data.get("gaps") or []),
        "signals": list(data.get("signals") or []),
    }
    raw_preview = content[:800] + ("…" if len(content) > 800 else "")
    logger.info("llm_score_raw_preview | %s", raw_preview.replace("\n", " "))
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
        "You rewrite resumes for software engineering candidates. "
        "Produce a single-page resume in Markdown that is ATS-friendly: "
        "one H1 line for the candidate name only; contact as plain lines; "
        "sections in order: ## Summary, ## Skills, ## Experience, ## Projects (if any), "
        "## Education, ## Honors and Awards (if any). "
        "Use ### Job Title — Company then one line Location | Start – End for each role. "
        "ASCII hyphen bullets only. Do not invent employers, dates, degrees, or skills. "
        "You may reorder bullets, tighten wording, and align keywords with the job description "
        "only when supported by the base resume. "
        "Keep the resume honest and one page when printed (be concise)."
    )
    user = (
        f"Target job title: {job_title}\nCompany: {company}\n"
        f"Match tier (1 best, 4 weakest): {tier}\nNotes: {tier_rationale}\n\n"
        f"Job description:\n{job_description}\n\n"
        f"Base resume Markdown to adapt:\n{base_resume_markdown}\n"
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
