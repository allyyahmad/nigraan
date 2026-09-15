"""Narration and the shift briefing — FR-M12-03, FR-M12-04, FR-M12-10.

FR-M12-03's requirement is not about prose. It is:

> The model SHALL NOT receive database access, arbitrary rows, or free-form
> retrieval.

BDR-005 shut the free-form door on the query skill; narration is the other door
into the same data, and a narrator that could ask follow-up questions of the
database would put it straight back. So the first section below checks the
*shape of the seam* — that a narrator is handed a payload and nothing it could
query with — rather than checking any sentence it produces.

The rest is about not overstating: a zone rule carries confidence 0.0 by design
(BDR-003) and rendering that as "0% confidence" would report a certainty as a
failed detection, which is the kind of wrong that survives review because it is
technically accurate.
"""

from __future__ import annotations

import inspect
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.assistant.narrate import Narrator, PlainNarrator
from app.assistant.payloads import (
    BriefingPayload,
    NarrationPayload,
    overnight_window,
)

NOW = datetime(2026, 9, 15, 7, 0, tzinfo=timezone.utc)


def payload(**overrides) -> NarrationPayload:
    base = {
        "incident_id": uuid.uuid4(),
        "crime_class": "Fighting",
        "source": "MODEL",
        "priority": "HIGH",
        "status": "RESOLVED",
        "confidence": 0.93,
        "weapon_signal": False,
        "detected_at": NOW,
        "onset_at": None,
        "camera_name": "Main gate — entry",
        "zone_name": None,
    }
    return NarrationPayload(**{**base, **overrides})


# ── FR-M12-03: the bound is the requirement ───────────────────────────────────


def test_a_narrator_is_handed_a_payload_and_nothing_it_could_query_with():
    """**The one to read first.**

    Checked by inspecting the signature, because "we just won't pass it a
    session" is a convention and this has to be a property. A future
    `LocalModelNarrator` that took a `db` would satisfy the Protocol at runtime
    and quietly reopen the door FR-M12-03 closes.
    """
    for method in (PlainNarrator.narrate, PlainNarrator.brief):
        parameters = list(inspect.signature(method).parameters)
        assert parameters == ["self", "payload"], (
            f"{method.__name__} takes {parameters}; a narrator may receive a payload only"
        )


def test_the_payload_is_frozen_so_a_narrator_cannot_edit_the_record():
    import dataclasses

    with pytest.raises(dataclasses.FrozenInstanceError):
        payload().crime_class = "Shooting"  # type: ignore[misc]


def test_the_payload_carries_only_the_fields_the_requirement_names():
    """FR-M12-03 lists incident record, event log, trail summary and guard
    outcome. A field that is not one of those is data leaving the database for
    no stated reason — and every field here is a field a cloud payload would
    have to redact under FR-M12-13."""
    allowed = {
        "incident_id",
        "crime_class",
        "source",
        "priority",
        "status",
        "confidence",
        "weapon_signal",
        "detected_at",
        "onset_at",
        "camera_name",
        "zone_name",
        "timeline",
        "guard_outcome",
        "dismissal_reason",
        "trail_summary",
        "auto_verified",
        "unassignable",
    }
    assert set(NarrationPayload.__dataclass_fields__) == allowed


def test_the_plain_narrator_satisfies_the_protocol():
    assert isinstance(PlainNarrator(), Narrator)


# ── not overstating what the record supports ──────────────────────────────────


def test_a_zone_rule_is_not_reported_as_zero_per_cent_confidence():
    """BDR-003: a rule-raised Intrusion carries confidence 0.0 because no model
    was consulted. "0% confidence" would read as a failed detection — the
    opposite of what a deterministic rule means."""
    text = PlainNarrator().narrate(
        payload(source="ZONE_RULE", crime_class="Intrusion", confidence=0.0)
    )
    assert "0%" not in text
    assert "zone rule" in text


def test_a_panic_press_says_a_guard_pressed_it():
    text = PlainNarrator().narrate(payload(source="PANIC", confidence=0.0))
    assert "panic" in text.lower()
    assert "0%" not in text


def test_a_model_detection_does_report_its_confidence():
    assert "93%" in PlainNarrator().narrate(payload(source="MODEL", confidence=0.93))


def test_a_weapon_signal_is_described_as_raising_priority_not_as_a_detection():
    """BDR-007: a weapon never raises an alert alone. A narrative saying "a
    weapon was detected" would report a capability the system does not claim."""
    text = PlainNarrator().narrate(payload(weapon_signal=True))
    assert "raised its priority" in text


def test_auto_verification_is_stated_rather_than_hidden():
    """FR-M06-02b requires a Recall action *because* nobody confirmed it. A
    report that omits this reads as though an operator agreed."""
    assert "without a human" in PlainNarrator().narrate(payload(auto_verified=True))


def test_an_unassignable_incident_says_nobody_was_on_shift():
    assert "Nobody was on shift" in PlainNarrator().narrate(payload(unassignable=True))


def test_the_onset_lag_is_reported_when_there_is_one():
    text = PlainNarrator().narrate(payload(onset_at=NOW - timedelta(seconds=6)))
    assert "6 seconds before" in text


def test_no_lag_sentence_when_onset_equals_detection():
    """A zone rule and a panic press have no run to escalate, so detection *is*
    onset. "began about 0 seconds before" is noise."""
    assert "seconds before" not in PlainNarrator().narrate(payload(onset_at=NOW))


def test_the_narrative_cites_the_incident_id():
    """FR-M12-10. A narrative an operator cannot trace back to a record is a
    story."""
    p = payload()
    assert str(p.incident_id) in PlainNarrator().narrate(p)


def test_a_missing_guard_outcome_is_simply_absent():
    """Nothing is invented for a field that is null: an incident nobody
    attended has no finding, and saying so would be a fabrication."""
    text = PlainNarrator().narrate(payload(guard_outcome=None))
    assert "guard" not in text.lower() or "dispatched" in text.lower()


def test_a_deleted_camera_still_narrates():
    """An incident can outlive its camera; it still happened somewhere."""
    assert PlainNarrator().narrate(payload(camera_name="a1b2c3d4"))


# ── FR-M12-04: the briefing ───────────────────────────────────────────────────


def briefing(**overrides) -> BriefingPayload:
    base = {
        "generated_at": NOW,
        "window_start": NOW - timedelta(hours=12),
        "window_end": NOW,
        "by_class": {"Fighting": 4, "Intrusion": 2},
        "by_priority": {"HIGH": 3, "MEDIUM": 3},
        "total": 6,
        "dismissed": 2,
        "resolved": 3,
        "camera_health": {"HEALTHY": 7, "OFFLINE": 1},
        "trailing_7day_average": 4.0,
    }
    return BriefingPayload(**{**base, **overrides})


def test_the_briefing_covers_everything_the_requirement_lists():
    """FR-M12-04 names six things plus the comparison. All seven, or the
    briefing is not the one that was specified."""
    text = PlainNarrator().brief(
        briefing(
            unresolved=((uuid.uuid4(), "Fighting", "HIGH", "North wall"),),
            busiest_zone="Guard post",
            busiest_camera="Main gate — entry",
        )
    )
    assert "Fighting" in text  # by class
    assert "HIGH" in text  # by priority
    assert "dismissal rate" in text  # dismissal rate
    assert "Cameras:" in text  # camera health
    assert "Still open" in text  # unresolved
    assert "Guard post" in text  # busiest zone
    assert "trailing 7-day average" in text  # the comparison


def test_a_quiet_night_says_so_rather_than_printing_empty_sections():
    text = PlainNarrator().brief(
        briefing(total=0, by_class={}, by_priority={}, dismissed=0, resolved=0)
    )
    assert "No incidents" in text
    assert "dismissal rate" not in text


def test_the_comparison_says_above_or_below_rather_than_judging():
    """ "Quiet" and "busy" are the reader's call. A system that editorialises
    about its own numbers is one they stop reading."""
    busy = PlainNarrator().brief(briefing(total=12, trailing_7day_average=4.0))
    calm = PlainNarrator().brief(briefing(total=2, trailing_7day_average=4.0))
    assert "above normal" in busy and "3.0x" in busy
    assert "below normal" in calm


def test_a_tiny_ratio_is_not_rendered_as_zero():
    """3 incidents against an average of 84 is a ratio of 0.036, and one decimal
    place renders that as "0.0x" — which reads as "nothing happened" on a night
    when three things did. Found by generating a real briefing."""
    text = PlainNarrator().brief(briefing(total=3, trailing_7day_average=84.1))
    assert "0.0x" not in text
    assert "far below" in text


def test_a_huge_ratio_is_stated_without_false_precision():
    text = PlainNarrator().brief(briefing(total=400, trailing_7day_average=4.0))
    assert "well above normal" in text


def test_no_comparison_is_offered_when_there_is_no_history():
    """A first night has nothing to be compared against, and "0.0x the average"
    is worse than saying nothing."""
    text = PlainNarrator().brief(briefing(trailing_7day_average=0.0))
    assert "average" not in text


def test_the_dismissal_rate_is_a_fraction_of_what_was_raised():
    assert briefing(total=6, dismissed=3).dismissal_rate == 0.5
    assert briefing(total=0, dismissed=0).dismissal_rate == 0.0


def test_unresolved_items_are_listed_with_something_to_search_on():
    """A handover line an operator cannot act on is decoration."""
    incident_id = uuid.uuid4()
    text = PlainNarrator().brief(
        briefing(unresolved=((incident_id, "Robbery", "CRITICAL", "Rear lane"),))
    )
    assert str(incident_id)[:8] in text
    assert "Rear lane" in text


def test_all_cameras_healthy_reads_as_one_clause_not_a_list():
    text = PlainNarrator().brief(briefing(camera_health={"HEALTHY": 8}))
    assert "all 8 healthy" in text


# ── the overnight window ──────────────────────────────────────────────────────


def test_the_window_is_the_shift_a_handover_covers():
    """A calendar day would put the interesting hours in the middle of the
    report rather than at its start."""
    start, end = overnight_window(NOW)
    assert start.hour == 18
    assert start < end <= NOW


def test_before_0600_the_window_ends_now_rather_than_in_the_future():
    """A briefing generated at 04:00 must not claim to cover hours that have not
    happened."""
    early = NOW.replace(hour=4)
    start, end = overnight_window(early)
    assert end == early
    assert start < end
