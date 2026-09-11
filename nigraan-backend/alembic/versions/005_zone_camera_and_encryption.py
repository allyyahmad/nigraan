"""Give a zone the camera whose frame it is drawn in, and encrypt camera URLs.

Revision ID: 005
Revises: 004

Two changes, together because both are prerequisites for M03 actually running.

**`zones.camera_id`.** A zone's polygon is stored in normalised *frame*
coordinates — a region of one camera's view, meaningless without knowing which
camera. The only link was `cameras.zone_id`, which points the other way and
allows exactly one zone per camera, so an operator could draw the gate or the
flower bed but not both. `ZoneRuleEngine.evaluate()` has always accepted a *set*
of zone ids for "the zones covering this camera"; nothing could supply one.

Backfilled from `cameras.zone_id` so existing zones keep working. That column
stays: five frontend components read it as a display grouping ("Zone a1b2c3d4"),
which is a different question from "whose frame is this polygon in". Collapsing
the two is drift item **D36**, not a migration to run while M03 is being built.

**`rtsp_url_encrypted` is finally encrypted.** FR-M02-05 requires AES-256
(Fernet) at rest and the column held `enc::rtsp://...` — a literal prefix, with
`Fernet` appearing only in a comment. The seed's own note said "encryption
arrives with M02", and M02 had no task in any phase.

The schema change is the **column width**. Fernet output is base64 and runs
about 1.4x the plaintext plus a 57-byte envelope, so a URL near the old 1024
limit would not fit its own ciphertext — and the failure would be a truncation
at write time on whichever estate happened to use long paths.

The *data* migration is deliberately not here. Alembic has no access to the key
volume in some deployments, and a migration that cannot read the key would
either fail the whole upgrade or silently skip rows and leave a mixed state
nobody notices. Instead `decrypt_url` accepts both forms and warns on the
legacy one, re-seeding writes ciphertext, and `make encrypt-urls` upgrades an
existing estate once — idempotently, reporting what it changed.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "005"
down_revision: str | None = "004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("zones", sa.Column("camera_id", postgresql.UUID(as_uuid=True), nullable=True))
    op.create_foreign_key(
        "fk_zones_camera_id",
        "zones",
        "cameras",
        ["camera_id"],
        ["camera_id"],
        ondelete="CASCADE",
    )
    # The rule engine's only query is "the active zones for this camera", so
    # the index leads on the column it filters by. Without it every frame of
    # every camera drives a sequential scan of the zone table.
    op.create_index("ix_zones_camera_id", "zones", ["camera_id"])

    # Backfill the relationship that already existed, in reverse. A camera
    # pointing at a zone is, today, the only statement anyone has made about
    # which frame that polygon belongs to.
    op.execute(
        """
        UPDATE zones z
           SET camera_id = c.camera_id
          FROM cameras c
         WHERE c.zone_id = z.zone_id
           AND z.camera_id IS NULL
        """
    )

    # Room for the ciphertext of a URL that fitted the old limit as plaintext.
    op.alter_column(
        "cameras",
        "rtsp_url_encrypted",
        existing_type=sa.String(length=1024),
        type_=sa.String(length=2048),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "cameras",
        "rtsp_url_encrypted",
        existing_type=sa.String(length=2048),
        type_=sa.String(length=1024),
        existing_nullable=False,
    )
    op.drop_index("ix_zones_camera_id", table_name="zones")
    op.drop_constraint("fk_zones_camera_id", "zones", type_="foreignkey")
    op.drop_column("zones", "camera_id")
