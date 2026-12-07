"""Email: forgotten passwords, invitations, the test email and alert emails
(`app/auth/links_router.py`, `app/admin/accounts.py`, `app/mail`).

Live against the stack, with email going to Mailpit as compose sets it up, and
read back from Mailpit's API the way a person would read their inbox. Each test
uses fresh addresses, so it reads only its own mail, and removes its accounts
through the database owner at the end, as `test_accounts.py` does.
"""

from __future__ import annotations

import asyncio
import os
import re
import secrets
import uuid

import httpx
import pytest

from app.core.config import settings
from tests import signin

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")
SOCKET_URL = E2E_URL.replace("/api/v1", "")
MAILPIT_URL = os.environ.get("NIGRAAN_MAILPIT_URL", "http://mailpit:8025")
LINK = re.compile(r"/set-password#([A-Za-z0-9_-]+)")


def _reachable(url: str) -> bool:
    try:
        return httpx.get(url, timeout=2.0).status_code == 200
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not (_reachable(f"{SOCKET_URL}/health") and _reachable(f"{MAILPIT_URL}/api/v1/info")),
    reason=f"no stack at {SOCKET_URL} or no Mailpit at {MAILPIT_URL}",
)


@pytest.fixture(autouse=True)
async def _fresh_budget():
    import redis.asyncio as aioredis

    async def clear() -> None:
        r = aioredis.from_url(settings.REDIS_URL)
        for pattern in ("ratelimit:auth:*", "resetmail:*"):
            async for key in r.scan_iter(pattern):
                await r.delete(key)
        await r.aclose()

    await clear()
    yield
    await clear()


@pytest.fixture
async def client():
    async with httpx.AsyncClient(base_url=E2E_URL, timeout=30) as c:
        yield c


@pytest.fixture
async def made():
    """Accounts a test makes, removed at the end."""
    accounts: list[dict] = []
    yield accounts
    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    engine = create_async_engine(
        settings.OWNER_DATABASE_URL or settings.DATABASE_URL, poolclass=NullPool
    )
    try:
        async with engine.begin() as conn:
            for account in accounts:
                await conn.execute(
                    text("DELETE FROM users WHERE user_id = :id"), {"id": account["user_id"]}
                )
    finally:
        await engine.dispose()


def _strong() -> str:
    return f"kite-{secrets.token_urlsafe(12)}"


def _address() -> str:
    return f"mail-{uuid.uuid4().hex[:10]}@nigraan.example"


async def _admin(client: httpx.AsyncClient) -> dict[str, str]:
    tokens = await signin.alogin(client, "admin")
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def _create(client, admin, made, **body) -> dict:
    payload = {
        "email": _address(),
        "full_name": "Sana Test",
        "role": "OPERATOR",
        **body,
    }
    if not payload.get("invite") and "password" not in payload:
        payload["password"] = _strong()
    r = await client.post("/admin/users", headers=admin, json=payload)
    assert r.status_code == 201, r.text
    account = r.json() | {"password": payload.get("password")}
    made.append(account)
    return account


async def _inbox(address: str, *, expect: int = 1, wait: float = 8.0) -> list[dict]:
    """The messages to this address, newest first, once `expect` have arrived."""
    async with httpx.AsyncClient(base_url=MAILPIT_URL, timeout=10) as mailpit:
        deadline = asyncio.get_running_loop().time() + wait
        while True:
            found = (
                await mailpit.get("/api/v1/search", params={"query": f'to:"{address}"'})
            ).json()["messages"]
            if len(found) >= expect or asyncio.get_running_loop().time() > deadline:
                break
            await asyncio.sleep(0.3)
        return [(await mailpit.get(f"/api/v1/message/{m['ID']}")).json() for m in found]


def _token(message: dict) -> str:
    match = LINK.search(message["Text"])
    assert match, message["Text"]
    return match.group(1)


async def _forgot(client, address: str) -> httpx.Response:
    return await client.post("/auth/forgot-password", json={"email": address})


# ── forgot password ───────────────────────────────────────────────────────────


async def test_forgot_password_answers_the_same_whether_or_not_the_address_has_an_account(
    client, made
):
    admin = await _admin(client)
    account = await _create(client, admin, made)
    nobody = _address()

    known = await _forgot(client, account["email"].upper())
    unknown = await _forgot(client, nobody)

    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()
    assert len(await _inbox(account["email"])) == 1
    assert await _inbox(nobody, expect=1, wait=1.5) == []


async def test_a_reset_link_sets_a_new_password_once_and_ends_every_session(client, made):
    admin = await _admin(client)
    account = await _create(client, admin, made)
    before = await client.post(
        "/auth/login", json={"email": account["email"], "password": account["password"]}
    )
    old_access = before.json()["access_token"]

    await _forgot(client, account["email"])
    (mail,) = await _inbox(account["email"])
    assert "Reset your Nigraan password" in mail["Subject"]
    token = _token(mail)

    info = await client.post("/auth/link", json={"token": token})
    assert info.status_code == 200, info.text
    assert info.json()["purpose"] == "RESET"
    assert info.json()["full_name"] == "Sana Test"

    weak = await client.post("/auth/reset-password", json={"token": token, "new_password": "short"})
    assert weak.status_code == 422

    new = _strong()
    done = await client.post("/auth/reset-password", json={"token": token, "new_password": new})
    assert done.status_code == 200, done.text
    assert done.json()["purpose"] == "RESET"

    again = await client.post("/auth/reset-password", json={"token": token, "new_password": new})
    assert again.status_code == 410

    me = await client.get("/auth/me", headers={"Authorization": f"Bearer {old_access}"})
    assert me.status_code == 401, "the session from before the reset must end"

    signed = await client.post("/auth/login", json={"email": account["email"], "password": new})
    assert signed.status_code == 200, signed.text
    old = await client.post(
        "/auth/login", json={"email": account["email"], "password": account["password"]}
    )
    assert old.status_code == 401

    # Told that it changed, in case it was not them.
    messages = await _inbox(account["email"], expect=2)
    assert any("password was changed" in m["Subject"] for m in messages)


async def test_a_newer_link_replaces_the_one_before(client, made):
    admin = await _admin(client)
    account = await _create(client, admin, made)
    await _forgot(client, account["email"])
    first = _token((await _inbox(account["email"]))[0])
    await _forgot(client, account["email"])
    messages = await _inbox(account["email"], expect=2)
    second = next(t for t in (_token(m) for m in messages) if t != first)

    assert (await client.post("/auth/link", json={"token": first})).status_code == 410
    assert (await client.post("/auth/link", json={"token": second})).status_code == 200


async def test_one_account_is_sent_at_most_three_reset_emails_an_hour(client, made):
    admin = await _admin(client)
    account = await _create(client, admin, made)
    for _ in range(5):
        assert (await _forgot(client, account["email"])).status_code == 202
    assert len(await _inbox(account["email"], expect=5, wait=3.0)) == 3


async def test_a_locked_or_deactivated_account_is_sent_no_link(client, made):
    admin = await _admin(client)
    locked = await _create(client, admin, made)
    gone = await _create(client, admin, made)
    await client.post(f"/admin/users/{locked['user_id']}/lock", headers=admin)
    await client.post(f"/admin/users/{gone['user_id']}/deactivate", headers=admin)

    await _forgot(client, locked["email"])
    await _forgot(client, gone["email"])
    assert await _inbox(locked["email"], wait=1.5) == []
    assert await _inbox(gone["email"], wait=0.5) == []


async def test_a_link_stops_working_when_the_account_is_locked(client, made):
    admin = await _admin(client)
    account = await _create(client, admin, made)
    await _forgot(client, account["email"])
    token = _token((await _inbox(account["email"]))[0])
    await client.post(f"/admin/users/{account['user_id']}/lock", headers=admin)

    r = await client.post("/auth/reset-password", json={"token": token, "new_password": _strong()})
    assert r.status_code == 410


async def test_a_password_an_administrator_sets_voids_an_emailed_link(client, made):
    admin = await _admin(client)
    account = await _create(client, admin, made)
    await _forgot(client, account["email"])
    token = _token((await _inbox(account["email"]))[0])
    r = await client.post(
        f"/admin/users/{account['user_id']}/password", headers=admin, json={"password": _strong()}
    )
    assert r.status_code == 200, r.text
    assert (await client.post("/auth/link", json={"token": token})).status_code == 410


async def test_a_made_up_token_is_refused(client):
    r = await client.post("/auth/link", json={"token": secrets.token_urlsafe(32)})
    assert r.status_code == 410


# ── invitations ───────────────────────────────────────────────────────────────


async def test_an_invited_person_chooses_their_own_password(client, made):
    admin = await _admin(client)
    account = await _create(client, admin, made, invite=True, role="SOCIETY_MANAGER")
    assert account["invitation_sent"] is True
    assert account["invitation"] == "pending"
    assert account["must_change_password"] is False

    (mail,) = await _inbox(account["email"])
    assert "Your Nigraan account" in mail["Subject"]
    assert "society manager" in mail["Text"]
    token = _token(mail)
    info = (await client.post("/auth/link", json={"token": token})).json()
    assert info["purpose"] == "INVITE"

    listed = (await client.get("/admin/users", headers=admin)).json()
    assert next(a for a in listed if a["user_id"] == account["user_id"])["invitation"] == "pending"

    new = _strong()
    done = await client.post("/auth/reset-password", json={"token": token, "new_password": new})
    assert done.status_code == 200, done.text
    assert done.json()["purpose"] == "INVITE"

    signed = await client.post("/auth/session", json={"email": account["email"], "password": new})
    assert signed.status_code == 200, signed.text
    assert signed.json()["user"]["must_change_password"] is False

    listed = (await client.get("/admin/users", headers=admin)).json()
    assert next(a for a in listed if a["user_id"] == account["user_id"])["invitation"] is None


async def test_an_invitation_can_be_sent_again_until_the_person_signs_in(client, made):
    admin = await _admin(client)
    account = await _create(client, admin, made, invite=True)
    first = _token((await _inbox(account["email"]))[0])

    again = await client.post(f"/admin/users/{account['user_id']}/invitation", headers=admin)
    assert again.status_code == 200, again.text
    assert again.json()["sent"] is True
    messages = await _inbox(account["email"], expect=2)
    second = next(t for t in (_token(m) for m in messages) if t != first)
    assert (await client.post("/auth/link", json={"token": first})).status_code == 410

    new = _strong()
    await client.post("/auth/reset-password", json={"token": second, "new_password": new})
    await client.post("/auth/login", json={"email": account["email"], "password": new})
    late = await client.post(f"/admin/users/{account['user_id']}/invitation", headers=admin)
    assert late.status_code == 409


async def test_a_new_account_needs_a_first_password_or_an_invitation(client):
    admin = await _admin(client)
    r = await client.post(
        "/admin/users",
        headers=admin,
        json={"email": _address(), "full_name": "Nobody", "role": "OPERATOR"},
    )
    assert r.status_code == 422


async def test_an_invited_account_cannot_sign_in_before_choosing_a_password(client, made):
    admin = await _admin(client)
    account = await _create(client, admin, made, invite=True)
    r = await client.post("/auth/login", json={"email": account["email"], "password": ""})
    assert r.status_code in (401, 422)


# ── the System screen's test, and alert emails ────────────────────────────────


async def test_the_test_email_goes_to_the_administrator_only(client):
    admin = await _admin(client)
    setup = (await client.get("/admin/email", headers=admin)).json()
    assert setup["configured"] is True
    assert "password" not in str(setup).lower()

    r = await client.post("/admin/email/test", headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["sent"] is True
    assert r.json()["to"] == "admin@nigraan.example"


async def test_an_alert_email_names_what_where_and_links_to_the_incident():
    from app.notifications.channels import EmailChannel

    address = _address()
    incident_id = str(uuid.uuid4())
    delivery = await EmailChannel().send(
        address,
        {
            "incident_id": incident_id,
            "crime_class": "FIGHTING",
            "priority": "CRITICAL",
            "camera_name": "Main gate",
            "detection_time": "2026-11-27T01:00:00+00:00",
        },
    )
    assert delivery.ok, delivery.detail
    (mail,) = await _inbox(address)
    assert mail["Subject"] == "[CRITICAL] Fighting on Main gate"
    assert "06:00 PKT" in mail["Text"]
    assert f"/incidents/{incident_id}" in mail["Text"]


def test_without_a_relay_email_is_off_and_says_so(monkeypatch):
    from app.mail import sender
    from app.realtime.discovery import discovery_document

    monkeypatch.setattr(settings, "SMTP_HOST", "")
    assert sender.configured() is False
    assert discovery_document()["password_reset"] == "administrator"  # noqa: S105
    with pytest.raises(sender.MailError):
        sender.send_now(sender.Email(to="a@b.example", subject="x", text="x"))
