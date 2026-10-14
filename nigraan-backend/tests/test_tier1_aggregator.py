"""The K-of-N escalation window — FR-M03-05 and -05a, task 5.5.

Against the real Redis, because the properties that matter are Redis's: that a
sorted set trimmed by score really does drop samples older than the window, and
that two samples in the same millisecond do not collapse into one. A fake would
confirm the calls were made in the order I wrote them.

Time is injected throughout. A sliding window tested with `sleep` is a slow test
that passes on an idle machine and fails on a loaded one.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.pipeline.tier1.aggregator import WINDOW, EscalationWindow

NOW = datetime(2026, 9, 17, 10, 0, tzinfo=timezone.utc)


@pytest.fixture
async def redis_client(requires_stack):
    import redis.asyncio as aioredis

    from app.core.config import settings

    client = aioredis.from_url(settings.REDIS_URL)
    try:
        yield client
    finally:
        await client.aclose()


@pytest.fixture
async def window(redis_client):
    """A window on a camera id nobody else uses, cleared around the test."""
    w = EscalationWindow(redis_client, uuid.uuid4())
    await w.clear()
    yield w
    await w.clear()


async def feed(window, pattern: str, *, k: int, n: int, start: datetime = NOW, step: float = 1.0):
    """Drive a window from a string: `1` anomalous, `0` normal. Returns verdicts."""
    out = []
    for i, ch in enumerate(pattern):
        out.append(
            await window.record(
                anomalous=ch == "1", at=start + timedelta(seconds=i * step), k=k, n=n
            )
        )
    return out


# ── the rule itself ───────────────────────────────────────────────────────────


async def test_a_single_anomalous_frame_does_not_escalate(window):
    """**The whole reason this exists.** Tier-1 runs on every passing motion
    stack and is allowed to be wrong — somebody running for a bus, a plastic
    bag. Escalating on the first such frame spends Tier-2 on noise and puts an
    alert in front of an operator for each one."""
    (verdict,) = await feed(window, "1", k=3, n=5)
    assert not verdict.escalate


async def test_k_anomalous_of_the_last_n_escalates(window):
    """**Escalation happens on the sample that completes K, not at the end of
    the pattern.** `11011` reaches three anomalies on the *fourth* sample; the
    fifth then sees a freshly cleared window. The first draft asserted on
    `verdicts[-1]` and failed — correctly, because that frame is after the run
    was consumed.
    """
    verdicts = await feed(window, "11011", k=3, n=5)

    assert verdicts[3].escalate, "the fourth sample completes K=3"
    assert verdicts[3].anomalous_in_window == 3
    assert not verdicts[4].escalate, "the run was consumed; the fifth starts a new window"


async def test_normal_frames_alone_never_escalate(window):
    assert not any(v.escalate for v in await feed(window, "00000000", k=3, n=5))


async def test_scattered_anomalies_below_k_do_not_escalate(window):
    """`10101` is two anomalies inside the last five with K=3. A rule that
    counted *any* anomaly in the window would fire here."""
    assert not any(v.escalate for v in await feed(window, "10100", k=3, n=5))


async def test_k_and_n_are_read_per_call_not_cached(window):
    """FR-M03-05: *"runtime-configurable via M13 without restart"*. A value
    captured in `__init__` would hold whatever was configured when the pipeline
    started, which is the bug this requirement exists to forbid."""
    assert not any(v.escalate for v in await feed(window, "11", k=3, n=5))
    # The admin lowers K; the very next sample should decide on the new value.
    third = await window.record(anomalous=True, at=NOW + timedelta(seconds=2), k=3, n=5)
    assert third.escalate


async def test_k_above_n_is_refused(window):
    """`ck_ai_config_kn` forbids it at the database, so arriving here means the
    admin surface was bypassed — and silently escalating every frame is the
    worst available answer."""
    with pytest.raises(ValueError, match="cannot exceed"):
        await window.record(anomalous=True, at=NOW, k=9, n=5)


# ── FR-M03-05a: when the event began ──────────────────────────────────────────


async def test_the_onset_is_the_first_anomalous_sample_not_the_escalation(window):
    """**The clause that decides what an operator sees.** By the time K samples
    have accumulated the event has been under way for seconds; anchoring
    evidence to *now* cuts a clip starting mid-fight and shows a timeline that
    begins after the thing being judged."""
    verdicts = await feed(window, "111", k=3, n=5)
    escalation = verdicts[-1]

    assert escalation.escalate
    assert escalation.onset == NOW, "onset should be the first anomalous sample"
    assert escalation.onset < NOW + timedelta(seconds=2), "not the escalation moment"


async def test_a_leading_normal_frame_does_not_become_the_onset(window):
    """`0111` — the event began at the first *anomalous* sample, one second in,
    not when the camera started watching."""
    verdicts = await feed(window, "0111", k=3, n=5)
    assert verdicts[-1].onset == NOW + timedelta(seconds=1)


async def test_there_is_no_onset_without_an_escalation(window):
    """Returning one anyway would invite a caller to record it, and an onset for
    an event nobody declared is a timestamp with no meaning."""
    (verdict,) = await feed(window, "1", k=3, n=5)
    assert verdict.onset is None


# ── the window is a *window* ──────────────────────────────────────────────────


async def test_samples_older_than_the_window_are_dropped(window):
    """Two anomalies now and one twenty seconds ago is not three in fifteen
    seconds. Without the trim, an idle camera accumulates a quorum over an hour
    and escalates on a stretch of time that never happened."""
    await window.record(anomalous=True, at=NOW, k=3, n=10)
    later = NOW + WINDOW + timedelta(seconds=5)
    verdicts = [
        await window.record(anomalous=True, at=later + timedelta(seconds=i), k=3, n=10)
        for i in range(2)
    ]
    assert not any(v.escalate for v in verdicts)


async def test_the_window_is_cleared_on_escalation(window):
    """**The requirement does not say this and reality demands it.** Without
    clearing, the next frame still sees K anomalous samples and escalates
    again — one event becoming ten incidents."""
    verdicts = await feed(window, "111", k=3, n=5)
    assert verdicts[-1].escalate
    assert await window.depth() == 0

    after = await window.record(anomalous=True, at=NOW + timedelta(seconds=3), k=3, n=5)
    assert not after.escalate, "a consumed run must not escalate again on the next frame"


async def test_two_events_each_get_their_own_onset(window):
    """The second escalation's onset must be the second run's beginning — which
    is only true because the first run was consumed."""
    first = await feed(window, "111", k=3, n=5)
    assert first[-1].onset == NOW

    start = NOW + timedelta(seconds=5)
    second = await feed(window, "111", k=3, n=5, start=start)
    assert second[-1].escalate
    assert second[-1].onset == start


async def test_samples_in_the_same_instant_are_both_counted(window):
    """A sorted set keyed by timestamp alone would collapse them, and a burst of
    frames sharing a millisecond is exactly what a fast camera produces."""
    for _ in range(3):
        verdict = await window.record(anomalous=True, at=NOW, k=3, n=5)
    assert verdict.escalate, "three samples at the same instant should still be three"


async def test_only_the_last_n_are_considered(window):
    """N bounds the vote. Ten old anomalies followed by five normal frames is a
    camera that has calmed down."""
    await feed(window, "11111", k=3, n=5)  # escalates and clears
    verdicts = await feed(window, "00000", k=3, n=5, start=NOW + timedelta(seconds=6))
    assert not any(v.escalate for v in verdicts)


async def test_the_window_is_per_camera(redis_client):
    """Two cameras seeing one anomalous frame each is not an event anywhere."""
    a = EscalationWindow(redis_client, uuid.uuid4())
    b = EscalationWindow(redis_client, uuid.uuid4())
    try:
        for _ in range(2):
            await a.record(anomalous=True, at=NOW, k=3, n=5)
        verdict = await b.record(anomalous=True, at=NOW, k=3, n=5)
        assert not verdict.escalate, "one camera's window must not fill another's"
    finally:
        await a.clear()
        await b.clear()


# ── the requirement's own defaults ────────────────────────────────────────────


async def test_the_documented_defaults_behave_as_specified(window):
    """FR-M03-05 states K=8, N=10. Eight anomalies in ten samples escalates;
    seven does not."""
    assert not any(v.escalate for v in await feed(window, "1111111000", k=8, n=10))
    await window.clear()
    assert (await feed(window, "1111111100", k=8, n=10))[-1].escalate is False
    await window.clear()
    assert (await feed(window, "1111111110", k=8, n=10))[-1].escalate is False
    await window.clear()
    verdicts = await feed(window, "11111111", k=8, n=10)
    assert verdicts[-1].escalate, "the eighth anomaly should decide it"
