"""`RealtimeEmitter` — role-gated Socket.IO emission from M06.

**Write-only, and from a process that holds no sockets.** The Triage consumer
runs on its own (BDR-004, FR-M06-01), so it has no connected clients of its
own; it publishes through the same Redis channel the API process's server
listens on. `write_only=True` says exactly that — do not start a listener
thread for events this process will never handle.

**Nothing here decides who may see an incident.** The room set comes from
`priority.rooms_for()`, which implements FR-M06-02a, and guards are addressed
individually by `guard:{user_id}` per FR-M01-08. An emitter that chose its own
audience would be a second authorisation model competing with the handshake's.
"""

from __future__ import annotations

import logging
import uuid

import socketio

from app.core.config import settings
from app.incidents.priority import COMMAND_ROOM, OPERATOR_ROOM, rooms_for
from app.models.incident import Incident

log = logging.getLogger(__name__)

# FR-M06-04b routes to ADMIN as well as command; no other emission does.
ADMIN_ROOM = "role:ADMIN"


def _payload(incident: Incident) -> dict:
    """The wire shape of an incident event.

    A deliberate subset. The client refetches through the REST API for detail;
    this is enough to render a queue row and decide whether to interrupt
    somebody, which keeps the socket payload small and stops the event from
    becoming a second, drifting copy of `IncidentOut`.
    """
    return {
        "incident_id": str(incident.incident_id),
        "camera_id": str(incident.camera_id),
        "zone_id": str(incident.zone_id) if incident.zone_id else None,
        "crime_class": incident.crime_class.value,
        "source": incident.source.value,
        "priority": incident.priority.value,
        "status": incident.status.value,
        "confidence": incident.confidence,
        "weapon_signal": incident.weapon_signal,
        "auto_verified": incident.auto_verified,
        "detection_time": incident.detection_time.isoformat(),
        "correlation_id": incident.correlation_id,
    }


class RealtimeEmitter:
    """Emits incident events to the rooms FR-M06-02a entitles."""

    def __init__(self, manager: socketio.AsyncRedisManager | None = None) -> None:
        self._manager = manager or socketio.AsyncRedisManager(settings.REDIS_URL, write_only=True)

    async def incident_created(self, incident: Incident) -> tuple[str, ...]:
        """FR-M06-07 — emit `incident:created` within 500 ms of creation.

        Returns the rooms it went to, so a caller (and a test) can assert the
        routing rather than trust it. An empty tuple means LOW: written to the
        database, deliberately surfaced to nobody.
        """
        rooms = rooms_for(incident.priority)
        if not rooms:
            log.info(
                "incident %s is %s — logged, not surfaced (FR-M06-02a)",
                incident.incident_id,
                incident.priority.value,
            )
            return ()

        body = _payload(incident)
        for room in rooms:
            await self._manager.emit("incident:created", body, room=room, namespace="/")
        return rooms

    async def incident_status_changed(self, incident: Incident) -> tuple[str, ...]:
        """`incident:status_changed`, for the transitions endpoint and timers.

        Addressed to the same priority-derived rooms, **plus** the assigned
        guard's own room when there is one — a guard must see their own
        dispatch progress without being able to see anybody else's
        (FR-M01-08).
        """
        rooms = list(rooms_for(incident.priority))
        if incident.guard_id:
            rooms.append(f"guard:{incident.guard_id}")
        if not rooms:
            return ()

        body = _payload(incident)
        for room in rooms:
            await self._manager.emit("incident:status_changed", body, room=room, namespace="/")
        return tuple(rooms)

    async def incident_escalated(self, incident: Incident) -> tuple[str, ...]:
        """`incident:escalated` — FR-M06-04, FR-M06-04a, FR-M06-04b.

        **Escalation is louder than the original routing, deliberately.** A
        MEDIUM incident normally reaches the operator alone; if it has sat
        unattended past its deadline, the point is that the operator did *not*
        see it, so telling only the operator again is the one audience that has
        already been proven not to be looking. Command is added.

        An `unassignable` incident additionally reaches ADMIN, per FR-M06-04b —
        nobody is coming, and that has to be somebody's problem.
        """
        rooms = [OPERATOR_ROOM, COMMAND_ROOM]
        if incident.unassignable:
            rooms.append(ADMIN_ROOM)

        body = _payload(incident) | {"unassignable": incident.unassignable}
        for room in rooms:
            await self._manager.emit("incident:escalated", body, room=room, namespace="/")
        return tuple(rooms)

    async def broadcast(self, event: str, body: dict) -> None:
        """Every connected socket. Only for system-wide state, such as the
        partition signal (B12): every socket is authenticated at handshake, and
        nothing incident-specific may ever travel this way."""
        await self._manager.emit(event, body, namespace="/")

    async def emit_to_guard(self, guard_id: uuid.UUID, event: str, body: dict) -> None:
        """Address one guard and nobody else.

        The room is `guard:{user_id}`, never `role:FIELD_GUARD` — that
        distinction is the whole of the guard half of FR-M01-08, and
        `tests/test_socket_auth.py` fails if it is ever collapsed.
        """
        await self._manager.emit(event, body, room=f"guard:{guard_id}", namespace="/")
