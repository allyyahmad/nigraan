"""A frame's wall-clock time, in capture order — never backwards.

The reader stamps each frame with `time.monotonic()`; events, evidence and the
learned path's buffers need wall-clock time. Converting each frame on its own,
as `now() - (monotonic() - captured_at)`, reads two clocks at two slightly
different instants, and on Windows `time.monotonic()` ticks every ~15.6 ms
(Python 3.11). Two frames decoded back to back then came out **up to 9 ms in
the wrong order** — and Tier-2's clip and Tier-1's stack history treat time
running backwards as a stream jump and start again. Measured on the demo: 19
of 181 clip resets in three minutes were this, most of them discarding a full
31-frame clip, so the camera reached Tier-2 with nothing to classify
(`unavailable=clip-not-full`).

**One offset between the clocks, kept.** `wall = offset + captured_at` is
ordered exactly as the capture stamps are. The offset is measured again only
when it has moved by more than `REANCHOR_SECONDS` — the system clock was set,
not jitter — which is the one case where a jump in event time is the truth.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

#: Larger than any jitter between the two clocks, smaller than a clock change
#: worth following.
REANCHOR_SECONDS = 1.0


class FrameClock:
    """Per camera: monotonic capture stamps to UTC datetimes, in order."""

    __slots__ = ("_wall", "_mono", "_offset")

    def __init__(
        self,
        *,
        wall: Callable[[], datetime] | None = None,
        mono: Callable[[], float] | None = None,
    ) -> None:
        self._wall = wall or (lambda: datetime.now(timezone.utc))
        self._mono = mono or time.monotonic
        self._offset: datetime | None = None

    def to_utc(self, captured_at: float) -> datetime:
        measured = self._wall() - timedelta(seconds=self._mono())
        if (
            self._offset is None
            or abs((measured - self._offset).total_seconds()) > REANCHOR_SECONDS
        ):
            self._offset = measured
        return self._offset + timedelta(seconds=captured_at)


__all__ = ["REANCHOR_SECONDS", "FrameClock"]
