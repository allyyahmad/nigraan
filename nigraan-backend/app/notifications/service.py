"""Who gets told, and on which channels — FR-M06-09, FR-M06-09a, FR-M06-12.

**Recipients come from the same place the socket rooms do.** `priority.rooms_for`
already implements FR-M06-02a's routing — CRITICAL to everyone, LOW to nobody —
and a second, parallel notion of "who should hear about this" would drift from
it the first time a priority tier changed. A notification that reaches somebody
the live surface does not is worse than either alone: two channels disagreeing
about who is responsible.

**A dispatch is addressed, not broadcast.** FR-M06-12 gives ten seconds to reach
*the assigned guard*, and BDR-009 makes that the LAN socket first. So a dispatch
fans out to one person on every channel, where a verification fans out to rooms
on the LAN socket alone — telling a whole shift by SMS that an incident was
verified is how a workforce learns to ignore its phone.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

import redis.asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import correlation_scope
from app.models.camera import Camera
from app.models.incident import Incident
from app.models.notification import NotificationChannel
from app.notifications import outbox
from app.notifications.channels import Channel, build_channels

log = logging.getLogger(__name__)

#: Channels a *dispatch* uses. LAN socket first (BDR-009), FCM as the redundant
#: secondary for a device that is off site, SMS as the last resort that works
#: when the handset has no data at all.
DISPATCH_CHANNELS: tuple[NotificationChannel, ...] = (
    NotificationChannel.LAN_SOCKET,
    NotificationChannel.FCM,
    NotificationChannel.SMS,
)

#: Channels a *verification* uses. On-site surfaces only: an operator and the
#: command room are already looking at a screen.
VERIFY_CHANNELS: tuple[NotificationChannel, ...] = (NotificationChannel.LAN_SOCKET,)


def payload_for(incident: Incident, trigger: str) -> dict[str, Any]:
    """The message body, frozen at the moment it was queued.

    Stored on the row so a replay after a partition reproduces *this* message
    rather than rebuilding it from an incident that has since moved on — a
    guard should not receive a dispatch describing a status two transitions
    later than the one that prompted it.
    """
    return {
        "trigger": trigger,
        "incident_id": str(incident.incident_id),
        "crime_class": incident.crime_class.value,
        "priority": incident.priority.value,
        # A guard's panic has no class to name; the phone says "Panic button"
        # from this, where it said "Alert".
        "source": incident.source.value,
        "status": incident.status.value,
        "camera_id": str(incident.camera_id),
        "detection_time": incident.detection_time.isoformat(),
    }


async def fan_out(
    db: AsyncSession,
    redis: aioredis.Redis,
    incident: Incident,
    *,
    trigger: str,
    recipients: list[str],
    channels: tuple[NotificationChannel, ...],
    extra: dict[str, Any] | None = None,
) -> int:
    """Queue one notification per recipient per channel. Returns how many.

    **NFR-OBS-2's last hop.** Runs under the incident's own correlation id, so
    the queue lines here and the delivery lines in the worker join the chain
    that began with the frame batch. `incident.correlation_id` rather than
    whatever context happens to be current: this is called from an API request
    that has its *own* id, and filing the notification under the operator's
    click rather than under the incident would break the trace at exactly the
    hop the requirement names.

    Enqueue only — nothing is sent here. The send happens in the worker, which
    is what FR-M06-09's "in parallel via Celery" buys: an SMS provider taking
    four seconds must not hold up the LAN socket that would have reached the
    guard in eighty milliseconds.
    """
    with correlation_scope(incident.correlation_id):
        # The camera's name travels with the message: a guard cannot read
        # `/cameras`, and a push that says "camera 3f2a…" sends nobody anywhere.
        camera_name = (
            await db.execute(select(Camera.name).where(Camera.camera_id == incident.camera_id))
        ).scalar_one_or_none()
        payload = payload_for(incident, trigger) | {"camera_name": camera_name} | (extra or {})
        queued = 0
        for recipient in recipients:
            for channel in channels:
                row = await outbox.enqueue(
                    db,
                    redis,
                    incident_id=incident.incident_id,
                    channel=channel,
                    recipient=recipient,
                    trigger=trigger,
                    payload=payload,
                )
                if row is not None:
                    queued += 1
        await db.commit()
        if queued:
            log.info(
                "incident %s: queued %d notification(s) for %s",
                incident.incident_id,
                queued,
                trigger,
            )
            await drain_soon()
        return queued


async def drain_soon() -> None:
    """Ask the worker to send what was just queued, now.

    **FR-M06-12 gives a dispatch ten seconds to reach the guard**, and the
    drain on Beat runs every thirty: a dispatch queued just after a pass waited
    up to half a minute (27 s measured in F3's guard-app journey). So a fan-out
    starts a drain at once, and the thirty-second sweep stays what FR-M06-10
    needs it for, the replay of anything still owed. Queuing the task is a
    Redis publish; a broker that refuses it costs this request nothing, and the
    sweep sends the notification on its next pass.
    """
    from app.tasks.celery_app import celery_app

    try:
        await asyncio.to_thread(celery_app.send_task, "nigraan.drain_notifications")
    except Exception:
        log.warning("could not start an immediate notification drain; the sweep will send it")


async def notify_verified(db: AsyncSession, redis: aioredis.Redis, incident: Incident) -> int:
    """FR-M06-09: on `VERIFIED`, fan out.

    Addressed to the rooms FR-M06-02a entitles, so this cannot disagree with
    what the live surface shows.
    """
    from app.incidents.priority import rooms_for

    rooms = rooms_for(incident.priority)
    if not rooms:
        # LOW is "silent log, no surface" (FR-M06-02a). Nobody is told, and that
        # is the requirement rather than an omission.
        return 0
    queued = await fan_out(
        db,
        redis,
        incident,
        trigger="VERIFIED",
        recipients=list(rooms),
        channels=VERIFY_CHANNELS,
    )
    return queued + await email_verified(db, redis, incident)


async def email_verified(db: AsyncSession, redis: aioredis.Redis, incident: Incident) -> int:
    """Email a verified incident of an alerting priority to the alerting roles.

    On top of the live alerts, for people who are often away from a console:
    security command and the society manager by default (`EMAIL_ALERT_ROLES`,
    `EMAIL_ALERT_PRIORITIES`). **Queued only when email is set up**: the live
    socket is what FR-M06-11 judges delivery by, and a row per person saying
    "no relay" on every incident would be noise rather than news.
    """
    from app.core.config import settings
    from app.mail import sender
    from app.models.user import User, UserRole

    if not sender.configured() or incident.priority.value not in settings.EMAIL_ALERT_PRIORITIES:
        return 0
    roles = [UserRole(r) for r in settings.EMAIL_ALERT_ROLES if r in UserRole.__members__]
    if not roles:
        return 0
    addresses = (
        await db.execute(select(User.email).where(User.role.in_(roles), User.is_active.is_(True)))
    ).scalars()
    recipients = sorted({a.lower() for a in addresses if a})
    if not recipients:
        return 0
    return await fan_out(
        db,
        redis,
        incident,
        trigger="VERIFIED",
        recipients=recipients,
        channels=(NotificationChannel.EMAIL,),
    )


async def notify_raised(db: AsyncSession, redis: aioredis.Redis, incident: Incident) -> int:
    """An incident the system raised already decided: tell whoever it reaches.

    **The path most dispatches take, and the one that told nobody.** A CRITICAL
    enters at `VERIFIED` and is dispatched to the nearest guard on duty inside
    `create_incident` (FR-M06-02a), with no human transition to call
    `notify_verified` or `notify_dispatched`. So until 3.92 the assigned guard
    got the socket's broadcast and nothing else: no push for a phone off the
    Wi-Fi or with the app closed, no delivery record for FR-M06-09b, no
    `NOTIFICATION_FAILED` for FR-M06-11, and no alert email. Measured on the
    running stack: 116 camera incidents auto-dispatched, none notified.

    Verified first (the rooms, and the alert email), then the dispatch to the
    guard, each on the same paths an operator's own transitions use.
    """
    from app.models.incident import IncidentStatus

    queued = 0
    if incident.auto_verified:
        queued += await notify_verified(db, redis, incident)
    if incident.status is IncidentStatus.DISPATCHED and incident.guard_id is not None:
        queued += await notify_dispatched(db, redis, incident)
    return queued


async def notify_dispatched(db: AsyncSession, redis: aioredis.Redis, incident: Incident) -> int:
    """FR-M06-12: on `DISPATCHED`, reach the assigned guard within ten seconds."""
    if incident.guard_id is None:
        log.warning(
            "incident %s is DISPATCHED with no guard assigned; nobody to notify",
            incident.incident_id,
        )
        return 0
    return await fan_out(
        db,
        redis,
        incident,
        trigger="DISPATCHED",
        recipients=[str(incident.guard_id)],
        channels=DISPATCH_CHANNELS,
    )


async def notify_panic(
    db: AsyncSession,
    redis: aioredis.Redis,
    incident: Incident,
    presser_id: uuid.UUID,
    presser_name: str,
) -> int:
    """FR-M11-07a: a guard's panic reaches **every** other guard on duty.

    On the LAN socket first, exactly as a dispatch does (BDR-009), so a panic
    during an internet partition still reaches every colleague on site. Until
    this, a panic went to the nearest other guard as a dispatch and to nobody
    else. The guard being dispatched to it is left out here: their dispatch
    already says where to go.
    """
    from app.models.user import DutyStatus, User, UserRole

    rows = await db.execute(
        select(User.user_id).where(
            User.role == UserRole.FIELD_GUARD,
            User.duty_status != DutyStatus.OFF_DUTY,
            User.is_active.is_(True),
            User.user_id != presser_id,
        )
    )
    recipients = [str(u) for u in rows.scalars() if u != incident.guard_id]
    if not recipients:
        return 0
    return await fan_out(
        db,
        redis,
        incident,
        trigger="PANIC",
        recipients=recipients,
        channels=DISPATCH_CHANNELS,
        extra={"raised_by": presser_name},
    )


async def drain(
    db: AsyncSession,
    redis: aioredis.Redis,
    *,
    channels: dict[NotificationChannel, Channel] | None = None,
    limit: int = 200,
) -> tuple[int, int]:
    """Attempt everything due. Returns `(attempted, succeeded)`.

    This is FR-M06-10's replay: it does not care *why* a notification is
    waiting — first attempt, back-off after a refusal, or a backlog that built
    up through a partition — and that is the point. A replay path only exercised
    after an outage is a replay path nobody has tested.
    """
    ready = await outbox.due(db, limit=limit)
    if not ready:
        return 0, 0

    available = channels or build_channels(db=db)
    attempted = succeeded = 0
    touched: set[uuid.UUID] = set()

    for row in ready:
        channel = available.get(row.channel)
        if channel is None:
            continue
        status = await outbox.attempt(db, redis, row, channel)
        attempted += 1
        succeeded += status.name in ("SENT", "DELIVERED")
        touched.add(row.incident_id)

    for incident_id in touched:
        await outbox.reconcile_incident(db, incident_id)

    log.info("notification drain: %d attempted, %d sent", attempted, succeeded)
    return attempted, succeeded
