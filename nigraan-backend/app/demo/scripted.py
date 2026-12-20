"""The scripted demo's shared state (DEMO ONLY, local).

The director (`demo/scripted/director.py`) plays the schedule in
`demo_config.json` and writes what it did to Redis; the API only reads it:

- `demo:state`            JSON: run id, loop start, which tiles show a crime now
- `demo:incident:{id}`    JSON: a scripted incident's video, onset second, full-clip key
- `demo:incidents`        set of scripted incident ids (never real detections)
- `demo:suspect`          set of sighting ids that are the scripted suspect
- `demo:trail`            JSON list of the suspect's scripted sightings this run
- `demo:commands`         list the API pushes "start" / "reset" onto

Every scripted incident is also written to the audit log as
`DEMO_SCRIPTED_DETECTION`, so it can be told apart from a model's detection.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta

from app.core.config import settings
from app.pipeline.reid.trail import Trail, TrailPoint
from app.utils.redis_client import get_redis

STATE = "demo:state"
INCIDENT = "demo:incident:{id}"
INCIDENTS = "demo:incidents"
SUSPECT = "demo:suspect"
TRAIL = "demo:trail"
COMMANDS = "demo:commands"


async def _json(key: str):
    raw = await (await get_redis()).get(key)
    return json.loads(raw) if raw else None


async def state() -> dict | None:
    return await _json(STATE)


async def incident(incident_id: uuid.UUID) -> dict | None:
    return await _json(INCIDENT.format(id=incident_id))


async def scripted_clip(incident_id: uuid.UUID) -> tuple[str, float] | None:
    """The full crime video's object key and the second the crime starts, for a scripted incident."""
    if not settings.DEMO_MODE:
        return None
    info = await incident(incident_id)
    if not info or not info.get("clip_key"):
        return None
    return info["clip_key"], float(info.get("onset_s", 0))


async def scripted_route(
    subject_sighting_id: uuid.UUID, subject_camera_id: uuid.UUID, subject_ts: datetime
) -> Trail | None:
    """The scripted suspect's trail: his fixed sightings so far, in time order. `None` for anyone else."""
    if not settings.DEMO_MODE:
        return None
    redis = await get_redis()
    if not await redis.sismember(SUSPECT, str(subject_sighting_id)):
        return None
    seen = json.loads(await redis.get(TRAIL) or "[]")
    # The video loops: only the sightings of the loop this person was chosen in.
    loop = float((await state() or {}).get("loop_seconds") or 150)
    seen = [
        s
        for s in seen
        if timedelta(seconds=-5)
        <= datetime.fromisoformat(s["ts"]) - subject_ts
        <= timedelta(seconds=loop)
    ]
    points = [
        TrailPoint(
            sighting_id=subject_sighting_id,
            camera_id=subject_camera_id,
            ts=subject_ts,
            score=1.0,
            is_subject=True,
        )
    ]
    for s in seen:
        points.append(
            TrailPoint(
                sighting_id=uuid.UUID(s["sighting_id"]),
                camera_id=uuid.UUID(s["camera_id"]),
                ts=datetime.fromisoformat(s["ts"]),
                score=float(s.get("score", 0.9)),
            )
        )
    points.sort(key=lambda p: p.ts)
    return Trail(
        subject_sighting_id=subject_sighting_id,
        points=points,
        blind_spots=[],
        threshold=settings.REID_CROSS_CAMERA_THRESHOLD,
        window=timedelta(minutes=settings.REID_TRAIL_MINUTES),
    )


async def command(name: str) -> None:
    await (await get_redis()).rpush(COMMANDS, name)
