"""Row-level security on `incidents` — FR-M01-02, closing the last of **O-23**.

> **FR-M01-02** — MUST. Enforce 5 roles via the JWT `role` claim **and Postgres
> RLS**.

The JWT half has worked since Phase 1. The RLS half was absent entirely: the
2026-09-16 audit found `pg_policies` returning **0**, `relrowsecurity` set on no
table, and no migration that had ever said `CREATE POLICY`.

It was also *unimplementable* until migration **017**, and that was proved
rather than assumed — the application connected as a superuser, and superusers
bypass RLS, so a deny-all policy returned every row. 017 created `nigraan_app`
with `NOBYPASSRLS`. This migration is what that unblocked.

## The rule being enforced

There is exactly one row-level rule in this system, and it is real:

> A **FIELD_GUARD** may see only the incidents assigned to them.

It is enforced in Python in three places — `GET /incidents/{id}` compares
`incident.guard_id` to the caller, the guard endpoints scope every query by the
token *"never by a parameter"*, and `GET /incidents` excludes guards from its
role list. All three are correct today. A fourth query path that forgets would
leak one guard's incidents to another, and that is the failure this policy
exists to make impossible rather than unlikely.

Every other role sees every incident, exactly as it does now. **So a correct
implementation changes no observable behaviour**, which is the point of defence
in depth and also the thing that makes it easy to ship something decorative.
`test_rls.py` therefore asserts against the database rather than the API, and
mutation-checks by dropping the policy.

## Three decisions that a first draft got wrong

**`FOR SELECT`, not `FOR ALL`.** Permissive policies are OR-ed together, so a
`FOR ALL` write policy permitting "anyone authenticated" would also permit
their `SELECT` — silently defeating the guard restriction while `pg_policies`
looked fully populated. The write policies below are spelled out per command
for that reason.

**Writes are not restricted by `guard_id`.** A guard's **panic button** creates
an incident with no `guard_id` — deliberately, since `exclude_guard` stops the
panicking guard being dispatched to their own alarm. Under `FOR ALL`, the guard
policy's implicit `WITH CHECK` would have rejected that insert and broken a
critical safety path. Write-side RLS is a follow-up that needs each write path
traced first; the grants from 017 and the endpoint roles still govern writes.

**No `FORCE ROW LEVEL SECURITY`.** The table owner (`nigraan`) must keep
bypassing, or Alembic and `pg_dump` would be subject to policies — and 3.53
already recorded what a constrained role does to a backup: it omits what it
cannot read and exits 0.

## What an unset actor gets

Nothing. `current_setting('app.role', true)` is NULL in a session nothing
stamped and `''` in one where a `SET LOCAL` was lost to a commit; neither
matches any policy, so the result is zero rows rather than every row. That is
the safe direction, and it is why `app/db/rls.py` re-stamps on **every**
transaction instead of setting a variable once.

Revision ID: 019
Revises: 018
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
from sqlalchemy import text

revision: str = "019"
down_revision: str | None = "018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "nigraan_app"
READONLY_ROLE = "nigraan_readonly"

#: Everyone who sees the whole estate. `SYSTEM` is the worker, Beat, the
#: pipeline and the triage consumer — not a user, and the only actor that
#: writes most incidents in the first place.
FULL_VIEW_ROLES = (
    "OPERATOR",
    "SECURITY_COMMAND",
    "ADMIN",
    "SOCIETY_MANAGER",
    "SYSTEM",
)

#: Deliberately absent from every policy: `ANONYMOUS`, which is what a request
#: carries before a user is resolved.
_FULL_VIEW_SQL = ", ".join(f"'{role}'" for role in FULL_VIEW_ROLES)

_POLICIES = ("incidents_select_guard", "incidents_select_staff")
_WRITE_POLICIES = ("incidents_insert", "incidents_update", "incidents_delete")


def upgrade() -> None:
    op.execute(text("ALTER TABLE incidents ENABLE ROW LEVEL SECURITY"))

    # ── SELECT: the rule FR-M01-02 is actually about ────────────────────────
    op.execute(
        text(
            f"""
            CREATE POLICY incidents_select_guard ON incidents
                FOR SELECT TO {APP_ROLE}, {READONLY_ROLE}
                USING (
                    current_setting('app.role', true) = 'FIELD_GUARD'
                    AND guard_id = nullif(current_setting('app.user_id', true), '')::uuid
                )
            """
        )
    )
    op.execute(
        text(
            f"""
            CREATE POLICY incidents_select_staff ON incidents
                FOR SELECT TO {APP_ROLE}, {READONLY_ROLE}
                USING (current_setting('app.role', true) IN ({_FULL_VIEW_SQL}))
            """
        )
    )

    # ── writes: unchanged behaviour, and ANONYMOUS still refused ────────────
    #
    # Spelled out per command rather than `FOR ALL`, because `FOR ALL` would
    # OR into SELECT and undo the guard restriction above.
    guard_clause = (
        "current_setting('app.role', true) IS NOT NULL "
        "AND current_setting('app.role', true) NOT IN ('', 'ANONYMOUS')"
    )
    op.execute(
        text(
            f"CREATE POLICY incidents_insert ON incidents FOR INSERT TO {APP_ROLE} "
            f"WITH CHECK ({guard_clause})"
        )
    )
    op.execute(
        text(
            f"CREATE POLICY incidents_update ON incidents FOR UPDATE TO {APP_ROLE} "
            f"USING ({guard_clause}) WITH CHECK ({guard_clause})"
        )
    )
    op.execute(
        text(
            f"CREATE POLICY incidents_delete ON incidents FOR DELETE TO {APP_ROLE} "
            f"USING ({guard_clause})"
        )
    )


def downgrade() -> None:
    for policy in (*_POLICIES, *_WRITE_POLICIES):
        op.execute(text(f"DROP POLICY IF EXISTS {policy} ON incidents"))
    op.execute(text("ALTER TABLE incidents DISABLE ROW LEVEL SECURITY"))
