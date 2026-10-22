"""Investigating an incident — F5: search (B7), the narrator's outcomes, the
assistant in Urdu (B15), and its usage (FR-M12-08).

**Search covers every incident, not the loaded page** (FR-M08-08, D58): the
totals are compared with the database, and an id read out from its start finds
its incident however far down the list it is.

**Urdu answers say what the English ones say.** The Urdu narrator is handed
the same payload and is checked to write Urdu (and only names and numbers in
Latin script), and a reader whose language is Urdu gets it from the live API.
"""

from __future__ import annotations

import os
import re
import uuid
from datetime import datetime, timezone

import httpx
import pytest
from sqlalchemy import text

from app.assistant.narrate import PlainNarrator
from app.assistant.payloads import NarrationPayload
from app.assistant.urdu import UrduNarrator, explain_ur
from app.core.config import settings
from tests import signin

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")


def _reachable() -> bool:
    try:
        return httpx.get(E2E_URL.replace("/api/v1", "/health"), timeout=2.0).status_code == 200
    except Exception:
        return False


live = pytest.mark.skipif(not _reachable(), reason=f"no stack at {E2E_URL}")


def _payload(**overrides) -> NarrationPayload:
    base = {
        "incident_id": uuid.uuid4(),
        "crime_class": "Robbery",
        "source": "MODEL",
        "priority": "HIGH",
        "status": "RESOLVED",
        "confidence": 0.93,
        "weapon_signal": False,
        "detected_at": datetime(2026, 10, 22, 2, 15, tzinfo=timezone.utc),
        "onset_at": None,
        "camera_name": "Main gate exit",
        "zone_name": None,
    }
    return NarrationPayload(**{**base, **overrides})


# ── the narrator, without a stack ────────────────────────────────────────────


@pytest.mark.parametrize(
    ("outcome", "phrase"),
    [
        ("REAL_INCIDENT", "confirmed it was real"),
        ("NOTHING_FOUND", "found nothing there"),
        ("ALREADY_RESOLVED", "over before the guard arrived"),
    ],
)
def test_the_narrator_names_what_the_guard_found(outcome, phrase):
    """It was keyed by outcomes the enum never had, and every resolved incident
    read "The guard recorded NOTHING_FOUND."."""
    text_ = PlainNarrator().narrate(_payload(guard_outcome=outcome))
    assert phrase in text_
    assert outcome not in text_


def test_the_urdu_narrator_writes_urdu():
    payload = _payload(guard_outcome="NOTHING_FOUND")
    out = UrduNarrator().narrate(payload).replace(str(payload.incident_id), "")
    assert re.search(r"[؀-ۿ]", out), "Urdu script"
    # Only the camera's own name, the id and numbers are in Latin script.
    latin = set(re.findall(r"[A-Za-z]{3,}", out.replace("Main gate exit", "")))
    assert not latin, latin
    assert "ڈکیتی" in out, "the class in Urdu"


def test_an_urdu_explanation_names_the_question_and_its_period():
    assert (
        explain_ur("incidents_by_class", "the last 7 days", "x")
        == "قسم کے لحاظ سے واقعات کی تعداد، پچھلے 7 دن۔"
    )
    assert explain_ur("not-a-template", None, "English kept") == "English kept"


# ── search, against the stack ───────────────────────────────────────────────


async def _count(sql: str, **params) -> int:
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    engine = create_async_engine(
        settings.OWNER_DATABASE_URL or settings.DATABASE_URL, poolclass=NullPool
    )
    try:
        async with engine.begin() as conn:
            return (await conn.execute(text(sql), params)).scalar_one()
    finally:
        await engine.dispose()


def _get(path: str, **params):
    r = httpx.get(
        f"{E2E_URL}{path}",
        params=params,
        headers={"Authorization": f"Bearer {signin.token('operator')}"},
        timeout=60,
    )
    r.raise_for_status()
    return r.json()


@live
async def test_search_by_camera_name_covers_every_incident():
    body = _get("/incidents", q="main gate exit", page_size=5)
    expected = await _count(
        "SELECT count(*) FROM incidents i JOIN cameras c USING (camera_id)"
        " WHERE c.name ILIKE '%main gate exit%' OR c.area ILIKE '%main gate exit%'"
    )
    assert body["total"] == expected
    assert expected > 5, "the estate has more than a page of them"


@live
async def test_an_id_read_from_its_start_finds_the_incident_beyond_the_first_page():
    deep = _get("/incidents", page_size=1, page=150)["items"]
    if not deep:
        pytest.skip("fewer than 150 incidents")
    wanted = deep[0]["incident_id"]
    found = _get("/incidents", q=wanted[:8], page_size=10)["items"]
    assert wanted in [i["incident_id"] for i in found]


@live
async def test_search_by_class():
    body = _get("/incidents", q="robbery", page_size=3)
    expected = await _count(
        "SELECT count(*) FROM incidents WHERE crime_class::text ILIKE '%robbery%'"
    )
    assert body["total"] == expected
    assert all(i["crime_class"] == "Robbery" for i in body["items"])


# ── the assistant in the reader's language, and its usage ───────────────────


@live
async def test_a_reader_whose_language_is_urdu_is_answered_in_urdu():
    incident = _get("/incidents", page_size=1)["items"][0]["incident_id"]
    me = _get("/auth/me")["user_id"]
    await _count("UPDATE users SET language = 'UR' WHERE user_id = :u RETURNING 1", u=me)
    try:
        narration = _get(f"/assistant/narrate/{incident}")
        assert narration["generated_by"] == "UrduNarrator"
        assert re.search(r"[؀-ۿ]", narration["narrative"])
        assert "English only" in narration["generation"]["reason"]
    finally:
        await _count("UPDATE users SET language = 'EN' WHERE user_id = :u RETURNING 1", u=me)


@live
def test_usage_says_how_much_of_the_hour_is_left():
    before = _get("/assistant/usage")
    assert before["limit"] == 30
    incident = _get("/incidents", page_size=1)["items"][0]["incident_id"]
    _get(f"/assistant/narrate/{incident}")
    after = _get("/assistant/usage")
    assert after["used"] == min(before["used"] + 1, 30)
    assert after["resets_in"] is not None
