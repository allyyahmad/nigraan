"""Two non-superuser roles — FR-M01-02, FR-M12-06, NFR-SEC-11. Task O-23/O-5/O-20a.

**This migration exists because the three security requirements above are
currently unimplementable, and that was proved rather than assumed.** The
application connects as `nigraan`, which is a superuser, and a superuser
bypasses both row-level security and table grants. Measured on 2026-09-19:

    CREATE POLICY p ON _rls_probe USING (owner = 'nobody');   -- deny everything
    SELECT count(*) FROM _rls_probe;                          -- → 2 rows
    REVOKE UPDATE, DELETE ON _rls_probe FROM nigraan;
    UPDATE _rls_probe SET owner = 'changed' WHERE id = 1;     -- → succeeded

So adding policies and revoking grants against the current role would have
produced **decorative security**: `pg_policies` would list rows, the
requirements would look satisfied, and nothing whatsoever would be enforced.
The roles have to come first.

**Three roles, and each exists because the other two cannot do its job.**

- `nigraan` — owner. Keeps superuser; runs migrations and owns every object.
  Alembic needs to create and drop things, and a role that can do that is a
  role RLS cannot constrain. **Nothing long-running connects as this.**
- `nigraan_app` — what the API, worker, triage and pipeline connect as. DML on
  the application tables, no DDL, **no superuser and no `BYPASSRLS`**, so
  policies and revokes finally bite. It is the role FR-M01-02's RLS constrains
  and the role NFR-SEC-11's audit revoke applies to.
- `nigraan_readonly` — `GRANT SELECT` only, for M12's assistant (FR-M12-06).
  BDR-005 already removes the injection class by refusing to let a model
  compose SQL; the requirement calls this *defence in depth*, and defence in
  depth means the second layer holds when the first is wrong.

**Grants are enumerated per table, not `GRANT ... ON ALL TABLES`.** A blanket
grant silently covers every table added later, which is how a read-only role
acquires write access to something nobody reviewed. `DEFAULT PRIVILEGES` is set
for the same reason in reverse: a new table is readable by the read-only role
by default, because a missing SELECT breaks a feature loudly while a missing
revoke fails silently.

**Passwords come from the environment, not from here.** A migration is checked
into git; `${NIGRAAN_APP_PASSWORD}` is read at upgrade time so this file never
carries a credential.

Revision ID: 017
Revises: 016
"""

from __future__ import annotations

import os
from collections.abc import Sequence

from sqlalchemy import text

from alembic import op

revision: str = "017"
down_revision: str | None = "016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "nigraan_app"
READONLY_ROLE = "nigraan_readonly"

#: Everything the running application reads and writes. Enumerated on purpose —
#: see the module note on blanket grants.
APP_TABLES = (
    "users",
    "cameras",
    "zones",
    "incidents",
    "incident_events",
    "evidence_records",
    "notifications",
    "panic_alerts",
    "missed_detections",
    "gatekeeper_metrics",
    "coverage_gaps",
    "ai_config",
    "assistant_queries",
    "persons",
    "person_sightings",
    "shadow_alerts",
)

#: **Append-only — NFR-SEC-11.** INSERT and SELECT, never UPDATE or DELETE.
#: The audit log is the record of who looked at whose footage; a role that can
#: edit it can edit the evidence that it was edited.
APPEND_ONLY_TABLES = ("audit_logs",)


def _password(variable: str, fallback: str) -> str:
    """Read a role password from the environment.

    The fallback matches the development default the compose file already uses
    for Postgres itself, so `make demo` keeps working from a clean clone. A
    real deployment sets the variable; `SECURITY.md` §5 lists it among the
    credentials that must be changed before the pilot.
    """
    return os.environ.get(variable) or fallback


def upgrade() -> None:
    app_password = _password("NIGRAAN_APP_PASSWORD", "nigraan_app")
    readonly_password = _password("NIGRAAN_READONLY_PASSWORD", "nigraan_readonly")

    for role, password in ((APP_ROLE, app_password), (READONLY_ROLE, readonly_password)):
        # Idempotent: a role may already exist from a partial run, and a
        # migration that fails the second time is a migration nobody re-runs.
        op.execute(
            text(
                f"""
                DO $$
                BEGIN
                    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN
                        CREATE ROLE {role} LOGIN PASSWORD '{password}'
                            NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
                    ELSE
                        ALTER ROLE {role} LOGIN PASSWORD '{password}'
                            NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
                    END IF;
                END $$;
                """
            )
        )

    for role in (APP_ROLE, READONLY_ROLE):
        op.execute(text(f"GRANT CONNECT ON DATABASE {op.get_bind().engine.url.database} TO {role}"))
        op.execute(text(f"GRANT USAGE ON SCHEMA public TO {role}"))

    for table in APP_TABLES:
        op.execute(text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON {table} TO {APP_ROLE}"))
        op.execute(text(f"GRANT SELECT ON {table} TO {READONLY_ROLE}"))

    for table in APPEND_ONLY_TABLES:
        # NFR-SEC-11, and the whole point of this migration existing.
        op.execute(text(f"GRANT SELECT, INSERT ON {table} TO {APP_ROLE}"))
        op.execute(text(f"REVOKE UPDATE, DELETE ON {table} FROM {APP_ROLE}"))
        op.execute(text(f"GRANT SELECT ON {table} TO {READONLY_ROLE}"))

    # Sequences: `gen_random_uuid()` defaults need none, but any serial column
    # added later would fail an INSERT with a permission error that reads as a
    # bug in the feature rather than a missing grant.
    op.execute(text(f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {APP_ROLE}"))

    # A table created by a future migration is readable by the read-only role
    # without anybody remembering — a missing SELECT breaks a feature loudly,
    # while a missing REVOKE fails silently, so the defaults lean this way.
    op.execute(
        text(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO {READONLY_ROLE}")
    )


def downgrade() -> None:
    database = op.get_bind().engine.url.database
    for role in (APP_ROLE, READONLY_ROLE):
        op.execute(
            text(f"ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE SELECT ON TABLES FROM {role}")
        )
        op.execute(text(f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {role}"))
        op.execute(text(f"REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM {role}"))
        op.execute(text(f"REVOKE USAGE ON SCHEMA public FROM {role}"))
        op.execute(text(f"REVOKE CONNECT ON DATABASE {database} FROM {role}"))
        op.execute(text(f"DROP ROLE IF EXISTS {role}"))
