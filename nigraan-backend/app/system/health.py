"""How the estate's system is doing, in two depths — B5, FR-M13-07, FR-M13-09.

- **`plain_status`**, for every signed-in role (FR-M13-09): how many cameras
  are being watched, whether detection is running, how full the disk is and
  how big the training export has grown (FR-M10-09b). Nothing technical, so a
  society manager need not hold ADMIN to know whether the system is working.
- **`service_health`**, for the administrator (FR-M13-07): each service's
  state from a signal it already gives off, the detection queue, the machine's
  load and memory, and the disk.

**No Docker socket.** Supervision stays with Docker's restart policies and
health checks, as FR-M13-07 requires; this only reads what each service
leaves behind (a heartbeat key, a probe's timestamp, a consumer group, an
answer to a ping). Giving the API the socket to ask Docker directly would hand
it root on the host.
"""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.camera import Camera, CameraStatus
from app.pipeline.events import GROUP, STREAM
from app.pipeline.snapshots import HEARTBEAT_KEY
from app.system import uplink

#: A heartbeat older than this means its service has stopped.
PIPELINE_STALE = timedelta(seconds=35)
#: The scheduler probes the link every 15 s; two missed rounds and more is a stop.
SCHEDULER_STALE = timedelta(seconds=60)


@dataclass
class Service:
    name: str
    state: str  # "ok" | "down" | "unknown"
    detail: str


@dataclass
class Health:
    services: list[Service] = field(default_factory=list)
    queue_length: int | None = None
    queue_pending: int | None = None
    streams_connected: int | None = None
    streams_total: int | None = None
    load_1m: float | None = None
    cpu_count: int | None = None
    memory_used_fraction: float | None = None
    disk_total_bytes: int = 0
    disk_free_bytes: int = 0


def _now() -> datetime:
    return datetime.now(timezone.utc)


def disk() -> tuple[int, int]:
    """Total and free bytes of the disk the stack's volumes live on."""
    usage = shutil.disk_usage("/")
    return usage.total, usage.free


def export_bytes(root: str | None = None) -> int | None:
    """The training export's size on disk (FR-M10-09b); None if it is not mounted."""
    root = root or settings.EXPORT_ROOT
    if not os.path.isdir(root):
        return None
    total = 0
    for folder, _, files in os.walk(root):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(folder, name))
            except OSError:
                continue
    return total


async def pipeline_heartbeat(redis) -> dict | None:
    raw = await redis.get(HEARTBEAT_KEY)
    if raw is None:
        return None
    try:
        beat = json.loads(raw)
        if _now() - datetime.fromisoformat(beat["ts"]) > PIPELINE_STALE:
            return None
        return beat
    except (ValueError, KeyError, TypeError):
        return None


async def camera_counts(db: AsyncSession) -> tuple[int, int]:
    """Cameras in service, and of those the ones whose last state is not offline."""
    total = await db.scalar(
        select(func.count()).select_from(Camera).where(Camera.is_active.is_(True))
    )
    offline = await db.scalar(
        select(func.count())
        .select_from(Camera)
        .where(Camera.is_active.is_(True), Camera.status == CameraStatus.OFFLINE)
    )
    return int(total or 0), int(total or 0) - int(offline or 0)


def _load() -> tuple[float | None, int | None, float | None]:
    """The one-minute load, the processor count, and memory in use, from /proc."""
    try:
        load = float(open("/proc/loadavg").read().split()[0])
    except (OSError, ValueError, IndexError):
        load = None
    used = None
    try:
        info = {}
        for line in open("/proc/meminfo"):
            key, value = line.split(":", 1)
            info[key] = int(value.split()[0])
        used = 1 - info["MemAvailable"] / info["MemTotal"]
    except (OSError, ValueError, KeyError, ZeroDivisionError):
        pass
    return load, os.cpu_count(), used


async def service_health(db: AsyncSession, redis) -> Health:
    health = Health()

    try:
        await db.execute(text("SELECT 1"))
        health.services.append(Service("Database", "ok", "Answering."))
    except Exception:  # noqa: BLE001 — any failure is "not answering"
        health.services.append(Service("Database", "down", "Not answering."))

    try:
        await redis.ping()
        health.services.append(Service("Message broker", "ok", "Answering."))
    except Exception:  # noqa: BLE001
        health.services.append(Service("Message broker", "down", "Not answering."))

    beat = await pipeline_heartbeat(redis)
    if beat is None:
        health.services.append(
            Service("Detection pipeline", "down", "No heartbeat for over 35 seconds.")
        )
    else:
        health.streams_connected = int(beat.get("connected", 0))
        health.streams_total = int(beat.get("total", 0))
        health.services.append(
            Service(
                "Detection pipeline",
                "ok",
                f"Running; {health.streams_connected} of {health.streams_total} streams connected.",
            )
        )

    link = await uplink.current(redis)
    if link.checked_at is None:
        health.services.append(Service("Scheduler", "unknown", "Has not run a link check yet."))
    elif _now() - link.checked_at > SCHEDULER_STALE:
        health.services.append(
            Service("Scheduler", "down", "No scheduled check for over a minute.")
        )
    else:
        health.services.append(Service("Scheduler", "ok", "Running its checks on time."))

    try:
        groups = await redis.xinfo_groups(STREAM)
        group = next(
            (g for g in groups if (g.get("name") or g.get(b"name")) in (GROUP, GROUP.encode())),
            None,
        )
        health.queue_length = int(await redis.xlen(STREAM))
        if group is None:
            health.services.append(
                Service("Incident triage", "down", "No triage worker has joined.")
            )
        else:
            consumers = int(group.get("consumers") or group.get(b"consumers") or 0)
            health.queue_pending = int(group.get("pending") or group.get(b"pending") or 0)
            state = "ok" if consumers else "down"
            health.services.append(
                Service(
                    "Incident triage",
                    state,
                    f"{health.queue_pending} detection{'s' if health.queue_pending != 1 else ''} waiting."
                    if consumers
                    else "No triage worker is connected.",
                )
            )
    except Exception:  # noqa: BLE001 — no stream yet is not an error to show as one
        health.services.append(
            Service("Incident triage", "unknown", "No detections have been queued yet.")
        )

    endpoint = settings.MINIO_ENDPOINT
    scheme = "https" if getattr(settings, "MINIO_SECURE", False) else "http"
    try:
        async with httpx.AsyncClient(timeout=2.0) as client:
            live = await client.get(f"{scheme}://{endpoint}/minio/health/live")
        health.services.append(
            Service(
                "Evidence storage",
                "ok" if live.status_code == 200 else "down",
                "Answering." if live.status_code == 200 else f"Answered {live.status_code}.",
            )
        )
    except httpx.HTTPError:
        health.services.append(Service("Evidence storage", "down", "Not answering."))

    health.load_1m, health.cpu_count, health.memory_used_fraction = _load()
    health.disk_total_bytes, health.disk_free_bytes = disk()
    return health
