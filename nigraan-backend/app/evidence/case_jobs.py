"""What an incident's transition does to its case folder, after the response.

Verifying an incident makes it a case (its evidence is copied to `cases/`), and
dismissing a verified one releases the case back to the ordinary expiry. Both
can take seconds against object storage, so the transition endpoint starts them
here and answers at once, as it queues the notification fan-out.

**Here, not in the router.** These run after the request has ended, as system
work on the one incident the user just acted on, in an explicit `system_scope`,
the way the triage consumer and the nightly sweeps run. A router never opens a
session of its own (`tests/test_rls.py`): a query there would run as the system
and see the whole estate whoever asked.
"""

from __future__ import annotations

import asyncio
import logging
import uuid

from app.db.rls import system_scope
from app.db.session import SessionLocal
from app.evidence.preserve import keep_for_case, release_case
from app.evidence.storage import ObjectStore
from app.models.incident import Incident
from app.utils.audit import audit_log
from app.utils.redis_client import get_redis

log = logging.getLogger(__name__)

_store: ObjectStore | None = None
#: Jobs in flight, held so the event loop does not drop them half-way.
_running: set[asyncio.Task] = set()


def _start(coro, name: str) -> None:
    task = asyncio.create_task(coro, name=name)
    _running.add(task)
    task.add_done_callback(_running.discard)


def keep_case_later(incident_id: uuid.UUID, actor_id: uuid.UUID | None) -> None:
    """A verified incident: copy its evidence into the case folder, off the request."""
    _start(_keep_case(incident_id, actor_id), f"keep-evidence-{incident_id}")


def release_case_later(incident_id: uuid.UUID, actor_id: uuid.UUID | None) -> None:
    """A dismissed incident: its case copies back on the ordinary expiry."""
    _start(_release(incident_id, actor_id), f"release-case-{incident_id}")


async def _keep_case(incident_id: uuid.UUID, actor_id: uuid.UUID | None) -> None:
    """Never fails the transition, which is already committed; a miss is logged and
    the evidence stays where it was (the consumer retries for clips still to come)."""
    global _store
    try:
        if _store is None:
            _store = ObjectStore()
        # System scope, as the transition's own commit is: the operator's role may
        # read evidence but is not the one that writes it.
        async with SessionLocal() as db, system_scope(db):
            incident = await db.get(Incident, incident_id)
            if incident is None:
                return
            outcome = await keep_for_case(db, _store, await get_redis(), incident, user_id=actor_id)
        log.info("incident %s verified: evidence %s", incident_id, outcome)
    except Exception:
        log.exception("incident %s: evidence was not added to the case folder", incident_id)


async def _release(incident_id: uuid.UUID, actor_id: uuid.UUID | None) -> None:
    """Audited only when there was a case to release."""
    try:
        async with SessionLocal() as db, system_scope(db):
            released = await release_case(db, incident_id)
            if released:
                await audit_log(
                    db,
                    action="EVIDENCE_CASE_RELEASED",
                    user_id=actor_id,
                    details={
                        "incident_id": str(incident_id),
                        "reason": "dismissed after verification",
                        "records": released,
                    },
                )
            await db.commit()
    except Exception:
        log.exception("incident %s: its case was not released on dismissal", incident_id)


__all__ = ["keep_case_later", "release_case_later"]
