"""An unknown contributing source must not take the incident list down.

Found by driving the operator screen in a browser, which reported it as a **CORS
error** — the API was returning 500, and a 500 carries no CORS headers, so the
browser blames the origin and the real cause is three layers down.

`contributing_sources` (FR-M03-18) was the one field on the detection stream not
coerced through its enum on the way in. `source` and `crime_class` both are, so
an unreadable value is refused at the boundary; this one passed raw strings into
a JSONB column that `IncidentOut` declares as `list[IncidentSource]`. M03 lives
in another process, so its vocabulary can move ahead of this one's — and when it
did, `GET /incidents` returned 500 for **every** incident in the estate, not
just the row that carried the unknown label.

Two guards, and they are not the same guard: `_known_sources` stops new rows,
the schema validator carries the rows already written.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone

import pytest

from app.models.incident import (
    CrimeClass,
    IncidentPriority,
    IncidentSource,
    IncidentStatus,
)
from app.pipeline.events import SCHEMA_VERSION, DetectionEvent, _known_sources
from app.schemas.incident import IncidentOut


def fields_for(sources: list[str]) -> dict[str, str]:
    """A stream entry carrying exactly these contributing sources."""
    return {
        "v": str(SCHEMA_VERSION),
        "payload": json.dumps(
            {
                "camera_id": str(uuid.uuid4()),
                "source": "MODEL",
                "crime_class": "Fighting",
                "confidence": 0.9,
                "detection_time": datetime.now(timezone.utc).isoformat(),
                "contributing_sources": sources,
            }
        ),
    }


# ── the ingest boundary ───────────────────────────────────────────────────────


def test_known_sources_pass_through_unchanged():
    assert _known_sources(["MODEL", "ZONE_RULE"]) == ["MODEL", "ZONE_RULE"]


def test_an_unknown_source_is_dropped_not_raised_on():
    """The asymmetry with `source` is deliberate: an unreadable *source* makes
    the event meaningless, an unreadable *contributing* source loses a label."""
    assert _known_sources(["MODEL", "WEAPON"]) == ["MODEL"]


def test_an_entry_of_only_unknown_sources_still_yields_an_event():
    """The incident survives even when every label on it is unreadable — which
    is the whole point of dropping rather than raising."""
    event = DetectionEvent.from_fields(fields_for(["WEAPON", "AUDIO", "THERMAL"]))
    assert event.contributing_sources == []
    assert event.crime_class is CrimeClass.FIGHTING


def test_the_event_still_parses_and_keeps_what_it_can():
    event = DetectionEvent.from_fields(fields_for(["MODEL", "WEAPON", "ZONE_RULE"]))
    assert event.contributing_sources == ["MODEL", "ZONE_RULE"]


def test_an_absent_field_is_an_empty_list_not_none():
    event = DetectionEvent.from_fields(
        {
            "v": str(SCHEMA_VERSION),
            "payload": json.dumps(
                {
                    "camera_id": str(uuid.uuid4()),
                    "source": "MODEL",
                    "crime_class": "Fighting",
                    "confidence": 0.9,
                    "detection_time": datetime.now(timezone.utc).isoformat(),
                }
            ),
        }
    )
    assert event.contributing_sources == []


@pytest.mark.parametrize("bad", ["", None, [], {}])
def test_empty_shapes_do_not_raise(bad):
    assert _known_sources(bad) == []


def test_an_unreadable_source_is_still_refused():
    """The guard is scoped to the supplementary field. `source` itself must keep
    failing loudly, or this fix would have quietly widened what the stream
    accepts."""
    payload = json.loads(fields_for(["MODEL"])["payload"])
    payload["source"] = "WEAPON"
    with pytest.raises(ValueError):
        DetectionEvent.from_fields({"v": str(SCHEMA_VERSION), "payload": json.dumps(payload)})


# ── the read path ─────────────────────────────────────────────────────────────


def incident_row(sources):
    now = datetime.now(timezone.utc)
    return {
        "incident_id": uuid.uuid4(),
        "crime_class": CrimeClass.FIGHTING,
        "source": IncidentSource.MODEL,
        "confidence": 0.9,
        "weapon_signal": True,
        "camera_id": uuid.uuid4(),
        "zone_id": None,
        "detection_time": now,
        "event_onset_time": now,
        "priority": IncidentPriority.HIGH,
        "status": IncidentStatus.PENDING_VERIFICATION,
        "contributing_sources": sources,
        "auto_verified": False,
        "is_stale": False,
        "unassignable": False,
        "operator_id": None,
        "guard_id": None,
        "guard_outcome": None,
        "dismissal_reason": None,
        "reopened_at": None,
        "notification_failed": False,
        "correlation_id": None,
        "created_at": now,
        "updated_at": now,
    }


def test_a_row_written_before_the_fix_still_serialises():
    """The regression itself: this raised `ValidationError`, and because the
    listing validates the whole page at once it took every other incident with
    it."""
    out = IncidentOut.model_validate(incident_row(["MODEL", "WEAPON"]))
    assert out.contributing_sources == [IncidentSource.MODEL]


def test_a_row_of_entirely_unknown_sources_serialises_to_empty():
    out = IncidentOut.model_validate(incident_row(["WEAPON", "AUDIO"]))
    assert out.contributing_sources == []


def test_null_is_still_null_rather_than_an_empty_list():
    """`None` and `[]` say different things — "never recorded" against "recorded
    and nothing agreed" — and the validator must not flatten one into the
    other."""
    out = IncidentOut.model_validate(incident_row(None))
    assert out.contributing_sources is None


def test_known_sources_survive_the_read_path():
    out = IncidentOut.model_validate(incident_row(["MODEL", "ZONE_RULE"]))
    assert out.contributing_sources == [IncidentSource.MODEL, IncidentSource.ZONE_RULE]


def test_one_poisoned_row_does_not_sink_the_page():
    """What actually broke: `PaginatedIncidents` validates `items` as a unit, so
    a single bad row 500s the operator's entire queue."""
    from app.schemas.incident import PaginatedIncidents

    page = PaginatedIncidents.model_validate(
        {
            "total": 3,
            "page": 1,
            "page_size": 50,
            "items": [
                incident_row(["MODEL"]),
                incident_row(["MODEL", "WEAPON"]),
                incident_row(["ZONE_RULE"]),
            ],
        }
    )
    assert len(page.items) == 3
    assert page.items[1].contributing_sources == [IncidentSource.MODEL]
