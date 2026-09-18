"""The K-of-N escalation window — FR-M03-05 and -05a, task 5.5.

> Maintain a **15-second sliding window per camera in Redis** of recent Tier-1
> scores; escalate to Tier-2 only when **K of the last N sampled frames** are
> classified anomalous. K and N SHALL be runtime-configurable via M13 without
> restart (defaults K=8, N=10).

**This exists because Tier-1 is allowed to be wrong.** A binary screener run on
every passing motion stack will call some frames anomalous that are not —
somebody running for a bus, a plastic bag, a shadow moving. Escalating on the
first such frame would spend Tier-2's expensive temporal inference on noise and
put an alert in front of an operator for each one. Requiring K of N converts a
twitchy per-frame signal into a claim about a *stretch of time*, which is the
only kind of claim a crime classification can honestly be.

**FR-M03-05a is the subtle half, and it decides what the operator sees:**

> On escalation, the aggregator SHALL record `event_onset_time` — **the
> timestamp of the first anomalous sample in the run that triggered
> escalation**.

Not the escalation moment. By the time K samples have accumulated, the event has
been under way for seconds; anchoring evidence to *now* would cut a clip that
starts mid-fight and show an operator a timeline beginning after the thing they
are being asked to judge. The onset is the earliest anomalous sample still in
the deciding window.

**The window is cleared on escalation, and the requirement does not say so.**
Without it the next frame still sees K anomalous samples and escalates again,
and again — one event becoming ten incidents. Clearing consumes the run: the
next escalation needs a fresh K, which is also what makes `event_onset_time`
meaningful the second time.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

log = logging.getLogger(__name__)

#: FR-M03-05's window. Bounds *staleness* — a sample from a minute ago says
#: nothing about now — while K and N bound the *vote*. Both are needed: N alone
#: would let ten samples spread over an idle hour escalate together.
WINDOW = timedelta(seconds=15)

#: One sorted set per camera, scored by unix timestamp.
WINDOW_KEY = "tier1:window:{camera_id}"


@dataclass(slots=True, frozen=True)
class Verdict:
    """What the aggregator decided about this frame."""

    escalate: bool
    anomalous_in_window: int
    considered: int
    #: FR-M03-05a. Set only when `escalate` is true — there is no onset for an
    #: event that has not been declared, and returning one anyway would invite
    #: a caller to record it.
    onset: datetime | None = None


class EscalationWindow:
    """Per camera, Redis-backed. K and N are read per call, never cached.

    **Read per call on purpose.** FR-M03-05 requires K and N to change without
    a restart, and a value captured in `__init__` would hold whatever was
    configured when the pipeline started. The cost is two integers passed down
    a call that already touches Redis.
    """

    def __init__(self, redis, camera_id: uuid.UUID, *, window: timedelta | None = None) -> None:
        self._redis = redis
        self.camera_id = camera_id
        self.window = window or WINDOW

    async def record(self, *, anomalous: bool, at: datetime, k: int, n: int) -> Verdict:
        """Add one Tier-1 verdict and say whether to escalate.

        `k` and `n` come from `ai_config` on every call; the caller holds the
        live snapshot.
        """
        if k > n:
            # Refused rather than clamped: `ck_ai_config_kn` already forbids it
            # at the database, so reaching here means something bypassed the
            # admin surface, and silently escalating on every frame is the
            # worst available response.
            raise ValueError(f"K ({k}) cannot exceed N ({n})")

        key = WINDOW_KEY.format(camera_id=self.camera_id)
        moment = at.timestamp()

        # The member must be unique or two samples in the same millisecond
        # collapse into one. The verdict is encoded in it so the window can be
        # counted without a second round trip.
        member = f"{moment:.6f}:{1 if anomalous else 0}:{uuid.uuid4().hex[:8]}"

        pipe = self._redis.pipeline()
        pipe.zadd(key, {member: moment})
        pipe.zremrangebyscore(key, "-inf", moment - self.window.total_seconds())
        # A window that stops being written to must not live forever; twice the
        # window is long enough that a live camera never loses its state.
        pipe.expire(key, int(self.window.total_seconds() * 2) + 1)
        await pipe.execute()

        # The last N *by time*, which is what "the last N sampled frames" means
        # once the 15-second trim has already removed anything older.
        recent = await self._redis.zrange(key, -n, -1)
        samples = [_decode(m) for m in recent]
        anomalies = [s for s in samples if s[1]]

        if len(anomalies) < k:
            return Verdict(
                escalate=False, anomalous_in_window=len(anomalies), considered=len(samples)
            )

        # FR-M03-05a: the earliest anomalous sample still in the deciding
        # window — the start of the run, not the moment the count was reached.
        onset = datetime.fromtimestamp(min(ts for ts, _ in anomalies), tz=timezone.utc)

        await self._redis.delete(key)
        log.info(
            "camera %s: escalating — %d of %d anomalous, onset %s",
            self.camera_id,
            len(anomalies),
            len(samples),
            onset.isoformat(),
        )
        return Verdict(
            escalate=True,
            anomalous_in_window=len(anomalies),
            considered=len(samples),
            onset=onset,
        )

    async def depth(self) -> int:
        """How many samples the window currently holds. For tests and status."""
        return int(await self._redis.zcard(WINDOW_KEY.format(camera_id=self.camera_id)))

    async def clear(self) -> None:
        await self._redis.delete(WINDOW_KEY.format(camera_id=self.camera_id))


def _decode(member) -> tuple[float, bool]:
    raw = member.decode() if isinstance(member, bytes) else member
    ts, flag, _ = raw.split(":", 2)
    return float(ts), flag == "1"


__all__ = ["WINDOW", "WINDOW_KEY", "EscalationWindow", "Verdict"]
