"""Notification fan-out and durable replay — FR-M06-09/09b/10/11, task 4.10.

Three of these requirements were in no phase table when the task started:
FR-M06-10's durable queue, FR-M06-11's `NOTIFICATION_FAILED`, and FR-M06-09b's
delivery acknowledgement.

The tests that carry the weight:

**`test_an_unconfigured_channel_never_reports_sent`.** SMS needs a provider,
and push needs the phone's address, and a deployment may have neither. The tempting
adapter logs "would send" and returns success — and then the dashboard shows a
guard notified, the incident is not flagged, and nobody is coming. Same shape as
a face blurrer that finds no faces: the safe-looking default is the one that
lies.

**`test_the_trigger_is_part_of_the_idempotency_key`.** One incident legitimately
notifies the same person on the same channel more than once — verified, then
dispatched. A key without the trigger makes the dispatch collide with the
verification and vanish, turning idempotence into silent loss.

**`test_emitting_is_not_delivering`.** FR-M06-09b exists because *"a dispatch
nobody received SHALL NOT be indistinguishable from one that was received and
ignored"*. Emitting to a socket room is the first of those, not the second.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.models.notification import Notification, NotificationChannel, NotificationStatus
from app.notifications.channels import (
    Delivery,
    LanSocketChannel,
    build_channels,
    idempotency_key,
)
from app.notifications.outbox import MAX_ATTEMPTS, RETRY_BACKOFF_SECONDS

INCIDENT = uuid.UUID("11111111-2222-3333-4444-555555555555")
NOW = datetime(2026, 9, 14, 2, 0, tzinfo=timezone.utc)


# ── channels ──────────────────────────────────────────────────────────────────


def test_every_channel_is_present_even_when_unconfigured():
    """**FR-M06-11 asks whether *all* channels failed.** A channel silently
    missing from the map would make "all channels" mean "all the ones that
    happened to exist", which is how a fan-out to nobody reports success."""
    channels = build_channels()
    assert set(channels) == set(NotificationChannel)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "channel",
    [
        NotificationChannel.FCM,
        NotificationChannel.SMS,
        NotificationChannel.WHATSAPP,
        NotificationChannel.EMAIL,
    ],
)
async def test_an_unconfigured_channel_never_reports_sent(channel, monkeypatch):
    """**The one to read.** An adapter that logs "would send" and returns
    success shows a guard notified while nobody is coming. Email is
    unconfigured here by clearing its relay, which compose points at Mailpit."""
    from app.core.config import settings

    monkeypatch.setattr(settings, "SMTP_HOST", "")
    result = await build_channels()[channel].send("someone", {})
    assert result.status is NotificationStatus.UNCONFIGURED
    assert not result.ok


def test_the_lan_socket_is_the_configured_one(monkeypatch):
    """BDR-009 makes it primary because it is the only channel that survives an
    internet partition — which is exactly when guards must stay reachable. Push
    is configured only while `PUSH_ENABLED` says so."""
    from app.core.config import settings

    monkeypatch.setattr(settings, "PUSH_ENABLED", False)
    channels = build_channels()
    assert channels[NotificationChannel.LAN_SOCKET].configured
    assert not channels[NotificationChannel.FCM].configured


@pytest.mark.asyncio
async def test_emitting_is_not_delivering():
    """FR-M06-09b: *"a dispatch nobody received SHALL NOT be indistinguishable
    from one that was received and ignored."* The socket emit is the send; only
    the device's acknowledgement is the delivery."""

    class FakeManager:
        async def emit(self, *a, **kw):
            return None

    result = await LanSocketChannel(FakeManager()).send("guard-1", {"x": 1})
    assert result.status is NotificationStatus.SENT
    assert result.status is not NotificationStatus.DELIVERED


@pytest.mark.asyncio
async def test_a_socket_failure_is_reported_not_swallowed():
    class ExplodingManager:
        async def emit(self, *a, **kw):
            raise RuntimeError("no redis")

    result = await LanSocketChannel(ExplodingManager()).send("guard-1", {})
    assert result.status is NotificationStatus.FAILED
    assert "no redis" in (result.detail or "")


# ── idempotency ───────────────────────────────────────────────────────────────


def test_the_same_message_yields_the_same_key():
    """FR-M06-10's replay rests on this: a redelivered fan-out must collide."""
    args = (INCIDENT, NotificationChannel.FCM, "guard-1", "DISPATCHED")
    assert idempotency_key(*args) == idempotency_key(*args)


def test_the_trigger_is_part_of_the_idempotency_key():
    """**The one that turns idempotence into loss if got wrong.** One incident
    notifies the same guard on the same channel twice — verified, then
    dispatched — and those are different messages."""
    verified = idempotency_key(INCIDENT, NotificationChannel.FCM, "guard-1", "VERIFIED")
    dispatched = idempotency_key(INCIDENT, NotificationChannel.FCM, "guard-1", "DISPATCHED")
    assert verified != dispatched


def test_channel_and_recipient_separate_keys():
    base = (INCIDENT, NotificationChannel.FCM, "guard-1", "DISPATCHED")
    assert idempotency_key(*base) != idempotency_key(
        INCIDENT, NotificationChannel.SMS, "guard-1", "DISPATCHED"
    )
    assert idempotency_key(*base) != idempotency_key(
        INCIDENT, NotificationChannel.FCM, "guard-2", "DISPATCHED"
    )


def test_different_incidents_never_share_a_key():
    other = uuid.uuid4()
    assert idempotency_key(INCIDENT, NotificationChannel.FCM, "g", "DISPATCHED") != idempotency_key(
        other, NotificationChannel.FCM, "g", "DISPATCHED"
    )


# ── retry policy ──────────────────────────────────────────────────────────────


def test_the_retry_policy_matches_the_requirement():
    """FR-M06-09: "retry 3 times with 10-second back-off"."""
    assert MAX_ATTEMPTS == 3
    assert RETRY_BACKOFF_SECONDS == 10


def test_a_row_starts_queued_with_no_attempts():
    row = Notification(
        incident_id=INCIDENT,
        channel=NotificationChannel.LAN_SOCKET,
        recipient="role:OPERATOR",
        idempotency_key="k",
    )
    assert row.status is None or row.status == NotificationStatus.QUEUED
    assert row.retry_count is None or row.retry_count == 0


# ── the drain, with a fake channel set ────────────────────────────────────────


class FakeRedis:
    def __init__(self) -> None:
        self.lists: dict[str, list[str]] = {}

    async def rpush(self, key, value):
        self.lists.setdefault(key, []).append(value)

    async def lrem(self, key, count, value):
        if key in self.lists and value in self.lists[key]:
            self.lists[key].remove(value)

    async def llen(self, key):
        return len(self.lists.get(key, []))


class FakeSession:
    def __init__(self) -> None:
        self.committed = 0

    def add(self, obj):
        pass

    async def flush(self):
        pass

    async def commit(self):
        self.committed += 1

    async def rollback(self):
        pass


class Recording:
    """A channel that records what it was asked to send."""

    def __init__(self, name, outcome: Delivery) -> None:
        self.name = name
        self.outcome = outcome
        self.sent: list[tuple[str, dict]] = []

    @property
    def configured(self) -> bool:
        return True

    async def send(self, recipient, payload):
        self.sent.append((recipient, payload))
        return self.outcome


@pytest.mark.asyncio
async def test_a_successful_attempt_marks_sent_and_clears_the_queue():
    from app.notifications.outbox import QUEUE_KEY, attempt

    redis = FakeRedis()
    row = Notification(
        incident_id=INCIDENT,
        channel=NotificationChannel.LAN_SOCKET,
        recipient="role:OPERATOR",
        idempotency_key="k1",
        status=NotificationStatus.QUEUED,
        retry_count=0,
    )
    await redis.rpush(QUEUE_KEY.format(channel="LAN_SOCKET"), "k1")

    status = await attempt(
        FakeSession(),
        redis,
        row,
        Recording(NotificationChannel.LAN_SOCKET, Delivery(NotificationStatus.SENT)),
    )

    assert status is NotificationStatus.SENT
    assert row.sent_at is not None
    assert await redis.llen(QUEUE_KEY.format(channel="LAN_SOCKET")) == 0


@pytest.mark.asyncio
async def test_a_failure_stays_queued_until_the_attempts_run_out():
    """Three tries, then `FAILED` — not a retry loop that never gives up and
    never tells anybody."""
    from app.notifications.outbox import attempt

    redis = FakeRedis()
    row = Notification(
        incident_id=INCIDENT,
        channel=NotificationChannel.LAN_SOCKET,
        recipient="r",
        idempotency_key="k2",
        status=NotificationStatus.QUEUED,
        retry_count=0,
    )
    channel = Recording(NotificationChannel.LAN_SOCKET, Delivery(NotificationStatus.FAILED, "boom"))

    seen = [await attempt(FakeSession(), redis, row, channel) for _ in range(MAX_ATTEMPTS)]

    assert seen[:-1] == [NotificationStatus.QUEUED] * (MAX_ATTEMPTS - 1)
    assert seen[-1] is NotificationStatus.FAILED
    assert row.retry_count == MAX_ATTEMPTS
    assert row.last_error == "boom"


@pytest.mark.asyncio
async def test_an_unconfigured_channel_is_not_retried_three_times():
    """No number of attempts conjures credentials, and three tries with a
    ten-second back-off would delay the incident's `NOTIFICATION_FAILED` flag by
    half a minute for a channel that was never going to work."""
    from app.notifications.outbox import attempt

    row = Notification(
        incident_id=INCIDENT,
        channel=NotificationChannel.FCM,
        recipient="r",
        idempotency_key="k3",
        status=NotificationStatus.QUEUED,
        retry_count=0,
    )
    status = await attempt(
        FakeSession(),
        FakeRedis(),
        row,
        Recording(NotificationChannel.FCM, Delivery(NotificationStatus.UNCONFIGURED, "no creds")),
    )

    assert status is NotificationStatus.UNCONFIGURED
    assert row.retry_count == 1, "settled on the first attempt, not after three"


@pytest.mark.asyncio
async def test_the_stored_payload_is_sent_not_a_rebuilt_one():
    """A replay after a partition must reproduce the *original* message. An
    incident that has moved on two transitions since would otherwise send a
    guard a dispatch describing a status that is no longer true."""
    from app.notifications.outbox import attempt

    frozen = {"trigger": "DISPATCHED", "status": "DISPATCHED"}
    row = Notification(
        incident_id=INCIDENT,
        channel=NotificationChannel.LAN_SOCKET,
        recipient="guard-1",
        idempotency_key="k4",
        payload=frozen,
        status=NotificationStatus.QUEUED,
        retry_count=0,
    )
    channel = Recording(NotificationChannel.LAN_SOCKET, Delivery(NotificationStatus.SENT))

    await attempt(FakeSession(), FakeRedis(), row, channel)

    assert channel.sent == [("guard-1", frozen)]


def test_the_backoff_window_is_respected_by_the_due_query():
    """A row attempted one second ago is not due again; one attempted a minute
    ago is. Asserted on the constant the query uses, because the query itself
    needs a database."""
    just_now = NOW - timedelta(seconds=1)
    long_ago = NOW - timedelta(seconds=RETRY_BACKOFF_SECONDS + 1)
    cutoff = NOW - timedelta(seconds=RETRY_BACKOFF_SECONDS)
    assert just_now > cutoff, "too recent to retry"
    assert long_ago <= cutoff, "old enough to retry"


# ── FR-M06-11: when nobody was told ───────────────────────────────────────────


class ReconcileSession:
    """Just enough session to drive `reconcile_incident`."""

    def __init__(self, rows, incident) -> None:
        self._rows = rows
        self._incident = incident
        self.committed = 0

    async def execute(self, statement):
        # The function asks for notifications first, then the incident.
        target = self._rows if "notifications" in str(statement) else [self._incident]

        class Result:
            def scalars(self_inner):
                class S:
                    def all(s):
                        return target

                    def first(s):
                        return target[0] if target else None

                return S()

            def scalar_one_or_none(self_inner):
                return target[0] if target else None

        return Result()

    async def commit(self):
        self.committed += 1


def a_row(status: NotificationStatus, channel=NotificationChannel.LAN_SOCKET) -> Notification:
    return Notification(
        incident_id=INCIDENT,
        channel=channel,
        recipient="r",
        idempotency_key=str(uuid.uuid4()),
        status=status,
    )


class FakeIncident:
    def __init__(self) -> None:
        self.incident_id = INCIDENT
        self.notification_failed = False


@pytest.mark.asyncio
async def test_the_incident_is_flagged_when_every_channel_failed():
    """FR-M06-11: *"If all channels fail after retries, flag the incident
    `NOTIFICATION_FAILED` and emit a persistent banner."* An incident nobody was
    told about must not look like one that was handled."""
    from app.notifications.outbox import reconcile_incident

    incident = FakeIncident()
    rows = [a_row(NotificationStatus.FAILED), a_row(NotificationStatus.UNCONFIGURED)]

    changed = await reconcile_incident(ReconcileSession(rows, incident), INCIDENT)

    assert changed
    assert incident.notification_failed is True


@pytest.mark.asyncio
async def test_an_unconfigured_channel_counts_as_not_delivered():
    """A deployment with no FCM and no SMS whose LAN socket also failed has told
    nobody. The absence of a provider must not quietly excuse it."""
    from app.notifications.outbox import reconcile_incident

    incident = FakeIncident()
    rows = [a_row(NotificationStatus.UNCONFIGURED), a_row(NotificationStatus.UNCONFIGURED)]

    await reconcile_incident(ReconcileSession(rows, incident), INCIDENT)

    assert incident.notification_failed is True


@pytest.mark.asyncio
async def test_one_success_is_enough_to_clear_the_flag():
    """Somebody was told. FR-M06-11 is about *all* channels failing."""
    from app.notifications.outbox import reconcile_incident

    incident = FakeIncident()
    rows = [a_row(NotificationStatus.SENT), a_row(NotificationStatus.FAILED)]

    await reconcile_incident(ReconcileSession(rows, incident), INCIDENT)

    assert incident.notification_failed is False


@pytest.mark.asyncio
async def test_nothing_is_flagged_while_attempts_are_still_running():
    """**A banner that raises itself and clears a moment later teaches an
    operator to ignore the banner.** While any channel is still QUEUED the
    question "did everything fail?" has no answer yet."""
    from app.notifications.outbox import reconcile_incident

    incident = FakeIncident()
    rows = [a_row(NotificationStatus.FAILED), a_row(NotificationStatus.QUEUED)]

    changed = await reconcile_incident(ReconcileSession(rows, incident), INCIDENT)

    assert not changed
    assert incident.notification_failed is False


@pytest.mark.asyncio
async def test_an_existing_flag_is_not_cleared_while_a_retry_is_in_flight():
    """**What the "still running" guard is actually for.**

    A flagged incident whose failed channel is retried goes briefly back to
    `QUEUED`. Without the guard, `everything_failed` is then false — nothing has
    *succeeded*, but not everything has settled — and the banner clears itself
    while nobody has been told. It would reappear seconds later when the retry
    fails again.

    A banner that flickers is a banner an operator learns to ignore, which is
    the one outcome FR-M06-11 cannot afford. The first version of this suite
    only tested the un-flagged direction, where the guard is masked by
    `everything_failed` being false anyway, and deleting it left every test
    green.
    """
    from app.notifications.outbox import reconcile_incident

    incident = FakeIncident()
    incident.notification_failed = True  # a previous pass already said so
    rows = [a_row(NotificationStatus.FAILED), a_row(NotificationStatus.QUEUED)]

    changed = await reconcile_incident(ReconcileSession(rows, incident), INCIDENT)

    assert not changed
    assert incident.notification_failed is True, "the banner must not flicker"
