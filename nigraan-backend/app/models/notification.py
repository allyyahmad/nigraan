"""Notification — what was sent, to whom, and whether it arrived.

Closes part of drift item **D24**: one of the seven ERD entities that had never
been created. SRS_v2 §7.1 models it with an `idempotency_key UK`, and that
unique constraint is not bookkeeping — it is the mechanism FR-M06-10's
"replay SHALL be idempotent" rests on. A replay that races another worker is
refused by Postgres rather than by a check-then-act nobody can make atomic.

**This table and the Redis queue are two halves of one design.** FR-M06-10 names
a durable Redis queue carrying `(channel, payload, target, attempt_count,
idempotency_key)`, and that is where *pending work* lives so a partition does
not lose it. This table is the **record**: it answers "was this already
delivered?" before any send is attempted, and it survives long after the queue
entry is gone. Redis drives attempts; Postgres decides whether an attempt is
allowed to happen at all.

**`LAN_SOCKET` is a channel the ERD does not list.** §7.1 enumerates
`FCM|SMS|WHATSAPP|EMAIL`, and BDR-009 later made the authenticated LAN
Socket.IO connection the *primary* dispatch channel with FCM demoted to
secondary (FR-M06-09a). The ERD predates that decision; the channel that
actually carries a dispatch on site has to be representable, or the record shows
a delivery over FCM that went over the LAN.
"""

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Enum, ForeignKey, Index, Integer, String, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, enum_values


class NotificationChannel(str, enum.Enum):
    """How a notification travels.

    `LAN_SOCKET` first, because BDR-009 makes it primary for dispatch: it is the
    only channel that works during an internet partition, which is exactly when
    an estate most needs its guards reachable.
    """

    LAN_SOCKET = "LAN_SOCKET"
    FCM = "FCM"
    SMS = "SMS"
    WHATSAPP = "WHATSAPP"
    EMAIL = "EMAIL"


class NotificationStatus(str, enum.Enum):
    """Where a notification is in its life.

    **`SENT` and `DELIVERED` are different facts and both are kept.** FR-M06-09b
    turns on exactly that distinction: a dispatch handed to a transport is not a
    dispatch a guard received, and "a dispatch nobody received SHALL NOT be
    indistinguishable from one that was received and ignored".
    """

    QUEUED = "QUEUED"
    SENT = "SENT"
    DELIVERED = "DELIVERED"
    FAILED = "FAILED"
    #: The channel exists but is not configured on this deployment — no
    #: credentials, no provider. Distinct from `FAILED`, which means it was
    #: tried and refused: one is a deployment gap, the other an incident.
    UNCONFIGURED = "UNCONFIGURED"


class Notification(Base):
    __tablename__ = "notifications"

    notif_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("incidents.incident_id", ondelete="CASCADE"),
        nullable=False,
    )

    channel: Mapped[NotificationChannel] = mapped_column(
        Enum(NotificationChannel, name="notificationchannel", values_callable=enum_values),
        nullable=False,
    )
    #: Who it went to, as the channel addresses them — a user id for
    #: `LAN_SOCKET`, an FCM token, a phone number. Opaque on purpose: the
    #: channel owns the format and this table only has to reproduce it.
    recipient: Mapped[str] = mapped_column(String(512), nullable=False)

    #: **The idempotency guarantee, enforced by the database.** Derived from
    #: `(incident_id, channel, recipient, trigger)`, so the same fan-out
    #: replayed after a partition collides instead of sending twice.
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)

    #: What was sent. Kept so a replay reproduces the original message rather
    #: than rebuilding it from an incident that has since moved on — a guard
    #: should not receive a dispatch describing a status two transitions later.
    payload: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), nullable=True)

    status: Mapped[NotificationStatus] = mapped_column(
        Enum(NotificationStatus, name="notificationstatus", values_callable=enum_values),
        default=NotificationStatus.QUEUED,
        server_default=NotificationStatus.QUEUED.value,
        nullable=False,
    )
    #: FR-M06-09's "3 times with 10-second back-off".
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[str | None] = mapped_column(String(512), nullable=True)

    queued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    #: Set by the transport's acknowledgement, not by the send. FR-M06-09b gives
    #: the mobile app 10 seconds to acknowledge; silence here is what makes a
    #: dispatch `UNDELIVERED`.
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_notifications_incident", "incident_id"),
        # The replay sweep's query: everything still owed, oldest first.
        Index(
            "ix_notifications_pending",
            "queued_at",
            postgresql_where=text("status = 'QUEUED'"),
        ),
    )
