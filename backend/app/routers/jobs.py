from __future__ import annotations

import hashlib
from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Query
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel as _BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.database import get_db
from app.models import Application, Job, JobScore, ResumeVersion, TokenUsage
from app.schemas import (
    JobBulkCreate,
    JobCreate,
    JobListOut,
    JobOut,
    JobScoreOut,
    JobUpdate,
    ResumeVersionOut,
)
from app.services import llm as llm_service
from app.services.llm import get_llm_config
from app.services.paths import ensure_tailored_dir, tailored_resume_path
from app.services.resume_io import read_base_resume_text


class _NoteBody(_BaseModel):
    note: str | None = None


router = APIRouter(prefix="/jobs", tags=["jobs"])


def _jd_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _latest_score(job: Job) -> JobScore | None:
    if not job.scores:
        return None
    return max(job.scores, key=lambda s: (s.computed_at, s.id))


def _latest_tailored(job: Job) -> ResumeVersion | None:
    tailored = [r for r in job.resume_versions if r.kind == "tailored"]
    if not tailored:
        return None
    return max(tailored, key=lambda r: (r.created_at, r.id))


def _job_to_out(job: Job) -> JobOut:
    ls = _latest_score(job)
    lt = _latest_tailored(job)
    notes = job.application.notes if job.application else None
    return JobOut(
        id=job.id,
        source=job.source,
        source_url=job.source_url,
        company=job.company,
        title=job.title,
        location=job.location,
        jd_text=job.jd_text,
        jd_hash=job.jd_hash,
        job_family=job.job_family,
        status=job.status,
        notes=notes,
        created_at=job.created_at,
        updated_at=job.updated_at,
        latest_score=JobScoreOut.model_validate(ls) if ls else None,
        latest_tailored=ResumeVersionOut.model_validate(lt) if lt else None,
    )


@router.post("", response_model=JobOut)
def create_job(payload: JobCreate, db: Session = Depends(get_db)) -> Any:
    job = Job(
        source=payload.source,
        source_url=payload.source_url,
        company=payload.company,
        title=payload.title,
        location=payload.location,
        jd_text=payload.jd_text,
        jd_hash=_jd_hash(payload.jd_text),
        job_family=payload.job_family,
        status="new",
    )
    db.add(job)
    db.flush()
    db.add(Application(job_id=job.id, status="new"))
    new_id = job.id
    db.commit()
    stmt = (
        select(Job)
        .where(Job.id == new_id)
        .options(
            selectinload(Job.scores),
            selectinload(Job.resume_versions),
            selectinload(Job.application),
        )
    )
    loaded = db.scalars(stmt).first()
    assert loaded
    return _job_to_out(loaded)


@router.post("/bulk", response_model=list[JobOut])
def create_jobs_bulk(payload: JobBulkCreate, db: Session = Depends(get_db)) -> Any:
    created_ids: list[int] = []
    for item in payload.jobs:
        job = Job(
            source=item.source,
            source_url=item.source_url,
            company=item.company,
            title=item.title,
            location=item.location,
            jd_text=item.jd_text,
            jd_hash=_jd_hash(item.jd_text),
            job_family=item.job_family,
            status="new",
        )
        db.add(job)
        db.flush()
        db.add(Application(job_id=job.id, status="new"))
        created_ids.append(job.id)
    db.commit()
    stmt = (
        select(Job)
        .where(Job.id.in_(created_ids))
        .options(
            selectinload(Job.scores),
            selectinload(Job.resume_versions),
            selectinload(Job.application),
        )
        .order_by(Job.id)
    )
    jobs = list(db.scalars(stmt).all())
    return [_job_to_out(j) for j in jobs]


@router.get("", response_model=JobListOut)
def list_jobs(
    db: Session = Depends(get_db),
    status: str | None = Query(None),
    tier: int | None = Query(None, ge=1, le=4),
) -> Any:
    stmt = (
        select(Job)
        .options(
            selectinload(Job.scores),
            selectinload(Job.resume_versions),
            selectinload(Job.application),
        )
        .order_by(Job.created_at.desc())
    )
    if status:
        stmt = stmt.where(Job.status == status)
    jobs = list(db.scalars(stmt).all())
    if tier is not None:
        filtered: list[Job] = []
        for job in jobs:
            ls = _latest_score(job)
            if ls and ls.tier == tier:
                filtered.append(job)
        jobs = filtered
    return JobListOut(items=[_job_to_out(j) for j in jobs], total=len(jobs))


@router.post("/{job_id}/score", response_model=JobOut)
def score_job(
    job_id: int, body: _NoteBody = Body(default=_NoteBody()), db: Session = Depends(get_db)
) -> Any:
    settings = get_settings()
    stmt = (
        select(Job)
        .where(Job.id == job_id)
        .options(
            selectinload(Job.scores),
            selectinload(Job.resume_versions),
            selectinload(Job.application),
        )
    )
    job = db.scalars(stmt).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    try:
        llm_cfg = get_llm_config(settings, db)
        base_md = read_base_resume_text(settings, db)
        score_json, model_id, prompt_hash, token_counts = llm_service.score_match(
            llm_cfg,
            base_resume_markdown=base_md,
            job_description=job.jd_text,
            job_title=job.title,
            company=job.company,
            note=body.note,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"LLM provider error: {e!s}") from e
    row = JobScore(
        job_id=job.id,
        tier=int(score_json["tier"]),
        score_json=score_json,
        model_id=model_id,
        prompt_hash=prompt_hash,
    )
    db.add(row)
    db.add(
        TokenUsage(
            job_id=job.id,
            operation="score",
            model_id=model_id,
            prompt_tokens=token_counts.get("prompt_tokens"),
            completion_tokens=token_counts.get("completion_tokens"),
            total_tokens=token_counts.get("total_tokens"),
        )
    )
    job.status = "tiered"
    if job.application:
        job.application.status = "tiered"
    db.commit()
    stmt2 = (
        select(Job)
        .where(Job.id == job_id)
        .options(
            selectinload(Job.scores),
            selectinload(Job.resume_versions),
            selectinload(Job.application),
        )
    )
    job = db.scalars(stmt2).first()
    assert job
    return _job_to_out(job)


@router.post("/{job_id}/tailor", response_model=JobOut)
def tailor_job(
    job_id: int, body: _NoteBody = Body(default=_NoteBody()), db: Session = Depends(get_db)
) -> Any:
    settings = get_settings()
    stmt = (
        select(Job)
        .where(Job.id == job_id)
        .options(
            selectinload(Job.scores),
            selectinload(Job.resume_versions),
            selectinload(Job.application),
        )
    )
    job = db.scalars(stmt).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    ls = _latest_score(job)
    if not ls:
        raise HTTPException(status_code=400, detail="Score the job first (POST /jobs/{id}/score)")
    try:
        llm_cfg = get_llm_config(settings, db)
        base_md = read_base_resume_text(settings, db)
        md, model_id, prompt_hash, token_counts = llm_service.tailor_resume_markdown(
            llm_cfg,
            base_resume_markdown=base_md,
            job_description=job.jd_text,
            job_title=job.title,
            company=job.company,
            tier=ls.tier,
            tier_rationale=str(ls.score_json.get("rationale", "")),
            note=body.note,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"LLM provider error: {e!s}") from e
    ensure_tailored_dir(settings)
    out_path = tailored_resume_path(settings, job.company, job.id, job.title)
    out_path.write_text(md, encoding="utf-8")
    rel = str(out_path.relative_to(settings.repo_root.resolve()))
    rv = ResumeVersion(
        job_id=job.id,
        kind="tailored",
        storage_path=rel,
        content_hash=llm_service.content_hash(md),
        model_id=model_id,
        prompt_hash=prompt_hash,
    )
    db.add(rv)
    db.add(
        TokenUsage(
            job_id=job.id,
            operation="tailor",
            model_id=model_id,
            prompt_tokens=token_counts.get("prompt_tokens"),
            completion_tokens=token_counts.get("completion_tokens"),
            total_tokens=token_counts.get("total_tokens"),
        )
    )
    db.flush()
    job.status = "tailored"
    if job.application:
        job.application.status = "tailored"
        job.application.tailored_resume_id = rv.id
    db.commit()
    stmt2 = (
        select(Job)
        .where(Job.id == job_id)
        .options(
            selectinload(Job.scores),
            selectinload(Job.resume_versions),
            selectinload(Job.application),
        )
    )
    job = db.scalars(stmt2).first()
    assert job
    return _job_to_out(job)


@router.get("/{job_id}/tailored-download")
def download_tailored_resume(job_id: int, db: Session = Depends(get_db)) -> FileResponse:
    stmt = (
        select(Job)
        .where(Job.id == job_id)
        .options(
            selectinload(Job.resume_versions),
            selectinload(Job.application),
            selectinload(Job.scores),
        )
    )
    job = db.scalars(stmt).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    tailored = [r for r in job.resume_versions if r.kind == "tailored"]
    if not tailored:
        raise HTTPException(status_code=404, detail="No tailored resume for this job")
    latest = max(tailored, key=lambda r: (r.created_at, r.id))
    settings = get_settings()
    path = (settings.repo_root / latest.storage_path).resolve()
    root = settings.repo_root.resolve()
    path.relative_to(root)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Tailored file missing on disk")
    return FileResponse(path, media_type="text/markdown; charset=utf-8", filename=path.name)


@router.get("/{job_id}/tailored-pdf")
def download_tailored_pdf(job_id: int, db: Session = Depends(get_db)) -> Response:
    stmt = (
        select(Job)
        .where(Job.id == job_id)
        .options(
            selectinload(Job.resume_versions),
            selectinload(Job.application),
            selectinload(Job.scores),
        )
    )
    job = db.scalars(stmt).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    tailored = [r for r in job.resume_versions if r.kind == "tailored"]
    if not tailored:
        raise HTTPException(status_code=404, detail="No tailored resume for this job")
    latest = max(tailored, key=lambda r: (r.created_at, r.id))
    settings = get_settings()
    md_path = (settings.repo_root / latest.storage_path).resolve()
    root = settings.repo_root.resolve()
    md_path.relative_to(root)  # security: ensure path stays inside repo root
    if not md_path.is_file():
        raise HTTPException(status_code=404, detail="Tailored file missing on disk")
    md_text = md_path.read_text(encoding="utf-8")
    from app.services.pdf_render import markdown_to_pdf

    try:
        pdf_bytes = markdown_to_pdf(md_text)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"PDF generation failed: {exc}") from exc
    filename = md_path.stem + ".pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{job_id}/tailored-docx")
def download_tailored_docx(job_id: int, db: Session = Depends(get_db)) -> Response:
    stmt = (
        select(Job)
        .where(Job.id == job_id)
        .options(
            selectinload(Job.resume_versions),
            selectinload(Job.application),
            selectinload(Job.scores),
        )
    )
    job = db.scalars(stmt).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    tailored = [r for r in job.resume_versions if r.kind == "tailored"]
    if not tailored:
        raise HTTPException(status_code=404, detail="No tailored resume for this job")
    latest = max(tailored, key=lambda r: (r.created_at, r.id))
    settings = get_settings()
    md_path = (settings.repo_root / latest.storage_path).resolve()
    md_path.relative_to(settings.repo_root.resolve())  # security check
    if not md_path.is_file():
        raise HTTPException(status_code=404, detail="Tailored file missing on disk")
    md_text = md_path.read_text(encoding="utf-8")
    from app.services.word_render import markdown_to_docx

    try:
        docx_bytes = markdown_to_docx(md_text)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Word generation failed: {exc}") from exc
    filename = md_path.stem + ".docx"
    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{job_id}", response_model=JobOut)
def get_job(job_id: int, db: Session = Depends(get_db)) -> Any:
    stmt = (
        select(Job)
        .where(Job.id == job_id)
        .options(
            selectinload(Job.scores),
            selectinload(Job.resume_versions),
            selectinload(Job.application),
        )
    )
    job = db.scalars(stmt).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return _job_to_out(job)


@router.patch("/{job_id}", response_model=JobOut)
def update_job(job_id: int, payload: JobUpdate, db: Session = Depends(get_db)) -> Any:
    stmt = (
        select(Job)
        .where(Job.id == job_id)
        .options(
            selectinload(Job.scores),
            selectinload(Job.resume_versions),
            selectinload(Job.application),
        )
    )
    job = db.scalars(stmt).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if payload.status is not None:
        job.status = payload.status
        if job.application:
            job.application.status = payload.status
    if payload.notes is not None and job.application:
        job.application.notes = payload.notes
    db.commit()
    stmt2 = (
        select(Job)
        .where(Job.id == job_id)
        .options(
            selectinload(Job.scores),
            selectinload(Job.resume_versions),
            selectinload(Job.application),
        )
    )
    job = db.scalars(stmt2).first()
    assert job
    return _job_to_out(job)
