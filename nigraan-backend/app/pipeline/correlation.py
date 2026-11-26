"""What each detection source leaves behind for the others — FR-M03-11/18.

Three short-lived facts per camera, each a Redis key whose TTL *is* the
correlation window (`ZONE_CORRELATION_WINDOW_SECONDS`, default 30 s), so there
is no sweeper to forget:

- `modelseen:{camera}` — the classifier raised an event here, and where.
- `zonecam:{camera}`   — a zone rule raised an Intrusion here, and where.
- `weaponseen:{camera}` — a confirmed, unsuppressed weapon is held here
  (WORKFLOW B3 step 7: "the signal is held for the window").

**Each value is the detection's box**, not just a flag, because FR-M03-18
folds two events into one incident only "where the detections overlap
spatially". A fight at one end of a car park and an intrusion at the other are
two occurrences on one camera, and folding them would hide one. Where either
box is unknown the overlap is assumed — the requirement's purpose is one row
per occurrence, and with no box there is no evidence of a second.

Redis rather than process memory for the reason `zones/publisher.py` gives: the
zone and model publishers run in different tasks and may one day run in
different processes, and a local dict would correlate per worker.
"""

from __future__ import annotations

import json
import uuid

import redis.asyncio as aioredis

from app.core.config import settings

Box = tuple[float, float, float, float]

_MODEL = "modelseen"
_ZONE = "zonecam"
_WEAPON = "weaponseen"


def _key(prefix: str, camera_id: uuid.UUID) -> str:
    return f"{prefix}:{camera_id}"


def _window() -> int:
    return settings.ZONE_CORRELATION_WINDOW_SECONDS


async def _note(redis: aioredis.Redis, prefix: str, camera_id: uuid.UUID, body: dict) -> None:
    await redis.set(_key(prefix, camera_id), json.dumps(body), ex=_window())


async def _read(redis: aioredis.Redis, prefix: str, camera_id: uuid.UUID) -> dict | None:
    raw = await redis.get(_key(prefix, camera_id))
    if raw is None:
        return None
    if isinstance(raw, bytes):
        raw = raw.decode()
    try:
        body = json.loads(raw)
    except ValueError:
        # A pre-5.9a writer stored the bare flag "1": present, location unknown.
        return {}
    return body if isinstance(body, dict) else {}


async def note_model(redis: aioredis.Redis, camera_id: uuid.UUID, bbox: Box | None) -> None:
    await _note(redis, _MODEL, camera_id, {"bbox": list(bbox) if bbox else None})


async def note_zone(redis: aioredis.Redis, camera_id: uuid.UUID, bbox: Box | None) -> None:
    await _note(redis, _ZONE, camera_id, {"bbox": list(bbox) if bbox else None})


async def model_seen(redis: aioredis.Redis, camera_id: uuid.UUID) -> dict | None:
    return await _read(redis, _MODEL, camera_id)


async def zone_seen(redis: aioredis.Redis, camera_id: uuid.UUID) -> dict | None:
    return await _read(redis, _ZONE, camera_id)


async def hold_weapon(
    redis: aioredis.Redis,
    camera_id: uuid.UUID,
    *,
    label: str,
    confidence: float,
    bbox: Box | None,
) -> None:
    """Hold a confirmed weapon for the window — refreshed while it stays in view."""
    await _note(
        redis,
        _WEAPON,
        camera_id,
        {"label": label, "confidence": confidence, "bbox": list(bbox) if bbox else None},
    )


async def held_weapon(redis: aioredis.Redis, camera_id: uuid.UUID) -> dict | None:
    return await _read(redis, _WEAPON, camera_id)


def overlaps(a, b) -> bool:
    """Whether two normalised boxes share any area. Unknown counts as overlap."""
    if not a or not b:
        return True
    ax1, ay1, ax2, ay2 = (float(v) for v in a)
    bx1, by1, bx2, by2 = (float(v) for v in b)
    return min(ax2, bx2) > max(ax1, bx1) and min(ay2, by2) > max(ay1, by1)


def corroborated_by(seen: dict | None, bbox) -> bool:
    """The other source fired inside the window and its box overlaps ours."""
    return seen is not None and overlaps(seen.get("bbox"), bbox)


__all__ = [
    "corroborated_by",
    "held_weapon",
    "hold_weapon",
    "model_seen",
    "note_model",
    "note_zone",
    "overlaps",
    "zone_seen",
]
