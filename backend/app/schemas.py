import datetime as dt
from typing import Any, List, Optional

from pydantic import BaseModel, Field


class JobCreate(BaseModel):
    company: str = Field(..., min_length=1, max_length=512)
    title: str = Field(..., min_length=1, max_length=512)
    jd_text: str = Field(..., min_length=1)
    source_url: Optional[str] = Field(None, max_length=2048)
    location: Optional[str] = Field(None, max_length=512)
    source: str = Field(default="manual", max_length=64)
    job_family: str = Field(default="software", max_length=64)


class JobBulkCreate(BaseModel):
    jobs: List[JobCreate]


class JobUpdate(BaseModel):
    status: Optional[str] = Field(None, max_length=32)
    notes: Optional[str] = None


class JobScoreOut(BaseModel):
    id: int
    tier: int
    score_json: dict
    model_id: Optional[str]
    prompt_hash: Optional[str]
    computed_at: dt.datetime

    model_config = {"from_attributes": True}


class ResumeVersionOut(BaseModel):
    id: int
    kind: str
    storage_path: str
    content_hash: str
    model_id: Optional[str]
    prompt_hash: Optional[str]
    created_at: dt.datetime

    model_config = {"from_attributes": True}


class JobOut(BaseModel):
    id: int
    source: str
    source_url: Optional[str]
    company: str
    title: str
    location: Optional[str]
    jd_text: str
    jd_hash: str
    job_family: str
    status: str
    notes: Optional[str] = None
    created_at: dt.datetime
    updated_at: dt.datetime
    latest_score: Optional[JobScoreOut] = None
    latest_tailored: Optional[ResumeVersionOut] = None

    model_config = {"from_attributes": True}


class JobListOut(BaseModel):
    items: List[JobOut]
    total: int
