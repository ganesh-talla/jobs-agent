from __future__ import annotations

import datetime as dt
import io
import logging
import re
from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.deps import verify_optional_api_token
from app.models import UploadedResume

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/resume", tags=["resume"])


def _extract_pdf_text(content: bytes) -> str:
    """Extract plain text from PDF bytes using pypdf (pure Python, no system deps)."""
    try:
        from pypdf import PdfReader
    except ImportError as e:
        raise RuntimeError("pypdf is not installed. Run: pip install pypdf") from e

    reader = PdfReader(io.BytesIO(content))
    pages: list[str] = []
    for page in reader.pages:
        text = page.extract_text() or ""
        if text.strip():
            pages.append(text.strip())
    return "\n\n".join(pages).strip()


@router.post("/upload")
async def upload_resume(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> Any:
    settings = get_settings()

    if not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are accepted.")

    content = await file.read()
    if len(content) > 10 * 1024 * 1024:  # 10 MB guard
        raise HTTPException(status_code=400, detail="PDF must be under 10 MB.")

    # Extract text
    try:
        extracted = _extract_pdf_text(content)
    except Exception as exc:
        logger.exception("PDF text extraction failed")
        raise HTTPException(status_code=400, detail=f"Could not parse PDF: {exc}") from exc

    if not extracted:
        raise HTTPException(
            status_code=400,
            detail=(
                "No text could be extracted from this PDF. "
                "It may be a scanned image — please use a text-based PDF."
            ),
        )

    # Save PDF to data/resumes/
    resumes_dir = settings.repo_root / "data" / "resumes"
    resumes_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^\w.\-]", "_", file.filename or "resume.pdf")
    out_path = resumes_dir / safe_name
    out_path.write_bytes(content)

    rel_path = str(out_path.relative_to(settings.repo_root.resolve()))
    now = dt.datetime.utcnow()

    # Upsert single row (id=1)
    row = db.scalars(select(UploadedResume).where(UploadedResume.id == 1)).first()
    if row:
        row.filename = file.filename or safe_name
        row.storage_path = rel_path
        row.extracted_text = extracted
        row.char_count = len(extracted)
        row.uploaded_at = now
    else:
        row = UploadedResume(
            id=1,
            filename=file.filename or safe_name,
            storage_path=rel_path,
            extracted_text=extracted,
            char_count=len(extracted),
            uploaded_at=now,
        )
        db.add(row)

    db.commit()
    logger.info(
        "resume_uploaded | filename=%s | chars=%s | path=%s",
        file.filename, len(extracted), rel_path,
    )
    logger.debug("resume_extracted_text | filename=%s |\n%s", file.filename, extracted)

    return {
        "uploaded": True,
        "filename": file.filename,
        "char_count": len(extracted),
        "uploaded_at": now.isoformat(),
        "preview": extracted[:400],
    }


@router.get("")
def get_resume(db: Session = Depends(get_db)) -> Any:
    row = db.scalars(select(UploadedResume).where(UploadedResume.id == 1)).first()
    if not row:
        return {"uploaded": False}
    return {
        "uploaded": True,
        "filename": row.filename,
        "char_count": row.char_count,
        "uploaded_at": row.uploaded_at.isoformat(),
        "preview": row.extracted_text[:400],
    }
