"""Who is on duty, and who is nearest — the seam D33 fills.

**This is a stub, and it is a stub on purpose.** FR-M06-02a and FR-M06-04a both
say "the nearest **on-duty** guard", and the `USER` table has no duty state and
no position. Drift item **D33** records that gap; until it closes there is no
honest way to answer the question.

The important decision is what to do meanwhile, and there were two bad options:

- **Guess.** Pick any `FIELD_GUARD`, or the first one by id. That dispatches a
  real person to a real incident on the strength of an ordering that means
  nothing — and worse, it *looks* like it works, so nobody notices the roster is
  missing until a guard is sent to a gate on their night off.
- **Skip the timer.** Leave FR-M06-04a unimplemented until D33 lands. Then the
  escalation path ships untested and arrives late, next to the roster it depends
  on, with both untried at once.

So: the seam exists, the timer runs through it, and it returns `None` — which
routes to **FR-M06-04b**, the requirement that already covers exactly this case.
The incident is flagged `unassignable`, a banner appears, and ADMIN and
SECURITY_COMMAND are told. *"Nobody could be assigned"* is true today for a
different reason than it will be later, and the reason is logged.

When D33 lands, this function gets a real body and nothing that calls it
changes.
"""

from __future__ import annotations

import logging
import uuid

from sqlalchemy.ext.asyncio import AsyncSession

log = logging.getLogger(__name__)

# Flipped by D33. Read by the escalation sweep so its log line can say which of
# the two reasons produced a `None` — "no roster exists" and "everyone is off
# shift" look identical from the outside and mean very different things.
DUTY_ROSTER_AVAILABLE = False


async def find_nearest_on_duty_guard(
    db: AsyncSession,
    *,
    camera_id: uuid.UUID,
    zone_id: uuid.UUID | None = None,
) -> uuid.UUID | None:
    """The guard who should attend this incident, or `None` if there is none.

    Returns `None` unconditionally until **D33** adds duty state and guard
    positions to `USER`. Callers must already handle `None` — FR-M06-04b makes
    it a first-class outcome, not an error.
    """
    log.info(
        "auto-assignment skipped for camera %s: no duty roster exists yet (D33). "
        "The incident will be flagged unassignable per FR-M06-04b.",
        camera_id,
    )
    return None
