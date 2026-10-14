"""Structured logs and correlation — NFR-OBS-1 and NFR-OBS-2, task 6.8.

Two requirements, and they fail in different ways. NFR-OBS-1 fails loudly: the
line is not JSON, or a field is missing. NFR-OBS-2 fails **silently and
plausibly** — every line is well-formed, every service is named, and the ids
simply do not match across the hops, so the one query the field exists for
returns one service's worth of lines and looks like a short incident rather than
a broken trace.

So the tests below spend most of their effort on the second kind: that a scope
restores what it replaced, that a credential cannot escape through an `extra`,
and that the id survives the two wire formats it has to cross.
"""

from __future__ import annotations

import json
import logging
import pathlib
import uuid
from datetime import datetime, timezone

import pytest

from app.core.logging import (
    CORRELATION_HEADER,
    CorrelationFilter,
    JsonFormatter,
    TextFormatter,
    correlation_scope,
    get_correlation_id,
    new_correlation_id,
    set_correlation_id,
)


def record(
    msg: str = "hello", *, level: int = logging.INFO, args=(), name: str = "test", **extra
) -> logging.LogRecord:
    rec = logging.LogRecord(name, level, "f.py", 1, msg, args, None)
    for key, value in extra.items():
        setattr(rec, key, value)
    CorrelationFilter().filter(rec)
    return rec


def rendered(rec: logging.LogRecord, service: str = "api") -> dict:
    return json.loads(JsonFormatter(service).format(rec))


# ── NFR-OBS-1: the four required fields ───────────────────────────────────────


def test_every_line_carries_level_timestamp_service_and_correlation_id():
    """The requirement names exactly these four. Absent any one of them the log
    is not what NFR-OBS-1 asks for, however pretty the rest is."""
    with correlation_scope("abc123"):
        out = rendered(record("something happened"))
    assert out["level"] == "INFO"
    assert out["service"] == "api"
    assert out["correlation_id"] == "abc123"
    assert out["timestamp"]


def test_the_timestamp_is_utc_and_ordered():
    out = rendered(record())
    parsed = datetime.fromisoformat(out["timestamp"])
    assert parsed.tzinfo is not None, "a naive timestamp cannot order events across hosts"
    assert parsed.utcoffset() == timezone.utc.utcoffset(None)


def test_a_line_outside_any_event_has_a_null_id_rather_than_a_fake_one():
    """`None` is the honest answer for a startup line. Minting an id here would
    put unrelated lines in a chain that never happened."""
    assert rendered(record())["correlation_id"] is None


def test_the_line_is_one_json_object_per_line():
    text = JsonFormatter("api").format(record("multi\nline message"))
    assert "\n" not in text, "a newline in the payload would split one event into two log lines"
    assert json.loads(text)["message"] == "multi\nline message"


def test_lazy_formatting_is_rendered():
    assert rendered(record("camera %s at %d fps", args=("cam-1", 10)))["message"] == (
        "camera cam-1 at 10 fps"
    )


def test_extras_are_carried():
    out = rendered(record("x", camera_id="cam-7", frames=3))
    assert out["camera_id"] == "cam-7"
    assert out["frames"] == 3


def test_a_value_json_cannot_serialise_does_not_lose_the_line():
    """A log line that raises while formatting is a log line that does not
    exist, and the moment that matters is the moment something is already
    wrong."""
    out = rendered(record("x", incident=uuid.uuid4(), when=datetime.now(timezone.utc)))
    assert isinstance(out["incident"], str)
    assert isinstance(out["when"], str)


def test_an_exception_is_carried_not_dropped():
    try:
        raise ValueError("boom")
    except ValueError:
        import sys

        rec = logging.LogRecord("t", logging.ERROR, "f.py", 1, "failed", (), sys.exc_info())
        CorrelationFilter().filter(rec)
    out = rendered(rec)
    assert "ValueError: boom" in out["exception"]


# ── credentials must not escape (FR-M02-05 still holds) ───────────────────────


def test_a_credential_in_the_message_is_scrubbed():
    out = rendered(record("opening rtsp://admin:hunter2@10.0.0.4/stream"))
    assert "hunter2" not in out["message"]
    assert "10.0.0.4" in out["message"], "the address is the useful half and must survive"


def test_a_credential_in_an_extra_is_scrubbed():
    """The gap a message-only scrub leaves. A filter that cleans the message and
    then lets a password out through `extra={"url": ...}` is worse than none,
    because it looks like one."""
    out = rendered(record("connecting", url="rtsp://admin:hunter2@10.0.0.4/s"))
    assert "hunter2" not in json.dumps(out)


def test_a_credential_in_a_lazy_argument_is_scrubbed():
    out = rendered(record("opening %s", args=("rtsp://admin:hunter2@10.0.0.4/s",)))
    assert "hunter2" not in out["message"]


# ── NFR-OBS-2: the id has to survive being passed around ──────────────────────


def test_a_scope_sets_and_then_restores():
    assert get_correlation_id() is None
    with correlation_scope("outer") as cid:
        assert cid == "outer"
        assert get_correlation_id() == "outer"
    assert get_correlation_id() is None


def test_a_nested_scope_restores_the_outer_one():
    """**The one that matters.** A consumer handling message B inside a context
    already handling A must not leave B's id behind — the next unrelated line
    would be filed under the wrong event, which is worse than no id at all."""
    with correlation_scope("outer"):
        with correlation_scope("inner"):
            assert get_correlation_id() == "inner"
        assert get_correlation_id() == "outer", "the inner scope leaked"


def test_a_scope_restores_even_when_the_body_raises():
    with pytest.raises(RuntimeError), correlation_scope("a"):
        raise RuntimeError("boom")
    assert get_correlation_id() is None


def test_an_empty_scope_mints_one():
    with correlation_scope(None) as cid:
        assert cid and len(cid) == 12


def test_ids_are_short_enough_to_read_and_long_enough_not_to_collide():
    ids = {new_correlation_id() for _ in range(5000)}
    assert len(ids) == 5000, "a collision in 5000 makes the id useless for tracing a shift"
    assert all(len(i) == 12 for i in ids)


def test_an_explicit_record_attribute_wins_over_the_context():
    """So a caller replaying an old event can log it under the id it had, rather
    than under the id of the replay."""
    with correlation_scope("current"):
        out = rendered(record("replaying", correlation_id="original"))
    assert out["correlation_id"] == "original"


# ── the plain-text format knows the same things ───────────────────────────────


def test_the_text_formatter_also_carries_service_and_id():
    with correlation_scope("abc123"):
        text = TextFormatter("pipeline").format(record("hello"))
    assert "pipeline/abc123" in text
    assert "hello" in text


# ── the id crosses the wire formats it has to ─────────────────────────────────


def test_the_evidence_request_round_trips_the_correlation_id():
    """Evidence capture happens in another process, across a Redis stream. If
    the id does not survive `to_fields`/`from_fields` the chain ends at the
    incident and the clip is untraceable."""
    from app.evidence.requests import ExtractionRequest

    now = datetime.now(timezone.utc)
    original = ExtractionRequest(
        incident_id=uuid.uuid4(),
        camera_id=uuid.uuid4(),
        onset=now,
        not_before=now,
        correlation_id="trace-me-123",
    )
    assert ExtractionRequest.from_fields(original.to_fields()).correlation_id == "trace-me-123"


def test_the_evidence_request_tolerates_an_older_payload_without_the_field():
    """A request queued before this field existed must still decode — it is on a
    durable stream that outlives a deploy."""
    from app.evidence.requests import ExtractionRequest

    now = datetime.now(timezone.utc)
    fields = ExtractionRequest(
        incident_id=uuid.uuid4(), camera_id=uuid.uuid4(), onset=now, not_before=now
    ).to_fields()
    body = json.loads(fields["payload"])
    body.pop("correlation_id")
    fields["payload"] = json.dumps(body)
    assert ExtractionRequest.from_fields(fields).correlation_id is None


def test_the_detection_event_round_trips_it_too():
    from app.models.incident import CrimeClass, IncidentSource
    from app.pipeline.events import DetectionEvent

    now = datetime.now(timezone.utc)
    event = DetectionEvent(
        camera_id=uuid.uuid4(),
        source=IncidentSource.ZONE_RULE,
        crime_class=CrimeClass.INTRUSION,
        confidence=0.0,
        detection_time=now,
        correlation_id="frame-batch-1",
    )
    assert DetectionEvent.from_fields(event.to_fields()).correlation_id == "frame-batch-1"


def test_triage_can_peek_the_id_without_decoding_the_whole_event():
    """The scope has to open *before* decoding, so a malformed entry is still
    attributable — it is exactly the one worth tracing."""
    from app.incidents.triage_consumer import _peek_correlation

    assert _peek_correlation({"payload": json.dumps({"correlation_id": "abc"})}) == "abc"
    assert _peek_correlation({b"payload": json.dumps({"correlation_id": "abc"}).encode()}) == "abc"
    assert _peek_correlation({"payload": "not json at all"}) is None
    assert _peek_correlation({}) is None


# ── the API boundary ──────────────────────────────────────────────────────────


def test_a_request_gets_an_id_and_the_response_echoes_it():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        response = client.get("/health")
    echoed = response.headers.get(CORRELATION_HEADER.lower())
    assert echoed and len(echoed) == 12


def test_an_inbound_id_is_honoured_so_the_chain_crosses_the_boundary():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        response = client.get("/health", headers={CORRELATION_HEADER: "caller-owned-id"})
    assert response.headers.get(CORRELATION_HEADER.lower()) == "caller-owned-id"


@pytest.mark.parametrize(
    "hostile",
    [
        "has space",
        "x" * 65,
        "semi;colon",
        '{"json":"ish"}',
        "",
    ],
)
def test_a_hostile_inbound_header_is_replaced_rather_than_trusted(hostile):
    """The header lands in every log line for the request. One carrying a
    newline or a quote could forge entries in a JSON log."""
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        response = client.get("/health", headers={CORRELATION_HEADER: hostile})
    echoed = response.headers.get(CORRELATION_HEADER.lower())
    assert echoed != hostile
    assert echoed and len(echoed) == 12


# ── entrypoint hygiene ────────────────────────────────────────────────────────


def test_no_service_entrypoint_defines_anything_after_its_main_guard():
    """Nothing may be defined below `if __name__ == "__main__":`.

    **Found the hard way.** A helper appended to the end of
    `triage_consumer.py` sat *below* `asyncio.run(main())`. Imported — which is
    what every unit test does — the guard is skipped and the `def` is reached,
    so the tests passed. Run as the service, `asyncio.run(main())` never
    returns, the `def` line is never executed, and the consumer died on
    `NameError` on its first message while looking perfectly healthy in CI.

    A structural check rather than another unit test, because no amount of
    importing the module can reproduce it.
    """
    import ast

    entrypoints = [
        "app/incidents/triage_consumer.py",
        "app/pipeline/runner.py",
        "app/tasks/celery_app.py",
        "app/main.py",
    ]
    offenders: list[str] = []
    for path in entrypoints:
        source = pathlib.Path(path).read_text(encoding="utf-8")
        tree = ast.parse(source)
        guard_line = None
        for node in tree.body:
            if (
                isinstance(node, ast.If)
                and isinstance(node.test, ast.Compare)
                and getattr(node.test.left, "id", None) == "__name__"
            ):
                guard_line = node.lineno
        if guard_line is None:
            continue
        for node in tree.body:
            if (
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Assign))
                and node.lineno > guard_line
            ):
                offenders.append(f"{path}:{node.lineno} {getattr(node, 'name', 'assignment')}")

    assert not offenders, (
        "defined below the __main__ guard, so it will not exist when the module "
        f"is run as a service: {offenders}"
    )


def teardown_function() -> None:
    """Leave no id behind for the next test — a leaked context var makes an
    unrelated test's assertion pass or fail for reasons it cannot see."""
    set_correlation_id(None)
