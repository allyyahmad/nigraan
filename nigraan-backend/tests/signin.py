"""Signing in from the live tests, second factor included (FR-M01-12).

Administrators and security command give an authenticator code with their
password, and the seed enrols the two development accounts with a published
secret (`app.seed.DEV_TOTP_SECRET`), so a test can compute the code as a phone
would.

**A code is accepted once** (RFC 6238 §5.2), and many tests sign in as the
administrator inside one thirty-second period. So a sign-in tries the current
code, then the next and the previous (the server accepts a period either side),
and waits for a fresh period only if all three are spent. And the tokens of
those two accounts are kept for ten minutes per test process, checked before
reuse, because a lockout test elsewhere may revoke every session they have.
"""

from __future__ import annotations

import os
import time

import httpx

from app.auth import totp
from app.seed import DEV_PASSWORD, DEV_TOTP_ACCOUNTS, DEV_TOTP_SECRET

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")
PASSWORD = DEV_PASSWORD
KEEP_FOR = 600

_kept: dict[str, tuple[dict, float]] = {}


def needs_code(who: str) -> bool:
    return who in DEV_TOTP_ACCOUNTS


def code(offset: int = 0) -> str:
    """The development authenticator's code, `offset` periods from now."""
    return totp.code_at(DEV_TOTP_SECRET, totp.counter_now() + offset)


def _bodies(who: str) -> list[dict]:
    body = {"email": f"{who}@nigraan.example", "password": PASSWORD}
    if not needs_code(who):
        return [body]
    return [{**body, "totp_code": code(offset)} for offset in (0, 1, -1)]


def _spent(response: httpx.Response) -> bool:
    return response.status_code == 401 and "already used" in response.text


def post_login(client: httpx.Client, who: str) -> httpx.Response:
    """`POST /auth/login` as a development account, with a fresh code if it
    needs one. Not kept: each call is a real sign-in."""
    for attempt in range(2):
        for body in _bodies(who):
            response = client.post("/auth/login", json=body)
            if not _spent(response):
                return response
        if attempt == 0:
            time.sleep(totp.PERIOD - time.time() % totp.PERIOD + 1)
    return response


async def apost_login(client: httpx.AsyncClient, who: str) -> httpx.Response:
    import asyncio

    for attempt in range(2):
        for body in _bodies(who):
            response = await client.post("/auth/login", json=body)
            if not _spent(response):
                return response
        if attempt == 0:
            await asyncio.sleep(totp.PERIOD - time.time() % totp.PERIOD + 1)
    return response


def _still_good(client: httpx.Client, tokens: dict) -> bool:
    me = client.get("/auth/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    return me.status_code == 200


def login(who: str, base: str = E2E_URL) -> dict:
    """The token pair for a development account; kept for the two that need a code."""
    with httpx.Client(base_url=base, timeout=30) as client:
        kept = _kept.get(who)
        if kept and time.time() - kept[1] < KEEP_FOR and _still_good(client, kept[0]):
            return kept[0]
        response = post_login(client, who)
        response.raise_for_status()
        tokens = response.json()
        if needs_code(who):
            _kept[who] = (tokens, time.time())
        return tokens


async def alogin(client: httpx.AsyncClient, who: str) -> dict:
    kept = _kept.get(who)
    if kept and time.time() - kept[1] < KEEP_FOR:
        me = await client.get(
            "/auth/me", headers={"Authorization": f"Bearer {kept[0]['access_token']}"}
        )
        if me.status_code == 200:
            return kept[0]
    response = await apost_login(client, who)
    response.raise_for_status()
    tokens = response.json()
    if needs_code(who):
        _kept[who] = (tokens, time.time())
    return tokens


def token(who: str, base: str = E2E_URL) -> str:
    return login(who, base)["access_token"]
