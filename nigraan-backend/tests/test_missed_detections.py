"""Reporting what the system missed — FR-M07-08, task 4.7.

**This is the only thing in the system that measures recall.** Verifications and
dismissals both answer "of the things we alerted on, how many were real" — which
is precision, and a model tuned to stay silent scores perfectly on it. Risk R11
is that four gates in series each shave recall and nothing notices, because
nothing asks.

Two properties carry the weight.

**The record survives without the clip.** The clip comes from a ring buffer that
holds about 75 seconds; a report about yesterday will never get one. If the clip
were a precondition, the refused reports would be exactly those about events old
enough that the system's silence went unnoticed longest — the most valuable ones.

**The clip is blurred or it does not exist.** A training artefact has no unmask
path, so an unblurred one would be an archive nobody audits and nothing deletes
— the very thing FR-M10-09a exists to prevent.
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.missed.requests import MissedClipRequest, clip_key
from app.models.incident import CrimeClass
from app.schemas.missed import MissedDetectionCreate

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")
PASSWORD = "nigraan-dev-1234"  # noqa: S105 — the seeded development password


def _reachable() -> bool:
    try:
        return httpx.get(E2E_URL.replace("/api/v1", "/health"), timeout=2.0).status_code == 200
    except Exception:
        return False


STACK_UP = _reachable()
live = pytest.mark.skipif(not STACK_UP, reason=f"no stack at {E2E_URL}")


def token(who: str) -> str:
    r = httpx.post(
        f"{E2E_URL}/auth/login",
        json={"email": f"{who}@nigraan.example", "password": PASSWORD},
        timeout=15,
    )
    r.raise_for_status()
    return r.json()["access_token"]


@pytest.fixture
def api():
    with httpx.Client(base_url=E2E_URL, timeout=30.0) as client:
        yield client


@pytest.fixture
def headers():
    return {
        who: {"Authorization": f"Bearer {token(who)}"}
        for who in ("operator", "admin", "guard", "manager")
    }


# ── what may be reported ──────────────────────────────────────────────────────


def test_the_time_defaults_to_now():
    """FR-M07-08 says "approximate time (defaulting to now)". An operator
    reporting what they have just watched should not have to type a timestamp."""
    body = MissedDetectionCreate(camera_id=uuid.uuid4(), crime_class=CrimeClass.FIGHTING)
    assert body.event_ts is None


def test_a_future_event_is_refused():
    """A miss is something that already happened. A future timestamp asks the
    buffer for frames that do not exist and files a training example against
    footage nobody has seen."""
    with pytest.raises(ValueError, match="future"):
        MissedDetectionCreate(
            camera_id=uuid.uuid4(),
            crime_class=CrimeClass.FIGHTING,
            event_ts=datetime.now(timezone.utc) + timedelta(hours=1),
        )


def test_a_little_clock_skew_is_tolerated():
    """An operator's browser clock is not the server's, and a report refused
    because two machines disagree by a minute is a report lost."""
    body = MissedDetectionCreate(
        camera_id=uuid.uuid4(),
        crime_class=CrimeClass.FIGHTING,
        event_ts=datetime.now(timezone.utc) + timedelta(minutes=1),
    )
    assert body.event_ts is not None


def test_an_ancient_report_is_refused():
    """Beyond a week the operator is recalling, not reporting, and a training
    label nobody can check against footage is worse than no label."""
    with pytest.raises(ValueError, match="days ago"):
        MissedDetectionCreate(
            camera_id=uuid.uuid4(),
            crime_class=CrimeClass.FIGHTING,
            event_ts=datetime.now(timezone.utc) - timedelta(days=30),
        )


def test_a_naive_timestamp_is_read_as_utc():
    """Clients do send them. Comparing a naive datetime to an aware `now()`
    raises rather than misbehaves, so the boundary is where it gets fixed."""
    body = MissedDetectionCreate(
        camera_id=uuid.uuid4(),
        crime_class=CrimeClass.FIGHTING,
        event_ts=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=5),
    )
    assert body.event_ts.tzinfo is not None


@pytest.mark.parametrize("bad", [CrimeClass.UNCLASSIFIED, CrimeClass.CAMERA_OFFLINE])
def test_the_system_only_classes_are_refused(bad):
    """`UNCLASSIFIED` is what the *system* says when it cannot tell; an operator
    reporting a miss watched the thing happen and can name it, and a positive
    example labelled "something" teaches nothing. `CAMERA_OFFLINE` is a system
    fact the pipeline raises for itself, not an event anybody witnessed."""
    with pytest.raises(ValueError, match="not something an operator can report"):
        MissedDetectionCreate(camera_id=uuid.uuid4(), crime_class=bad)


def test_a_real_class_is_accepted():
    for good in (CrimeClass.FIGHTING, CrimeClass.ROBBERY, CrimeClass.INTRUSION):
        assert MissedDetectionCreate(camera_id=uuid.uuid4(), crime_class=good)


# ── the clip's key ────────────────────────────────────────────────────────────


def test_the_clip_lives_under_its_own_prefix():
    """Not `evidence/{incident}/`: these are training artefacts, and
    FR-M05-08's 90-day lifecycle is a retention promise about *evidence*. The
    prefix says which is which without reading the database."""
    key = clip_key(uuid.UUID("11111111-2222-3333-4444-555555555555"))
    assert key.startswith("evidence/missed/")
    assert key.endswith("/clip.mp4")


def test_the_clip_is_never_restricted():
    """It is blurred by construction, so it belongs on the presignable side —
    and an unblurred one is never written at all."""
    from app.evidence import storage

    assert not storage.is_restricted(clip_key(uuid.uuid4()))


# ── the request contract ──────────────────────────────────────────────────────


def test_a_request_survives_the_round_trip():
    original = MissedClipRequest(
        missed_id=uuid.uuid4(),
        camera_id=uuid.uuid4(),
        event_ts=datetime(2026, 9, 13, 12, 30, tzinfo=timezone.utc),
    )
    assert MissedClipRequest.from_fields(original.to_fields()) == original


def test_a_request_from_a_future_schema_is_refused_loudly():
    """Same contract as the detection stream: a consumer meeting a version it
    does not understand refuses rather than guessing at the payload."""
    fields = MissedClipRequest(
        missed_id=uuid.uuid4(), camera_id=uuid.uuid4(), event_ts=datetime.now(timezone.utc)
    ).to_fields()
    fields["v"] = "99"
    with pytest.raises(ValueError, match="schema v99"):
        MissedClipRequest.from_fields(fields)


def test_a_naive_event_time_on_the_wire_is_read_as_utc():
    """The window arithmetic compares this to aware timestamps from the buffer."""
    fields = {
        "v": "1",
        "payload": json.dumps(
            {
                "missed_id": str(uuid.uuid4()),
                "camera_id": str(uuid.uuid4()),
                # No offset — exactly what a driver that lost the timezone hands back.
                "event_ts": "2026-09-13T12:30:00",
            }
        ),
    }
    assert MissedClipRequest.from_fields(fields).event_ts.tzinfo is not None


# ── the API, against a running stack ──────────────────────────────────────────


def a_camera(api, headers) -> str:
    r = api.get("/cameras", headers=headers["operator"])
    r.raise_for_status()
    items = r.json()
    items = items["items"] if isinstance(items, dict) else items
    return items[0]["camera_id"]


@live
def test_a_guard_cannot_report_a_miss(api, headers):
    """A guard is dispatched to a place; they do not watch the wall and cannot
    see that nothing fired."""
    r = api.post(
        "/missed-detections",
        json={"camera_id": str(uuid.uuid4()), "crime_class": CrimeClass.FIGHTING.value},
        headers=headers["guard"],
    )
    assert r.status_code == 403, r.text


@live
def test_an_unknown_camera_is_refused(api, headers):
    r = api.post(
        "/missed-detections",
        json={"camera_id": str(uuid.uuid4()), "crime_class": CrimeClass.FIGHTING.value},
        headers=headers["operator"],
    )
    assert r.status_code == 404, r.text


@live
def test_a_report_is_recorded_and_readable(api, headers):
    """The record is the recall measurement, and it lands whatever the buffer
    holds."""
    camera_id = a_camera(api, headers)
    r = api.post(
        "/missed-detections",
        json={"camera_id": camera_id, "crime_class": CrimeClass.FIGHTING.value},
        headers=headers["operator"],
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["crime_class"] == CrimeClass.FIGHTING.value
    assert body["camera_id"] == camera_id
    assert body["exported"] is False, "M10 has not collected it yet"

    again = api.get(f"/missed-detections/{body['missed_id']}", headers=headers["operator"])
    assert again.status_code == 200
    assert again.json()["missed_id"] == body["missed_id"]


@live
def test_a_report_about_the_recent_past_expects_a_clip(api, headers):
    """`clip_expected` reads the camera's live buffer extent from the pipeline
    heartbeat — it answers "worth looking for one" before the operator goes
    looking."""
    camera_id = a_camera(api, headers)
    recent = datetime.now(timezone.utc) - timedelta(seconds=20)
    r = api.post(
        "/missed-detections",
        json={
            "camera_id": camera_id,
            "event_ts": recent.isoformat(),
            "crime_class": CrimeClass.ROBBERY.value,
        },
        headers=headers["operator"],
    )
    assert r.status_code == 201, r.text
    assert r.json()["clip_expected"] is True, "the buffer holds ~75 s; 20 s ago is inside it"


@live
def test_a_report_about_last_week_is_kept_without_expecting_a_clip(api, headers):
    """**The property the ordering exists for.** The buffer cannot reach back
    days, and refusing the report to protect a clip that was never going to
    exist would discard the more valuable half."""
    camera_id = a_camera(api, headers)
    old = datetime.now(timezone.utc) - timedelta(days=2)
    r = api.post(
        "/missed-detections",
        json={
            "camera_id": camera_id,
            "event_ts": old.isoformat(),
            "crime_class": CrimeClass.ASSAULT.value,
        },
        headers=headers["operator"],
    )
    assert r.status_code == 201, r.text
    assert r.json()["clip_expected"] is False
    assert r.json()["clip_url"] is None


@live
def test_the_list_is_newest_first(api, headers):
    r = api.get("/missed-detections", params={"limit": 20}, headers=headers["operator"])
    assert r.status_code == 200, r.text
    stamps = [item["event_ts"] for item in r.json()["items"]]
    assert stamps == sorted(stamps, reverse=True)


# ── the consumer's privacy rule ───────────────────────────────────────────────


def a_buffer(seconds: float = 80.0):
    """A ring holding `seconds` of frames ending now."""
    import cv2
    import numpy as np

    from app.pipeline.evidence_buffer import EvidenceBuffer

    buffer = EvidenceBuffer(max_seconds=600.0, sample_fps=5.0)
    img = np.full((180, 320, 3), 90, dtype=np.uint8)
    cv2.rectangle(img, (40, 40), (160, 120), (20, 200, 20), -1)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    now = datetime.now(timezone.utc)
    for index in range(int(seconds * 2)):
        buffer.add(now - timedelta(seconds=seconds) + timedelta(seconds=index / 2), buf.tobytes())
    return buffer


class BlackBoxBlurrer:
    def __init__(self) -> None:
        self.calls = 0

    def apply(self, image):
        self.calls += 1
        out = image.copy()
        out[0:10, 0:10] = 0
        return out, 1


@pytest.mark.asyncio
async def test_no_blurrer_means_no_clip_not_an_unblurred_one():
    """**The privacy rule, and the reason it is a rule rather than a habit.**

    A missed-detection clip is training data: it has no unmask path and nothing
    scheduled to delete it. Storing an unblurred one would build exactly the
    archive FR-M10-09a exists to prevent. The report still counts — the record
    is what measures recall.

    **This test found a real flaw by failing in the container and passing
    locally.** `blurrer=None` used to mean "not supplied, build the default", so
    there was no way to say "deliberately no blurrer" — the state that carries
    the whole privacy meaning. Locally `build_face_blurrer()` returns `None`
    anyway because the model is not at the container's path, so the test passed
    for the wrong reason; in the container it built a real one and the assertion
    collapsed. Hence `DEFAULT_BLURRER`.
    """
    from app.missed.clips import MissedClipConsumer

    consumer = MissedClipConsumer(
        redis=None, buffers=lambda _cid: a_buffer(), blurrer=None, store=None
    )
    request = MissedClipRequest(
        missed_id=uuid.uuid4(),
        camera_id=uuid.uuid4(),
        event_ts=datetime.now(timezone.utc) - timedelta(seconds=30),
    )
    assert await consumer.cut(request) is None


@pytest.mark.asyncio
async def test_a_clip_is_cut_and_every_frame_is_blurred():
    pytest.importorskip("av")
    from app.missed.clips import MissedClipConsumer

    class FakeStore:
        def __init__(self):
            self.objects = {}

        def put(self, key, data, content_type):
            self.objects[key] = data
            return key

    store, blurrer = FakeStore(), BlackBoxBlurrer()
    consumer = MissedClipConsumer(
        redis=None, buffers=lambda _cid: a_buffer(), blurrer=blurrer, store=store
    )
    request = MissedClipRequest(
        missed_id=uuid.uuid4(),
        camera_id=uuid.uuid4(),
        event_ts=datetime.now(timezone.utc) - timedelta(seconds=30),
    )

    key = await consumer.cut(request)

    assert key == clip_key(request.missed_id)
    assert store.objects[key][:12], "something was written"
    assert blurrer.calls > 0, "every distinct frame goes through the blur"


@pytest.mark.asyncio
async def test_a_camera_with_no_buffer_yields_no_clip():
    """A camera the pipeline is not running — deactivated, or added since the
    last reload. The report is still worth keeping."""
    from app.missed.clips import MissedClipConsumer

    consumer = MissedClipConsumer(
        redis=None, buffers=lambda _cid: None, blurrer=BlackBoxBlurrer(), store=None
    )
    request = MissedClipRequest(
        missed_id=uuid.uuid4(), camera_id=uuid.uuid4(), event_ts=datetime.now(timezone.utc)
    )
    assert await consumer.cut(request) is None


@pytest.mark.asyncio
async def test_an_event_older_than_the_buffer_yields_no_clip(caplog):
    """The buffer holds ~75 s. Asking it for last week returns nothing.

    **The assertion on the log line is the point, not decoration.** Returning
    `None` here happens either way — with the guard removed the encoder raises
    on an empty grid and the result is the same, which is exactly what a
    mutation run showed. What the guard actually buys is the *diagnostic*: the
    window asked for and what the buffer held, which is how anyone answers "why
    did my report get no clip?" without attaching a debugger to the pipeline.
    """
    import logging

    from app.missed.clips import MissedClipConsumer

    consumer = MissedClipConsumer(
        redis=None, buffers=lambda _cid: a_buffer(), blurrer=BlackBoxBlurrer(), store=None
    )
    request = MissedClipRequest(
        missed_id=uuid.uuid4(),
        camera_id=uuid.uuid4(),
        event_ts=datetime.now(timezone.utc) - timedelta(days=2),
    )

    with caplog.at_level(logging.WARNING, logger="app.missed.clips"):
        assert await consumer.cut(request) is None

    assert "nothing buffered" in caplog.text
    assert "buffer holds" in caplog.text, "it has to say what the buffer did have"
