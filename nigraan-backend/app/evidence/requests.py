"""The `evidence` stream — what M06 asks M02 for, and when — task 4.4.

M06 decides that an incident deserves a clip; only M02 can cut one, because the
frames are in its memory and nowhere else (`app/pipeline/evidence_buffer.py`
says why they cannot be in Redis). This module is the seam between them.

**A stream, not a Celery task, and the reason is that Celery cannot do the
work.** `celery_app` names evidence extraction as deferred work and it is — but
a Celery worker is a different process with no frames in it, so routing through
one would buy the deferral and then need a second hop to reach the buffer
anyway. The deferral is a property of the *request*, so it travels on the
request: `not_before` is a timestamp in the payload, and the consumer that owns
the frames is the one that waits.

**Durability is the point of the choice.** FR-M05-01b defers extraction by 20 s,
which is 20 s in which the pipeline can restart. A stream entry survives that
and is redelivered through the pending-entries list; a `call_later` would not,
and the incident would keep its clip only when nothing went wrong.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import redis.asyncio as aioredis

# The stream, and the consumer group that reads it.
STREAM = "evidence"
GROUP = "extractor"

#: Bumped when the payload shape changes incompatibly — same contract as the
#: `detection` stream: a consumer meeting a version it does not understand
#: refuses loudly rather than guessing.
SCHEMA_VERSION = 1

#: One entry per incident that earns a clip, so this is bounded by the incident
#: rate rather than the frame rate. Generous, because an entry only leaves when
#: a clip has been written and losing one loses an incident's evidence.
MAX_STREAM_LEN = 10_000


@dataclass(frozen=True, slots=True)
class ExtractionRequest:
    """Cut `[onset − pre, onset + post]` for this incident, not before `not_before`.

    **`onset`, resolved by the publisher, not the consumer.** FR-M05-01a anchors
    the window to `event_onset_time`, which the aggregator sets on escalation —
    but a zone rule and a panic press have no run to escalate and no onset, so
    for them the detection *is* the onset. Resolving it here means the consumer
    has one timestamp to reason about and no branch that could pick the wrong
    one; `onset_is_estimated` records which kind it was, because a clip anchored
    to a detection carries the 5–7 s lag FR-M05-01a warns about and a reviewer
    should be able to tell.
    """

    incident_id: uuid.UUID
    camera_id: uuid.UUID
    onset: datetime
    not_before: datetime
    onset_is_estimated: bool = False
    #: Normalised [0, 1] frame coordinates, matching every other box in the
    #: system — FR-M05-02's overlay is drawn against each keyframe's own size,
    #: which is not necessarily the size the detection was made at (FR-M02-01
    #: allows a mid-run switch to a sub-stream).
    bbox: tuple[float, float, float, float] | None = None
    priority: str | None = None
    #: **NFR-OBS-2's fourth hop.** The requirement traces one id from the frame
    #: batch through detection, incident creation, *evidence capture* and
    #: notification — and evidence capture happens in a different process, on
    #: the other side of this stream. Without carrying it here the chain ended
    #: at the incident, and the clip nobody could tie back to it was the whole
    #: point of tracing.
    correlation_id: str | None = None
    #: Only the three stills, cut at once from what the buffer already holds. The
    #: full clip needs the post-roll plus an encode (30-60 s on a busy host); an
    #: operator decides in ten, so the stills go out first and the clip's row,
    #: written later, replaces them.
    stills_only: bool = False

    # ── wire format ───────────────────────────────────────────────────────────

    def to_fields(self) -> dict[str, str]:
        body: dict[str, Any] = {
            "incident_id": str(self.incident_id),
            "camera_id": str(self.camera_id),
            "onset": self.onset.isoformat(),
            "not_before": self.not_before.isoformat(),
            "onset_is_estimated": self.onset_is_estimated,
            "bbox": list(self.bbox) if self.bbox else None,
            "priority": self.priority,
            "correlation_id": self.correlation_id,
            "stills_only": self.stills_only,
        }
        return {"v": str(SCHEMA_VERSION), "payload": json.dumps(body)}

    @classmethod
    def from_fields(cls, fields: dict[bytes | str, bytes | str]) -> ExtractionRequest:
        """Rebuild a request read off the stream. Raises on anything unusable."""

        def get(key: str) -> str | None:
            for k, v in fields.items():
                name = k.decode() if isinstance(k, bytes) else k
                if name == key:
                    return v.decode() if isinstance(v, bytes) else v
            return None

        version = int(get("v") or 0)
        if version != SCHEMA_VERSION:
            raise ValueError(f"evidence request schema v{version}, expected v{SCHEMA_VERSION}")

        body = json.loads(get("payload") or "{}")
        bbox = body.get("bbox")
        return cls(
            incident_id=uuid.UUID(body["incident_id"]),
            camera_id=uuid.UUID(body["camera_id"]),
            onset=_utc(body["onset"]),
            not_before=_utc(body["not_before"]),
            onset_is_estimated=bool(body.get("onset_is_estimated")),
            bbox=tuple(bbox) if bbox else None,
            priority=body.get("priority"),
            correlation_id=body.get("correlation_id"),
            stills_only=bool(body.get("stills_only")),
        )


def _utc(raw: str) -> datetime:
    """Parse an ISO timestamp, assuming UTC when it carries no offset.

    Naive timestamps are never correct here, but they do arrive: a datetime read
    back from a column declared `timezone=True` on a driver that lost the offset
    is naive, and comparing it to an aware `now()` raises rather than misbehaves.
    Normalising at the boundary keeps that failure out of the arithmetic.
    """
    parsed = datetime.fromisoformat(raw)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


async def request_extraction(redis: aioredis.Redis, request: ExtractionRequest) -> str:
    """Append a request to the stream. Returns the Redis message id."""
    message_id = await redis.xadd(
        STREAM, request.to_fields(), maxlen=MAX_STREAM_LEN, approximate=True
    )
    return message_id.decode() if isinstance(message_id, bytes) else message_id
