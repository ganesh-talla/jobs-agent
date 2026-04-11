from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, Field


class JobCreate(BaseModel):
    company: str = Field(..., min_length=1, max_length=512)
    title: str = Field(..., min_length=1, max_length=512)
    jd_text: str = Field(..., min_length=1)
    source_url: str | None = Field(None, max_length=2048)
    location: str | None = Field(None, max_length=512)
    source: str = Field(default="manual", max_length=64)
    job_family: str = Field(default="software", max_length=64)


class JobBulkCreate(BaseModel):
    jobs: list[JobCreate]


class JobUpdate(BaseModel):
    status: str | None = Field(None, max_length=32)
    notes: str | None = None


class JobScoreOut(BaseModel):
    id: int
    tier: int
    score_json: dict
    model_id: str | None
    prompt_hash: str | None
    computed_at: dt.datetime

    model_config = {"from_attributes": True}


class ResumeVersionOut(BaseModel):
    id: int
    kind: str
    storage_path: str
    content_hash: str
    model_id: str | None
    prompt_hash: str | None
    created_at: dt.datetime

    model_config = {"from_attributes": True}


class JobOut(BaseModel):
    id: int
    source: str
    source_url: str | None
    company: str
    title: str
    location: str | None
    jd_text: str
    jd_hash: str
    job_family: str
    status: str
    notes: str | None = None
    created_at: dt.datetime
    updated_at: dt.datetime
    latest_score: JobScoreOut | None = None
    latest_tailored: ResumeVersionOut | None = None

    model_config = {"from_attributes": True}


class JobListOut(BaseModel):
    items: list[JobOut]
    total: int
