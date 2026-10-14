"""Who is asking, told to Postgres so a policy can act on it — **O-23**.

> **FR-M01-02** — MUST. Enforce 5 roles via the JWT `role` claim **and Postgres
> RLS**: OPERATOR, SECURITY_COMMAND, FIELD_GUARD, ADMIN, SOCIETY_MANAGER.

The JWT half has worked since Phase 1. The RLS half was absent entirely —
`pg_policies` returned 0 — and it was *unimplementable* until migration 017,
because the application connected as a superuser and superusers bypass RLS.
Measured then rather than assumed: a deny-all policy returned every row.

**Every user shares one database connection.** `nigraan_app` is the role the
API, worker, triage and pipeline all connect as, so a policy cannot ask
`current_user` who is asking — it has to be told. This module is the telling.

## Why it hooks `after_begin` rather than setting a variable once

Measured against the running database, and both obvious approaches are wrong:

    SET LOCAL app.role = 'OPERATOR'   then COMMIT   ->  '' (lost)
    SET       app.role = 'OPERATOR'   then COMMIT   ->  'OPERATOR'
                                      next session  ->  'OPERATOR'  **leaked**

`SET LOCAL` is transaction-scoped, and handlers commit — so a policy evaluated
after the first commit would read an empty string. `SET` survives the commit
and **leaks across pooled connections**: the next request inherits the previous
request's role, which is not a lesser bug than having no policy at all.

So the value is re-applied at the start of **every** transaction, from a
`contextvars` actor that belongs to the request rather than the connection.
Verified: the value holds across two commits in one session, and a different
actor on the *same* pooled connection reads its own value.

## The sentinel, and which direction is safe

`ANONYMOUS` is what an unauthenticated request carries, and no policy grants it
anything — a handler that reads `incidents` without resolving a user gets zero
rows rather than everything.

`SYSTEM` is the default when nothing has set an actor, which is every worker,
Beat task and pipeline session. Fourteen modules build their own session
factories, and requiring each to opt in would mean fourteen chances to forget,
with the failure arriving as a background job breaking under load. The API, by
contrast, creates sessions in exactly one place, so the middleware that stamps
`ANONYMOUS` is one function rather than fourteen — and `test_rls.py` asserts
structurally that no API module builds a session outside it.

`set_config(..., true)` rather than an interpolated `SET LOCAL`: it is the
transaction-local form and it takes bind parameters, so a role name can never
be SQL. The values are an enum member and a UUID today; that is a reason not to
worry, not a reason to concatenate.
"""

from __future__ import annotations

import contextvars
import logging
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass

from sqlalchemy import event, text
from sqlalchemy.engine import Engine

log = logging.getLogger(__name__)

#: Transaction-local (`set_config(..., true)` is `SET LOCAL`), re-applied on
#: every `after_begin`. Built once; it is executed on every transaction the
#: process opens.
_STAMP = text("SELECT set_config('app.role', :role, true), set_config('app.user_id', :uid, true)")

#: Nobody has authenticated. Granted nothing by any policy.
ANONYMOUS = "ANONYMOUS"

#: Not a user at all — a worker, a Beat task, the pipeline, the triage consumer.
#: These run the estate rather than serve a person, and there is no request to
#: take a role from.
SYSTEM = "SYSTEM"

#: A stand-in `user_id` for actors that are not users. A policy comparing
#: `guard_id` against this matches nothing, which is the point: SYSTEM is
#: allowed by *role*, never by pretending to be somebody.
NIL_USER = uuid.UUID(int=0)


@dataclass(frozen=True)
class Actor:
    """The identity a transaction is executed on behalf of."""

    role: str
    user_id: uuid.UUID = NIL_USER


#: `None` rather than `Actor(SYSTEM)` as the default, and the linter was right
#: to insist: a `ContextVar` default is one object shared by every context, so
#: anything mutable there is a cross-request channel. `Actor` is frozen and
#: would have been safe — but the rule is cheap to satisfy and the alternative
#: is a suppression a reader has to evaluate.
#:
#: The `SYSTEM` default now lives in exactly one place, `current_actor()`.
_actor: contextvars.ContextVar[Actor | None] = contextvars.ContextVar(
    "nigraan_rls_actor", default=None
)


def current_actor() -> Actor:
    """The actor for this task, defaulting to `SYSTEM`.

    Background work — the worker, Beat, the pipeline, the triage consumer — has
    no request to take an identity from, and `SYSTEM` is what it is. Inside a
    request the middleware overwrites this with `ANONYMOUS` before any handler
    runs, so the permissive default is never what an unauthenticated caller
    gets. See the module note on why the two directions differ.
    """
    return _actor.get() or Actor(SYSTEM)


def set_actor(actor: Actor) -> contextvars.Token:
    """Set the actor for this task. Returns a token the caller may reset with."""
    return _actor.set(actor)


def as_anonymous() -> contextvars.Token:
    """Start a request with no identity. Upgraded once a user is resolved."""
    return _actor.set(Actor(ANONYMOUS))


def install() -> None:
    """Re-apply the actor at the start of every transaction, for every session.

    Registered once, on `Engine` rather than on a particular factory, because
    the fourteen modules that build their own factories must be covered without
    each having to know this exists — and because a Core `engine.begin()` has
    no `Session` to hook at all.

    **Synchronous on purpose.** The event hands over the sync `Connection`
    inside SQLAlchemy's greenlet, so a plain `connection.execute()` here is the
    supported way to run a statement at transaction start from an async
    session; awaiting is not available and not needed.
    """
    if getattr(install, "_done", False):
        return

    @event.listens_for(Engine, "begin")
    def _stamp_actor(connection):
        """One listener, on the Core transaction, covering everything.

        **Measured, because the obvious choice was the redundant one.** A first
        version listened on `Session` "after_begin", which covers ORM sessions
        and misses `engine.begin()` — a test backdating a row through a Core
        connection silently updated **0 rows**, since nothing stamped it and no
        policy matched a NULL `app.role`. Adding the Core listener alongside
        then made every ORM transaction fire *both*, paying for two round trips
        and failing the test that counts them.

        Counting which fires for what settled it:

            ORM session   -> core-begin, orm-after_begin
            engine.begin()-> core-begin
            ORM + commit  -> core-begin, orm-after_begin, core-begin, ...

        `Engine` "begin" fires for every transaction of either kind, including
        the one that follows a commit. The ORM listener was pure duplication.
        """
        actor = current_actor()
        connection.execute(_STAMP, {"role": actor.role, "uid": str(actor.user_id)})

    install.listener = _stamp_actor
    install._done = True
    log.info("RLS actor stamping installed (FR-M01-02)")


async def adopt(session, actor: Actor) -> None:
    """Become `actor` for this task **and for `session`'s open transaction**.

    **`set_actor` alone is not enough, and that was found by running.** The
    stamp is applied by `after_begin`, which fires once per transaction — and
    by the time a request knows who is asking, a transaction is already open:
    `get_current_user` had to query `users` to resolve them. The handler then
    reuses that same transaction, so it kept the `ANONYMOUS` stamp the
    middleware set, and an operator's `GET /incidents` returned **0 of 2,901
    incidents** while looking like a successful request.

    So the context is updated for every *future* transaction and the current
    one is re-stamped in place.

    **On the connection, not through the session — and SQLAlchemy 2.1 is why.**
    `session.execute()` autoflushes pending ORM changes first on 2.1, and did
    not for a plain `text()` statement on 2.0. Measured on both:

        session.execute(text(...))               2.0.54: no flush   2.1.4: FLUSH
        session.connection().execute(text(...))  2.0.54: no flush   2.1.4: no flush

    So on 2.1, entering `system_scope` flushed a guard's pending
    `guard_id = NULL` (declining an assignment) *before* the SYSTEM stamp ran,
    wrote it as the guard, and RLS refused it — a 500 on a path that had been
    green the day before, with no change to this code. A stamp sets a
    connection-level variable; executing it on the connection says what it is
    and cannot trigger an ORM flush on any version.
    """
    _actor.set(actor)
    connection = await session.connection()
    await connection.execute(_STAMP, {"role": actor.role, "uid": str(actor.user_id)})


@asynccontextmanager
async def system_scope(session):
    """Run a write as `SYSTEM`, after the application has authorised the actor.

    **This exists because RLS on `SELECT` changes what a write can do, which
    was found by running rather than by reading the manual.** Postgres applies
    the SELECT policy when finding the rows an `UPDATE` will touch, so a row
    the actor cannot see is a row they cannot modify — even one they just
    inserted in the same transaction.

    Two real flows hit it, and both are safety-critical:

    * **The panic button.** `create_incident` inserts with `guard_id = NULL`
      (deliberately — `exclude_guard` stops the alarm being dispatched back to
      the guard who pressed it) and then updates it to VERIFIED. By the update
      the row is invisible to that guard, and SQLAlchemy raised
      `StaleDataError: expected to update 1 row(s); 0 were matched`.
    * **A guard declining an assignment**, which nulls their own `guard_id`
      and so removes their visibility of the row mid-transaction.

    **The split is read as the actor, write as the system.** Authorisation has
    already happened in Python by this point — the transition handler compares
    `incident.guard_id` to the caller and answers 403, and the read that
    fetched the incident ran under the actor's own policy, so a guard cannot
    reach here holding somebody else's row. What RLS is protecting is *reads*;
    making the state machine run as the actor would mean a guard's own correct
    action fails because of a row they legitimately may not browse.

    Narrow on purpose: it wraps individual writes, not a request, and it
    restores the previous actor on the way out even if the write raises.
    """
    previous = current_actor()
    await adopt(session, Actor(SYSTEM))
    try:
        yield
    except BaseException:
        # **Restore the context, but do not touch the session.** A `finally`
        # that re-stamped unconditionally ran SQL on a transaction that had
        # already failed, and SQLAlchemy answered `PendingRollbackError` —
        # **masking the original exception**. That turned the triage consumer's
        # duplicate-key redelivery, which it catches on purpose to prove
        # exactly-once delivery, into an unhandled error one line later.
        #
        # Nothing is lost by skipping it: the caller will roll back, and the
        # next transaction is stamped from the context restored here.
        _actor.set(previous)
        raise
    else:
        # **Flush before handing back, so nothing staged inside the scope is
        # written as the actor.** With the stamp no longer autoflushing, a change
        # made inside the scope and left pending would otherwise flush later,
        # under the restored identity — the same failure moved to the exit.
        # Changes staged *before* entry flush inside, as SYSTEM, which is what
        # the authorised write means.
        await session.flush()
        await adopt(session, previous)


async def observed_actor(session) -> tuple[str | None, str | None]:
    """What the *database* thinks the current actor is.

    For tests and probes. Reading it back through the connection is the only
    way to be sure the stamping happened — a `contextvars` value proves what
    Python intended, not what Postgres was told.
    """
    row = (
        await session.execute(
            text("SELECT current_setting('app.role', true), current_setting('app.user_id', true)")
        )
    ).first()
    return (row[0] or None, row[1] or None)


__all__ = [
    "ANONYMOUS",
    "adopt",
    "NIL_USER",
    "SYSTEM",
    "Actor",
    "as_anonymous",
    "current_actor",
    "install",
    "observed_actor",
    "set_actor",
    "system_scope",
]
