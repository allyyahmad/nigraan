"""Row-level security actually enforces something — FR-M01-02, **O-23**.

> Enforce 5 roles via the JWT `role` claim **and Postgres RLS**.

The 2026-09-16 audit found the RLS half absent entirely: `pg_policies`
returned 0. Migration **017** then found it was *unimplementable* — the
application connected as a superuser, and a deny-all policy returned every
row. Migration **019** is what that unblocked.

**The whole risk here is building something decorative**, and this project has
already measured what that looks like. A populated `pg_policies` proves
nothing; every assertion below is made against what the database *returns*,
and the policy is mutation-checked by disabling RLS and watching a guard's
count jump from its own rows to all of them.

**And the rule being enforced had no test at all.** A FIELD_GUARD may see only
their assigned incidents. It is enforced in Python in three places and nothing
asserted any of them, which is how a fourth query path would have leaked one
guard's incidents to another.
"""

from __future__ import annotations

import ast
import os
import pathlib
import uuid

import httpx
import pytest
from sqlalchemy import text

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


# ── the stamping, which is what makes a policy able to decide anything ───────


def test_importing_a_model_is_enough_to_install_the_stamping():
    """**The coverage claim, asserted rather than reasoned.**

    Fourteen modules build their own session factory — the Celery tasks and the
    pipeline each need an engine bound to their own event loop — so
    `app/db/session.py` is not a chokepoint. `app/db/base.py` is, because every
    model imports it. If that stops being true, background transactions go
    unstamped and every policy silently denies them.
    """
    import importlib

    from sqlalchemy import event
    from sqlalchemy.engine import Engine

    importlib.import_module("app.models.incident")
    from app.db import rls

    assert event.contains(Engine, "begin", rls.install.listener), (
        "importing a model must register the RLS stamping listener"
    )


@live
async def test_each_transaction_is_stamped_exactly_once(session_factory):
    """`install()` is called from both `app/db/base.py` and
    `app/db/session.py` — the reliable place and the obvious one — so it has to
    be idempotent, or every transaction pays for the statement twice.

    Counted by watching the statements the engine actually issues, rather than
    by inspecting a flag: the flag is the mechanism, and the cost is the thing
    that would be wrong.
    """
    from sqlalchemy import event as sa_event
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.config import settings
    from app.db import rls

    rls.install()
    rls.install()

    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    seen: list[str] = []

    @sa_event.listens_for(engine.sync_engine, "before_cursor_execute")
    def _count(conn, cursor, statement, params, context, executemany):  # noqa: ARG001
        if "set_config" in statement:
            seen.append(statement)

    try:
        async with factory() as s:
            await s.execute(text("SELECT 1"))
    finally:
        sa_event.remove(engine.sync_engine, "before_cursor_execute", _count)
        await engine.dispose()

    assert len(seen) == 1, f"expected one stamp per transaction, saw {len(seen)}"


@live
async def test_the_database_is_told_who_is_asking(session_factory):
    """`contextvars` prove what Python intended; only a read-back proves what
    Postgres was told."""
    from app.db.rls import ANONYMOUS, SYSTEM, Actor, as_anonymous, observed_actor, set_actor

    async with session_factory() as s:
        assert (await observed_actor(s))[0] == SYSTEM, "background work defaults to SYSTEM"

    as_anonymous()
    async with session_factory() as s:
        assert (await observed_actor(s))[0] == ANONYMOUS

    who = uuid.uuid4()
    set_actor(Actor("FIELD_GUARD", who))
    async with session_factory() as s:
        role, uid = await observed_actor(s)
        assert (role, uid) == ("FIELD_GUARD", str(who))

    set_actor(Actor(SYSTEM))


@live
async def test_the_stamp_survives_a_commit(session_factory):
    """**The measurement that chose the design.** `SET LOCAL` is lost on commit
    and plain `SET` leaks to the next pooled connection; re-stamping on every
    `after_begin` is what does neither."""
    from app.db.rls import SYSTEM, Actor, observed_actor, set_actor

    who = uuid.uuid4()
    set_actor(Actor("OPERATOR", who))
    try:
        async with session_factory() as s:
            assert (await observed_actor(s))[0] == "OPERATOR"
            await s.commit()
            assert (await observed_actor(s))[0] == "OPERATOR", (
                "the stamp must be re-applied on the transaction that follows a commit"
            )
    finally:
        set_actor(Actor(SYSTEM))


# ── the policy, asserted against what the database returns ───────────────────


@live
async def test_rls_is_enabled_but_not_forced(session_factory):
    """Not forced, deliberately: the owner runs Alembic and `pg_dump`, and 3.53
    recorded what a constrained role does to a backup — it omits what it cannot
    read and exits 0."""
    async with session_factory() as s:
        row = (
            await s.execute(
                text(
                    "SELECT relrowsecurity, relforcerowsecurity "
                    "FROM pg_class WHERE relname = 'incidents'"
                )
            )
        ).first()
    assert row[0] is True, "RLS is not enabled on incidents"
    assert row[1] is False, "forcing RLS would subject the owner, and so backups, to policies"


@live
async def test_select_policies_cover_both_connecting_roles(session_factory):
    """The assistant reads through `nigraan_readonly`; a policy naming only
    `nigraan_app` would leave that path unconstrained."""
    async with session_factory() as s:
        rows = (
            await s.execute(
                text(
                    "SELECT policyname, roles::text FROM pg_policies "
                    "WHERE tablename = 'incidents' AND cmd = 'SELECT'"
                )
            )
        ).all()
    by_name = {r[0]: r[1] for r in rows}
    assert "incidents_select_guard" in by_name
    assert "incidents_select_staff" in by_name
    for name, roles in by_name.items():
        assert "nigraan_readonly" in roles, f"{name} does not cover the read-only role"


@live
async def test_no_select_policy_is_for_all(session_factory):
    """**A `FOR ALL` write policy would OR into SELECT** and silently undo the
    guard restriction, while `pg_policies` looked fully populated. This is the
    shape of the mistake, pinned."""
    async with session_factory() as s:
        cmds = (
            (await s.execute(text("SELECT cmd FROM pg_policies WHERE tablename = 'incidents'")))
            .scalars()
            .all()
        )
    assert "ALL" not in cmds, (
        "a FOR ALL policy on incidents grants SELECT to everyone it permits, "
        f"defeating incidents_select_guard; policies are {sorted(set(cmds))}"
    )


# ── what each actor can actually see ─────────────────────────────────────────


async def _count_as(session_factory, role: str, user_id: uuid.UUID | None = None) -> int:
    from app.db.rls import NIL_USER, SYSTEM, Actor, set_actor

    set_actor(Actor(role, user_id or NIL_USER))
    try:
        async with session_factory() as s:
            return (await s.execute(text("SELECT count(*) FROM incidents"))).scalar()
    finally:
        set_actor(Actor(SYSTEM))


@live
async def test_a_guard_sees_only_their_own_incidents(session_factory):
    """The rule FR-M01-02 is about, and the one nothing asserted before."""
    async with session_factory() as s:
        guard = (
            await s.execute(
                text(
                    "SELECT guard_id FROM incidents WHERE guard_id IS NOT NULL "
                    "GROUP BY guard_id ORDER BY count(*) DESC LIMIT 1"
                )
            )
        ).scalar()
    if guard is None:
        pytest.skip("no incident is assigned to a guard on this estate")

    async with session_factory() as s:
        theirs = (
            await s.execute(
                text("SELECT count(*) FROM incidents WHERE guard_id = :g"), {"g": guard}
            )
        ).scalar()

    everything = await _count_as(session_factory, "SYSTEM")
    assert await _count_as(session_factory, "FIELD_GUARD", guard) == theirs
    assert await _count_as(session_factory, "FIELD_GUARD", uuid.uuid4()) == 0
    assert theirs < everything, "this estate cannot distinguish scoped from unscoped"


@live
@pytest.mark.parametrize("role", ["OPERATOR", "SECURITY_COMMAND", "ADMIN", "SOCIETY_MANAGER"])
async def test_staff_roles_see_the_whole_estate(session_factory, role):
    """RLS must change nothing for the roles that already saw everything —
    that is what makes it defence in depth rather than a new feature."""
    everything = await _count_as(session_factory, "SYSTEM")
    assert await _count_as(session_factory, role) == everything


@live
async def test_an_unauthenticated_request_sees_nothing(session_factory):
    """`ANONYMOUS` is what the middleware stamps before a user is resolved.

    A handler reading `incidents` without authenticating gets zero rows rather
    than inheriting the process-wide `SYSTEM` default.
    """
    assert await _count_as(session_factory, "ANONYMOUS") == 0


@live
async def test_an_unknown_role_sees_nothing(session_factory):
    """Deny is the default. A role nobody wrote a policy for — a typo, a new
    role added to the enum and not to the policy — gets nothing rather than
    everything."""
    assert await _count_as(session_factory, "MAINTENANCE_ROBOT") == 0


# ── the structural guarantee behind the ANONYMOUS default ────────────────────


def test_no_router_creates_a_session_outside_get_db():
    """**What makes `ANONYMOUS` reachable at all.**

    The middleware stamps every request, and `get_current_user` upgrades it.
    A router that built its own session would run under whatever the process
    default is — `SYSTEM` — and see the whole estate regardless of who asked.
    """
    offenders = []
    for path in pathlib.Path("app").rglob("*.py"):
        if path.name not in {"router.py", "routes.py"} and "router" not in path.name:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and node.id in {
                "SessionLocal",
                "async_sessionmaker",
                "create_async_engine",
            }:
                offenders.append(f"{path}: {node.id}")
    assert not offenders, (
        "routers must take a session through `get_db`, so the request's actor "
        f"applies; found: {offenders}"
    )


# ── through the API, which is where the change is observable ────────────────


def _token(who: str) -> str:
    r = httpx.post(
        f"{E2E_URL}/auth/login",
        json={"email": f"{who}@nigraan.example", "password": PASSWORD},
        timeout=20,
    )
    r.raise_for_status()
    return r.json()["access_token"]


@live
def test_a_guard_reading_another_guards_incident_gets_404_not_403():
    """**The one observable change RLS made, pinned deliberately.**

    `GET /incidents/{id}` used to answer 403 — *"Field guard may only view
    their assigned incidents"* — from a Python check. The row is now invisible
    to that guard, so the lookup above the check finds nothing and answers 404.

    That is the better answer and not merely a side effect: a 403 confirms the
    incident exists, so a guard who can enumerate ids learns which are real.
    404 is not an existence oracle. Pinned because it is a contract change, and
    a future reader finding 404 where the handler plainly says 403 deserves to
    be told why rather than to go looking.
    """
    guard = {"Authorization": f"Bearer {_token('guard')}"}
    operator = {"Authorization": f"Bearer {_token('operator')}"}

    mine = httpx.get(f"{E2E_URL}/guards/me/incidents", headers=guard, timeout=20).json()
    mine_ids = {i["incident_id"] for i in mine}

    pool = httpx.get(
        f"{E2E_URL}/incidents", params={"page_size": 100}, headers=operator, timeout=20
    ).json()["items"]
    other = next((i["incident_id"] for i in pool if i["incident_id"] not in mine_ids), None)
    if other is None:
        pytest.skip("every incident on this estate is assigned to this guard")

    r = httpx.get(f"{E2E_URL}/incidents/{other}", headers=guard, timeout=20)
    assert r.status_code == 404, (
        f"expected the row to be invisible, got {r.status_code}: {r.text[:200]}"
    )


@live
def test_a_guard_can_still_read_their_own_incident():
    """The permit case. A policy that denied everything would pass every test
    above this one."""
    guard = {"Authorization": f"Bearer {_token('guard')}"}
    mine = httpx.get(f"{E2E_URL}/guards/me/incidents", headers=guard, timeout=20).json()
    if not mine:
        pytest.skip("this guard has no assigned incidents")

    r = httpx.get(f"{E2E_URL}/incidents/{mine[0]['incident_id']}", headers=guard, timeout=20)
    assert r.status_code == 200, r.text


@live
def test_an_operator_still_sees_the_whole_estate():
    """**RLS must change nothing for the roles that already saw everything.**

    The failure this catches is the one that matters most: a policy that
    quietly scopes staff to nothing looks identical to a working one in
    `pg_policies`, and the estate would go blank rather than error.
    """
    operator = {"Authorization": f"Bearer {_token('operator')}"}
    body = httpx.get(
        f"{E2E_URL}/incidents", params={"page_size": 1}, headers=operator, timeout=20
    ).json()
    assert body["total"] > 0, "an operator seeing zero incidents means the policy is too tight"


# ── stamping must never flush, on any SQLAlchemy version ────────────────────


@live
async def test_stamping_the_actor_does_not_flush_pending_changes(session_factory):
    """**Found when SQLAlchemy 2.1 arrived, and pinned so it names itself.**

    `adopt()` used to stamp through `session.execute()`. On 2.0 a plain `text()`
    statement there did not autoflush; on 2.1 it does. So entering
    `system_scope` flushed a guard's pending `guard_id = NULL` *before* the
    SYSTEM stamp applied, wrote it as the guard, and RLS refused it — a 500 on
    "decline an assignment" with no change to this code.

    Measured on both versions:

        session.execute(text(...))               2.0.54: no flush   2.1.4: flush
        session.connection().execute(text(...))  2.0.54: no flush   2.1.4: no flush

    This stages a real change, stamps, and asserts nothing was flushed. The
    change is rolled back; nothing is written.
    """
    from sqlalchemy import event, select

    from app.db.rls import SYSTEM, Actor, adopt
    from app.models.camera import Camera

    async with session_factory() as session:
        camera = (await session.execute(select(Camera).limit(1))).scalar_one_or_none()
        if camera is None:
            pytest.skip("no camera to stage a change on")

        flushed: list[str] = []
        event.listen(session.sync_session, "before_flush", lambda *a: flushed.append("flush"))

        camera.name = f"{camera.name} (staged, never written)"
        await adopt(session, Actor(SYSTEM))

        assert not flushed, (
            "stamping the actor flushed pending ORM changes; on SQLAlchemy 2.1 that "
            "writes them under the *previous* identity and RLS refuses them"
        )
        await session.rollback()
