"""Push to the guard app through Expo (`app/notifications/push.py`).

Expo's service is stood in for by an `httpx.MockTransport` that answers the
way Expo does, so these run without the internet and in CI. What they hold:
the message a guard reads, in their language; what Expo is asked to do; and
what each of Expo's answers becomes in the record.
"""

from __future__ import annotations

import json

import httpx
import pytest

from app.core.config import settings
from app.models.notification import NotificationStatus
from app.notifications.push import ANDROID_CHANNEL, PushChannel, message

ADDRESS = "ExponentPushToken[xxxxxxxxxxxxxxxxxxxxxx]"
GUARD = "4f6c2a8e-0000-4000-8000-000000000001"
DISPATCH = {
    "trigger": "DISPATCHED",
    "incident_id": "11111111-2222-3333-4444-555555555555",
    "crime_class": "Fighting",
    "priority": "CRITICAL",
    "camera_name": "Main gate",
}


def expo(answer: dict, status: int = 200, seen: list | None = None) -> httpx.AsyncClient:
    def handle(request: httpx.Request) -> httpx.Response:
        if seen is not None:
            seen.append(request)
        return httpx.Response(status, json=answer)

    return httpx.AsyncClient(transport=httpx.MockTransport(handle))


def channel(client, address=ADDRESS, language="EN", forgotten=None) -> PushChannel:
    async def lookup(recipient):
        return (address, language) if recipient == GUARD else None

    async def forget(recipient):
        if forgotten is not None:
            forgotten.append(recipient)

    return PushChannel(lookup, forget, client=client)


# ── what the guard reads ──────────────────────────────────────────────────────


def test_an_assignment_names_the_class_and_the_place():
    assert message(DISPATCH, "EN") == (
        "New assignment: Fight",
        "Main gate. Open the app to accept.",
    )


def test_an_urdu_guard_reads_it_in_urdu():
    title, body = message(DISPATCH, "UR")
    assert title == "نئی اسائنمنٹ: لڑائی"
    assert body.startswith("Main gate")


def test_a_panic_says_who_needs_help():
    title, _ = message({**DISPATCH, "trigger": "PANIC", "raised_by": "Imran Shah"}, "EN")
    assert title == "Panic: Imran Shah needs help"


# ── what Expo is asked, and what its answers become ───────────────────────────


async def test_an_accepted_push_is_sent_loud_and_carries_the_incident():
    seen: list[httpx.Request] = []
    delivery = await channel(expo({"data": {"status": "ok", "id": "ticket-1"}}, seen=seen)).send(
        GUARD, DISPATCH
    )

    assert delivery.status is NotificationStatus.SENT
    assert "ticket-1" in (delivery.detail or "")
    (request,) = seen
    assert str(request.url) == settings.EXPO_PUSH_URL
    body = json.loads(request.content)
    assert body["to"] == ADDRESS
    assert body["priority"] == "high"
    assert body["channelId"] == ANDROID_CHANNEL
    assert body["data"] == {"incident_id": DISPATCH["incident_id"], "trigger": "DISPATCHED"}


async def test_a_phone_that_is_gone_is_forgotten_and_not_retried():
    forgotten: list[str] = []
    answer = {
        "data": {
            "status": "error",
            "message": "not a registered push notification recipient",
            "details": {"error": "DeviceNotRegistered"},
        }
    }
    delivery = await channel(expo(answer), forgotten=forgotten).send(GUARD, DISPATCH)

    assert forgotten == [GUARD]
    assert delivery.status is NotificationStatus.UNCONFIGURED, "no retry can reach it"


async def test_a_refusal_or_an_outage_is_a_failure_to_retry():
    refused = await channel(
        expo(
            {
                "data": {
                    "status": "error",
                    "message": "rate",
                    "details": {"error": "MessageRateExceeded"},
                }
            }
        )
    ).send(GUARD, DISPATCH)
    assert refused.status is NotificationStatus.FAILED
    assert "MessageRateExceeded" in (refused.detail or "")

    down = await channel(expo({"errors": []}, status=503)).send(GUARD, DISPATCH)
    assert down.status is NotificationStatus.FAILED

    def unreachable(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route to host", request=request)

    offline = PushChannel(
        channel(None)._lookup, client=httpx.AsyncClient(transport=httpx.MockTransport(unreachable))
    )
    assert (await offline.send(GUARD, DISPATCH)).status is NotificationStatus.FAILED


@pytest.mark.parametrize(
    ("address", "why"),
    [(None, "has not registered"), ("fcm-device-token-from-an-old-app", "cannot use")],
)
async def test_without_a_usable_address_nothing_is_sent(address, why):
    seen: list[httpx.Request] = []
    delivery = await channel(expo({}, seen=seen), address=address).send(GUARD, DISPATCH)
    assert delivery.status is NotificationStatus.UNCONFIGURED
    assert why in (delivery.detail or "")
    assert seen == []


async def test_a_room_is_not_pushed_to():
    """Push is addressed to people; the rooms a verification goes to are the socket's."""
    delivery = await channel(expo({})).send("role:OPERATOR", DISPATCH)
    assert delivery.status is NotificationStatus.UNCONFIGURED


async def test_turned_off_it_sends_nothing(monkeypatch):
    monkeypatch.setattr(settings, "PUSH_ENABLED", False)
    seen: list[httpx.Request] = []
    delivery = await channel(expo({}, seen=seen)).send(GUARD, DISPATCH)
    assert delivery.status is NotificationStatus.UNCONFIGURED
    assert seen == []


async def test_an_access_token_is_sent_when_set(monkeypatch):
    monkeypatch.setattr(settings, "EXPO_ACCESS_TOKEN", "secret-token")
    seen: list[httpx.Request] = []
    await channel(expo({"data": {"status": "ok", "id": "t"}}, seen=seen)).send(GUARD, DISPATCH)
    assert seen[0].headers["Authorization"] == "Bearer secret-token"
