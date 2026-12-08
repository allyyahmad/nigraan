"""Push to the guard app through Expo's push service (FR-M06-09, FR-M11-01).

**Why Expo's service rather than FCM directly.** The app is an Expo app, and
Expo's service takes one kind of address for Android and iOS alike, then hands
each message to FCM (or Apple) with the credentials uploaded to the Expo
project once. This server therefore holds no Firebase service account, and the
same code reaches a phone running Expo Go during development and the installed
app at the demo. The channel keeps the name `FCM` in the record: on Android,
that is the road the message travels.

**What `SENT` means here**: Expo accepted the message (a "ticket"). Whether the
phone showed it is the phone's to say, as on every channel (FR-M06-09b).

**Addresses are per person, and they go stale.** A guard's phone registers its
address after sign-in (`PUT /guards/me/push-token`) and clears it on sign-out.
When Expo answers that a phone is no longer registered (the app was removed,
or its data cleared), the address is forgotten, so the next dispatch does not
try it again and the record says why.

**In the guard's language.** Guards default to Urdu (BO-7), and a push is read
on the lock screen, before the app can translate anything.
"""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.notification import NotificationChannel, NotificationStatus
from app.notifications.channels import Delivery

log = logging.getLogger(__name__)

#: An Expo push address: `ExponentPushToken[…]` (or the newer `ExpoPushToken[…]`).
EXPO_ADDRESS = re.compile(r"^Expo(nent)?PushToken\[[A-Za-z0-9_\-]+\]$")

#: The Android notification channel the app creates for assignments: loudest
#: importance, its own vibration, so it is heard through a pocket.
ANDROID_CHANNEL = "dispatch"

#: Seconds Expo and FCM keep trying a phone that is off. An assignment older
#: than ten minutes is stale news; the control room has moved on by then.
TIME_TO_LIVE = 600

TIMEOUT_SECONDS = 10

#: The classes as the guard app names them (`nigraan-mobile/lib/i18n.tsx`).
CLASS_NAMES: dict[str, dict[str, str]] = {
    "EN": {
        "Fighting": "Fight",
        "Assault": "Assault",
        "Robbery": "Robbery",
        "Shooting": "Shooting",
        "Intrusion": "Intrusion",
        "UNCLASSIFIED": "Alert",
        "CAMERA_OFFLINE": "Camera offline",
    },
    "UR": {
        "Fighting": "لڑائی",
        "Assault": "حملہ",
        "Robbery": "ڈکیتی",
        "Shooting": "فائرنگ",
        "Intrusion": "بلا اجازت داخلہ",
        "UNCLASSIFIED": "الرٹ",
        "CAMERA_OFFLINE": "کیمرہ بند",
    },
}

#: Who the push is for, and their language, or None.
Lookup = Callable[[str], Awaitable[tuple[str | None, str] | None]]
#: Forget a person's address once Expo says the phone is gone.
Forget = Callable[[str], Awaitable[None]]


def message(payload: dict[str, Any], language: str) -> tuple[str, str]:
    """The title and body a guard reads on the lock screen."""
    lang = "UR" if language == "UR" else "EN"
    crime_class = str(payload.get("crime_class", ""))
    crime = CLASS_NAMES[lang].get(crime_class, crime_class or CLASS_NAMES[lang]["UNCLASSIFIED"])
    place = payload.get("camera_name") or ""
    trigger = payload.get("trigger")
    if trigger == "PANIC":
        who = payload.get("raised_by") or ("ایک گارڈ" if lang == "UR" else "A guard")
        if lang == "UR":
            return f"پینک: {who} کو مدد چاہیے", f"{place}۔ ایپ کھولیں۔" if place else "ایپ کھولیں۔"
        return f"Panic: {who} needs help", f"{place}. Open the app." if place else "Open the app."
    if trigger == "DISPATCHED":
        if lang == "UR":
            title = f"نئی اسائنمنٹ: {crime}"
            body = (
                f"{place}۔ قبول کرنے کے لیے ایپ کھولیں۔"
                if place
                else "قبول کرنے کے لیے ایپ کھولیں۔"
            )
            return title, body
        title = f"New assignment: {crime}"
        return title, f"{place}. Open the app to accept." if place else "Open the app to accept."
    return ("نگران" if lang == "UR" else "Nigraan"), f"{crime}, {place}" if place else crime


class PushChannel:
    """Push through Expo. `lookup` finds the person's address and language;
    `forget` clears an address Expo reports gone."""

    name = NotificationChannel.FCM

    def __init__(
        self,
        lookup: Lookup | None,
        forget: Forget | None = None,
        *,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._lookup = lookup
        self._forget = forget
        self._client = client

    @property
    def configured(self) -> bool:
        return settings.PUSH_ENABLED

    async def send(self, recipient: str, payload: dict[str, Any]) -> Delivery:
        if not settings.PUSH_ENABLED:
            return Delivery(NotificationStatus.UNCONFIGURED, "push is turned off (PUSH_ENABLED)")
        if self._lookup is None:
            return Delivery(
                NotificationStatus.UNCONFIGURED, "push has no way to find addresses here"
            )
        found = await self._lookup(recipient)
        if found is None or not found[0]:
            return Delivery(
                NotificationStatus.UNCONFIGURED,
                "this person's phone has not registered for push (signed in on the guard app?)",
            )
        address, language = found
        if not EXPO_ADDRESS.match(address):
            return Delivery(
                NotificationStatus.UNCONFIGURED,
                "the phone registered an address Expo cannot use; update the guard app",
            )

        title, body = message(payload, language)
        outgoing = {
            "to": address,
            "title": title,
            "body": body,
            "data": {
                "incident_id": payload.get("incident_id"),
                "trigger": payload.get("trigger"),
            },
            "sound": "default",
            "priority": "high",
            "channelId": ANDROID_CHANNEL,
            "ttl": TIME_TO_LIVE,
        }
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if settings.EXPO_ACCESS_TOKEN:
            headers["Authorization"] = f"Bearer {settings.EXPO_ACCESS_TOKEN}"

        try:
            if self._client is not None:
                response = await self._client.post(
                    settings.EXPO_PUSH_URL, json=outgoing, headers=headers
                )
            else:
                async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS) as client:
                    response = await client.post(
                        settings.EXPO_PUSH_URL, json=outgoing, headers=headers
                    )
        except httpx.HTTPError as err:
            return Delivery(NotificationStatus.FAILED, f"Expo push unreachable: {err!r}"[:400])

        if response.status_code != 200:
            return Delivery(
                NotificationStatus.FAILED,
                f"Expo push answered {response.status_code}: {response.text}"[:400],
            )
        try:
            ticket = response.json()["data"]
            if isinstance(ticket, list):
                ticket = ticket[0]
        except (ValueError, KeyError, IndexError, TypeError):
            return Delivery(NotificationStatus.FAILED, f"unreadable answer: {response.text}"[:400])

        if ticket.get("status") == "ok":
            return Delivery(
                NotificationStatus.SENT, f"accepted by Expo push, ticket {ticket.get('id')}"
            )
        error = (ticket.get("details") or {}).get("error")
        if error == "DeviceNotRegistered" and self._forget is not None:
            await self._forget(recipient)
            log.warning("push address of %s is no longer registered; forgotten", recipient)
            return Delivery(
                NotificationStatus.UNCONFIGURED,
                "the phone is no longer registered for push; it registers again at its next sign-in",
            )
        return Delivery(
            NotificationStatus.FAILED,
            f"Expo push refused it: {error or ''} {ticket.get('message', '')}".strip()[:400],
        )


def for_database(db: AsyncSession) -> PushChannel:
    """A push channel that reads addresses from the users table in this session.

    The address is looked up when the message is sent, not frozen when it was
    queued: a guard who signs in on a new phone between the two gets the push
    there. Forgetting an address is committed with the attempt's own record.
    """
    from app.models.user import User

    async def lookup(recipient: str) -> tuple[str | None, str] | None:
        try:
            user_id = uuid.UUID(recipient)
        except ValueError:
            return None  # a room, not a person: push is addressed to people
        row = (
            await db.execute(select(User.fcm_token, User.language).where(User.user_id == user_id))
        ).one_or_none()
        if row is None:
            return None
        return row[0], row[1].value

    async def forget(recipient: str) -> None:
        await db.execute(
            update(User).where(User.user_id == uuid.UUID(recipient)).values(fcm_token=None)
        )

    return PushChannel(lookup, forget)
