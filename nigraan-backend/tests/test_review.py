"""The manager's review and the AI's record — F6, B6 and B9.

The heatmap, trends and patrol planning count incidents a person verified,
checked against the database; patrol planning carries counts and recency and
no score; the model review reports what the estate records and says in words
what it cannot report yet, quoting SRS §9.1's matching rule exactly.
"""

from __future__ import annotations

import os

import httpx
import pytest
from sqlalchemy import text

from app.analytics.review import EVENT_RULE
from app.core.config import settings
from tests import signin

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")


def _reachable() -> bool:
    try:
        return httpx.get(E2E_URL.replace("/api/v1", "/health"), timeout=2.0).status_code == 200
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _reachable(), reason=f"no stack at {E2E_URL}")


def _get(path: str, who: str = "manager", **params):
    return httpx.get(
        f"{E2E_URL}{path}",
        params=params,
        headers={"Authorization": f"Bearer {signin.token(who)}"},
        timeout=60,
    )


async def _scalar(sql: str) -> int:
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    engine = create_async_engine(
        settings.OWNER_DATABASE_URL or settings.DATABASE_URL, poolclass=NullPool
    )
    try:
        async with engine.begin() as conn:
            return (await conn.execute(text(sql))).scalar_one()
    finally:
        await engine.dispose()


async def test_the_heatmap_counts_verified_incidents_in_the_window():
    body = _get("/analytics/heatmap", days=30).json()
    expected = await _scalar(
        "SELECT count(*) FROM incidents WHERE status IN"
        " ('VERIFIED','DISPATCHED','ACKNOWLEDGED','ON_SCENE','RESOLVED')"
        " AND detection_time >= now() - interval '30 days'"
    )
    # A moment apart: one incident may be verified between the two reads.
    assert abs(body["total"] - expected) <= 1
    assert body["points"] == sorted(body["points"], key=lambda p: -p["count"])


async def test_trends_add_up_to_the_heatmap_and_name_their_peaks():
    heat = _get("/analytics/heatmap", days=30).json()
    trends = _get("/analytics/trends", days=30).json()
    assert len(trends["by_hour"]) == 24 and len(trends["by_weekday"]) == 7
    assert abs(sum(trends["by_hour"]) - heat["total"]) <= 1
    if trends["total"]:
        assert trends["by_hour"][trends["peak_hour"]] == max(trends["by_hour"])


def test_patrol_planning_is_counts_and_recency_with_no_score():
    body = _get("/analytics/patrol", days=30).json()
    assert len(body["places"]) <= 6
    assert all(set(p) == {"name", "kind", "count", "last_seen"} for p in body["places"])
    counts = [p["count"] for p in body["places"]]
    assert counts == sorted(counts, reverse=True)


def test_the_model_review_reports_what_exists_and_says_what_does_not():
    body = _get("/analytics/model-review", days=30).json()
    assert body["event_rule"] == EVENT_RULE
    assert "±5-second tolerance" in body["event_rule"]
    assert "No evaluation run is recorded" in body["evaluation"]
    assert body["shadow"]["target_per_shift"] == 2.0
    for day in body["dismissals"]:
        assert day["flagged"] == (day["raised"] > 0 and day["dismissed"] / day["raised"] > 0.30)


def test_an_operator_does_not_see_the_review():
    assert _get("/analytics/heatmap", who="operator", days=30).status_code == 403


async def test_the_summary_counts_what_the_database_holds_and_medians_from_the_log():
    body = _get("/analytics/summary", days=30).json()
    now = body["current"]
    raised = await _scalar(
        "SELECT count(*) FROM incidents WHERE detection_time >= now() - interval '30 days'"
    )
    dismissed = await _scalar(
        "SELECT count(*) FROM incidents WHERE status = 'DISMISSED'"
        " AND detection_time >= now() - interval '30 days'"
    )
    # A moment apart: the live pipeline may raise one between the two reads.
    assert abs(now["raised"] - raised) <= 3
    assert abs(now["dismissed"] - dismissed) <= 3
    assert set(body["previous"]) == set(now)
    for key in ("decision_seconds", "dispatch_seconds", "arrival_seconds", "response_seconds"):
        assert now[key] is None or now[key] >= 0
    if now["dismissal_rate"] is not None:
        assert 0 <= now["dismissal_rate"] <= 1
    assert sum(c["raised"] for c in body["by_class"]) == now["raised"]
    assert body["weekly"] == sorted(body["weekly"], key=lambda w: w["week"])


def test_the_summary_is_for_reviewers_only():
    assert _get("/analytics/summary", who="operator", days=30).status_code == 403
