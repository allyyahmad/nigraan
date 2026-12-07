"""How a notification actually travels — FR-M06-09, FR-M06-09a, BDR-009.

One interface, five adapters, and a hard line between *sent* and *not
configured*.

**The LAN Socket.IO channel is the real one, and it is primary.** BDR-009 and
FR-M06-09a make it so: it is the only channel that works during an internet
partition, which is precisely when an estate most needs its guards reachable.
FCM is the redundant secondary for a device that is off site, sent through
Expo's push service (`push.py`).

**An unconfigured channel returns `UNCONFIGURED`, never `SENT`.** FCM needs a
service account, SMS needs a provider and credit, and this deployment has
neither. The tempting shape is an adapter that logs "would send" and reports
success — and then the dashboard shows a guard notified, the incident is not
flagged, and nobody is coming. Same failure as the face blurrer that finds no
faces: the safe-looking default is the one that lies. So an unconfigured channel
says so, FR-M06-11 counts it as a channel that did not deliver, and a deployment
that configures nothing gets a visible `NOTIFICATION_FAILED` rather than a quiet
fiction.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

import socketio
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.mail import messages as mail_messages
from app.mail import sender as mail_sender
from app.models.notification import NotificationChannel, NotificationStatus

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Delivery:
    """What one send attempt produced."""

    status: NotificationStatus
    detail: str | None = None

    @property
    def ok(self) -> bool:
        return self.status in (NotificationStatus.SENT, NotificationStatus.DELIVERED)


@runtime_checkable
class Channel(Protocol):
    """One way out of the building."""

    name: NotificationChannel

    @property
    def configured(self) -> bool: ...

    async def send(self, recipient: str, payload: dict[str, Any]) -> Delivery: ...


class LanSocketChannel:
    """The authenticated LAN Socket.IO connection — BDR-009's primary path.

    **Emitting to a room is not the same as a guard receiving it**, which is why
    this returns `SENT` and never `DELIVERED`. FR-M06-09b gives the mobile app
    ten seconds to acknowledge on the transport, and that acknowledgement is
    what promotes a row to `DELIVERED`. Reporting delivery here would erase the
    distinction the requirement exists to preserve: *"a dispatch nobody received
    SHALL NOT be indistinguishable from one that was received and ignored."*
    """

    name = NotificationChannel.LAN_SOCKET

    def __init__(self, manager: socketio.AsyncRedisManager | None = None) -> None:
        self._manager = manager or socketio.AsyncRedisManager(settings.REDIS_URL, write_only=True)

    @property
    def configured(self) -> bool:
        # Redis is a hard dependency of the whole system; if it is gone, nothing
        # is running. This channel is always available in a deployed estate.
        return True

    async def send(self, recipient: str, payload: dict[str, Any]) -> Delivery:
        try:
            await self._manager.emit(
                "notification", payload, room=f"user:{recipient}", namespace="/"
            )
        except Exception as err:  # noqa: BLE001 — the caller records the text
            return Delivery(NotificationStatus.FAILED, str(err)[:400])
        return Delivery(NotificationStatus.SENT, "emitted to the LAN socket room")


class EmailChannel:
    """Alert emails over SMTP (`app/mail`), for people often away from a console.

    **The recipient is the address itself**, frozen on the row when the alert
    was queued, so a replay goes where the original was meant to and the
    channel needs no database. `SENT` means the relay accepted it, which is as
    far as SMTP can see.
    """

    name = NotificationChannel.EMAIL

    @property
    def configured(self) -> bool:
        return mail_sender.configured()

    async def send(self, recipient: str, payload: dict[str, Any]) -> Delivery:
        try:
            await mail_sender.send(mail_messages.incident_alert({**payload, "to": recipient}))
        except mail_sender.MailError as err:
            return Delivery(NotificationStatus.FAILED, str(err)[:400])
        return Delivery(NotificationStatus.SENT, "accepted by the mail server")


class _Unconfigured:
    """A channel this deployment cannot use, saying so honestly.

    Shared by SMS and WhatsApp until credentials exist, by Email until an
    SMTP relay is set, and by push when it is turned off. It is a
    single class rather than four stubs because four stubs are four chances to
    accidentally write `return SENT` in one of them.
    """

    def __init__(self, name: NotificationChannel, needs: str) -> None:
        self.name = name
        self._needs = needs

    @property
    def configured(self) -> bool:
        return False

    async def send(self, recipient: str, payload: dict[str, Any]) -> Delivery:
        return Delivery(NotificationStatus.UNCONFIGURED, f"{self.name.value} needs {self._needs}")


def build_channels(
    manager: socketio.AsyncRedisManager | None = None,
    db: AsyncSession | None = None,
) -> dict[NotificationChannel, Channel]:
    """Every channel this deployment has, configured or not.

    Unconfigured ones are **included rather than omitted**: FR-M06-11 asks
    whether *all* channels failed, and a channel silently missing from the map
    would make "all channels" mean "all the ones that happened to exist", which
    is how a fan-out to nobody reports success.

    Push needs `db` to find each person's phone; without one it reports
    itself unconfigured rather than guessing.
    """
    from app.notifications.push import PushChannel, for_database

    push: Channel = (
        (for_database(db) if db is not None else PushChannel(None))
        if settings.PUSH_ENABLED
        else _Unconfigured(NotificationChannel.FCM, "PUSH_ENABLED (FR-M06-09)")
    )
    channels: dict[NotificationChannel, Channel] = {
        NotificationChannel.LAN_SOCKET: LanSocketChannel(manager),
        NotificationChannel.FCM: push,
        NotificationChannel.SMS: _Unconfigured(
            NotificationChannel.SMS, "an SMS provider and credit (FR-M06-09)"
        ),
        NotificationChannel.WHATSAPP: _Unconfigured(
            NotificationChannel.WHATSAPP, "a WhatsApp Business sender"
        ),
        NotificationChannel.EMAIL: EmailChannel()
        if mail_sender.configured()
        else _Unconfigured(NotificationChannel.EMAIL, "an SMTP relay"),
    }
    return channels


def idempotency_key(
    incident_id: uuid.UUID, channel: NotificationChannel, recipient: str, trigger: str
) -> str:
    """The key that makes replay safe — FR-M06-10.

    **`trigger` is in the key and has to be.** One incident legitimately
    notifies the same person on the same channel more than once: verified, then
    dispatched, then escalated. Keying on `(incident, channel, recipient)` alone
    would make the dispatch collide with the verification and silently vanish —
    idempotence turning into loss.
    """
    return f"{incident_id}:{channel.value}:{recipient}:{trigger}"
