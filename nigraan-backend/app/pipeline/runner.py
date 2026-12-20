"""M03 as a running service — tasks 3.5 and 5.4/5.5.

    RTSP -> StreamReader -> Gatekeeper -+-> ZoneRuleEngine ------------------> detection stream
                                        +-> Tier-1 -> K-of-N -> Tier-2 ------> detection stream

This is the module that turns every Phase 3 component from a tested function
into something that fires on its own. It is also where FR-M13-04's claim
finally becomes testable end to end: a zone saved in the dashboard reaches a
running pipeline in under five seconds **without a restart**.

**The learned path is wired as of task 5.4/5.5** — see `learned_path.py`.
Until then this module stopped at the zone rules, because publishing on a
single frame's stub score would have bypassed FR-M03-05 and flooded the
operator. It now runs through the K-of-N window, and with the heuristic
screener it still publishes nothing by default (`LEARNED_PATH_PUBLISH=auto`):
the funnel fills, Tier-2 is exercised, and the operator's queue only receives
learned detections once a trained Tier-1 is loaded.

**One asyncio task per camera, one thread per camera under it.** Decode blocks
in C (`StreamReader`), and the gatekeeper is 20-40 ms of OpenCV per frame, so
it runs through `asyncio.to_thread` rather than on the loop. Eight cameras
holding the loop for 30 ms each in turn would give the socket server a quarter
of a second of latency per frame cycle, which is the entire alert budget.

**Frames are consumed by sequence, not by clock.** The reader publishes the
newest frame and overwrites; a pipeline polling faster than the camera delivers
would otherwise re-process one frame many times, which is not merely wasted
work — it teaches MOG2 that the scene is static and makes optical flow read
exactly zero. Both gates would go quiet on a busy camera.
"""

from __future__ import annotations

import asyncio
import contextlib
import faulthandler
import json
import logging
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone

import cv2
import redis.asyncio as aioredis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.crypto import decrypt_url
from app.core.log_filter import install as install_log_filter
from app.core.logging import configure as configure_logging
from app.core.logging import correlation_scope
from app.db.session import SessionLocal
from app.evidence.consumer import EvidenceConsumer
from app.evidence.faces import build_face_blurrer
from app.evidence.storage import ObjectStore
from app.missed.clips import MissedClipConsumer
from app.models.camera import Camera
from app.models.zone import Zone
from app.pipeline import live_frames, verifying
from app.pipeline.ai_config import AIConfigSnapshot, acknowledge, load_ai_config
from app.pipeline.background import reserve_memory
from app.pipeline.config_channel import watch_config
from app.pipeline.evidence_buffer import (
    MIN_RETENTION_SECONDS,
    EvidenceBuffer,
    per_camera_budget,
    report_allocation,
    report_usage,
    required_retention,
)
from app.pipeline.factory import build_classifier, build_screener
from app.pipeline.frame_clock import FrameClock
from app.pipeline.gatekeeper.bouncer2_person import PersonDetector, build_person_detector
from app.pipeline.gatekeeper.cascade import Gatekeeper
from app.pipeline.gatekeeper.metrics import BUCKET_MINUTES, GatekeeperCounters
from app.pipeline.health import record_status
from app.pipeline.learned_path import LearnedPath, Tier2Budget
from app.pipeline.reid.crops import CropStore
from app.pipeline.reid.embedder import build_embedder
from app.pipeline.reid.index import EmbeddingIndex
from app.pipeline.reid.recorder import SightingRecorder, box_from
from app.pipeline.shadow import record_alert as record_shadow_alert
from app.pipeline.snapshots import (
    HEARTBEAT_INTERVAL,
    HEARTBEAT_KEY,
    HEARTBEAT_TTL,
    SNAPSHOT_QUALITY,
    SNAPSHOT_TTL,
    snapshot_key,
)
from app.pipeline.stage_clock import ProcessCpu, StageClock, summarise
from app.pipeline.stream_reader import StreamConfig, StreamReader
from app.pipeline.tier1.base import BinaryScreener
from app.pipeline.weapon.branch import WeaponBranch
from app.pipeline.weapon.detector import WeaponDetector, build_weapon_detector
from app.pipeline.zones.publisher import publish_zone_event
from app.pipeline.zones.rule_engine import ZoneRuleEngine

log = logging.getLogger(__name__)

#: How often the stage budget is summarised and published (NFR-PER-3/5).
STAGE_REPORT_SECONDS = 60.0


#: How long a reader may take to come up before its failure to connect counts as
#: a coverage loss rather than a slow start.
#:
#: **Without this, every restart raised a camera-loss security event for every
#: camera.** A reader that has not connected yet reports OFFLINE — correct for
#: the stream — and the health recorder wrote a `coverage_gaps` row and a
#: `CAMERA_OFFLINE` incident for each, then closed the gap seconds later when
#: the connection came up. Measured: 7 of 9 stored gaps were under 30 seconds,
#: all of them restarts.
#:
#: 30 s because FR-M02-01's backoff caps there: a camera that can be reached has
#: been reached by then, and one that has not is genuinely absent — which is the
#: case `cam-08` exists to prove.
STARTUP_GRACE_SECONDS = 30


#: How often a camera task looks for a new frame. Comfortably faster than any
#: camera delivers, so the pipeline is never the reason a frame is late; the
#: sequence check makes polling cheap when nothing has arrived.
POLL_INTERVAL = 0.01


@dataclass(slots=True)
class ZoneBinding:
    """The compiled zone set, and which zones belong to which camera.

    Held together and swapped as one object. A reload that replaced the engine
    and the mapping in two steps would leave a window where a camera's zone ids
    name polygons the engine no longer holds — briefly evaluating nothing,
    silently.
    """

    engine: ZoneRuleEngine
    by_camera: dict[uuid.UUID, set[uuid.UUID]] = field(default_factory=dict)

    def for_camera(self, camera_id: uuid.UUID) -> set[uuid.UUID]:
        return self.by_camera.get(camera_id, set())


async def load_zones(session: AsyncSession) -> ZoneBinding:
    """Read every armed zone and group it by the camera whose frame it is in.

    Zones without a `camera_id` are skipped rather than evaluated against every
    camera: a polygon in normalised frame coordinates describes one camera's
    view, and testing it against another's would fire on coordinates that mean
    nothing there.
    """
    rows = (
        (
            await session.execute(
                select(Zone).where(Zone.is_active.is_(True), Zone.camera_id.is_not(None))
            )
        )
        .scalars()
        .all()
    )

    by_camera: dict[uuid.UUID, set[uuid.UUID]] = {}
    for row in rows:
        by_camera.setdefault(row.camera_id, set()).add(row.zone_id)

    orphans = (
        (
            await session.execute(
                select(Zone.zone_id).where(Zone.is_active.is_(True), Zone.camera_id.is_(None))
            )
        )
        .scalars()
        .all()
    )
    if orphans:
        log.warning(
            "%d active zones have no camera and will never be evaluated; "
            "set zones.camera_id to arm them",
            len(orphans),
        )

    return ZoneBinding(engine=ZoneRuleEngine(rows), by_camera=by_camera)


def stream_of(camera: Camera) -> str:
    """The encrypted address this camera is ingested from: its sub-stream when
    one is stored and preferred (FR-M02-03), else its main stream."""
    if camera.prefer_substream and camera.rtsp_substream_url_encrypted:
        return camera.rtsp_substream_url_encrypted
    return camera.rtsp_url_encrypted


async def load_cameras(session: AsyncSession) -> list[Camera]:
    return list(
        (await session.execute(select(Camera).where(Camera.is_active.is_(True)))).scalars().all()
    )


class CameraPipeline:
    """One camera, from RTSP to published Intrusion."""

    def __init__(
        self,
        camera: Camera,
        *,
        redis: aioredis.Redis,
        person_detector: PersonDetector,
        binding: ZoneBinding,
        shadow_mode: bool = False,
        recorder: SightingRecorder | None = None,
        session_factory: Callable[[], AsyncSession] | None = None,
        shadow_label: str | None = None,
        screener: BinaryScreener | None = None,
        tier2: Tier2Budget | None = None,
        weapon_detector: WeaponDetector | None = None,
        audit_session_factory: Callable[[], AsyncSession] | None = None,
    ) -> None:
        self.camera_id = camera.camera_id
        self.name = camera.name
        self._redis = redis
        self._binding = binding
        self._shadow = shadow_mode
        #: Only used by the shadow path (FR-M10-07). The live path publishes to
        #: Redis and lets the triage consumer own the write, which is why this
        #: is `None` for every non-shadow worker and nothing else touches it.
        self._session_factory = session_factory
        #: Which candidate configuration this run represents. Two configs over
        #: the same footage are comparable only if each alert says which raised
        #: it — see migration 016.
        self._shadow_label = shadow_label
        #: M04's sighting recorder, or `None` where Re-ID is not configured.
        #: Per camera, because the IoU tracker holds per-camera scene state —
        #: boxes are in frame coordinates and two cameras' frames are not the
        #: same space.
        self._recorder = recorder

        #: Where this camera's time goes, stage by stage (NFR-PER-3/5).
        self.stages = StageClock()
        if recorder is not None:
            recorder.clock = self.stages
        self._reader = StreamReader(
            camera.camera_id, decrypt_url(stream_of(camera)), StreamConfig(), clock=self.stages
        )
        self._clock = FrameClock()
        # The detector is shared across cameras: an ONNX session is thread-safe
        # for inference and holds ~12 MB of weights, so one per camera would
        # cost eight copies of the same model for nothing. The gatekeeper's
        # other two stages are per-camera because they hold scene state.
        self._gatekeeper = Gatekeeper(
            person_detector, frame_skip=camera.frame_skip, clock=self.stages
        )
        self.counters = GatekeeperCounters(camera.camera_id, shadow_mode=shadow_mode)

        # Stages 4-5. Per camera, because the stack history, the clip and the
        # escalation window are all scene state; the screener and Tier-2 are
        # shared, for the reason the person detector is. `None` when the
        # runner was built without them — a test driving only the zone path.
        self._learned: LearnedPath | None = None
        if screener is not None and tier2 is not None:
            self._learned = LearnedPath(
                camera.camera_id,
                redis=redis,
                screener=screener,
                tier2=tier2,
                counters=self.counters,
                shadow_mode=shadow_mode,
                session_factory=session_factory,
                shadow_label=shadow_label,
                # FR-M07-12. Shadow mode raises nothing, so it has nothing to show.
                on_verifying=None if shadow_mode else verifying.announce,
                clock=self.stages,
            )

        # FR-M03-09/10/11 — the weapon branch, beside the cascade. Per camera
        # for its duty-cycle phase and persistence run; the detector session is
        # shared, like the person detector's.
        self._weapon: WeaponBranch | None = None
        if weapon_detector is not None:
            self._weapon = WeaponBranch(
                camera.camera_id,
                redis=redis,
                detector=weapon_detector,
                # Live as well as shadow: AUTHORISED_GUARD is an audit record
                # (WORKFLOW B3 step 5), which is a write the live path needs.
                session_factory=audit_session_factory,
                publish_signals=not shadow_mode,
            )

        # FR-M02-02: the rolling pre-incident window. Per camera, because it is
        # per camera that the budget is specified and per camera that a clip is
        # cut.
        self.buffer = EvidenceBuffer(
            max_bytes=settings.EVIDENCE_BUFFER_MAX_MB * 1024 * 1024,
            max_seconds=settings.EVIDENCE_BUFFER_SECONDS,
            sample_fps=settings.EVIDENCE_BUFFER_FPS,
        )

        self._last_sequence = 0
        self._task: asyncio.Task | None = None
        #: The sightings being recorded, off the frame loop (see `_process`).
        self._reid_task: asyncio.Task | None = None

    def rebind(self, binding: ZoneBinding) -> None:
        """Adopt a reloaded zone set. Atomic — one reference assignment."""
        self._binding = binding

    def retune(self, config: AIConfigSnapshot, *, frame_skip: int) -> None:
        """Adopt reloaded AI configuration — FR-M13-05.

        In place, so the camera keeps its background model and its place in the
        frame-skip phase. `frame_skip` comes from the camera row rather than the
        config table; see `app/models/ai_config.py` for why it is not
        duplicated.
        """
        self._gatekeeper.retune(frame_skip=frame_skip, **config.gatekeeper)
        if self._learned is not None:
            self._learned.retune(config)
        if self._weapon is not None:
            self._weapon.retune(stride=config.weapon_detector_stride)

    async def start(self) -> None:
        self._reader.start()
        self._task = asyncio.create_task(self._loop(), name=f"pipeline-{self.camera_id}")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        if self._reid_task is not None:
            self._reid_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._reid_task
            self._reid_task = None
        if self._learned is not None:
            await self._learned.stop()
        # After the task, so a frame in flight is never read from a released
        # capture.
        self._reader.stop()

    @property
    def stats(self):
        return self._reader.stats()

    def latest_frame(self):
        return self._reader.latest()

    @property
    def gates_warm(self) -> bool:
        """False while Bouncer 1 is still learning the scene and passing
        everything. Reported on the health surface because a funnel taken then
        shows no filtering and looks like a broken cascade."""
        return self._gatekeeper.is_warm

    async def _loop(self) -> None:
        log.info("pipeline started for camera %s (%s)", self.camera_id, self.name)
        # `PIPELINE_MAX_FPS`. A little under the full gap, so a 30 fps camera
        # capped at 15 keeps every second frame rather than every third one when
        # capture times jitter.
        gap = 0.8 / settings.PIPELINE_MAX_FPS if settings.PIPELINE_MAX_FPS > 0 else 0.0
        last_taken: float | None = None
        while True:
            frame = self._reader.latest()
            if frame is None or frame.sequence == self._last_sequence:
                await asyncio.sleep(POLL_INTERVAL)
                continue
            self._last_sequence = frame.sequence
            if gap and last_taken is not None and 0 <= frame.captured_at - last_taken < gap:
                await asyncio.sleep(POLL_INTERVAL)
                continue
            last_taken = frame.captured_at

            try:
                with self.stages.time("frame"):
                    await self._process(frame)
            except asyncio.CancelledError:
                raise
            except Exception:
                # One bad frame must not end the camera. A pipeline that dies
                # on an unexpected shape stops surveilling a place and says so
                # only in a log line nobody is reading at 3 a.m.
                log.exception("camera %s: frame processing failed", self.camera_id)

    async def _process(self, frame) -> None:
        # **Wall-clock time of the frame, not of this moment.** The event is
        # about when the person was there; FR-M03-07's 2-second budget is
        # measured from that, and anchoring to now would quietly consume the
        # budget it is supposed to prove. The evidence buffer needs the same
        # instant for the same reason: its window is arithmetic on event time.
        # Through one clock offset, so frames keep their capture order (see
        # `frame_clock.py`: per-frame conversion put frames out of order and
        # reset Tier-2's clip).
        captured_utc = self._clock.to_utc(frame.captured_at)

        # **Before the gatekeeper, and every frame.** The buffer exists to hold
        # what happened *before* anything fired, so sampling only frames that
        # passed a gate would keep precisely the footage nobody needs to be
        # shown and discard the approach.
        await self._buffer_frame(frame, captured_utc)

        result = await asyncio.to_thread(self._gatekeeper.process, frame.image)
        self.counters.record(result)

        # **Stages 4-5, before the zone gate and guarded on their own.** The
        # learned path needs every non-skipped frame for its history, not only
        # frames with people in a zone; and a failure in it must not cost this
        # frame its zone rule, which is the one path that alerts with no model
        # at all (BDR-003).
        if self._learned is not None:
            try:
                await self._learned.observe(frame.image, result, at=captured_utc)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("camera %s: learned path failed on a frame", self.camera_id)

        # The weapon branch, before the zone rules: a weapon confirmed on this
        # frame is held in Redis, so an Intrusion raised on the same frame below
        # already carries it (WORKFLOW B3's 18:05 example). Guarded on its own,
        # for the learned path's reason.
        if self._weapon is not None:
            try:
                with self.stages.time("weapon"):
                    await self._weapon.observe(
                        frame.image, result, at=captured_utc, binding=self._binding
                    )
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("camera %s: weapon branch failed on a frame", self.camera_id)

        if not result.people:
            return

        # **Before the zone gate, and on every person the detector found.**
        # A trail is drawn across the estate (FR-M04-04), so it needs sightings
        # from cameras where nothing was raised — most of them, most of the
        # time. Recording only what a zone rule fired on would leave a trail
        # with holes exactly where somebody walked through unwatched ground,
        # which is the shape of evidence FR-M04-06 exists to mark rather than
        # to create.
        #
        # **Beside the frame loop, not in it.** Awaited inline, a sighting's
        # embedding, index search and database write held the camera's next
        # frame: measured in the demo at 1.5-26 s per frame, every one of the
        # 98 slow frames in two minutes, and each stall reset Tier-2's clip, so
        # alerts arrived `clip-not-full`. The recorder's own rule is that the
        # trail never costs a detection. One recording per camera at a time;
        # a frame that arrives while one is running records nothing, which
        # FR-M04-02's rate bound makes cheap — the tracker still sees every
        # frame, and the same people are due again at the next interval.
        if self._recorder is not None:
            with self.stages.time("reid"):
                due = self._recorder.track(
                    [box_from(p.box, frame.image) for p in result.people], at=captured_utc
                )
            if due and (self._reid_task is None or self._reid_task.done()):
                self._reid_task = asyncio.create_task(
                    self._recorder.record(frame.image, due, at=captured_utc),
                    name=f"reid-{self.camera_id}",
                )

        zone_ids = self._binding.for_camera(self.camera_id)
        if not zone_ids:
            return

        for person in result.people:
            # Guard zones never raise an Intrusion (WORKFLOW B2 step 6); they
            # exist for the weapon branch's suppression rule.
            match = self._binding.engine.evaluate(
                person.box, now=captured_utc, zone_ids=zone_ids, guard_zones=False
            )
            if match is None:
                continue
            if self._shadow:
                # **FR-M10-07, not FR-M03-17.** This comment cited the Tier-2
                # fallback requirement for three phases; FR-M03-17 is about
                # publishing `UNCLASSIFIED` when Tier-2 times out and has
                # nothing to do with suppressing alerts.
                #
                # Run everything, publish nothing, and **record it** — the log
                # line alone was not enough. SC-9 is a *rate* (≤ 2 unverified
                # alerts per camera per 8-hour shift), and a rate cannot be
                # computed from log lines that rotate.
                await self._record_shadow(match, at=captured_utc)
                continue
            # **NFR-OBS-2 starts here.** This is "the originating frame
            # batch": the id minted now is carried on the detection event, onto
            # the incident the triage consumer creates from it, into the
            # evidence request and out to the notification. Nothing generated
            # one before — `correlation_id` was a column every layer carried
            # faithfully and nobody ever filled in, so every chain began, and
            # ended, as `None`.
            with correlation_scope() as correlation_id:
                log.info("camera %s: intrusion in zone %s", self.camera_id, match.zone_name)
                await publish_zone_event(
                    self._redis,
                    camera_id=self.camera_id,
                    match=match,
                    detected_at=captured_utc,
                    bbox=person.box,
                    correlation_id=correlation_id,
                )

    async def _record_shadow(self, match, *, at: datetime) -> None:
        """Write the candidate alert FR-M10-07 asks for.

        Guarded like `_buffer_frame`: a shadow run is a measurement, and losing
        the camera to a failed insert would cost the very footage it exists to
        measure. A dropped row understates the alert rate slightly; a dead
        camera loses the shift.
        """
        log.info(
            "[shadow] camera %s would raise Intrusion in zone %s",
            self.camera_id,
            match.zone_name,
        )
        if self._session_factory is None:
            return
        try:
            async with self._session_factory() as db:
                await record_shadow_alert(
                    db,
                    camera_id=self.camera_id,
                    zone_id=getattr(match, "zone_id", None),
                    crime_class="Intrusion",
                    source="ZONE_RULE",
                    priority=getattr(match, "priority", None),
                    detected_at=at,
                    config_label=self._shadow_label,
                )
        except Exception:
            log.exception("camera %s: could not record a shadow alert", self.camera_id)

    def _encode_timed(self, image) -> bytes | None:
        with self.stages.time("evidence"):
            return _encode_jpeg(image, settings.EVIDENCE_BUFFER_QUALITY)

    async def _buffer_frame(self, frame, at: datetime) -> None:
        """Sample this frame into the evidence ring, if it is due.

        Guarded separately from `_loop`'s catch-all: buffering runs first, and
        an exception here that reached the loop would cost the frame its
        *detection* as well as its place in the clip. Evidence is worth less
        than the alert it illustrates.
        """
        try:
            if not self.buffer.due(at):
                return
            jpeg = await asyncio.to_thread(self._encode_timed, frame.image)
            if jpeg is not None:
                self.buffer.add(at, jpeg)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("camera %s: could not buffer a frame", self.camera_id)


class PipelineRunner:
    """Every active camera, the shared zone set, and the config watcher."""

    def __init__(
        self,
        redis: aioredis.Redis,
        *,
        session_factory: Callable[[], AsyncSession] | None = None,
        shadow_mode: bool = False,
    ) -> None:
        self._redis = redis
        # Injected for the same reason `TriageConsumer` takes one: a factory
        # bound at import time belongs to whichever event loop imported it, and
        # under pytest-asyncio that loop is closed by the time a test runs.
        self._session_factory = session_factory or SessionLocal
        self._shadow = shadow_mode
        self._pipelines: dict[uuid.UUID, CameraPipeline] = {}
        #: The encrypted address each running pipeline was started on, so a changed
        #: stream is noticed and restarted (`reconcile_cameras`).
        self._streams: dict[uuid.UUID, str] = {}
        self._binding = ZoneBinding(engine=ZoneRuleEngine([]))
        #: Last read of `ai_config`. Defaults until the first load, so a
        #: camera started before the database is reachable still has numbers.
        self._ai_config = AIConfigSnapshot.defaults()
        self._detector: PersonDetector | None = None
        self._screener: BinaryScreener | None = None
        self._tier2: Tier2Budget | None = None
        #: Tier-2's own `StageClock`: one model, shared by every camera.
        self._tier2_stages = StageClock()
        self._process_cpu = ProcessCpu()
        #: The last minute's budget, published on the heartbeat (NFR-PER-3/5).
        self._stages_summary: dict[str, object] | None = None
        self._weapon_detector: WeaponDetector | None = None
        self._tasks: list[asyncio.Task] = []
        self._evidence: EvidenceConsumer | None = None
        self._missed: MissedClipConsumer | None = None
        self._started_at = time.monotonic()

    @property
    def cameras(self) -> list[uuid.UUID]:
        return list(self._pipelines)

    def buffer_for(self, camera_id: uuid.UUID) -> EvidenceBuffer | None:
        """The evidence ring for one camera, or `None` if we do not run it.

        Handed to `EvidenceConsumer` as a callable rather than as a dict, so a
        camera activated after the consumer started is visible to it — the
        reconcile path replaces entries in `_pipelines` and a captured dict
        would go stale the first time somebody added a camera.
        """
        pipeline = self._pipelines.get(camera_id)
        return pipeline.buffer if pipeline is not None else None

    async def start(self) -> None:
        install_log_filter()
        self._detector = build_person_detector()
        # **One embedder for the process, like the person detector.** An ONNX
        # session is thread-safe for inference and holds the weights once;
        # per-camera copies would multiply that by eight for nothing. `None`
        # when no weights are installed, which is the normal state today — the
        # recorder then runs its tracker and records nothing.
        # DEMO ONLY: the scripted demo records its own fixed sightings, none from here.
        self._embedder = None if settings.DEMO_MODE else build_embedder()
        # One index for every camera, so its vector cache is shared: a sighting
        # on one camera is searched against all of them (FR-M04-04).
        self._reid_index = EmbeddingIndex(self._redis)
        # FR-M04-04a: each sighting's picture, face-blurred, so the operator can
        # see whom they are choosing. Only where Re-ID runs at all.
        self._reid_crops = (
            CropStore(ObjectStore(), build_face_blurrer()) if self._embedder is not None else None
        )
        # Tier-1 and Tier-2, once each for the process — plan §3.1's factory,
        # which logs what it chose and falls back to the stubs when a weights
        # file is absent or will not load.
        # DEMO ONLY: the scripted demo raises its detections at fixed times, so
        # no crime model is loaded or run at all (and none can raise an alert).
        if settings.DEMO_MODE:
            log.warning(
                "DEMO_MODE: Tier-1, Tier-2, weapon and Re-ID models are not loaded; detections are scripted"
            )
        else:
            self._screener = build_screener()
            self._tier2 = Tier2Budget(build_classifier(), clock=self._tier2_stages)
            # FR-M03-09. Once per process, like the person detector.
            self._weapon_detector = build_weapon_detector()

        async with self._session_factory() as session:
            self._binding = await load_zones(session)
            cameras = await load_cameras(session)
            # Read once at boot as well as on every change. Without this the
            # cascade would run on `settings` defaults until somebody happened
            # to edit the configuration, which is the D39 behaviour wearing a
            # config table.
            self._ai_config = await load_ai_config(session)
            await acknowledge(self._redis, session)

        self._report_tier1_threshold()

        for camera in cameras:
            await self._add(camera)
            self._pipelines[camera.camera_id].retune(self._ai_config, frame_skip=camera.frame_skip)
        self._rebalance_buffers()

        log.info(
            "pipeline runner up: %d cameras, %d armed zones, person detector IMPL=%s, "
            "Tier-1 IMPL=%s, Tier-2 IMPL=%s, weapon IMPL=%s, low-light %s%s",
            len(self._pipelines),
            len(self._binding.engine),
            getattr(self._detector, "impl_name", "?"),
            getattr(self._screener, "impl_name", "off (demo)"),
            getattr(self._tier2, "impl_name", "off (demo)"),
            getattr(self._weapon_detector, "impl_name", "off (demo)"),
            "on" if self._ai_config.low_light_enabled else "off",
            " [SHADOW MODE — nothing will be published]" if self._shadow else "",
        )
        self._report_buffer_allocation()

        self._evidence = EvidenceConsumer(
            self._redis, self.buffer_for, session_factory=self._session_factory
        )
        # FR-M07-08. Hosted here for the same reason as the evidence consumer —
        # the frames are in this process — but sharing the buffers and the
        # blurrer rather than building a second of each.
        self._missed = MissedClipConsumer(
            self._redis,
            self.buffer_for,
            blurrer=self._evidence.blurrer,
            session_factory=self._session_factory,
        )
        self._tasks = [
            asyncio.create_task(self._watch_config(), name="pipeline-config-watch"),
            asyncio.create_task(self._flush_metrics(), name="pipeline-metrics-flush"),
            asyncio.create_task(self._heartbeat(), name="pipeline-heartbeat"),
            asyncio.create_task(self._report_stages(), name="pipeline-stage-budget"),
            # The console grid's frames (FR-M07-01, M07-R1), for watched cameras only.
            asyncio.create_task(
                live_frames.publish_loop(self._redis, self._pipelines), name="pipeline-live-frames"
            ),
            asyncio.create_task(self._evidence.run(), name="pipeline-evidence"),
            asyncio.create_task(self._missed.run(), name="pipeline-missed-clips"),
        ]

    def _report_tier1_threshold(self) -> None:
        """Say which Tier-1 threshold is applied, against the one the model was
        calibrated at.

        `ai_config.tier1_confidence` is what the pipeline applies — FR-M03-16
        makes it an administrator's setting. A trained screener also carries the
        operating point its validation numbers were measured at, and a gap
        between the two means the deployed recall is not the reported one.
        Warned rather than corrected: overriding an administrator's value from a
        file would make the admin surface lie.
        """
        calibrated = getattr(self._screener, "threshold", None)
        if calibrated is None:
            return
        applied = self._ai_config.tier1_confidence
        if abs(applied - calibrated) > 1e-6:
            log.warning(
                "Tier-1 applies ai_config.tier1_confidence=%.2f but %s was calibrated at %.2f "
                "(recall >= 0.95 on validation) — its reported recall does not hold here",
                applied,
                getattr(self._screener, "model_version", "the model"),
                calibrated,
            )
        else:
            log.info("Tier-1 threshold %.2f — the model's calibrated operating point", applied)

    def _rebalance_buffers(self) -> None:
        """Share NFR-PER-8's total budget across however many cameras there are.

        Called whenever the camera set changes, because the per-camera share
        does: activating a ninth camera must not raise the estate's total, it
        must divide the same total nine ways.
        """
        budget = per_camera_budget(
            len(self._pipelines),
            settings.EVIDENCE_BUFFER_MAX_MB,
            settings.EVIDENCE_BUFFER_TOTAL_MB,
        )
        for pipeline in self._pipelines.values():
            pipeline.buffer.set_max_bytes(budget)

    def _report_buffer_allocation(self) -> None:
        """NFR-PER-8 and FR-M02-02a's start-up report, plus the check the SRS
        does not make: that the configured retention can actually serve the
        window FR-M05-01 asks for."""
        buffers = {cid: p.buffer for cid, p in self._pipelines.items()}
        log.info("%s", report_allocation(buffers))

        needed = required_retention(
            settings.EVIDENCE_PRE_SECONDS,
            settings.EVIDENCE_POST_SECONDS,
            settings.EVIDENCE_EXTRACT_DELAY_SECONDS,
        )
        if settings.EVIDENCE_BUFFER_SECONDS < needed:
            log.warning(
                "evidence buffer holds %.0f s but FR-M05-01's window needs %.0f s at the "
                "moment of the cut — clips will start after the event did",
                settings.EVIDENCE_BUFFER_SECONDS,
                needed,
            )
        if settings.EVIDENCE_BUFFER_SECONDS < MIN_RETENTION_SECONDS:
            log.warning(
                "evidence buffer holds %.0f s, under FR-M02-02a's %d s floor",
                settings.EVIDENCE_BUFFER_SECONDS,
                MIN_RETENTION_SECONDS,
            )

    async def stop(self) -> None:
        # Asked to finish before the cancellations below, so an extraction in
        # progress gets its clip out rather than losing frames that exist
        # nowhere else.
        if self._evidence is not None:
            self._evidence.stop()
        if self._missed is not None:
            self._missed.stop()
        for task in self._tasks:
            task.cancel()
        for task in self._tasks:
            with contextlib.suppress(asyncio.CancelledError):
                await task
        self._tasks = []

        await asyncio.gather(*(p.stop() for p in self._pipelines.values()))
        # One last drain, so the final bucket is not lost to a clean shutdown —
        # which is exactly the window a demo ends in.
        await self._write_metrics()
        self._pipelines.clear()

    async def _add(self, camera: Camera) -> None:
        pipeline = CameraPipeline(
            camera,
            redis=self._redis,
            person_detector=self._detector,
            session_factory=self._session_factory if self._shadow else None,
            shadow_label=settings.SHADOW_CONFIG_LABEL or None,
            recorder=SightingRecorder(
                camera.camera_id,
                embedder=self._embedder,
                index=self._reid_index,
                crops=self._reid_crops,
                session_factory=self._session_factory,
                interval_s=self._ai_config.reid_embedding_interval_seconds,
            ),
            binding=self._binding,
            shadow_mode=self._shadow,
            screener=self._screener,
            tier2=self._tier2,
            weapon_detector=self._weapon_detector,
            audit_session_factory=self._session_factory,
        )
        self._pipelines[camera.camera_id] = pipeline
        self._streams[camera.camera_id] = stream_of(camera)
        await pipeline.start()

    # -- hot reload -----------------------------------------------------------

    async def _watch_config(self) -> None:
        """FR-M13-04/M03-16: apply a config change within 5 s, no restart."""

        async def on_change(topic: str) -> None:
            log.info("config change on %r", topic)
            if topic in ("zones", "pipeline"):
                await self.reload_zones()
            if topic in ("cameras", "pipeline"):
                await self.reconcile_cameras()
            # Last, and on both topics: `cameras` carries `frame_skip`, so a
            # stride edit has to reach the cascade too, and reconciling first
            # means a camera started by this very message is retuned as well.
            if topic in ("pipeline", "cameras"):
                await self.reload_ai_config()

        await watch_config(self._redis, on_change)

    async def reload_zones(self) -> None:
        """Re-read zones and hand the new set to every running camera.

        Re-read rather than take the payload: the channel carries only *what*
        changed (see `config_channel`), so a subscriber that missed a message
        still converges instead of holding a stale polygon forever.
        """
        async with self._session_factory() as session:
            self._binding = await load_zones(session)
        for pipeline in self._pipelines.values():
            pipeline.rebind(self._binding)
        log.info("zones reloaded: %d armed", len(self._binding.engine))

    async def reload_ai_config(self) -> None:
        """Re-read `ai_config` and retune every running camera — FR-M13-05.

        Re-read rather than take a payload, for the reason `config_channel`
        gives: the message says only *what* changed, so a subscriber that missed
        one still converges instead of holding a stale threshold forever.

        **Retunes rather than rebuilds.** See `Gatekeeper.retune` — rebuilding
        would reset every camera's background model, and a cold motion gate
        passes every frame, so tightening a threshold would briefly do the
        opposite of what was asked.
        """
        async with self._session_factory() as session:
            self._ai_config = await load_ai_config(session)
            # `.all()` first, and not `dict(result)`: a SQLAlchemy `Result`
            # has a `.keys()` method, so `dict()` takes the *mapping* protocol
            # and tries to subscript it — `'ChunkedIteratorResult' object is not
            # subscriptable`, from a line that reads like it should work.
            rows = (await session.execute(select(Camera.camera_id, Camera.frame_skip))).all()
            strides = {camera_id: frame_skip for camera_id, frame_skip in rows}

            for camera_id, pipeline in self._pipelines.items():
                pipeline.retune(self._ai_config, frame_skip=strides.get(camera_id, 3))
            # After the retune, so "applied" is true when the page says it.
            await acknowledge(self._redis, session)
        log.info(
            "AI config applied to %d camera(s): motion %.3f-%.3f, person %.2f, chaos %.3f, "
            "tier-1 %.2f, K/N %d/%d, weapon 1 in %d, low-light %s",
            len(self._pipelines),
            self._ai_config.motion_min_ratio,
            self._ai_config.motion_max_ratio,
            self._ai_config.person_conf_threshold,
            self._ai_config.chaos_threshold,
            self._ai_config.tier1_confidence,
            self._ai_config.aggregator_k,
            self._ai_config.aggregator_n,
            self._ai_config.weapon_detector_stride,
            "on" if self._ai_config.low_light_enabled else "off",
        )

    async def reconcile_cameras(self) -> None:
        """Start pipelines for new cameras, stop them for removed ones, and
        restart one whose stream changed (a new address, or the sub-stream
        chosen or dropped, B3).

        Cameras that otherwise changed are left running: a restart drops the
        MOG2 background model and the optical-flow reference, so the camera is
        blind to the band for its whole warm-up. Nothing else an edit changes
        (name, GPS, area label) affects a running pipeline.
        """
        async with self._session_factory() as session:
            cameras = await load_cameras(session)

        wanted = {c.camera_id: c for c in cameras}
        for camera_id in set(self._pipelines) - set(wanted):
            log.info("camera %s deactivated; stopping its pipeline", camera_id)
            self._streams.pop(camera_id, None)
            await self._pipelines.pop(camera_id).stop()
        for camera_id in set(self._pipelines) & set(wanted):
            if self._streams.get(camera_id) != stream_of(wanted[camera_id]):
                log.info("camera %s changed stream; restarting its pipeline", camera_id)
                await self._pipelines.pop(camera_id).stop()
        for camera_id in set(wanted) - set(self._pipelines):
            log.info("camera %s activated; starting its pipeline", camera_id)
            await self._add(wanted[camera_id])
        self._rebalance_buffers()

    # -- liveness -------------------------------------------------------------

    async def health(self) -> dict[str, object]:
        """Per-camera stream state, for the container probe and FR-M02-04.

        **Connected cameras, not running tasks.** A runner whose readers have
        all lost their streams is a process that is up and surveilling nothing,
        which is precisely the failure a `pgrep` cannot see and the one that
        matters at 3 a.m.
        """
        cameras = {}
        connected = 0
        for camera_id, pipeline in self._pipelines.items():
            stats = pipeline.stats
            cameras[str(camera_id)] = {
                "status": stats.status.value,
                "gates_warm": pipeline.gates_warm,
                "ever_connected": stats.ever_connected,
                "fps": round(stats.fps, 1) if stats.fps is not None else None,
                "nominal_fps": stats.nominal_fps,
                "frames": stats.frames_decoded,
                "reconnects": stats.reconnects,
                # FR-M02-02a's "actual retained duration per camera". Reported
                # rather than assumed: a buffer that is quietly holding four
                # seconds looks exactly like one holding seventy-five until
                # somebody asks it.
                "buffer_seconds": round(pipeline.buffer.retention_seconds, 1),
                "buffer_mb": round(pipeline.buffer.nbytes / 1048576, 2),
                # Frames as well as seconds, because the duration alone does not
                # say whether the window is dense or sparse — a 75-second buffer
                # holding twelve frames satisfies FR-M02-02a's floor and is
                # useless, and the two numbers together are the sampling rate
                # the camera *actually* achieved.
                "buffer_frames": pipeline.buffer.frames,
            }
            connected += bool(stats.connected)
        return {
            "cameras": cameras,
            "connected": connected,
            "total": len(self._pipelines),
            # NFR-PER-3/5: the last minute's measured budget per stage, or
            # `None` until the first minute has passed.
            "stages": self._stages_summary,
            # When this snapshot was taken. The key's 35 s TTL already bounds
            # staleness, but a reader deciding *how old is too old* should not
            # have to infer it from the fact that the key still exists — and
            # `missed/router.py` judges buffer coverage against this instant.
            "ts": datetime.now(timezone.utc).isoformat(),
        }

    async def _report_stages(self) -> None:
        """Publish where the last minute went — NFR-PER-3/5's measured budget.

        One log line and the heartbeat's `stages`: per stage, calls a second,
        milliseconds a call and share of a core, summed over cameras; the whole
        process's cores beside them, and `untimed` for what no stage accounts
        for (decoding, the live grid, evidence extraction, the event loop).
        """
        self._process_cpu.take()
        window_started = time.monotonic()
        while True:
            await asyncio.sleep(STAGE_REPORT_SECONDS)
            try:
                window = time.monotonic() - window_started
                window_started = time.monotonic()
                takes = [p.stages.take() for p in self._pipelines.values()]
                takes.append(self._tier2_stages.take())
                stages = summarise(takes, window)
                process = self._process_cpu.take()
                timed_cores = sum(
                    v["cores"] for k, v in stages.items() if k not in ("frame", "tier2_wait")
                )
                self._stages_summary = {
                    "window_s": round(window, 1),
                    "cameras": len(self._pipelines),
                    "process_cores": process,
                    "untimed_cores": round(max(process - timed_cores, 0.0), 2),
                    "stages": stages,
                }
                log.info(
                    "stage budget over %.0f s, %d camera(s): process %.2f cores; %s",
                    window,
                    len(self._pipelines),
                    process,
                    "; ".join(
                        f"{k} {v['per_s']}/s {v['ms']} ms {v['cores']} cores"
                        for k, v in stages.items()
                    ),
                )
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("could not report the stage budget")

    async def _heartbeat(self) -> None:
        while True:
            try:
                snapshot = await self.health()
                await self._redis.set(HEARTBEAT_KEY, json.dumps(snapshot), ex=HEARTBEAT_TTL)
                await self._publish_snapshots()
                await self._persist_camera_health()
                self._report_buffer_usage()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("could not publish pipeline health")
            await asyncio.sleep(HEARTBEAT_INTERVAL)

    def _report_buffer_usage(self) -> None:
        """FR-M02-02a, on the heartbeat rather than only at start-up.

        **Silent for the first minute.** Every buffer is legitimately below the
        floor while it fills, and a warning that fires on every restart is a
        warning nobody reads by the time it means something.
        """
        buffers = {cid: p.buffer for cid, p in self._pipelines.items()}
        if not buffers:
            return
        line, starved = report_usage(buffers)
        log.debug("%s", line)
        filling = time.monotonic() - self._started_at < settings.EVIDENCE_BUFFER_SECONDS
        if starved and not filling:
            log.warning(
                "%d camera(s) hold less than FR-M02-02a's %d s of evidence: %s",
                len(starved),
                MIN_RETENTION_SECONDS,
                ", ".join(str(c) for c in starved[:5]),
            )

    async def _persist_camera_health(self) -> None:
        """FR-M02-04/04a/04b — task 4.4a.

        **The heartbeat is where this belongs**, not a separate 30-second timer.
        The requirement says evaluate every 30 s; the heartbeat runs at 10 s and
        already holds each reader's measured state, so a second scheduler would
        duplicate the read and could disagree with what the health key says.

        `record_status` acts only on *transitions* against what the database
        already holds, so calling it three times a minute for an unchanged
        camera costs one indexed read and writes nothing.
        """
        async with self._session_factory() as db:
            changed = False
            for camera_id, pipeline in self._pipelines.items():
                try:
                    stats = pipeline.stats
                    # **Starting is not the same as lost.** See
                    # `STARTUP_GRACE_SECONDS`: a reader that has never been up
                    # and is still inside its grace window is coming up, and
                    # recording that as a coverage loss is how a restart became
                    # eight security events.
                    if not stats.ever_connected and stats.uptime < STARTUP_GRACE_SECONDS:
                        continue
                    if await record_status(db, self._redis, camera_id, stats.status):
                        changed = True
                except Exception:
                    # One camera's transition must not stop the others being
                    # recorded — and a failure here is exactly when the estate
                    # most needs the rest of the picture.
                    log.exception("could not record health for camera %s", camera_id)
            if changed:
                await db.commit()

    async def _publish_snapshots(self) -> None:
        """A JPEG per camera, for the zone editor to draw on.

        Encoded off the event loop: JPEG is a few milliseconds per frame and
        eight of them in a row is long enough to be felt by the socket server.
        A camera with no frame publishes nothing rather than a placeholder —
        the editor must be able to tell "this camera is down" from "this is
        what the camera sees".
        """
        for camera_id, pipeline in self._pipelines.items():
            frame = pipeline.latest_frame()
            if frame is None:
                continue
            encoded = await asyncio.to_thread(_encode_jpeg, frame.image)
            if encoded is None:
                continue
            await self._redis.set(snapshot_key(camera_id), encoded, ex=SNAPSHOT_TTL)

    # -- the funnel -----------------------------------------------------------

    async def _flush_metrics(self) -> None:
        """Write one bucket of counters per camera, per stage (FR-M10-03)."""
        while True:
            await asyncio.sleep(BUCKET_MINUTES * 60)
            try:
                await self._write_metrics()
            except asyncio.CancelledError:
                raise
            except Exception:
                # A failed write loses one bucket of a chart. Ending the task
                # would lose every bucket after it, silently, while detection
                # carried on working.
                log.exception("could not flush gatekeeper metrics")

    async def _write_metrics(self) -> None:
        rows = [row for p in self._pipelines.values() for row in p.counters.drain()]
        if not rows:
            return
        async with self._session_factory() as session:
            session.add_all(rows)
            await session.commit()
        log.debug("flushed %d gatekeeper metric rows", len(rows))


def _encode_jpeg(image, quality: int = SNAPSHOT_QUALITY) -> bytes | None:
    ok, buffer = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    return buffer.tobytes() if ok else None


async def main() -> None:
    """Entry point for the `pipeline` compose service."""
    # A native crash ends the process with no log line; this leaves every thread's
    # Python stack on stderr, so the next one can be traced.
    faulthandler.enable()
    reserve_memory(settings.PIPELINE_RESERVE_MB)
    cv2.setNumThreads(settings.PIPELINE_OPENCV_THREADS)
    # NFR-OBS-1. `configure` installs the credential filter itself; the
    # `install_log_filter()` in `start()` stays, because a caller that starts a
    # runner without configuring logging — a test, a probe — must still not
    # leak an RTSP password (FR-M02-05). `install` is idempotent.
    configure_logging("pipeline")

    # Bounded waits (D71): a dead connection failed after ~30 s, and every camera
    # waited on it at once. The socket timeout stays above the stream consumers'
    # blocking reads, which wait up to BLOCK_MS by design.
    redis = aioredis.from_url(
        settings.REDIS_URL,
        decode_responses=True,
        socket_connect_timeout=3,
        socket_timeout=10,
        health_check_interval=15,
        # No `retry_on_timeout`: a timed-out XADD may already be on the stream,
        # and sending it again publishes the detection twice, which triage
        # turns into two incidents (their ids derive from the message id).
    )
    runner = PipelineRunner(redis, shadow_mode=settings.PIPELINE_SHADOW_MODE)
    await runner.start()
    try:
        await asyncio.Event().wait()
    finally:
        await runner.stop()
        await redis.aclose()


if __name__ == "__main__":
    asyncio.run(main())
