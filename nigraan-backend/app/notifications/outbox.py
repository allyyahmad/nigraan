"""The durable outbound queue — FR-M06-10, FR-M06-11.

*"When the link is unavailable, ALL outbound notifications SHALL persist to a
durable Redis queue (AOF enabled) with `(channel, payload, target,
attempt_count, idempotency_key)` and SHALL replay automatically within 60
seconds of reconnection. Replay SHALL be idempotent: a message already delivered
SHALL NOT be delivered twice."*

**Two stores, two jobs, and neither is redundant.** Redis carries the *pending
work*: a list per channel, on the AOF-enabled instance BDR-004 already mandates,
so a queue survives the restart that a partition often comes with. Postgres
carries the *record*, with `idempotency_key` unique — and that constraint is
what makes replay idempotent in the only way that actually holds. A
check-then-act ("is it already sent? no? send it") has a window between the
check and the act, and two workers replaying the same backlog will both pass it.
A unique index has no window.

So the order is: **insert the record first, enqueue second.** A row with no
queue entry is a notification that will be picked up by the next sweep. A queue
entry with no row is a message nobody can prove was authorised to be sent, and
which a replay cannot deduplicate.

**Attempts are bounded and visible.** FR-M06-09 allows three tries with a
ten-second back-off; after that the row is `FAILED`, and when *every* channel
for an incident has failed, FR-M06-11's `notification_failed` flag goes on the
incident so the operator and command dashboards can say so persistently.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import redis.asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.incident import Incident
from app.models.notification import Notification, NotificationChannel, NotificationStatus
from app.notifications.channels import Channel, idempotency_key

log = logging.getLogger(__name__)

#: One Redis list per channel, so a dead SMS provider cannot stall the LAN
#: socket queue behind it. `notify:pending:LAN_SOCKET` and friends.
QUEUE_KEY = "notify:pending:{channel}"

#: FR-M06-09. Three attempts, then the row is FAILED and FR-M06-11 applies.
MAX_ATTEMPTS = 3

#: FR-M06-09's back-off, in seconds. A notification is not retried before this
#: much time has passed since its last attempt.
RETRY_BACKOFF_SECONDS = 10


async def enqueue(
    db: AsyncSession,
    redis: aioredis.Redis,
    *,
    incident_id: uuid.UUID,
    channel: NotificationChannel,
    recipient: str,
    trigger: str,
    payload: dict[str, Any],
) -> Notification | None:
    """Record a notification and queue it. `None` if it already exists.

    `None` is the **normal** result of a replay, not an error: it means this
    exact message was already accepted once, and the unique constraint said so.
    """
    key = idempotency_key(incident_id, channel, recipient, trigger)
    row = Notification(
        incident_id=incident_id,
        channel=channel,
        recipient=recipient,
        idempotency_key=key,
        payload=payload,
        status=NotificationStatus.QUEUED,
    )
    try:
        # **A SAVEPOINT, not the whole transaction.** A duplicate here is the
        # *normal* outcome of a replay, and a replay is usually partial: the LAN
        # socket already went out, the SMS never did. `await db.rollback()`
        # would discard the SMS along with the duplicate, undo every other
        # channel queued in the same fan-out, and expire every object in the
        # session — which is how this was first written, and what made a
        # subsequent attribute access raise `MissingGreenlet` instead of
        # returning a row.
        async with db.begin_nested():
            db.add(row)
            await db.flush()
    except IntegrityError:
        log.info("notification %s already exists; not queued twice (FR-M06-10)", key)
        return None

    await redis.rpush(QUEUE_KEY.format(channel=channel.value), key)
    return row


async def due(
    db: AsyncSession, *, now: datetime | None = None, limit: int = 200
) -> list[Notification]:
    """Queued notifications whose back-off has elapsed.

    Read from Postgres rather than popped from Redis, deliberately. A pop is
    destructive: a worker that dies between popping and sending has lost the
    message, and FR-M06-10 is a durability requirement. The Redis list is the
    *signal* that work exists; the table is the work.
    """
    moment = now or datetime.now(timezone.utc)
    cutoff = moment - timedelta(seconds=RETRY_BACKOFF_SECONDS)
    result = await db.execute(
        select(Notification)
        .where(
            Notification.status == NotificationStatus.QUEUED,
            Notification.retry_count < MAX_ATTEMPTS,
            # Never attempted, or attempted long enough ago.
            (Notification.sent_at.is_(None)) | (Notification.sent_at <= cutoff),
        )
        .order_by(Notification.queued_at)
        .limit(limit)
    )
    return list(result.scalars().all())


async def attempt(
    db: AsyncSession, redis: aioredis.Redis, row: Notification, channel: Channel
) -> NotificationStatus:
    """Try to send one notification and record what happened.

    Returns the status the row ends in. Commits, because each notification is
    independently meaningful: one failing must not roll back the nine that
    succeeded before it.
    """
    now = datetime.now(timezone.utc)
    outcome = await channel.send(row.recipient, row.payload or {})
    row.retry_count += 1
    row.sent_at = now

    if outcome.ok:
        row.status = NotificationStatus.SENT
        row.last_error = None
        # Off the pending list: the record is authoritative from here.
        await redis.lrem(QUEUE_KEY.format(channel=row.channel.value), 0, row.idempotency_key)
    elif outcome.status is NotificationStatus.UNCONFIGURED:
        # Not a failure to retry — no number of attempts conjures credentials.
        # Recorded as its own state so FR-M06-11 can still count it as "did not
        # deliver" without three pointless tries and a thirty-second delay.
        row.status = NotificationStatus.UNCONFIGURED
        row.last_error = outcome.detail
        await redis.lrem(QUEUE_KEY.format(channel=row.channel.value), 0, row.idempotency_key)
    else:
        row.last_error = outcome.detail
        row.status = (
            NotificationStatus.FAILED
            if row.retry_count >= MAX_ATTEMPTS
            else NotificationStatus.QUEUED
        )
        if row.status is NotificationStatus.FAILED:
            await redis.lrem(QUEUE_KEY.format(channel=row.channel.value), 0, row.idempotency_key)
            log.warning(
                "notification %s failed after %d attempts: %s",
                row.idempotency_key,
                row.retry_count,
                outcome.detail,
            )

    await db.commit()
    return row.status


async def acknowledge(
    db: AsyncSession, *, incident_id: uuid.UUID, recipient: str
) -> Notification | None:
    """FR-M06-09b's transport acknowledgement — the promotion to `DELIVERED`.

    Marks the most recent sent notification for this recipient as delivered.
    Sent is what *we* did; delivered is what *happened*, and only the device can
    say so.
    """
    row = (
        (
            await db.execute(
                select(Notification)
                .where(
                    Notification.incident_id == incident_id,
                    Notification.recipient == recipient,
                    Notification.status == NotificationStatus.SENT,
                )
                .order_by(Notification.sent_at.desc())
                .limit(1)
            )
        )
        .scalars()
        .first()
    )
    if row is None:
        return None
    row.delivered_at = datetime.now(timezone.utc)
    row.status = NotificationStatus.DELIVERED
    await db.commit()
    return row


async def reconcile_incident(db: AsyncSession, incident_id: uuid.UUID) -> bool:
    """FR-M06-11: flag the incident when **every** channel has failed.

    Returns whether the flag changed. "Every channel" includes the unconfigured
    ones — a deployment with no FCM and no SMS whose LAN socket also failed has
    notified nobody, and the banner has to say so rather than the absence of a
    provider quietly excusing it.
    """
    rows = (
        (await db.execute(select(Notification).where(Notification.incident_id == incident_id)))
        .scalars()
        .all()
    )
    if not rows:
        return False

    settled = [r for r in rows if r.status is not NotificationStatus.QUEUED]
    if len(settled) != len(rows):
        # Still trying. Flagging now would raise a banner that clears itself a
        # moment later, which trains an operator to ignore the banner.
        return False

    everything_failed = all(
        r.status in (NotificationStatus.FAILED, NotificationStatus.UNCONFIGURED) for r in rows
    )
    incident = (
        await db.execute(select(Incident).where(Incident.incident_id == incident_id))
    ).scalar_one_or_none()
    if incident is None or incident.notification_failed == everything_failed:
        return False

    incident.notification_failed = everything_failed
    await db.commit()
    if everything_failed:
        log.error(
            "incident %s: every notification channel failed — nobody was told (FR-M06-11)",
            incident_id,
        )
    return True


async def pending_depth(redis: aioredis.Redis) -> dict[str, int]:
    """How much is waiting, per channel. For the health surface and for tests."""
    out: dict[str, int] = {}
    for channel in NotificationChannel:
        out[channel.value] = await redis.llen(QUEUE_KEY.format(channel=channel.value))
    return out
