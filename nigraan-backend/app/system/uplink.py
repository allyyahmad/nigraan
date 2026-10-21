"""Is the internet link up? The partition signal, B12 (FR-M07-11, NFR-PART-3).

**Found missing in F1.** FR-M07-11 asks the operator's header for a "partition
banner when the link is down" and NFR-PART-3 for a persistent one on every
dashboard, and nothing on the server knew whether the link was down. The
legacy console's "offline" banner was a local toggle.

**What "up" means here: an outside service accepts a TCP connection.** The
targets are the ones partition actually costs: the push provider the
notification fan-out needs (FR-M06-09) and a public address that needs no DNS,
so a dead resolver and a dead link both read as down. A connection is opened
and closed; nothing is sent. Any one target answering is enough.

**Debounced in one direction.** A single lost probe on a busy link is not a
partition, so the state turns `down` only after `UPLINK_DOWN_AFTER_FAILURES`
failures in a row. It turns `up` on the first success: telling operators the
link is back a probe late costs nothing, and a banner that flaps costs trust.

**`unknown` is a state, not a default.** Before the first probe, or with no
targets configured, the server does not know, and says so rather than
claiming the link is up.

Runs as a Celery beat task (`app/tasks/uplink_tasks.py`), so exactly one
process probes. The state lives in Redis for the status endpoint; a change is
broadcast to every connected socket as `system:uplink`.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
from typing import Literal

from app.core.config import settings

State = Literal["up", "down", "unknown"]
KEY = "system:uplink"
EVENT = "system:uplink"


@dataclass(frozen=True, slots=True)
class Uplink:
    state: State = "unknown"
    #: When the current state began; None until the first probe.
    since: datetime | None = None
    checked_at: datetime | None = None
    #: Failed probes in a row, for the debounce.
    failures: int = 0

    def to_json(self) -> str:
        raw = asdict(self)
        for key in ("since", "checked_at"):
            raw[key] = raw[key].isoformat() if raw[key] else None
        return json.dumps(raw)

    @classmethod
    def from_json(cls, text: str | bytes | None) -> Uplink:
        if not text:
            return cls()
        raw = json.loads(text)
        for key in ("since", "checked_at"):
            raw[key] = datetime.fromisoformat(raw[key]) if raw.get(key) else None
        return cls(**raw)

    def public(self) -> dict:
        """What clients see: the state and its times, not the debounce counter."""
        return {
            "state": self.state,
            "since": self.since.isoformat() if self.since else None,
            "checked_at": self.checked_at.isoformat() if self.checked_at else None,
        }


def advance(previous: Uplink, reachable: bool, now: datetime, down_after: int) -> Uplink:
    """The next state after one probe. Pure, so the debounce is testable."""
    if reachable:
        if previous.state == "up":
            return replace(previous, checked_at=now, failures=0)
        return Uplink(state="up", since=now, checked_at=now, failures=0)

    failures = previous.failures + 1
    if previous.state == "down":
        return replace(previous, checked_at=now, failures=failures)
    if failures >= down_after:
        return Uplink(state="down", since=now, checked_at=now, failures=failures)
    # Not yet a partition: keep the state, count the miss.
    return replace(previous, checked_at=now, failures=failures)


def parse_targets(raw: list[str]) -> list[tuple[str, int]]:
    targets = []
    for item in raw:
        host, _, port = item.rpartition(":")
        if host and port.isdigit():
            targets.append((host, int(port)))
    return targets


async def probe(targets: list[tuple[str, int]], timeout: float) -> bool:
    """True if any target accepts a TCP connection within `timeout` seconds."""
    for host, port in targets:
        try:
            _, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout)
        except (OSError, TimeoutError):
            continue
        writer.close()
        try:
            await writer.wait_closed()
        except OSError:
            pass
        return True
    return False


Prober = Callable[[list[tuple[str, int]], float], Awaitable[bool]]
Announce = Callable[[Uplink], Awaitable[None]]


async def check(
    redis, announce: Announce, *, prober: Prober = probe, now: datetime | None = None
) -> Uplink:
    """Probe once, store the result, and announce it if the state changed."""
    previous = Uplink.from_json(await redis.get(KEY))
    targets = parse_targets(settings.UPLINK_PROBE_TARGETS)
    if not targets:
        current = Uplink()  # nothing to probe: honestly unknown
    else:
        reachable = await prober(targets, settings.UPLINK_PROBE_TIMEOUT_SECONDS)
        current = advance(
            previous,
            reachable,
            now or datetime.now(timezone.utc),
            settings.UPLINK_DOWN_AFTER_FAILURES,
        )
    await redis.set(KEY, current.to_json())
    if current.state != previous.state:
        await announce(current)
    return current


async def current(redis) -> Uplink:
    return Uplink.from_json(await redis.get(KEY))
