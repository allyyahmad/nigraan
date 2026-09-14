"""The `missed-clips` stream — what M07 asks M02 for — FR-M07-08, task 4.7.

**Separate from the consumer, and the separation is load-bearing.** The API
publishes on this stream and the pipeline reads it; if the two lived in one
module the API would import OpenCV, the face detector and the ring buffer to
name a Redis key. `app/evidence/requests.py` is split from its consumer for the
same reason, and `app/pipeline/snapshots.py` exists entirely because of it.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import redis.asyncio as aioredis

from app.evidence import storage

STREAM = "missed-clips"
GROUP = "missed-extractor"
SCHEMA_VERSION = 1

#: Bounded by the operator-report rate, which is a handful a day at most.
MAX_STREAM_LEN = 1_000

BLOCK_MS = 5_000


def clip_key(missed_id: uuid.UUID) -> str:
    """Its own prefix, under the public one.

    Not `evidence/{id}/`: these are training artefacts, not an incident's
    evidence, and FR-M05-08's 90-day lifecycle is a retention promise about
    *evidence*. Keeping them apart means either policy can change without
    silently rewriting the other — and the prefix says which is which without
    reading the database.
    """
    return f"{storage.PUBLIC_PREFIX}/missed/{missed_id}/clip.mp4"


@dataclass(frozen=True, slots=True)
class MissedClipRequest:
    """Cut the window around a reported miss and attach it to the row."""

    missed_id: uuid.UUID
    camera_id: uuid.UUID
    event_ts: datetime

    def to_fields(self) -> dict[str, str]:
        body: dict[str, Any] = {
            "missed_id": str(self.missed_id),
            "camera_id": str(self.camera_id),
            "event_ts": self.event_ts.isoformat(),
        }
        return {"v": str(SCHEMA_VERSION), "payload": json.dumps(body)}

    @classmethod
    def from_fields(cls, fields: dict[bytes | str, bytes | str]) -> MissedClipRequest:
        def get(key: str) -> str | None:
            for k, v in fields.items():
                name = k.decode() if isinstance(k, bytes) else k
                if name == key:
                    return v.decode() if isinstance(v, bytes) else v
            return None

        version = int(get("v") or 0)
        if version != SCHEMA_VERSION:
            raise ValueError(f"missed-clip request schema v{version}, expected v{SCHEMA_VERSION}")

        body = json.loads(get("payload") or "{}")
        parsed = datetime.fromisoformat(body["event_ts"])
        return cls(
            missed_id=uuid.UUID(body["missed_id"]),
            camera_id=uuid.UUID(body["camera_id"]),
            event_ts=parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc),
        )


async def request_clip(redis: aioredis.Redis, request: MissedClipRequest) -> str:
    message_id = await redis.xadd(
        STREAM, request.to_fields(), maxlen=MAX_STREAM_LEN, approximate=True
    )
    return message_id.decode() if isinstance(message_id, bytes) else message_id
