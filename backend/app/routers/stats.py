from __future__ import annotations

import datetime as dt
from collections import defaultdict
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import TokenUsage

router = APIRouter(prefix="/stats", tags=["stats"])


class UsageSummary(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    calls: int


class DayUsage(BaseModel):
    date: str
    total_tokens: int
    prompt_tokens: int
    completion_tokens: int
    calls: int


class StatsOut(BaseModel):
    total: UsageSummary
    today: UsageSummary
    by_day: list[DayUsage]  # last 14 days, ascending
    by_operation: dict[str, UsageSummary]
    by_model: dict[str, UsageSummary]


def _summarise(rows: list[Any]) -> UsageSummary:
    return UsageSummary(
        prompt_tokens=sum(r.prompt_tokens or 0 for r in rows),
        completion_tokens=sum(r.completion_tokens or 0 for r in rows),
        total_tokens=sum(r.total_tokens or 0 for r in rows),
        calls=len(rows),
    )


@router.get("", response_model=StatsOut)
def get_stats(db: Session = Depends(get_db)) -> Any:
    all_rows = list(db.scalars(select(TokenUsage).order_by(TokenUsage.created_at)).all())

    now_utc = dt.datetime.now(dt.UTC).replace(tzinfo=None)
    today_utc = now_utc.date()
    today_rows = [r for r in all_rows if r.created_at.date() == today_utc]

    # Per-day buckets for last 14 days
    cutoff = now_utc - dt.timedelta(days=13)
    recent = [r for r in all_rows if r.created_at >= cutoff]
    by_day_map: dict[str, list] = defaultdict(list)
    for r in recent:
        by_day_map[r.created_at.date().isoformat()].append(r)

    by_day: list[DayUsage] = []
    for i in range(14):
        d = (now_utc - dt.timedelta(days=13 - i)).date().isoformat()
        rows = by_day_map.get(d, [])
        by_day.append(
            DayUsage(
                date=d,
                total_tokens=sum(r.total_tokens or 0 for r in rows),
                prompt_tokens=sum(r.prompt_tokens or 0 for r in rows),
                completion_tokens=sum(r.completion_tokens or 0 for r in rows),
                calls=len(rows),
            )
        )

    # By operation
    by_op_map: dict[str, list] = defaultdict(list)
    for r in all_rows:
        by_op_map[r.operation].append(r)
    by_operation = {op: _summarise(rows) for op, rows in by_op_map.items()}

    # By model
    by_model_map: dict[str, list] = defaultdict(list)
    for r in all_rows:
        key = r.model_id or "unknown"
        by_model_map[key].append(r)
    by_model = {m: _summarise(rows) for m, rows in by_model_map.items()}

    return StatsOut(
        total=_summarise(all_rows),
        today=_summarise(today_rows),
        by_day=by_day,
        by_operation=by_operation,
        by_model=by_model,
    )
