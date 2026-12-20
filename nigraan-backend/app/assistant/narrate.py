"""Turning a bounded payload into prose — FR-M12-03, FR-M12-04, FR-M12-05.

**Deterministic first, model second, and in that order for a reason.** A
narrator here receives a `NarrationPayload` or a `BriefingPayload` and **nothing
else** — no session, no query callable, no incident id it could look anything
up with. That is FR-M12-03's *"the model SHALL NOT receive database access,
arbitrary rows, or free-form retrieval"* expressed as a call signature rather
than as a promise, and `test_assistant_narration.py` asserts it by inspecting
the signature.

Task 6.3 adds a `LocalModelNarrator` behind the same Protocol. It will phrase
this better; it will not know more. FR-M12-12 says generation uses the **local**
model by default in connected mode as well as partitioned, so there is never a
version of this that sends *"three robberies at the Block-C gate last Tuesday at
02:00"* off the premises unless an admin has explicitly turned that on
(FR-M12-13) — and then with names and ids redacted.

**Why the deterministic narrator is not a placeholder.** FR-M12-05 restricts
model generation to *"scheduled or explicitly-requested operations"* because the
local model competes with the detection pipeline for CPU (risk R15). Something
has to produce a narrative when a model would be too expensive or is not
loaded, and a briefing that fails to generate is worse than one written plainly.
It also gives 6.3 a baseline to be compared against: if the model's prose is not
better than this, it is not worth the cores.
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol, runtime_checkable
from zoneinfo import ZoneInfo

from app.assistant.payloads import BriefingPayload, NarrationPayload
from app.core.config import settings

#: Statuses rendered as a phrase rather than a token, so an operator reads a
#: sentence instead of an enum.
_STATUS_PHRASE = {
    "DETECTED": "was detected",
    "PENDING_VERIFICATION": "is waiting for an operator to verify it",
    "VERIFIED": "was verified",
    "DISPATCHED": "was dispatched to a guard",
    "ACKNOWLEDGED": "was acknowledged by the guard",
    "ON_SCENE": "has a guard on scene",
    "RESOLVED": "was resolved",
    "DISMISSED": "was dismissed",
}

# Keyed by `GuardOutcome` as guards record it. This listed `FALSE_ALARM` and
# `UNABLE_TO_VERIFY`, values the enum never had, so every resolved incident
# was narrated as "The guard recorded NOTHING_FOUND." (found in F5).
_OUTCOME_PHRASE = {
    "REAL_INCIDENT": "the guard confirmed it was real",
    "NOTHING_FOUND": "the guard found nothing there",
    "ALREADY_RESOLVED": "it was over before the guard arrived",
}


@runtime_checkable
class Narrator(Protocol):
    """The seam task 6.3 fills.

    **Both methods take a payload and nothing else.** An implementation cannot
    reach the database because it is never handed anything that could.
    """

    def narrate(self, payload: NarrationPayload) -> str: ...

    def brief(self, payload: BriefingPayload) -> str: ...


def _when(moment: datetime) -> str:
    """On the estate's clock, as every screen shows it: a UTC hour read as local was 5 h out."""
    if moment.tzinfo is not None:
        moment = moment.astimezone(ZoneInfo(settings.SITE_TIMEZONE))
    return moment.strftime("%d %b at %H:%M")


#: What the incident is, as a noun the sentence can carry ("a high-priority robbery").
_NOUN = {
    "Fighting": "fight",
    "Assault": "assault",
    "Robbery": "robbery",
    "Shooting": "shooting",
    "Intrusion": "intrusion",
    "UNCLASSIFIED": "alert the model could not name",
    "CAMERA_OFFLINE": "camera loss",
}


def _noun(crime_class: str, source: str) -> str:
    if source == "PANIC" and crime_class == "UNCLASSIFIED":
        return "panic button alarm"
    return _NOUN.get(crime_class, crime_class.replace("_", " ").lower())


class PlainNarrator:
    """Rules, no model. Reads like a person wrote it in a hurry, which is fine.

    Every sentence is derived from a field on the payload; nothing is inferred,
    softened or embellished. An incident report that reads better than the
    evidence supports is worse than a blunt one.
    """

    def narrate(self, payload: NarrationPayload) -> str:
        parts: list[str] = []

        where = f"on {payload.camera_name}"
        if payload.zone_name:
            where += f" in {payload.zone_name}"

        # **`source` before `confidence`, and sometimes instead of it.** A zone
        # rule and a panic press carry confidence 0.0, and reporting "0%
        # confidence" for a deterministic rule reads as a failed detection
        # rather than a certainty. BDR-003 is the reason `source` exists.
        if payload.source == "ZONE_RULE":
            basis = "raised by the zone rule"
        elif payload.source == "PANIC":
            basis = "raised by a guard pressing the panic button"
        elif payload.source == "SYSTEM":
            basis = "raised by the system"
        else:
            basis = f"detected by the model at {payload.confidence:.0%} confidence"

        parts.append(
            f"A {payload.priority.lower()}-priority {_noun(payload.crime_class, payload.source)} "
            f"{where}, {basis} on {_when(payload.detected_at)}."
        )

        if payload.onset_at and payload.onset_at < payload.detected_at:
            lag = (payload.detected_at - payload.onset_at).total_seconds()
            parts.append(f"The event began about {lag:.0f} seconds before it was detected.")

        if payload.weapon_signal:
            # BDR-007: a weapon never raises an alert alone, it raises the
            # priority of one. Saying so keeps the reader from concluding the
            # system detected a weapon by itself.
            parts.append("A weapon signal accompanied it, which raised its priority.")

        if payload.auto_verified:
            parts.append("It was verified automatically, without a human confirming it first.")

        phrase = _STATUS_PHRASE.get(payload.status, f"is {payload.status}")
        parts.append(f"It {phrase}.")

        if payload.unassignable:
            parts.append("Nobody was on shift to attend it.")

        if payload.guard_outcome:
            parts.append(
                _OUTCOME_PHRASE.get(
                    payload.guard_outcome, f"The guard recorded {payload.guard_outcome}."
                ).capitalize()
                + "."
            )
        if payload.dismissal_reason:
            parts.append(
                f"It was dismissed as {payload.dismissal_reason.replace('_', ' ').lower()}."
            )

        if payload.timeline:
            first, last = payload.timeline[0], payload.timeline[-1]
            span = (last[0] - first[0]).total_seconds()
            count = len(payload.timeline)
            events = "1 event is" if count == 1 else f"{count} events are"
            if count == 1:
                parts.append(f"{events} recorded against it.")
            elif span < 60:
                parts.append(f"{events} recorded against it, within a minute.")
            else:
                minutes = round(span / 60)
                parts.append(
                    f"{events} recorded against it, over {minutes} minute{'' if minutes == 1 else 's'}."
                )

        if payload.trail_summary:
            parts.append(payload.trail_summary)

        # FR-M12-10: cite the incident. A narrative an operator cannot trace
        # back to a record is a story.
        parts.append(f"(Incident {payload.incident_id})")
        return " ".join(parts)

    def brief(self, payload: BriefingPayload) -> str:
        window = f"{_when(payload.window_start)} to {_when(payload.window_end)}"
        lines = [f"Overnight briefing for {window}.", ""]

        if payload.total == 0:
            lines.append("No incidents were raised overnight.")
        else:
            comparison = ""
            if payload.trailing_7day_average:
                ratio = payload.versus_average
                # Stated as a comparison rather than a verdict: "quiet" and
                # "busy" are the reader's call, and a system that editorialises
                # about its own numbers is one they stop reading.
                average = payload.trailing_7day_average
                if ratio < 0.1:
                    # **Not "0.0x".** Three incidents against an average of 84
                    # is a ratio of 0.036, and one decimal place renders that as
                    # zero — which reads as "nothing happened" on a night when
                    # three things did. Found by running it against the estate.
                    comparison = (
                        f" That is far below the trailing 7-day average of {average:.1f} a night."
                    )
                elif ratio >= 10:
                    comparison = (
                        f" That is more than {int(ratio)}x the trailing 7-day average of "
                        f"{average:.1f} a night, well above normal."
                    )
                else:
                    direction = "above" if ratio > 1 else "below"
                    comparison = (
                        f" That is {ratio:.1f}x the trailing 7-day average of "
                        f"{average:.1f} a night, {direction} normal."
                    )
            raised = "1 incident was" if payload.total == 1 else f"{payload.total} incidents were"
            lines.append(f"{raised} raised.{comparison}")

            if payload.by_priority:
                ordered = sorted(payload.by_priority.items(), key=lambda kv: -kv[1])
                lines.append(
                    "By priority: " + ", ".join(f"{count} {name}" for name, count in ordered) + "."
                )
            if payload.by_class:
                ordered = sorted(payload.by_class.items(), key=lambda kv: -kv[1])
                lines.append(
                    "By type: " + ", ".join(f"{count} {name}" for name, count in ordered) + "."
                )
            lines.append(
                f"{payload.dismissed} {'was' if payload.dismissed == 1 else 'were'} dismissed "
                f"and {payload.resolved} resolved "
                f"(a dismissal rate of {payload.dismissal_rate:.0%})."
            )

        if payload.busiest_camera:
            busiest = f"Busiest camera: {payload.busiest_camera}"
            if payload.busiest_zone:
                busiest += f"; busiest zone: {payload.busiest_zone}"
            lines.append(busiest + ".")

        if payload.camera_health:
            healthy = payload.camera_health.get("HEALTHY", 0)
            total = sum(payload.camera_health.values())
            trouble = {k: v for k, v in payload.camera_health.items() if k != "HEALTHY"}
            if trouble:
                detail = ", ".join(f"{count} {name.lower()}" for name, count in trouble.items())
                lines.append(f"Cameras: {healthy} of {total} healthy; {detail}.")
            else:
                lines.append(f"Cameras: all {total} healthy.")

        if payload.unresolved:
            lines.append("")
            lines.append(f"Still open ({len(payload.unresolved)}):")
            for incident_id, crime_class, priority, camera in payload.unresolved:
                lines.append(f"  - {priority} {crime_class} on {camera} ({str(incident_id)[:8]})")

        return "\n".join(lines)


__all__ = ["Narrator", "PlainNarrator"]
