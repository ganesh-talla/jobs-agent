from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Dict, Tuple

from openai import OpenAI

from app.config import Settings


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
    if not settings.openai_api_key:
        raise ValueError("OPENAI_API_KEY is not set")
    system = (
        "You are an expert technical recruiter for software engineering IC roles. "
        "Given a candidate base resume (Markdown) and a job description, assign tier 1-4: "
        "1 = strongest match, 2 = good match, 3 = partial or stretch match, 4 = weak mismatch. "
        "Do not invent employers, degrees, or skills the candidate does not have. "
        "Output strict JSON with keys: tier (integer 1-4), rationale (string), gaps (array of strings), "
        "signals (array of strings, optional match signals)."
    )
    user = (
        f"Job title: {job_title}\nCompany: {company}\n\n"
        f"Job description:\n{job_description}\n\n"
        f"Candidate base resume (Markdown):\n{base_resume_markdown}\n"
    )
    prompt_hash = _hash_text(system, user, settings.openai_model)
    client = OpenAI(api_key=settings.openai_api_key)
    resp = client.chat.completions.create(
        model=settings.openai_model,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=0.2,
    )
    content = resp.choices[0].message.content or "{}"
    data = json.loads(content)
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
    model_id = resp.model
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
    if not settings.openai_api_key:
        raise ValueError("OPENAI_API_KEY is not set")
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
    client = OpenAI(api_key=settings.openai_api_key)
    resp = client.chat.completions.create(
        model=settings.openai_model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=0.3,
    )
    text = (resp.choices[0].message.content or "").strip()
    text = re.sub(r"^```(?:markdown)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text, resp.model, prompt_hash


def content_hash(markdown: str) -> str:
    return hashlib.sha256(markdown.encode("utf-8")).hexdigest()
