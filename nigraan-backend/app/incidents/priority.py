"""Priority assignment and its routing consequences — FR-M06-02, FR-M06-02a.

Pure functions, in their own module, because **priority is not a display
field**. BDR-008 exists because it used to be: priority was computed carefully
and then used only for the siren and the sort order, while a CRITICAL
armed-robbery alert and a MEDIUM ambiguous-scuffle alert went through the same
two people in the same queue.

Everything here is a function of the event alone — no database, no clock, no
I/O — so the rules can be tested exhaustively rather than inferred from what
the consumer happened to do.
"""

from __future__ import annotations

from app.core.config import settings
from app.models.incident import CrimeClass, IncidentPriority, IncidentSource
from app.pipeline.events import DetectionEvent

# FR-M06-02's thresholds, set to the model's own scale (D66): see
# `PRIORITY_HIGH_CONFIDENCE` in `app/core/config.py` for the measurement.
HIGH_CONFIDENCE = settings.PRIORITY_HIGH_CONFIDENCE
MEDIUM_CONFIDENCE = settings.PRIORITY_MEDIUM_CONFIDENCE


#: Why Tier-2 gave no class when it **could not look**: out of time, the model
#: busy with another camera, a clip broken by a stall, an error, or no model.
#: FR-M03-17 routes these at MEDIUM, "Unclassified anomaly — review footage":
#: Tier-1 saw something, and nothing has said it was harmless. The other two
#: reasons are the model looking: `uncertain` (no class clearly ahead) is
#: logged at LOW, and `normal` is not published at all.
COULD_NOT_CLASSIFY = frozenset({"timeout", "busy", "clip-not-full", "error", "no-model"})


def tier2_unavailable(modality: str | None) -> str | None:
    """The `unavailable=` reason the learned path stamps into `modality`."""
    for part in (modality or "").split(":"):
        if part.startswith("unavailable="):
            return part.removeprefix("unavailable=")
    return None


def could_not_classify(crime_class: CrimeClass, unavailable: str | None) -> bool:
    """An `UNCLASSIFIED` because Tier-2 could not look, rather than looked."""
    return crime_class is CrimeClass.UNCLASSIFIED and unavailable in COULD_NOT_CLASSIFY


def surfaces(crime_class: CrimeClass, confidence: float, unavailable: str | None) -> bool:
    """Whether a learned detection would reach anyone, before the weapon bump.

    Shared with M03 (`learned_path.py`) so that a detection nobody will be
    shown does not take its camera's 30-second claim and block the
    classification of the next one — the fight that starts a few seconds later.
    """
    if crime_class is CrimeClass.UNCLASSIFIED:
        return could_not_classify(crime_class, unavailable)
    return confidence >= MEDIUM_CONFIDENCE


def is_high(confidence: float, *, sustained: bool = False) -> bool:
    """Whether a named learned detection is HIGH (D66, D67), before the weapon bump."""
    if sustained and confidence >= MEDIUM_CONFIDENCE:
        return True
    return confidence >= HIGH_CONFIDENCE


# Ordered low to high, so "raise by one level" is an index step.
_LADDER: tuple[IncidentPriority, ...] = (
    IncidentPriority.LOW,
    IncidentPriority.MEDIUM,
    IncidentPriority.HIGH,
    IncidentPriority.CRITICAL,
)


def raise_one_level(priority: IncidentPriority) -> IncidentPriority:
    """BDR-007. A weapon signal never raises an alert **alone**.

    It raises an existing alert's priority by one step — so a weapon detected
    with no underlying event produces nothing, and a weapon corroborating a HIGH
    detection produces CRITICAL. Saturates at CRITICAL rather than wrapping.
    """
    index = _LADDER.index(priority)
    return _LADDER[min(index + 1, len(_LADDER) - 1)]


def base_priority(
    event: DetectionEvent,
    zone_priority: IncidentPriority | None = None,
    *,
    zone_active: bool = False,
) -> IncidentPriority:
    """Priority before the weapon signal is applied.

    `zone_priority` is the zone's own `default_priority`, looked up by the
    caller when the event came from the rule engine. **The decision stays
    here**, in M06, rather than being carried on the event: FR-M06-02 is an M06
    requirement, and putting a priority into what M03 publishes would move it
    across a module boundary the whole design turns on.
    """
    # A panic press is a person saying "I need help now". There is no confidence
    # to threshold and nothing to classify; BDR-008 names it alongside a
    # weapon-corroborated detection as the other unambiguous case.
    if event.source is IncidentSource.PANIC:
        return IncidentPriority.CRITICAL

    # FR-M03-17. Tier-2 could not name a class, so there is a real anomaly with
    # no label. **Where it could not look** (out of time, busy, a broken clip,
    # an error, no model) it is routed at MEDIUM, as the SRS says: an operator
    # looks at it rather than it being dropped or given an invented class. D66
    # had logged these at LOW too, and on a loaded CPU, where every check timed
    # out, that left nothing at all on the operator's screen.
    #
    # **Where Tier-2 looked and was unsure** (D66), the model is saying "none
    # of my classes", which on the test clips was mostly normal footage: logged
    # at LOW, still written so analytics and the active-learning export see it.
    # An event with no reason recorded predates the distinction and keeps the
    # SRS's MEDIUM.
    if event.crime_class is CrimeClass.UNCLASSIFIED:
        reason = tier2_unavailable(event.modality)
        if reason is None or reason in COULD_NOT_CLASSIFY:
            return IncidentPriority.MEDIUM
        return IncidentPriority.LOW

    # **FR-M02-04a, stated precisely in SRS §FR-M02-04a**: MEDIUM, or HIGH when
    # the camera covers a zone that is *currently* active.
    #
    # Without this a camera going dark fell through to the confidence ladder
    # below, and `confidence = 0.0` — correct, because no model ran — put it at
    # LOW, which `rooms_for` routes to **nobody**. An incident no one is told
    # about is not a security event, and "a red tile that nobody is looking at,
    # at 03:00, is not a response".
    #
    # `zone_active` is whether the schedule is armed *now*, not whether a zone
    # exists: a perimeter camera failing during its night window is a different
    # fact from the same camera failing at noon.
    if event.crime_class is CrimeClass.CAMERA_OFFLINE:
        return IncidentPriority.HIGH if zone_active else IncidentPriority.MEDIUM

    # FR-M06-02: "Zone events default to HIGH, configurable per zone."
    #
    # The override arrived with the rule engine in Phase 3. HIGH remains the
    # fallback for a zone that has since been deleted — an incident whose zone
    # is gone is still an intrusion, and dropping it to LOW because the
    # configuration moved would be the wrong direction to fail in.
    if event.source is IncidentSource.ZONE_RULE:
        return zone_priority or IncidentPriority.HIGH

    if is_high(event.confidence, sustained=event.sustained):
        return IncidentPriority.HIGH
    if event.confidence >= MEDIUM_CONFIDENCE:
        return IncidentPriority.MEDIUM
    return IncidentPriority.LOW


def assign_priority(
    event: DetectionEvent,
    zone_priority: IncidentPriority | None = None,
    *,
    zone_active: bool = False,
) -> IncidentPriority:
    """FR-M06-02, complete: base priority, then the weapon bump."""
    priority = base_priority(event, zone_priority, zone_active=zone_active)
    if event.weapon_signal:
        priority = raise_one_level(priority)
    return priority


# ── Routing (FR-M06-02a) ──────────────────────────────────────────────────────

OPERATOR_ROOM = "role:OPERATOR"
COMMAND_ROOM = "role:SECURITY_COMMAND"


def rooms_for(priority: IncidentPriority) -> tuple[str, ...]:
    """Which rooms an incident of this priority is announced to.

    Straight from FR-M06-02a:

    - **CRITICAL** — operator **and** command, simultaneously.
    - **HIGH** — both queues at the same moment; either role may act.
    - **MEDIUM** — operator only.
    - **LOW** — *"silent log, no surface"*. No rooms at all.

    LOW returning an empty tuple is the point, not an oversight. A LOW incident
    is still written to the database, so it reaches analytics and the
    active-learning export; it simply never interrupts anybody. Emitting it
    "just in case" would reintroduce the alert fatigue SC-9 is measured on.
    """
    if priority in (IncidentPriority.CRITICAL, IncidentPriority.HIGH):
        return (OPERATOR_ROOM, COMMAND_ROOM)
    if priority is IncidentPriority.MEDIUM:
        return (OPERATOR_ROOM,)
    return ()
