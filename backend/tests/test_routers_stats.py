"""Tests for /api/stats endpoint."""

from __future__ import annotations

import datetime as dt

from app.models import TokenUsage


def _add_usage(
    db_session,
    operation="score",
    model_id="gpt-4o-mini",
    prompt=100,
    completion=50,
    created_at=None,
):
    row = TokenUsage(
        job_id=None,
        operation=operation,
        model_id=model_id,
        prompt_tokens=prompt,
        completion_tokens=completion,
        total_tokens=prompt + completion,
    )
    if created_at:
        row.created_at = created_at
    db_session.add(row)
    db_session.commit()
    return row


def test_stats_empty(client):
    resp = client.get("/api/stats")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total"]["calls"] == 0
    assert data["total"]["total_tokens"] == 0
    assert data["today"]["calls"] == 0
    assert len(data["by_day"]) == 14
    assert data["by_operation"] == {}
    assert data["by_model"] == {}


def test_stats_total_aggregation(client, db_session):
    _add_usage(db_session, operation="score", model_id="gpt-4o-mini", prompt=100, completion=50)
    _add_usage(db_session, operation="tailor", model_id="gpt-4o-mini", prompt=200, completion=300)

    resp = client.get("/api/stats")
    data = resp.json()
    assert data["total"]["calls"] == 2
    assert data["total"]["prompt_tokens"] == 300
    assert data["total"]["completion_tokens"] == 350
    assert data["total"]["total_tokens"] == 650


def test_stats_today_count(client, db_session):
    _add_usage(db_session)
    resp = client.get("/api/stats")
    data = resp.json()
    assert data["today"]["calls"] == 1


def test_stats_excludes_old_from_today(client, db_session):
    old_date = dt.datetime.now(dt.UTC).replace(tzinfo=None) - dt.timedelta(days=5)
    _add_usage(db_session, created_at=old_date)

    resp = client.get("/api/stats")
    data = resp.json()
    assert data["today"]["calls"] == 0
    assert data["total"]["calls"] == 1


def test_stats_by_operation(client, db_session):
    _add_usage(db_session, operation="score")
    _add_usage(db_session, operation="score")
    _add_usage(db_session, operation="tailor")

    resp = client.get("/api/stats")
    data = resp.json()
    assert data["by_operation"]["score"]["calls"] == 2
    assert data["by_operation"]["tailor"]["calls"] == 1


def test_stats_by_model(client, db_session):
    _add_usage(db_session, model_id="gpt-4o-mini")
    _add_usage(db_session, model_id="claude-3-5-haiku-20241022")
    _add_usage(db_session, model_id="gpt-4o-mini")

    resp = client.get("/api/stats")
    data = resp.json()
    assert data["by_model"]["gpt-4o-mini"]["calls"] == 2
    assert data["by_model"]["claude-3-5-haiku-20241022"]["calls"] == 1


def test_stats_by_day_contains_14_days(client, db_session):
    _add_usage(db_session)
    resp = client.get("/api/stats")
    data = resp.json()
    assert len(data["by_day"]) == 14
    # Today's bucket should have a call
    today = dt.datetime.now(dt.UTC).date().isoformat()
    today_bucket = next(d for d in data["by_day"] if d["date"] == today)
    assert today_bucket["calls"] == 1
