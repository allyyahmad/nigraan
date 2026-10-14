"""Break the cameras↔zones cycle — drift item D36, and the FR-M02-04a bug under it.

**Two foreign keys ran between these tables in opposite directions**, and they
meant different things under the same name:

- `zones.camera_id` — *whose frame this polygon is drawn in.* Load-bearing: a
  polygon is stored in normalised frame coordinates and means nothing without
  the camera it was normalised against. The pipeline reads exactly this
  (`runner.py` builds "the zones covering this camera" from it).
- `cameras.zone_id` — *which part of the estate this camera watches.* An area
  label. Two cameras on the same stretch of wall legitimately share one.

Naming both `zone_id` made them look like one relationship, and the pair was a
genuine cycle: SQLAlchemy could not topologically sort the tables (silenced
with `use_alter`), and the seed needed a **two-phase insert** because neither
table could be written first with both columns populated.

**Running the estate showed the cost was not cosmetic.** `cameras.zone_id` is
singular and points the wrong way, and `pipeline/health.py` used it to tag a
`CAMERA_OFFLINE` event for **FR-M02-04a** — *"a camera going dark is MEDIUM, or
HIGH if it covers a zone that is currently armed."* On this estate that gave:

    camera              cameras.zone_id →        zone actually drawn in its frame
    North wall — east   Perimeter — north wall   (none)
    North wall — west   Perimeter — north wall   Perimeter — north wall
    Main gate — entry   Guard post — main gate   Guard post — main gate
    Main gate — exit    Guard post — main gate   TEMP shadow proof — full frame

So the **exit** camera going dark consulted the *guard post's* schedule rather
than the schedule of the zone actually in its frame, and the **east** camera
consulted a polygon belonging to the west camera. A camera covering two zones
could only ever consult one, because the column holds one id. The priority of a
camera-loss alert — the difference between MEDIUM and HIGH — was being decided
from the wrong row.

**The fix is to keep the direction that is true and drop the one that is not.**
`cameras.zone_id` becomes `cameras.area`, a plain label with no foreign key:

- the cycle is gone, so `use_alter` and the seed's second pass are unnecessary;
- many cameras sharing an area is now expressible rather than tolerated;
- and FR-M02-04a resolves covering zones from `zones.camera_id`, asking whether
  **any** of them is armed. That change is in `triage_consumer.py`, not here.

**Nothing is lost in the move.** The label is backfilled from the zone's own
name, so `North wall — east` reads `Perimeter — north wall` exactly as before —
and now reads it as text an operator can use. The frontend rendered the old
column as a truncated UUID (`Zone 0cfb4a4a`), so a name is strictly better
there too; the four components doing so are listed in the implementation plan
against 6.0.

Revision ID: 018
Revises: 017
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "018"
down_revision: str | None = "017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("cameras", sa.Column("area", sa.String(length=255), nullable=True))

    # **Backfill before the drop, in one statement.** The zone name is the only
    # place the label exists; dropping the column first would discard it, and
    # this migration would then be an unrecoverable rename.
    op.execute(
        """
        UPDATE cameras c
           SET area = z.name
          FROM zones z
         WHERE z.zone_id = c.zone_id
        """
    )

    op.drop_constraint("fk_cameras_zone_id", "cameras", type_="foreignkey")
    op.drop_column("cameras", "zone_id")


def downgrade() -> None:
    """Restore the column, and say plainly what cannot be restored.

    The label is matched back to a zone **by name**, which is the only handle
    left once the id is gone. A camera whose area never named a zone — or whose
    zone has since been renamed — comes back `NULL`, which is the same value it
    would have had if nobody had configured it. That is the honest outcome
    rather than a guess, and it is why the upgrade is the direction with the
    information in it.

    **A down-and-up cycle therefore loses labels, measured rather than
    reasoned.** Run against a freshly seeded scratch database, where areas are
    proper area names rather than the zone names the upgrade backfills: of
    eight cameras only the two reading `Perimeter — north wall` survived the
    round trip, because that is the one area that is also a zone name. `Main
    gate` and `Children's park` came back `NULL` — their zones are called
    `Guard post — main gate` and `Children's park — after hours`.

    So this downgrade is for getting a schema back, not a value back. On an
    estate migrated *by* this script the labels are zone names by construction
    and would all match; on any estate somebody has since edited, they will
    not. Take a dump first.
    """
    op.add_column(
        "cameras", sa.Column("zone_id", postgresql.UUID(as_uuid=True), nullable=True)
    )
    op.create_foreign_key(
        "fk_cameras_zone_id",
        "cameras",
        "zones",
        ["zone_id"],
        ["zone_id"],
        ondelete="SET NULL",
    )
    op.execute(
        """
        UPDATE cameras c
           SET zone_id = z.zone_id
          FROM zones z
         WHERE z.name = c.area
        """
    )
    op.drop_column("cameras", "area")
