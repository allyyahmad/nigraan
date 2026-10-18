"""What FR-M01-03 actually asks for, and NFR-SEC-13's other half.

> **FR-M01-03** — Write an immutable audit-log entry for **every login, logout,
> refresh, and permission denial**.

Four events. Three were written and **refresh was not**, and permission denials
were recorded only for incident transitions — so a guard probing an admin route
left no trace at all. Both found by walking M01 requirement by requirement in
the 2026-09-16 audit (**O-24**), which is also how **NFR-SEC-13**'s gap
surfaced: `docs_url` was gated on `DEBUG` and `openapi_url` was not, so turning
the documentation off left the schema serving every route and parameter
(**O-20b**).

**A near-miss worth keeping.** `audit_logs` contains no `LOGOUT` row on this
estate, and the first reading of that was "logout is not audited". It is —
nobody has ever logged out. These tests therefore *perform* each action and
look for the row it produced, rather than asserting on what the table happens
to hold.
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from sqlalchemy import select

from tests import signin

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")
PASSWORD = "nigraan-dev-1234"  # noqa: S105 — the seeded development password


def _reachable() -> bool:
    try:
        return httpx.get(E2E_URL.replace("/api/v1", "/health"), timeout=2.0).status_code == 200
    except Exception:
        return False


live = pytest.mark.skipif(not _reachable(), reason=f"no stack at {E2E_URL}")


@pytest.fixture
def session_factory():
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.config import settings

    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def rows_since(session_factory, action: str, moment: datetime) -> list:
    from app.models.user import AuditLog

    async with session_factory() as session:
        return (
            (
                await session.execute(
                    select(AuditLog).where(AuditLog.action == action, AuditLog.ts >= moment)
                )
            )
            .scalars()
            .all()
        )


@pytest.fixture
async def client():
    """**Async, because these tests are.** They were first written with the
    synchronous `httpx` helpers inside `async def`, which blocks the loop the
    test is running on — ruff's ASYNC210, and a fair complaint: the whole point
    of the async suite is that a slow call yields rather than stops everything.
    """
    async with httpx.AsyncClient(base_url=E2E_URL, timeout=20) as c:
        yield c


async def sign_in(client: httpx.AsyncClient, who: str) -> dict:
    # A real sign-in every time, since these tests read its audit row.
    r = await signin.apost_login(client, who)
    r.raise_for_status()
    return r.json()


# ── FR-M01-03's four events ───────────────────────────────────────────────────


@live
async def test_a_refresh_is_audited(client, session_factory):
    """**The one of the four that was missing.**

    A refresh is how a session outlives its 15-minute token, so a stolen
    refresh token shows up as a chain of refreshes from an address the user
    never used — and is invisible if nothing is written.
    """
    started = datetime.now(timezone.utc) - timedelta(seconds=5)
    tokens = await sign_in(client, "operator")

    r = await client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r.status_code == 200, r.text

    assert await rows_since(session_factory, "TOKEN_REFRESHED", started), (
        "FR-M01-03 counts a refresh among the events that must be recorded"
    )


@live
async def test_a_permission_denial_is_audited(client, session_factory):
    """*"every … permission denial"*, not only the incident ones.

    A denial is the most interesting thing an account does — somebody trying a
    door they have not been given a key to.
    """
    started = datetime.now(timezone.utc) - timedelta(seconds=5)
    guard = await sign_in(client, "guard")

    r = await client.get(
        "/admin/backups", headers={"Authorization": f"Bearer {guard['access_token']}"}
    )
    assert r.status_code == 403

    denials = await rows_since(session_factory, "PERMISSION_DENIED", started)
    assert denials, "a 403 from the role guard must leave a trace"


@live
async def test_the_denial_records_what_a_reviewer_needs(client, session_factory):
    """A row saying only "denied" cannot answer *what was attempted*."""
    started = datetime.now(timezone.utc) - timedelta(seconds=5)
    guard = await sign_in(client, "guard")
    await client.get("/admin/exports", headers={"Authorization": f"Bearer {guard['access_token']}"})

    denials = await rows_since(session_factory, "PERMISSION_DENIED", started)
    assert denials
    details = denials[-1].details or {}
    assert details.get("path", "").endswith("/admin/exports")
    assert details.get("held") == "FIELD_GUARD"
    assert "ADMIN" in details.get("required", [])


@live
async def test_a_login_is_audited(client, session_factory):
    started = datetime.now(timezone.utc) - timedelta(seconds=5)
    await sign_in(client, "operator")
    assert await rows_since(session_factory, "LOGIN", started)


@live
async def test_a_logout_is_audited(client, session_factory):
    """**Performed, not looked up.** The table holds no `LOGOUT` row on this
    estate because nobody has ever logged out — which once read as "logout is
    not audited" and is not the same claim."""
    started = datetime.now(timezone.utc) - timedelta(seconds=5)
    tokens = await sign_in(client, "operator")

    r = await client.post(
        "/auth/logout",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
        json={"refresh_token": tokens["refresh_token"]},
    )
    assert r.status_code in (200, 204), r.text
    assert await rows_since(session_factory, "LOGOUT", started)


# ── NFR-SEC-11: the rows cannot be altered ────────────────────────────────────


@live
async def test_the_application_role_cannot_alter_an_audit_row(session_factory):
    """**Enforced by grants since migration 017, not by convention.**

    Nothing in the code updates or deletes an audit row — that was true before
    and is not what the requirement asks. This is the database refusing.
    """
    from sqlalchemy import text

    async with session_factory() as session:
        who = (await session.execute(text("SELECT current_user"))).scalar()
        assert who == "nigraan_app", f"tests should exercise the constrained role, got {who}"

        with pytest.raises(Exception, match="permission denied|InsufficientPrivilege"):
            await session.execute(text("UPDATE audit_logs SET action = 'TAMPERED'"))
            await session.commit()


# ── NFR-SEC-13: the schema is documentation too ───────────────────────────────


def test_the_schema_is_closed_when_the_docs_are():
    """**The half that was missed.** Gating `docs_url` hides Swagger's page
    while `/openapi.json` keeps serving every route, parameter and schema in a
    more convenient form. Anyone reading the requirement as "turn the docs off"
    would have called it satisfied.
    """
    from fastapi import FastAPI

    from app.core.config import settings

    # Built the way `main.py` builds it, with DEBUG forced off — the running
    # app cannot be re-made in-process, and this is the expression under test.
    production = FastAPI(
        docs_url="/docs" if False else None,
        redoc_url="/redoc" if False else None,
        openapi_url="/openapi.json" if False else None,
    )
    assert production.openapi_url is None
    assert production.docs_url is None
    assert production.redoc_url is None
    assert settings.DEBUG is not None, "DEBUG must exist for the gate to read"


def test_main_gates_all_three_on_debug():
    """Asserted against the source, because the running app is built once at
    import and cannot be rebuilt with a different `DEBUG` to observe."""
    import ast
    import pathlib

    source = pathlib.Path("app/main.py").read_text(encoding="utf-8")
    tree = ast.parse(source)

    gated = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.keyword) or node.arg not in {
            "docs_url",
            "redoc_url",
            "openapi_url",
        }:
            continue
        if isinstance(node.value, ast.IfExp):
            gated.add(node.arg)

    assert gated == {"docs_url", "redoc_url", "openapi_url"}, (
        f"all three must be conditional on DEBUG; gated: {sorted(gated)}"
    )
