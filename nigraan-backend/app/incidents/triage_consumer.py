"""The Triage Agent — FR-M06-01, FR-M06-02, BDR-004, NFR-REL-7.

Runs as its **own process**. Not a Celery task, not a FastAPI startup hook, not
a thread in a uvicorn worker. FR-M06-01 gives both reasons and they are
different failures:

- with four uvicorn workers each subscribed, **four** incidents get created from
  one detection;
- with pub/sub, everything published during a restart is **lost**, silently,
  with nothing recording that a detection ever happened.

A stream plus a consumer group fixes both: exactly one member of the group is
handed each entry, and an entry stays pending until someone acknowledges it.

**Exactly-once, and how.** A consumer group guarantees at-*least*-once: crash
after writing the incident but before `XACK` and the entry is redelivered. The
duplicate has to be stopped by the database, because nothing else in the system
can be authoritative about what was already written. So the incident id is
**derived from the stream message id** — `uuid5(NAMESPACE, message_id)` — and
the primary key does the work. A redelivered entry tries to insert a row that
is already there, Postgres refuses, and the consumer acknowledges and moves on.

That is why this needs no `processed_ids` table and no Redis set: both would be
a second store to keep in step with the first, and neither can be written
atomically with the incident row. The primary key already is.

*The one caveat, stated rather than buried:* stream ids are unique per stream
and monotonic, so this holds for the life of the stream. Deleting and recreating
the stream could in principle re-issue an id within the same millisecond and a
genuinely new event would then be dropped as a duplicate. Nothing in the system
deletes the stream, and `make nuke` clears Redis and Postgres together, so the
incidents that would collide are gone too.
"""

from __future__ import annotations

import asyncio
import logging
import os
import signal
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

import redis.asyncio as aioredis
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import configure as configure_logging
from app.core.logging import correlation_scope, get_correlation_id
from app.db.session import SessionLocal
from app.evidence.requests import ExtractionRequest, request_extraction
from app.incidents.priority import assign_priority
from app.incidents.service import create_incident
from app.incidents.socketio_emitter import RealtimeEmitter
from app.models.incident import CrimeClass, IncidentPriority, IncidentSource
from app.pipeline.events import GROUP, STREAM, DetectionEvent, WeaponSignal, entry_kind

log = logging.getLogger(__name__)

# Stable for the life of the deployment. Changing it would make every already
# processed message look new, so it is a constant and not a setting.
INCIDENT_NAMESPACE = uuid.UUID("6f3c8f52-9a1d-4f6e-9b0b-2b6a0f9d1c77")

# How long to wait on XREADGROUP before looping. Bounded so shutdown is prompt
# and the reclaim pass below runs on a predictable cadence.
BLOCK_MS = 5_000

# An entry pending this long belongs to a consumer that died holding it.
RECLAIM_AFTER_MS = 60_000

#: FR-M05-01's list, verbatim. See `_request_evidence` for why LOW is absent.
_EVIDENCE_PRIORITIES = frozenset(
    {IncidentPriority.CRITICAL, IncidentPriority.HIGH, IncidentPriority.MEDIUM}
)


def incident_id_for(message_id: str) -> uuid.UUID:
    """The incident a given stream entry creates — the same one, every time.

    This is the idempotency key. See the module docstring.
    """
    return uuid.uuid5(INCIDENT_NAMESPACE, message_id)


class TriageConsumer:
    """Reads `detection`, writes incidents, announces them."""

    def __init__(
        self,
        redis: aioredis.Redis,
        emitter: RealtimeEmitter | None = None,
        consumer_name: str | None = None,
        session_factory: Callable[[], AsyncSession] | None = None,
    ) -> None:
        self._redis = redis
        self._emitter = emitter or RealtimeEmitter()
        # Distinct per process, so two consumers in the same group do not claim
        # each other's pending entries as their own.
        self._name = consumer_name or f"triage-{os.getpid()}"
        # Injected rather than reached for. In this process it is always
        # `SessionLocal`, but an asyncpg pool belongs to the event loop that
        # created it, and a test that runs each case on a fresh loop would
        # otherwise reuse connections bound to a loop that has closed.
        self._session_factory = session_factory or SessionLocal
        self._stopping = asyncio.Event()

    # ── lifecycle ─────────────────────────────────────────────────────────────

    async def ensure_group(self) -> None:
        """Create the group, and the stream with it if it does not exist yet.

        `MKSTREAM` matters: the consumer usually starts before anything has ever
        been published, and without it the group creation fails and the process
        dies on an empty system.

        `id="0"` rather than `"$"` so a group created after events already exist
        reads them rather than skipping to the end. Skipping is how a
        redeployment loses the backlog it was supposed to be durable against.
        """
        try:
            await self._redis.xgroup_create(STREAM, GROUP, id="0", mkstream=True)
            log.info("created consumer group %s on %s", GROUP, STREAM)
        except aioredis.ResponseError as err:
            if "BUSYGROUP" not in str(err):
                raise

    def stop(self) -> None:
        self._stopping.set()

    async def run(self) -> None:
        await self.ensure_group()
        log.info("triage consumer %s reading %s", self._name, STREAM)

        while not self._stopping.is_set():
            try:
                await self._reclaim_abandoned()
                await self._read_batch()
            except asyncio.CancelledError:
                raise
            except aioredis.ResponseError as err:
                # **The group itself is gone** — Redis restarted without its
                # data, or was flushed. Retrying the same read can never
                # succeed: the demo logged this 510 times while the pipeline
                # kept publishing and not one incident was created. Make the
                # group again and carry on from the stream's start.
                if "NOGROUP" not in str(err):
                    log.exception("triage loop error; retrying")
                    await asyncio.sleep(1.0)
                    continue
                log.warning("consumer group %s on %s is gone; recreating it", GROUP, STREAM)
                await self.ensure_group()
            except Exception:
                # A consumer that exits on a transient Redis blip stops the
                # entire alert path. Log, pause, continue — the entries stay
                # pending and nothing is lost.
                log.exception("triage loop error; retrying")
                await asyncio.sleep(1.0)

        log.info("triage consumer %s stopped", self._name)

    # ── reading ───────────────────────────────────────────────────────────────

    async def _read_batch(self) -> int:
        response = await self._redis.xreadgroup(
            GROUP, self._name, {STREAM: ">"}, count=32, block=BLOCK_MS
        )
        handled = 0
        for _stream, entries in response or []:
            for message_id, fields in entries:
                await self.handle(_as_str(message_id), fields)
                handled += 1
        return handled

    async def _reclaim_abandoned(self) -> int:
        """Take over entries a dead consumer left pending.

        Without this, an entry held by a process that crashed stays pending
        forever and that detection is never turned into an incident — the exact
        loss the durable stream was chosen to prevent.
        """
        cursor = "0-0"
        reclaimed = 0
        while True:
            result = await self._redis.xautoclaim(
                STREAM, GROUP, self._name, min_idle_time=RECLAIM_AFTER_MS, start_id=cursor, count=32
            )
            # redis-py returns (next_cursor, entries) or (next, entries, deleted).
            next_cursor, entries = _as_str(result[0]), result[1]
            for message_id, fields in entries:
                log.warning("reclaiming abandoned detection %s", _as_str(message_id))
                await self.handle(_as_str(message_id), fields)
                reclaimed += 1
            if next_cursor in ("0-0", "") or not entries:
                break
            cursor = next_cursor
        return reclaimed

    # ── the work ──────────────────────────────────────────────────────────────

    async def handle(self, message_id: str, fields: dict) -> None:
        """Wraps `_handle` in the detection's own correlation scope — NFR-OBS-2.

        The id is read from the event the pipeline published, so every line this
        consumer writes about it — and every line the incident service, the
        emitter and the evidence request write underneath — carries the same id
        as the frame that caused it.

        The scope opens around decoding too: an undecodable entry is exactly the
        one worth tracing, and a failure with no id is a failure nobody can
        connect to anything.
        """
        peeked = _peek_correlation(fields)
        with correlation_scope(peeked):
            await self._handle(message_id, fields)

    async def _handle(self, message_id: str, fields: dict) -> None:
        """Turn one stream entry into (at most) one incident, then acknowledge.

        **Every path acknowledges.** An entry that is never acked stays pending
        and is retried forever, so a single malformed message would block the
        group and stop every later detection. The three outcomes:

        - created → ack;
        - already existed (redelivery) → ack, having changed nothing;
        - unusable (bad schema, unknown camera) → ack, logged at ERROR.

        The third is a deliberate poison-message policy. Retrying a foreign key
        violation against a camera that does not exist cannot ever succeed, and
        the cost of that retry is the whole alert path.
        """
        # **A weapon signal is not a detection**, and branches before anything
        # tries to decode one (BDR-007): it may change an open incident, and it
        # may never create one.
        if entry_kind(fields) == WeaponSignal.KIND:
            await self._handle_weapon(message_id, fields)
            return

        try:
            event = DetectionEvent.from_fields(fields)
        except Exception:
            log.exception("undecodable detection %s; acknowledging to unblock", message_id)
            await self._ack(message_id)
            return

        # FR-M06-02's per-zone override. One indexed lookup, and only for the
        # events that need it — a model detection never touches the table.
        zone_priority = None
        if event.source is IncidentSource.ZONE_RULE and event.zone_id:
            zone_priority = await self._zone_priority(event.zone_id)

        # FR-M02-04a: a camera going dark is MEDIUM, or HIGH if it covers a
        # zone that is *currently* armed. Only this class pays for the lookup —
        # a camera failing at noon and the same camera failing during its night
        # window are different facts, and the schedule is the difference.
        #
        # **Resolved from the camera, not from `event.zone_id`, since D36.** The
        # event used to carry `cameras.zone_id`, a single id pointing the wrong
        # way down a relationship that meant something else: on this estate the
        # gate's *exit* camera consulted the guard post's schedule rather than
        # the zone actually drawn in its frame, and a camera covering two zones
        # could only ever consult one. `zones.camera_id` is the direction that
        # is true, and **any** armed zone makes the loss HIGH.
        zone_active = False
        if event.crime_class is CrimeClass.CAMERA_OFFLINE:
            zone_active = await self._any_covering_zone_armed(event.camera_id, event.detection_time)

        priority = assign_priority(event, zone_priority, zone_active=zone_active)

        # FR-M03-18, closing D60: the second sighting of one occurrence folds
        # into the first rather than raising a second row.
        if event.corroborates and await self._fold(message_id, event, priority):
            return
        # D67: a stronger answer for the camera's open MEDIUM raises that alert.
        if event.upgrades and await self._raise(message_id, event, priority):
            return

        incident_id = incident_id_for(message_id)

        try:
            async with self._session_factory() as db:
                incident = await create_incident(
                    db,
                    {
                        "incident_id": incident_id,
                        "camera_id": event.camera_id,
                        "zone_id": event.zone_id,
                        "source": event.source,
                        "crime_class": event.crime_class,
                        "confidence": event.confidence,
                        "weapon_signal": event.weapon_signal,
                        "detection_time": event.detection_time,
                        "event_onset_time": event.event_onset_time,
                        "priority": priority,
                        "correlation_id": event.correlation_id,
                        "contributing_sources": event.contributing_sources or None,
                    },
                )
                await db.commit()
                # Read what the emitter needs before the session closes, so a
                # lazy load cannot fire on a detached instance. This is the
                # `MissingGreenlet` that turned a refused transition into a 500
                # in Phase 1; the shape of the bug is the same here.
                await db.refresh(incident)
                snapshot = incident

        except IntegrityError as err:
            if _is_duplicate_incident(err):
                # The redelivery path. The incident already exists, which means
                # a previous attempt committed and died before acknowledging.
                log.info("detection %s already produced an incident; acknowledging", message_id)
            else:
                log.exception("detection %s violates a constraint; dropping", message_id)
            await self._ack(message_id)
            return

        # Emitting after the commit, deliberately. Announcing an incident that
        # then fails to persist is worse than announcing it late: the operator
        # would click a row that does not exist.
        try:
            rooms = await self._emitter.incident_created(snapshot)
            log.info(
                "detection %s -> incident %s (%s) announced to %s",
                message_id,
                snapshot.incident_id,
                priority.value,
                list(rooms) or "nobody (LOW)",
            )
        except Exception:
            # The incident is committed; a failed emit must not cause a redelivery
            # that would try to write it again. The operator's client refetches
            # on reconnect, which is the recovery path for a missed event.
            log.exception("incident %s created but not announced", snapshot.incident_id)

        # A CRITICAL arrives verified and dispatched: the guard and the
        # alerting roles are told on every channel, as an operator's own
        # transitions would tell them. A failure here is logged, never a
        # redelivery: the incident exists and has been announced.
        if snapshot.auto_verified:
            await self._notify(snapshot)

        # **After the announcement, deliberately.** FR-M05-01b: incident
        # creation, alerting and dispatch never wait on evidence — the operator
        # has a live tile meanwhile and the clip attaches when it is ready.
        await self._request_evidence(event, snapshot, priority)

        await self._ack(message_id)

    async def _notify(self, incident) -> None:
        from app.db.rls import system_scope
        from app.notifications.service import notify_raised

        try:
            async with self._session_factory() as db, system_scope(db):
                await notify_raised(db, self._redis, incident)
        except Exception:
            log.exception(
                "incident %s raised but its notifications not queued", incident.incident_id
            )

    async def _fold(self, message_id: str, event: DetectionEvent, priority) -> bool:
        """Fold a corroborating detection into the other source's open alert.

        False — create as usual — when there is no such alert: the other
        source's incident may have been dismissed in the meantime, and a
        corroboration of nothing is a detection in its own right.
        """
        from app.incidents.fold import find_open_alert, fold_detection

        if event.source not in (IncidentSource.MODEL, IncidentSource.ZONE_RULE):
            return False
        other = (
            IncidentSource.ZONE_RULE
            if event.source is IncidentSource.MODEL
            else IncidentSource.MODEL
        )
        try:
            async with self._session_factory() as db:
                incident = await find_open_alert(
                    db, event.camera_id, sources=(other,), at=event.detection_time
                )
                if incident is None:
                    return False
                await fold_detection(db, incident, event, priority, message_id=message_id)
                await db.commit()
                await db.refresh(incident)
                snapshot = incident
        except Exception:
            log.exception("could not fold detection %s; creating it instead", message_id)
            return False

        log.info(
            "detection %s folded into incident %s (%s, sources %s) — FR-M03-18",
            message_id,
            snapshot.incident_id,
            snapshot.priority.value,
            snapshot.contributing_sources,
        )
        try:
            await self._emitter.incident_status_changed(snapshot)
        except Exception:
            log.exception("incident %s folded but not announced", snapshot.incident_id)
        await self._ack(message_id)
        return True

    async def _raise(self, message_id: str, event: DetectionEvent, priority) -> bool:
        """Raise the open alert and announce it as an arrival: a HIGH owes the
        operator its popup and siren however it came to be HIGH (D65, D67)."""
        from app.incidents.fold import find_open_alert, raise_detection

        try:
            async with self._session_factory() as db:
                incident = await find_open_alert(
                    db, event.camera_id, sources=(IncidentSource.MODEL,), at=event.detection_time
                )
                if incident is None:
                    return False
                applied = await raise_detection(
                    db, incident, event, priority, message_id=message_id
                )
                await db.commit()
                await db.refresh(incident)
                snapshot = incident
        except Exception:
            log.exception("could not raise an alert for %s; creating it instead", message_id)
            return False

        if not applied:
            # A redelivery of an entry already applied: announcing it again
            # would pop the arrival alert and sound it a second time.
            log.info("detection %s already raised incident %s", message_id, snapshot.incident_id)
            await self._ack(message_id)
            return True

        log.info(
            "detection %s raised incident %s to %s",
            message_id,
            snapshot.incident_id,
            priority.value,
        )
        try:
            await self._emitter.incident_created(snapshot)
        except Exception:
            log.exception("incident %s raised but not announced", snapshot.incident_id)
        await self._ack(message_id)
        return True

    async def _handle_weapon(self, message_id: str, fields: dict) -> None:
        """FR-M03-11: attach to an open action or zone alert, or do nothing.

        "Nothing" is correct and not a loss: the weapon branch also held the
        signal in Redis for the correlation window, so an alert raised inside it
        carries `weapon_signal` from creation (WORKFLOW B3 step 7). No
        standalone weapon alert exists.
        """
        from app.incidents.fold import attach_weapon, find_open_alert

        try:
            signal = WeaponSignal.from_fields(fields)
        except Exception:
            log.exception("undecodable weapon signal %s; acknowledging", message_id)
            await self._ack(message_id)
            return

        try:
            async with self._session_factory() as db:
                incident = await find_open_alert(db, signal.camera_id, at=signal.detected_at)
                if incident is None:
                    log.info(
                        "weapon signal %s on camera %s: no open alert to attach to — held, "
                        "not raised (BDR-007)",
                        message_id,
                        signal.camera_id,
                    )
                    await self._ack(message_id)
                    return
                raised = await attach_weapon(db, incident, signal, message_id=message_id)
                await db.commit()
                await db.refresh(incident)
                snapshot = incident
        except Exception:
            log.exception("could not attach weapon signal %s", message_id)
            await self._ack(message_id)
            return

        log.warning(
            "weapon signal %s attached to incident %s — %s%s",
            message_id,
            snapshot.incident_id,
            snapshot.priority.value,
            "" if raised else " (already weapon-flagged)",
        )
        try:
            await self._emitter.incident_status_changed(snapshot)
        except Exception:
            log.exception("incident %s weapon-flagged but not announced", snapshot.incident_id)
        await self._ack(message_id)

    async def _request_evidence(self, event: DetectionEvent, incident, priority) -> None:
        """Ask M02 for a clip, if this incident earns one — FR-M05-01/01a/01b.

        **LOW does not.** FR-M05-01 names CRITICAL, HIGH and MEDIUM, and the
        omission is the same judgement as FR-M06-02a's silent log: a priority
        that reaches no operator does not need a clip nobody will watch, and
        encoding one costs the detection loop real cycles on a host that has
        none spare.

        **Nor does a camera that has gone dark.** A `CAMERA_OFFLINE` incident is
        MEDIUM or HIGH by FR-M02-04a, so it qualifies on priority — and the one
        thing certainly true about it is that there are no frames. Asking would
        spend the post-roll to produce an empty clip and a row saying so.
        """
        if priority not in _EVIDENCE_PRIORITIES:
            return
        if event.crime_class is CrimeClass.CAMERA_OFFLINE:
            return

        # FR-M05-01a. `event_onset_time` is set by the aggregator on escalation;
        # a zone rule and a panic press have no run to escalate, so for them the
        # detection *is* the onset — carrying the 5-7 s lag the requirement
        # warns about, which `onset_is_estimated` records so a reviewer can tell.
        onset = event.event_onset_time or event.detection_time
        try:
            now = datetime.now(timezone.utc)
            # Two requests for one incident. The first is the operator's first look:
            # three stills from what the buffer holds now, ready in seconds. The
            # second is the clip, after the post-roll (FR-M05-01b); it writes a later
            # row and the API serves the better of the two.
            for stills_only, not_before in (
                (True, now),
                (False, now + timedelta(seconds=settings.EVIDENCE_EXTRACT_DELAY_SECONDS)),
            ):
                await request_extraction(
                    self._redis,
                    ExtractionRequest(
                        incident_id=incident.incident_id,
                        camera_id=event.camera_id,
                        onset=onset,
                        not_before=not_before,
                        onset_is_estimated=event.event_onset_time is None,
                        bbox=event.bbox,
                        priority=priority.value,
                        # Carried across the stream so the extractor's log lines
                        # join the same chain — NFR-OBS-2.
                        correlation_id=get_correlation_id(),
                        stills_only=stills_only,
                    ),
                )
        except Exception:
            # The incident is committed and announced. A failed evidence request
            # must not cause a redelivery that would try to write it again.
            log.exception("incident %s: could not request evidence", incident.incident_id)

    async def _zone_priority(self, zone_id: uuid.UUID):
        """The zone's configured priority, or `None` if it has gone.

        A missing zone is not an error: zones are soft-deleted and an incident
        may outlive an edit. `base_priority` falls back to HIGH, which is the
        documented default and the safe direction.
        """
        from sqlalchemy import select

        from app.models.zone import Zone

        try:
            async with self._session_factory() as db:
                result = await db.execute(
                    select(Zone.default_priority).where(Zone.zone_id == zone_id)
                )
                return result.scalar_one_or_none()
        except Exception:
            log.exception("could not read zone %s; falling back to the default", zone_id)
            return None

    async def _any_covering_zone_armed(self, camera_id: uuid.UUID, at: datetime) -> bool:
        """Is **any** zone in this camera's frame armed at `at`? FR-M02-04a.

        "Covering" means `zones.camera_id` — the camera whose frame the polygon
        was drawn in — which is the same binding `ZoneRuleEngine` evaluates
        against. The two therefore cannot disagree about which zones a camera
        has, which the old reading of `cameras.zone_id` could and did (D36).

        **Any, not the first.** A camera can hold several polygons with
        different windows; the gate post is armed around the clock while a
        park zone wakes at 23:00. If one of them is live, the estate is blind
        to something that is currently being watched, and that is the HIGH.

        Evaluated with the same `ScheduleMatcher` the rule engine uses, so
        "currently active" means one thing — including the midnight wrap, where
        a window listed for Monday covers Tuesday morning.

        No zones, no schedule, or a read that fails all mean **not** armed:
        MEDIUM rather than HIGH. That is the quieter direction, and the loud one
        here would be paging Security Command about a camera covering a zone
        nobody configured.
        """
        from sqlalchemy import select

        from app.models.zone import Zone
        from app.pipeline.zones.schedule import ScheduleMatcher

        try:
            async with self._session_factory() as db:
                schedules = (
                    (
                        await db.execute(
                            select(Zone.active_schedule).where(
                                Zone.camera_id == camera_id, Zone.is_active.is_(True)
                            )
                        )
                    )
                    .scalars()
                    .all()
                )
            return any(s and ScheduleMatcher(s).is_active(at) for s in schedules)
        except Exception:
            log.exception(
                "could not evaluate camera %s's covering zones; treating as unarmed", camera_id
            )
            return False

    async def _ack(self, message_id: str) -> None:
        await self._redis.xack(STREAM, GROUP, message_id)


def _as_str(value: bytes | str) -> str:
    return value.decode() if isinstance(value, bytes) else value


def _is_duplicate_incident(err: IntegrityError) -> bool:
    """Distinguish "already processed" from "the data is wrong".

    Postgres reports a primary-key violation as SQLSTATE 23505. Since the
    incident id is derived from the message id, a collision on that key means
    this exact stream entry has been handled before — not that two different
    events clashed.
    """
    code = getattr(getattr(err, "orig", None), "sqlstate", None) or getattr(
        getattr(err, "orig", None), "pgcode", None
    )
    return code == "23505"


# ── entrypoint ────────────────────────────────────────────────────────────────


async def main() -> None:
    configure_logging("triage")  # NFR-OBS-1
    redis = aioredis.from_url(settings.REDIS_URL)
    consumer = TriageConsumer(redis)

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, consumer.stop)
        except NotImplementedError:
            pass  # Windows

    try:
        await consumer.run()
    finally:
        await redis.aclose()


def _peek_correlation(fields: dict) -> str | None:
    """The correlation id on a stream entry, without committing to decoding it.

    `DetectionEvent.from_fields` raises on a malformed entry, and the scope has
    to be open *before* that so the failure is attributable. So this reads the
    one field it needs and swallows everything — a missing id is not worth an
    exception, and `correlation_scope(None)` simply mints a fresh one.
    """
    import json

    try:
        for key, value in fields.items():
            name = key.decode() if isinstance(key, bytes) else key
            if name != "payload":
                continue
            raw = value.decode() if isinstance(value, bytes) else value
            found = json.loads(raw).get("correlation_id")
            return str(found) if found else None
    except Exception:
        return None
    return None


if __name__ == "__main__":
    asyncio.run(main())
