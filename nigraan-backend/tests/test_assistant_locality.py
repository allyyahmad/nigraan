"""The assistant stays on the premises — FR-M12-12/13, drift item **D21**.

`IDEA.md` §4's position is that resident data does not leave the site. The way
that promise breaks is not by someone deciding to break it; it is by a cloud
model being reachable and therefore used, which satisfies every other
requirement and quietly contradicts this one.

So the tests below are about two things nobody would notice going wrong:

1. **The default.** Off, in connected mode as well as partitioned — a system
   that uses the cloud whenever it *can* has a promise that depends on the
   network rather than on a decision.
2. **The redaction, proven exhaustively.** Not "the camera name is absent" —
   *nothing identifying is present*, checked by serialising the payload and
   searching it for every identifying value that went in. The fields that leak
   are the ones nobody thought to write a test for.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.assistant.locality import (
    CLOUD_SAFE_KEYS,
    Destination,
    GenerationPolicy,
    Operation,
    for_cloud,
)
from app.assistant.payloads import BriefingPayload, NarrationPayload

NOW = datetime(2026, 9, 15, 2, 0, tzinfo=timezone.utc)

#: Deliberately recognisable. If any of these survive redaction, the string
#: search below finds them — which is the point of choosing them rather than
#: realistic-looking values.
CAMERA = "Block-C gate"
ZONE = "Residents car park"
INCIDENT = uuid.UUID("deadbeef-1234-5678-9abc-def012345678")


def narration() -> NarrationPayload:
    return NarrationPayload(
        incident_id=INCIDENT,
        crime_class="Robbery",
        source="MODEL",
        priority="CRITICAL",
        status="RESOLVED",
        confidence=0.91,
        weapon_signal=True,
        detected_at=NOW,
        onset_at=NOW - timedelta(seconds=6),
        camera_name=CAMERA,
        zone_name=ZONE,
        timeline=((NOW, "AUTO_PENDING", "SYSTEM"),),
        guard_outcome="REAL_INCIDENT",
        dismissal_reason=None,
    )


def briefing() -> BriefingPayload:
    return BriefingPayload(
        generated_at=NOW,
        window_start=NOW - timedelta(hours=8),
        window_end=NOW,
        by_class={"Robbery": 3, "Fighting": 1},
        by_priority={"CRITICAL": 3, "HIGH": 1},
        total=4,
        dismissed=1,
        resolved=2,
        camera_health={"HEALTHY": 7},
        unresolved=((INCIDENT, "Robbery", "CRITICAL", CAMERA),),
        busiest_zone=ZONE,
        busiest_camera=CAMERA,
        trailing_7day_average=2.0,
    )


# ── the default is the requirement ────────────────────────────────────────────


def test_generation_is_local_out_of_the_box():
    """FR-M12-12. No configuration, no admin action: nothing leaves."""
    assert GenerationPolicy().destination(Operation.GENERATION) is Destination.LOCAL


def test_a_reachable_cloud_model_is_not_a_reason_to_use_one():
    """**The failure this task exists to prevent.** A cloud endpoint being
    configured must not silently start sending incident data — FR-M12-12 says
    local *in connected mode as well as partitioned*, and the whole point of
    D21 is that this is not the same question task 6.3 answers."""
    policy = GenerationPolicy(cloud_generation_enabled=False, cloud_configured=True)
    assert policy.destination(Operation.GENERATION) is Destination.LOCAL


def test_permission_without_a_configured_endpoint_stays_local():
    """ "Allowed" and "available" are different facts; neither alone sends
    anything."""
    policy = GenerationPolicy(cloud_generation_enabled=True, cloud_configured=False)
    assert policy.destination(Operation.GENERATION) is Destination.LOCAL


def test_generation_goes_to_the_cloud_only_when_both_are_true():
    policy = GenerationPolicy(cloud_generation_enabled=True, cloud_configured=True)
    assert policy.destination(Operation.GENERATION) is Destination.CLOUD


def test_classification_may_use_the_cloud_regardless_of_the_setting():
    """FR-M12-13 says so explicitly, and the reason is worth keeping straight:
    intent classification sees only *the user's own question*. "how many fights
    last week" says nothing about the estate; the **answer** does."""
    policy = GenerationPolicy(cloud_generation_enabled=False, cloud_configured=True)
    assert policy.destination(Operation.CLASSIFICATION) is Destination.CLOUD


def test_the_policy_is_frozen():
    import dataclasses

    with pytest.raises(dataclasses.FrozenInstanceError):
        GenerationPolicy().cloud_generation_enabled = True  # type: ignore[misc]


# ── FR-M12-13: what is transmitted, stated and true ───────────────────────────


def test_the_statement_matches_what_the_policy_actually_does():
    """FR-M12-13 requires the admin panel to *"state in plain language exactly
    what is transmitted"*. A sentence written beside the switch drifts from it;
    this one is generated from the same method that makes the decision."""
    local = GenerationPolicy().explain()
    assert "leaves this site" in local.lower() or "nothing" in local.lower()

    cloud = GenerationPolicy(cloud_generation_enabled=True, cloud_configured=True).explain()
    assert "never sent" in cloud
    assert "camera names" in cloud and "incident identifiers" in cloud


def test_permission_without_an_endpoint_says_why_nothing_changed():
    """An admin who turns the switch on and reads "nothing leaves this site" is
    owed the reason. Saying only that generation is local would be true and
    would look like the switch was broken."""
    text = GenerationPolicy(cloud_generation_enabled=True, cloud_configured=False).explain()
    assert "no cloud model is configured" in text
    assert "not being used" in text


def test_the_plain_local_statement_does_not_mention_a_cloud_model():
    """The ordinary case reads cleanly — a caveat about a feature nobody
    enabled is noise on the screen every admin sees."""
    text = GenerationPolicy().explain()
    assert "cloud" not in text.lower()


# ── the redaction, proven rather than asserted ────────────────────────────────


@pytest.mark.parametrize("payload", [narration(), briefing()])
def test_nothing_identifying_survives_redaction(payload):
    """**The one to read first.**

    Not "the camera name is absent" — *no identifying value is present anywhere
    in the serialised output*. Checked by searching the JSON for every
    recognisable thing that went in, because the field that leaks is the one
    nobody thought to name in an assertion.
    """
    sent = json.dumps(for_cloud(payload), default=str)

    for forbidden in (CAMERA, ZONE, str(INCIDENT), INCIDENT.hex, "deadbeef"):
        assert forbidden not in sent, f"{forbidden!r} reached a cloud-bound payload"

    # Times identify an event as surely as a name does: "02:00 last Tuesday at
    # the Block-C gate" is the example FR-M12-12 itself objects to.
    for year in ("2026", "T02:", "02:00"):
        assert year not in sent, f"a timestamp fragment {year!r} reached the payload"


@pytest.mark.parametrize("payload", [narration(), briefing()])
def test_the_payload_contains_only_the_permitted_keys(payload):
    """Enumerated rather than filtered: a field added to `NarrationPayload`
    tomorrow cannot start being transmitted, because this asserts the whole
    shape rather than the absence of known-bad names."""
    assert set(for_cloud(payload)) == CLOUD_SAFE_KEYS


def test_counts_and_classes_do_survive():
    """The redaction has to leave something, or the feature is pointless —
    FR-M12-13 permits *"counts and classes only"*."""
    sent = for_cloud(briefing())
    assert sent["total"] == 4
    assert sent["counts_by_class"] == {"Robbery": 3, "Fighting": 1}
    assert sent["counts_by_priority"] == {"CRITICAL": 3, "HIGH": 1}


def test_a_narration_reduces_to_almost_nothing_and_that_is_correct():
    """One incident's narrative is inherently about a place at a time. Strip
    those and there is no narrative left — which is an argument for keeping
    generation local, not for sending more."""
    sent = for_cloud(narration())
    assert sent["total"] == 1
    assert sent["counts_by_class"] == {"Robbery": 1}
    assert "camera_name" not in sent


def test_redaction_is_enumerative_not_subtractive():
    """A subtractive redactor copies the payload and deletes known-sensitive
    fields, so it leaks everything added later. This asserts the implementation
    builds a fresh structure: an unknown field on the input changes nothing
    about the output's shape.
    """
    import dataclasses

    extended = dataclasses.replace(narration(), trail_summary="walked from Block C to the gate")
    sent = for_cloud(extended)
    assert set(sent) == CLOUD_SAFE_KEYS
    assert "Block C" not in json.dumps(sent)


def test_the_dismissal_rate_is_rounded_rather_than_a_fingerprint():
    """A rate of 0.33333333333 over a small estate is closer to an identifier
    than a statistic — it says how many incidents there were."""
    sent = for_cloud(briefing())
    assert len(str(sent["dismissal_rate"]).split(".")[-1]) <= 3
