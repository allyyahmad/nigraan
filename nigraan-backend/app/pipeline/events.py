"""`DetectionEvent` and the `detection` stream publisher — M03, FR-M03-07.

**One stream, discriminated by `source`.** `MODULES_v2.md` §M03 is explicit:
detections, zone-rule firings and panic presses all travel the single
`detection` stream and are told apart by the `source` field. Separate streams
per source would need separate consumer groups, separate ordering guarantees
and separate replay logic, and would make FR-M03-18's cross-source duplicate
suppression a distributed problem instead of a local one.

**A stream, not pub/sub, and that is BDR-004.** Pub/sub drops anything published
while no subscriber is listening — so every detection during a consumer restart
would be lost, silently, with nothing anywhere recording that it happened.
A stream retains the entry until a consumer acknowledges it (NFR-REL-7).

This module is the *producer* side and belongs to M03. The consumer is
`app/incidents/triage_consumer.py` and belongs to M06. They share only this
file, which is the seam plan §7 names.
"""

from __future__ import annotations

import json
import logging
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

import redis.asyncio as aioredis

from app.models.incident import CrimeClass, IncidentSource

# The stream, and the consumer group that reads it.
STREAM = "detection"
GROUP = "triage"

# Bumped when the payload shape changes incompatibly. A consumer that meets a
# version it does not understand must refuse the message loudly rather than
# guess at it — a half-understood detection is worse than a missing one.
SCHEMA_VERSION = 1

# Bound on the stream's length. Approximate (`~`) so Redis can trim on macro-node
# boundaries, which is dramatically cheaper. At eight cameras this is days of
# headroom; it exists so an unconsumed stream cannot exhaust memory on the edge
# host, which has 8 GB and other things to do.
MAX_STREAM_LEN = 100_000

log = logging.getLogger(__name__)


def _known_sources(raw: Any) -> list[str]:
    """The contributing sources this build understands, and only those.

    **An unknown label is dropped, not raised on** — and that asymmetry with
    `source` and `crime_class` is the point. Those two name what the incident
    *is*; a value we cannot read makes the event meaningless, so refusing it is
    right. `contributing_sources` is FR-M03-18's supplementary "what agreed with
    what", and losing one label must never cost the incident that carries it.

    The cost of not doing this was not theoretical. M03 is a separate process on
    the other side of a Redis stream, so its vocabulary can move ahead of this
    one's; the column is JSONB and keeps whatever it is given; and `IncidentOut`
    declares `list[IncidentSource]`. One unrecognised string therefore took out
    `GET /incidents` **entirely** — not the row, the whole page — and a browser
    reports that 500 as a CORS failure, which sends the search somewhere else
    completely.
    """
    if not raw:
        return []
    known, unknown = [], []
    for value in raw:
        try:
            known.append(IncidentSource(value).value)
        except ValueError:
            unknown.append(str(value))
    if unknown:
        log.warning(
            "dropping contributing source(s) this build does not know: %s — "
            "the incident is kept; see FR-M03-18",
            ", ".join(unknown),
        )
    return known


@dataclass(frozen=True, slots=True)
class DetectionEvent:
    """What M03 publishes when something happened worth an incident.

    Field set is FR-M03-07's `(camera_id, timestamp, crime_class, confidence,
    bbox, modality, correlation_id)` plus the three the later requirements
    added: `event_onset_time` (FR-M03-05a, FR-M05-01a — evidence is anchored to
    onset, not to detection, because detection lags onset by 5–7 s),
    `weapon_signal` (BDR-007) and `contributing_sources` (FR-M03-18).
    """

    camera_id: uuid.UUID
    source: IncidentSource
    crime_class: CrimeClass
    confidence: float
    detection_time: datetime

    event_onset_time: datetime | None = None
    weapon_signal: bool = False
    zone_id: uuid.UUID | None = None
    #: **Normalised [0, 1], not pixels.** Every box in this system is
    #: normalised at the detector, because FR-M02-01 lets a camera switch to a
    #: sub-stream at a different resolution mid-run and a pixel box would then
    #: describe a rectangle that has moved. This field was annotated `int` and
    #: populated by nothing at all until task 4.4 needed it for FR-M05-02's
    #: keyframe overlay.
    bbox: tuple[float, float, float, float] | None = None
    modality: str | None = None
    correlation_id: str | None = None
    contributing_sources: list[str] = field(default_factory=list)
    #: FR-M03-18. Set by the publisher when the *other* source — a zone rule
    #: for a model event, the classifier for a zone event — fired on this camera
    #: inside the correlation window **and the two detections overlap**. It
    #: asks M06 to fold this event into that open incident rather than raise a
    #: second one. Optional, so schema version 1 entries without it still read.
    corroborates: bool = False
    #: D67: the same crime named repeatedly on this camera, so HIGH (M06 decides).
    sustained: bool = False
    #: D67: raises this camera's open MEDIUM alert rather than opening a second.
    upgrades: bool = False

    # ── wire format ───────────────────────────────────────────────────────────

    def to_fields(self) -> dict[str, str]:
        """Redis stream entries are flat string maps.

        The payload goes in one JSON field rather than spread across many:
        a flat map has no types, so every consumer would re-parse `"false"` and
        `"0.93"` by hand and one of them would eventually get it wrong. `v` sits
        outside the JSON so a consumer can check the version without parsing.
        """
        body: dict[str, Any] = asdict(self)
        body["camera_id"] = str(self.camera_id)
        body["zone_id"] = str(self.zone_id) if self.zone_id else None
        body["source"] = self.source.value
        body["crime_class"] = self.crime_class.value
        body["detection_time"] = self.detection_time.isoformat()
        body["event_onset_time"] = (
            self.event_onset_time.isoformat() if self.event_onset_time else None
        )
        body["bbox"] = list(self.bbox) if self.bbox is not None else None
        return {"v": str(SCHEMA_VERSION), "payload": json.dumps(body)}

    @classmethod
    def from_fields(cls, fields: dict[bytes | str, bytes | str]) -> DetectionEvent:
        """Rebuild an event read off the stream. Raises on anything unusable.

        **Every enum on the way in is coerced through its own type**, so a value
        this build does not know is caught here at the process boundary rather
        than three hops later. `contributing_sources` was the exception — it
        passed raw strings through to a JSONB column that `IncidentOut` then
        declares as `list[IncidentSource]`, so one unrecognised label made the
        *entire* incident listing 500. See `_known_sources`.
        """

        def get(key: str) -> str | None:
            return _field(fields, key)

        if get("kind") == WeaponSignal.KIND:
            # A weapon signal is not a detection and must never become an
            # incident (BDR-007). The consumer branches on `kind` first; reaching
            # here means it did not, and refusing loudly beats a Shooting
            # incident built from a knife.
            raise ValueError("a weapon_signal entry is not a DetectionEvent")

        raw_version = get("v")
        if raw_version is None or int(raw_version) != SCHEMA_VERSION:
            raise ValueError(f"unsupported detection schema version {raw_version!r}")

        raw_payload = get("payload")
        if raw_payload is None:
            raise ValueError("detection entry has no payload")
        body = json.loads(raw_payload)

        def when(value: str | None) -> datetime | None:
            if not value:
                return None
            parsed = datetime.fromisoformat(value)
            # Naive timestamps are treated as UTC rather than as local time.
            # The alternative silently shifts every evidence window by the host
            # timezone, which on a Karachi edge box is five hours of wrong clip.
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)

        detection_time = when(body["detection_time"])
        if detection_time is None:
            raise ValueError("detection entry has no detection_time")

        bbox = body.get("bbox")

        return cls(
            contributing_sources=_known_sources(body.get("contributing_sources")),
            camera_id=uuid.UUID(body["camera_id"]),
            source=IncidentSource(body["source"]),
            crime_class=CrimeClass(body["crime_class"]),
            confidence=float(body["confidence"]),
            detection_time=detection_time,
            event_onset_time=when(body.get("event_onset_time")),
            weapon_signal=bool(body.get("weapon_signal", False)),
            zone_id=uuid.UUID(body["zone_id"]) if body.get("zone_id") else None,
            bbox=tuple(float(v) for v in bbox) if bbox else None,
            modality=body.get("modality"),
            correlation_id=body.get("correlation_id"),
            corroborates=bool(body.get("corroborates", False)),
            sustained=bool(body.get("sustained", False)),
            upgrades=bool(body.get("upgrades", False)),
        )


def _field(fields: dict, key: str) -> str | None:
    for k, v in fields.items():
        name = k.decode() if isinstance(k, bytes) else k
        if name == key:
            return v.decode() if isinstance(v, bytes) else v
    return None


def entry_kind(fields: dict) -> str:
    """`detection` or `weapon_signal` — what the consumer branches on first."""
    return _field(fields, "kind") or "detection"


@dataclass(frozen=True, slots=True)
class WeaponSignal:
    """A confirmed, unsuppressed weapon on a camera — FR-M03-09/10/11, BDR-007.

    **On the `detection` stream, and never an incident.** MODULES §M03 puts the
    weapon signal on the one stream "discriminated by source"; it carries
    `kind = weapon_signal` outside the payload so the consumer can branch
    without decoding a `DetectionEvent` it would have to refuse. M06 attaches
    it to an open action or zone alert on the camera — raising that incident's
    priority by one level — or, if there is none, does nothing: the signal is
    also held in Redis for the correlation window, and an alert raised inside
    it picks the weapon up at creation (WORKFLOW B3 steps 6-7).
    """

    KIND = "weapon_signal"

    camera_id: uuid.UUID
    label: str
    confidence: float
    detected_at: datetime
    bbox: tuple[float, float, float, float] | None = None
    correlation_id: str | None = None

    def to_fields(self) -> dict[str, str]:
        body = {
            "source": "WEAPON",
            "camera_id": str(self.camera_id),
            "label": self.label,
            "confidence": self.confidence,
            "detected_at": self.detected_at.isoformat(),
            "bbox": list(self.bbox) if self.bbox is not None else None,
            "correlation_id": self.correlation_id,
        }
        return {"v": str(SCHEMA_VERSION), "kind": self.KIND, "payload": json.dumps(body)}

    @classmethod
    def from_fields(cls, fields: dict) -> WeaponSignal:
        if _field(fields, "kind") != cls.KIND:
            raise ValueError("not a weapon_signal entry")
        raw = _field(fields, "payload")
        if raw is None:
            raise ValueError("weapon_signal entry has no payload")
        body = json.loads(raw)
        at = datetime.fromisoformat(body["detected_at"])
        bbox = body.get("bbox")
        return cls(
            camera_id=uuid.UUID(body["camera_id"]),
            label=str(body["label"]),
            confidence=float(body["confidence"]),
            detected_at=at if at.tzinfo else at.replace(tzinfo=timezone.utc),
            bbox=tuple(float(v) for v in bbox) if bbox else None,
            correlation_id=body.get("correlation_id"),
        )


async def publish(redis: aioredis.Redis, event: DetectionEvent | WeaponSignal) -> str:
    """Append an event to the stream. Returns the Redis message id.

    That id is the idempotency key the consumer derives the incident id from —
    see `triage_consumer.incident_id_for`.
    """
    message_id = await redis.xadd(
        STREAM, event.to_fields(), maxlen=MAX_STREAM_LEN, approximate=True
    )
    return message_id.decode() if isinstance(message_id, bytes) else message_id
