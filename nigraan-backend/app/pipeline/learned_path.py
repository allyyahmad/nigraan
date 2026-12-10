"""The learned path — stages 4 and 5 of the cascade, tasks 5.4 and 5.5.

    gatekeeper result ─► MotionStackBuilder ─► Tier-1 score ─► K-of-N window
                                                                    │ escalate
                       ClipBuffer (16 frames) ─────────────► Tier-2 (≤ 1.5 s)
                                                                    │
                                      DetectionEvent(source=MODEL) ─► `detection`

**Everything here sits behind the two Protocols.** `LearnedPath` takes a
`BinaryScreener` and a `Tier2Classifier` and never asks which. With the stubs
it runs the heuristic and the scripted classifier; with `TIER1_IMPL=onnx` and
`TIER2_IMPL=videomae` and two files in `models/` it runs the trained models —
and no line in this module changes (plan §3.1).

**What reaches each stage.**

- *Every decoded frame*, with its timestamp, is offered to the trained models'
  buffers — Tier-1 v3 resamples to 10 fps and Tier-2 v4 to 8 fps **by time**,
  as their training data was, so they need frames to choose from that frame
  skip would have thrown away. (The stubs' buffers take only frames past frame
  skip, as before.) Feeding only frames that passed Bouncer 3 would difference
  frames that are not the trained interval apart, and give Tier-2 a clip in
  which time jumps.
- *Only frames that passed all three Bouncers* are scored by Tier-1
  (FR-M03-02: "frames failing any stage SHALL NOT proceed to Tier-1"), and
  at most once per the model's scoring stride (0.5 s for v3).
- *Only escalations* reach Tier-2 — K anomalous of the last N inside 15 s
  (FR-M03-05).

**Tier-2 runs off the frame loop.** An escalation becomes its own task, so the
camera keeps feeding its stack and its Bouncers while the transformer runs; a
loop blocked for 1.5 s would drop ~12 frames and teach MOG2 that the scene had
frozen. One Tier-2 inference per camera at a time, and one per process across
all cameras (`Tier2Budget`) — a CPU-only box that starts eight transformer
passes at once finishes none of them inside the budget.

**FR-M03-17, exactly.** If Tier-2 times out, errors, has no full clip, or has no
loaded model — and `ScriptedClassifier` is not a model — the escalation is still
published, as `UNCLASSIFIED` with `source = MODEL` and the aggregator's anomaly
confidence. It never invents a class, and it never drops the escalation.
"""

from __future__ import annotations

import asyncio
import contextlib
import heapq
import itertools
import logging
import threading
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime

import cv2
import numpy as np
import redis.asyncio as aioredis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.logging import correlation_scope
from app.incidents.priority import is_high, surfaces
from app.models.incident import CrimeClass
from app.models.metrics import GatekeeperStage
from app.pipeline.ai_config import AIConfigSnapshot
from app.pipeline.gatekeeper.cascade import CascadeResult
from app.pipeline.gatekeeper.metrics import GatekeeperCounters
from app.pipeline.model_publisher import claim_active, publish_model_event
from app.pipeline.motion_stack import MotionStackBuilder
from app.pipeline.shadow import record_alert as record_shadow_alert
from app.pipeline.stage_clock import StageClock, timed
from app.pipeline.tier1.aggregator import EscalationWindow, Verdict
from app.pipeline.tier1.base import BinaryScreener
from app.pipeline.tier2.base import Tier2Classifier
from app.pipeline.tier2.clip_buffer import ClipBuffer

log = logging.getLogger(__name__)

PUBLISH_MODES = ("auto", "always", "never")


# ── Tier-2's budget, shared across cameras ──────────────────────────────────


@dataclass(frozen=True, slots=True)
class Tier2Outcome:
    """What Tier-2 said, or why it said nothing."""

    crime_class: CrimeClass
    confidence: float
    #: `None` when a class was produced; otherwise the FR-M03-17 reason, logged
    #: and stamped into `modality` so an `UNCLASSIFIED` incident says *why*.
    unavailable: str | None = None
    latency_ms: float | None = None
    #: The model's own label for its top output (`Fight/Assault`), when it ran.
    label: str | None = None
    #: The model's probability for its answer, kept for Normal too, whose
    #: `confidence` is the aggregator's share by FR-M03-17.
    model_confidence: float | None = None
    #: Of `latency_ms`, how long was spent waiting for another camera's turn.
    waited_ms: float | None = None


class _PriorityGate:
    """A lock that, when released, goes to the most urgent waiter (D72).

    `threading.Lock` wakes waiters in no particular order, so with four
    cameras queued a quiet one was as likely to get the model next as the one
    showing a fight. Higher `priority` first; equal priorities in arrival
    order. Released from any thread, like the lock it replaces.
    """

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._busy = False
        self._waiting: list[tuple[int, int]] = []
        self._seq = itertools.count()

    def acquire(self, priority: int = 0, timeout: float | None = None) -> bool:
        with self._cond:
            if not self._busy and not self._waiting:
                self._busy = True
                return True
            ticket = (-priority, next(self._seq))
            heapq.heappush(self._waiting, ticket)
            deadline = None if timeout is None else time.monotonic() + timeout
            while True:
                if not self._busy and self._waiting[0] == ticket:
                    heapq.heappop(self._waiting)
                    self._busy = True
                    return True
                remaining = None if deadline is None else deadline - time.monotonic()
                if remaining is not None and remaining <= 0:
                    self._waiting.remove(ticket)
                    heapq.heapify(self._waiting)
                    # The next in line may now be at the front.
                    self._cond.notify_all()
                    return False
                self._cond.wait(remaining)

    def release(self) -> None:
        with self._cond:
            self._busy = False
            self._cond.notify_all()

    def locked(self) -> bool:
        with self._cond:
            return self._busy


class Tier2Budget:
    """One Tier-2 inference at a time per process, inside FR-M03-17's budget.

    **The lock is a thread-side gate (`_PriorityGate`), released by the worker
    thread.** An ONNX
    Runtime `run()` cannot be interrupted, so when the budget expires the
    thread carries on and finishes on its own. An `asyncio.Semaphore` would be
    released by the cancelled waiter at that moment — letting the next
    escalation start a second inference beside the abandoned one, and the next
    a third. Releasing from the thread means "free" means the CPU really is.

    Time spent waiting for the lock counts against the budget. The requirement
    is about when the operator hears something, not about how long the model
    itself took.
    """

    def __init__(
        self,
        classifier: Tier2Classifier,
        *,
        timeout: float | None = None,
        clock: StageClock | None = None,
    ) -> None:
        self._classifier = classifier
        self._timeout = timeout if timeout is not None else settings.TIER2_TIMEOUT_SECONDS
        self._lock = _PriorityGate()
        #: Process-wide: Tier-2 is one model shared by every camera.
        self.clock = clock

    @property
    def impl_name(self) -> str:
        return self._classifier.impl_name

    @property
    def classifier(self) -> Tier2Classifier:
        return self._classifier

    @property
    def is_model(self) -> bool:
        """Whether a trained model is loaded. FR-M03-17's "no loaded model"
        includes the scripted stand-in unless a demo explicitly opts in."""
        if self._classifier.impl_name == "scripted":
            return settings.TIER2_SCRIPTED_PUBLISHES_CLASS
        return True

    async def classify(
        self,
        clip,
        *,
        fallback_confidence: float,
        fresh=None,
        camera: object = None,
        priority: int = 0,
    ) -> Tier2Outcome:
        """`fresh` returns the camera's newest clip once this call has the
        model. Waiting behind other cameras must not mean classifying the moment
        the camera escalated: the operator wants to know what is happening now."""
        if clip is None:
            return _unclassified(fallback_confidence, "clip-not-full")
        if not self.is_model:
            return _unclassified(fallback_confidence, "no-model")

        started = time.monotonic()
        # **Shielded, and handed back if the wait is cancelled.** The gate is
        # taken on a thread, and a thread cannot be cancelled: when the camera
        # stops while waiting (removed, or its stream address changed), the
        # thread still takes the gate a moment later. Unshielded, that result
        # was discarded and the gate was never released, so every camera's
        # Tier-2 answered "busy" until the pipeline restarted.
        waiting = asyncio.ensure_future(
            asyncio.to_thread(self._lock.acquire, priority, self._timeout)
        )
        try:
            acquired = await asyncio.shield(waiting)
        except asyncio.CancelledError:
            waiting.add_done_callback(self._release_if_taken)
            raise
        if not acquired:
            return _unclassified(fallback_confidence, "busy")

        waited_ms = (time.monotonic() - started) * 1000
        if self.clock is not None:
            self.clock.add("tier2_wait", waited_ms / 1000)
        remaining = self._timeout - waited_ms / 1000
        loop = asyncio.get_running_loop()
        future = loop.run_in_executor(None, self._run_locked, clip, fresh)
        try:
            # `shield`: on timeout, stop *waiting* — do not try to cancel a
            # future whose thread cannot be stopped.
            model_class, confidence, label, uncertain = await asyncio.wait_for(
                asyncio.shield(future), timeout=max(remaining, 0.0)
            )
        except asyncio.TimeoutError:
            log.warning(
                "Tier-2 exceeded its %.1f s budget; publishing UNCLASSIFIED (FR-M03-17)",
                self._timeout,
            )
            return _unclassified(fallback_confidence, "timeout")
        except Exception:
            log.exception("Tier-2 failed; publishing UNCLASSIFIED (FR-M03-17)")
            return _unclassified(fallback_confidence, "error")

        latency_ms = (time.monotonic() - started) * 1000
        if model_class is None:
            # Tier-2 v5's Normal output: the model says nothing criminal is
            # happening. Not a class, and never shown (D66) — logged as "normal".
            log.info(
                "camera %s: Tier-2 says normal (%.2f; waited %.0f ms, ran %.0f ms)",
                camera,
                confidence,
                waited_ms,
                latency_ms - waited_ms,
            )
            return Tier2Outcome(
                crime_class=CrimeClass.UNCLASSIFIED,
                confidence=fallback_confidence,
                unavailable="normal",
                latency_ms=latency_ms,
                label=label,
                model_confidence=confidence,
                waited_ms=waited_ms,
            )
        if uncertain:
            # The model looked and saw nothing clearly criminal. Not a class,
            # and not to be dressed up as one — FR-M03-17's UNCLASSIFIED.
            log.info(
                "camera %s: Tier-2 uncertain (%s %.2f; waited %.0f ms, ran %.0f ms); "
                "publishing UNCLASSIFIED",
                camera,
                label,
                confidence,
                waited_ms,
                latency_ms - waited_ms,
            )
            return Tier2Outcome(
                crime_class=CrimeClass.UNCLASSIFIED,
                confidence=fallback_confidence,
                unavailable="uncertain",
                latency_ms=latency_ms,
                label=label,
            )
        log.info(
            "camera %s: Tier-2 says %s %.2f (waited %.0f ms, ran %.0f ms)",
            camera,
            label,
            confidence,
            waited_ms,
            latency_ms - waited_ms,
        )
        return Tier2Outcome(
            crime_class=model_class.to_crime_class(),
            confidence=confidence,
            latency_ms=latency_ms,
            label=label,
            model_confidence=confidence,
            waited_ms=waited_ms,
        )

    def _release_if_taken(self, waiting: asyncio.Future) -> None:
        """For a cancelled wait: give the gate back if the thread took it."""
        if not waiting.cancelled() and waiting.exception() is None and waiting.result():
            self._lock.release()

    def _run_locked(self, clip, fresh=None):
        """`(class, confidence, label, uncertain)` — the detailed call where the
        classifier has one, the bare Protocol otherwise."""
        try:
            if fresh is not None:
                try:
                    newest = fresh()
                    clip = clip if newest is None else newest
                except (RuntimeError, ValueError):
                    pass  # A generic buffer changing under us: the escalation's clip will do.
            with timed(self.clock, "tier2_run"):
                detailed = getattr(self._classifier, "classify_detailed", None)
                if detailed is not None:
                    r = detailed(clip)
                    return r.crime_class, r.confidence, r.label, r.uncertain
                model_class, confidence = self._classifier.classify(clip)
                return model_class, confidence, model_class.value, False
        finally:
            self._lock.release()


def _unclassified(confidence: float, reason: str) -> Tier2Outcome:
    return Tier2Outcome(
        crime_class=CrimeClass.UNCLASSIFIED, confidence=confidence, unavailable=reason
    )


# ── one camera's learned path ───────────────────────────────────────────────


class LearnedPath:
    """Per camera. Holds the stack history, the clip and the escalation window."""

    def __init__(
        self,
        camera_id: uuid.UUID,
        *,
        redis: aioredis.Redis,
        screener: BinaryScreener,
        tier2: Tier2Budget,
        counters: GatekeeperCounters,
        config: AIConfigSnapshot | None = None,
        shadow_mode: bool = False,
        session_factory: Callable[[], AsyncSession] | None = None,
        shadow_label: str | None = None,
        publish_mode: str | None = None,
        on_outcome: Callable[[Verdict, Tier2Outcome, datetime], None] | None = None,
        on_verifying: Callable[[uuid.UUID, bool], Awaitable[None]] | None = None,
        cooldown_s: float | None = None,
        clip_wait_s: float | None = None,
        clock: StageClock | None = None,
    ) -> None:
        self.camera_id = camera_id
        #: The camera's `StageClock`: `buffers` and `tier1` (NFR-PER-3).
        self._clock = clock
        #: Called with every escalation's outcome, before publishing. The replay
        #: tool (`app/pipeline/replay.py`) collects predictions through it; the
        #: running pipeline passes nothing.
        self._on_outcome = on_outcome
        #: FR-M07-12: told `True` when Tier-2 starts on this camera and `False`
        #: when it has answered, so the console's tile shows the ~2 s gap
        #: instead of looking like a quiet camera. The runner announces it on
        #: the socket; a failure to announce never touches the escalation.
        self._on_verifying = on_verifying
        #: D66's per-camera bound on Tier-2 demand; see `TIER2_CAMERA_COOLDOWN_SECONDS`.
        self._cooldown_s = (
            settings.TIER2_CAMERA_COOLDOWN_SECONDS if cooldown_s is None else cooldown_s
        )
        #: How long an escalation waits for the clip; see `TIER2_CLIP_WAIT_SECONDS`.
        self._clip_wait_s = settings.TIER2_CLIP_WAIT_SECONDS if clip_wait_s is None else clip_wait_s
        self._tier2_done_at: float | None = None
        #: The last answer named something, so the shorter cooldown applies.
        self._hot = False
        #: The last answer was a Normal the model was sure of: the longer one.
        self._calm = False
        #: D67: `(class, answers so far, when the last was)`.
        self._streak: tuple[CrimeClass, int, datetime] | None = None
        self._redis = redis
        self._screener = screener
        self._tier2 = tier2
        self._counters = counters
        self._config = config or AIConfigSnapshot.defaults()
        self._shadow = shadow_mode
        self._session_factory = session_factory
        self._shadow_label = shadow_label

        mode = (publish_mode or settings.LEARNED_PATH_PUBLISH).strip().lower()
        if mode not in PUBLISH_MODES:
            log.error("LEARNED_PATH_PUBLISH=%r is not one of %s; using 'auto'", mode, PUBLISH_MODES)
            mode = "auto"
        self._publish_mode = mode

        # **Each trained model brings its own buffer**, built from the recipe it
        # was trained with; the stubs get the generic ones. Asking the model
        # rather than branching on its name keeps `factory.py` the only module
        # that knows which implementation is running (plan §3.1).
        make_stacks = getattr(screener, "make_stack_builder", None)
        self._resampled_stacks = make_stacks is not None
        if make_stacks is not None:
            self._stacks = make_stacks()
            self._score_stride = float(self._stacks.recipe.stride_s)
        else:
            self._stack_size = int(getattr(screener, "input_size", 224))
            self._stacks = MotionStackBuilder()
            self._score_stride = 0.0
        self._last_score_t: float | None = None

        make_clip = getattr(tier2.classifier, "make_clip_buffer", None)
        self._resampled_clip = make_clip is not None
        self._clip = make_clip() if make_clip is not None else ClipBuffer(num_frames=16, size=224)
        self._window = EscalationWindow(redis, camera_id)
        self._inflight: asyncio.Task | None = None

    # ── configuration ────────────────────────────────────────────────────────

    def retune(self, config: AIConfigSnapshot) -> None:
        """FR-M03-16: `tier1_confidence`, K and N, applied on the next sample."""
        self._config = config

    @property
    def publishes(self) -> bool:
        """Whether an escalation reaches the `detection` stream — see
        `LEARNED_PATH_PUBLISH` in `app/core/config.py`."""
        if self._publish_mode == "always":
            return True
        if self._publish_mode == "never":
            return False
        return self._screener.impl_name != "heuristic"

    def reset(self) -> None:
        """On reconnect. Neither the stack nor the clip may span the gap."""
        self._stacks.reset()
        self._clip.reset()
        self._last_score_t = None

    # ── the per-frame step ───────────────────────────────────────────────────

    async def observe(
        self, image: np.ndarray, result: CascadeResult, *, at: datetime
    ) -> Verdict | None:
        """Feed one frame's gatekeeper result through Tier-1 and the window.

        Returns the aggregator's verdict when Tier-1 ran, else `None`.
        """
        skipped = result.stopped_at is GatekeeperStage.FRAME_SKIP
        if skipped and not (self._resampled_stacks or self._resampled_clip):
            return None

        score = await asyncio.to_thread(self._screen, image, result, at.timestamp())
        if score is None:
            return None

        anomalous = score >= self._config.tier1_confidence
        self._counters.record_learned(GatekeeperStage.TIER1, passed=anomalous)

        verdict = await self._window.record(
            anomalous=anomalous,
            at=at,
            k=self._config.aggregator_k,
            n=self._config.aggregator_n,
        )
        if verdict.escalate:
            self._escalate(verdict, result, at=at)
        return verdict

    def _screen(self, image: np.ndarray, result: CascadeResult, t: float) -> float | None:
        """Off the event loop: history, clip and — if the frame earned it — a score."""
        skipped = result.stopped_at is GatekeeperStage.FRAME_SKIP
        bgr = image if image.ndim == 3 else cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)

        # Tier-2's clip. The trained buffer takes every frame and keeps 8 fps by
        # time, with Bouncer 2's boxes where it ran — `None` (not `[]`) where
        # the cascade stopped before it, so "nobody here" and "nobody looked"
        # stay different things.
        with timed(self._clock, "buffers"):
            if self._resampled_clip:
                ran_bouncer2 = result.stopped_at not in (
                    GatekeeperStage.FRAME_SKIP,
                    GatekeeperStage.MOTION,
                )
                self._clip.push(bgr, t, people=result.people if ran_bouncer2 else None)
            elif not skipped:
                self._clip.push(bgr)

            # Tier-1's history.
            if self._resampled_stacks:
                kept = self._stacks.push(bgr, t)
                stack = self._stacks.stack() if kept else None
            elif not skipped:
                grey = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
                grey = cv2.resize(
                    grey, (self._stack_size, self._stack_size), interpolation=cv2.INTER_AREA
                )
                stack = self._stacks.push(grey)
            else:
                stack = None

        if not result.reached_tier1 or stack is None:
            return None
        if self._last_score_t is not None and t - self._last_score_t < self._score_stride - 1e-6:
            return None
        self._last_score_t = t
        # `person_count` is the heuristic's optional extra; the ONNX screener
        # accepts and ignores it. See `HeuristicScreener.score`.
        with timed(self._clock, "tier1"):
            return float(self._screener.score(stack, person_count=len(result.people)))

    # ── escalation ───────────────────────────────────────────────────────────

    def _escalate(self, verdict: Verdict, result: CascadeResult, *, at: datetime) -> None:
        if self._inflight is not None and not self._inflight.done():
            # The window has already been cleared, so this run is consumed;
            # the escalation in flight is the same occurrence, and FR-M03-18's
            # claim would suppress a second publish anyway.
            log.info("camera %s: escalation while Tier-2 is still running; folded", self.camera_id)
            return
        if (
            self._cooldown_s > 0
            and self._tier2_done_at is not None
            and time.monotonic() - self._tier2_done_at < self._current_cooldown()
        ):
            log.debug("camera %s: escalation inside the Tier-2 cooldown; skipped", self.camera_id)
            return
        clip = self._clip.snapshot()
        self._inflight = asyncio.create_task(
            self._classify_and_publish(verdict, clip, _union_box(result), at=at),
            name=f"tier2-{self.camera_id}",
        )

    async def _wait_for_clip(self):
        """The clip, once it has filled, or `None` after `_clip_wait_s`.

        **An escalation before the clip is full waits for it** rather than
        being raised `clip-not-full` at once. The frames keep coming while this
        task waits (it is not the frame loop), and whatever made Tier-1
        escalate is still in view a few seconds later: classifying it then
        names it, where raising it now names nothing. A camera that stays
        stalled past the wait is still raised, unclassified, as before.
        """
        deadline = time.monotonic() + self._clip_wait_s
        while time.monotonic() < deadline:
            await asyncio.sleep(0.1)
            clip = self._clip.snapshot()
            if clip is not None:
                log.info("camera %s: Tier-2's clip filled; classifying", self.camera_id)
                return clip
        return None

    def _current_cooldown(self) -> float:
        if self._hot:
            return min(self._cooldown_s, settings.TIER2_HOT_COOLDOWN_SECONDS)
        if self._calm:
            return max(self._cooldown_s, settings.TIER2_NORMAL_COOLDOWN_SECONDS)
        return self._cooldown_s

    async def _classify_and_publish(
        self,
        verdict: Verdict,
        clip: np.ndarray | None,
        bbox: tuple[float, float, float, float] | None,
        *,
        at: datetime,
    ) -> None:
        # FR-M03-17's "aggregator's anomaly confidence": the share of the
        # deciding window that Tier-1 called anomalous.
        anomaly = verdict.anomalous_in_window / max(verdict.considered, 1)

        # **Do not run Tier-2 for an event that will be thrown away.** On real
        # footage a busy camera escalates every few seconds, and FR-M03-18's
        # claim publishes one learned event per camera per correlation window.
        # Classifying the rest spent a 2-3 s CPU transformer pass per
        # escalation on answers nobody would see — measured live, it starved
        # the inferences that *would* be published into timing out. Shadow
        # mode and the replay tool still classify every escalation: they are
        # measuring, and the claim does not apply to them.
        if not self._shadow and self.publishes and await claim_active(self._redis, self.camera_id):
            log.debug(
                "camera %s: escalation inside the claim window; Tier-2 skipped", self.camera_id
            )
            return
        await self._announce_verifying(True)
        try:
            if clip is None:
                clip = await self._wait_for_clip()
            with correlation_scope() as correlation_id:
                try:
                    outcome = await self._tier2.classify(
                        clip,
                        fallback_confidence=anomaly,
                        fresh=self._clip.snapshot if clip is not None else None,
                        camera=self.camera_id,
                        # A camera whose last answer was a crime, or an unsure
                        # Normal, goes ahead of cameras that are quietly normal.
                        priority=1 if self._hot else 0,
                    )
                finally:
                    self._tier2_done_at = time.monotonic()
                    await self._announce_verifying(False)
                shown = surfaces(outcome.crime_class, outcome.confidence, outcome.unavailable)
                # A class the operator will see. An unclassified anomaly is shown
                # too (FR-M03-17) but names no crime, so it starts no D67 run.
                named = shown and outcome.crime_class is not CrimeClass.UNCLASSIFIED
                # Looked again sooner after a crime, and after a Normal the model
                # was unsure of: test6's shooting read Normal in a third of its
                # windows, and the 8 s rest after each let it go by (D71).
                self._hot = outcome.unavailable is None or (
                    outcome.unavailable == "normal"
                    and (outcome.model_confidence or 1.0) < settings.TIER2_UNSURE_NORMAL_BELOW
                )
                self._calm = (
                    outcome.unavailable == "normal"
                    and (outcome.model_confidence or 0.0) >= settings.TIER2_CONFIDENT_NORMAL_AT
                )
                sustained = self._note_answer(outcome.crime_class, at) if named else False
                self._counters.record_learned(
                    GatekeeperStage.TIER2, passed=outcome.unavailable is None
                )
                if self._on_outcome is not None:
                    self._on_outcome(verdict, outcome, at)
                modality = f"tier1:{self._screener.impl_name}+tier2:{self._tier2.impl_name}"
                if outcome.label:
                    # D61: the model's own label, so a `Fighting` incident from
                    # the merged `Fight/Assault` output says so.
                    modality += f":label={outcome.label}"
                if outcome.unavailable:
                    modality += f":unavailable={outcome.unavailable}"

                if outcome.unavailable == "normal":
                    # **The model looked and said nothing criminal is happening.**
                    # Not an incident at all: written as LOW rows, these were the
                    # bulk of the 1,800 nobody was ever shown. It is still counted
                    # (the TIER2 funnel row above: in, not passed).
                    return
                if self._shadow:
                    await self._record_shadow(outcome, at=at, correlation_id=correlation_id)
                    return
                if not self.publishes:
                    log.info(
                        "camera %s: learned path would raise %s %.2f — not published, Tier-1 "
                        "is the %s screener (LEARNED_PATH_PUBLISH=%s)",
                        self.camera_id,
                        outcome.crime_class.value,
                        outcome.confidence,
                        self._screener.impl_name,
                        self._publish_mode,
                    )
                    return
                await publish_model_event(
                    self._redis,
                    camera_id=self.camera_id,
                    crime_class=outcome.crime_class,
                    confidence=outcome.confidence,
                    detected_at=at,
                    onset=verdict.onset,
                    bbox=bbox,
                    modality=modality,
                    correlation_id=correlation_id,
                    # Only what someone will be shown claims the camera (D66):
                    # an unsure or low answer is logged, and the next
                    # escalation is still classified.
                    claim=shown,
                    high=named and is_high(outcome.confidence, sustained=sustained),
                    sustained=sustained,
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            # Same rule as the frame loop: one failed escalation must not take
            # the camera with it.
            log.exception("camera %s: escalation failed", self.camera_id)

    def _note_answer(self, crime_class: CrimeClass, at: datetime) -> bool:
        """D67: whether this answer completes a run of crime answers.

        **Any crime, not the same one (D71).** On the robbery clip the model's
        answers alternated Robbery and Fight/Assault, so a same-class run never
        formed and the robbery never reached HIGH. Two crime answers at the MEDIUM
        threshold inside the window are repeated evidence that something is
        happening; the alert names what this answer says.
        """
        count = 1
        if self._streak is not None:
            _, last_count, last_at = self._streak
            within = (at - last_at).total_seconds() <= settings.PRIORITY_SUSTAINED_WINDOW_SECONDS
            if within:
                count = last_count + 1
        self._streak = (crime_class, count, at)
        return count >= settings.PRIORITY_SUSTAINED_ANSWERS

    async def _announce_verifying(self, verifying: bool) -> None:
        if self._on_verifying is None:
            return
        try:
            await self._on_verifying(self.camera_id, verifying)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.warning("camera %s: could not announce verification state", self.camera_id)

    async def _record_shadow(self, outcome: Tier2Outcome, *, at: datetime, correlation_id) -> None:
        log.info(
            "[shadow] camera %s would raise %s %.2f",
            self.camera_id,
            outcome.crime_class.value,
            outcome.confidence,
        )
        if self._session_factory is None:
            return
        try:
            async with self._session_factory() as db:
                await record_shadow_alert(
                    db,
                    camera_id=self.camera_id,
                    crime_class=outcome.crime_class.value,
                    source="MODEL",
                    confidence=outcome.confidence,
                    detected_at=at,
                    config_label=self._shadow_label,
                    correlation_id=correlation_id,
                )
        except Exception:
            log.exception("camera %s: could not record a shadow alert", self.camera_id)

    async def stop(self) -> None:
        if self._inflight is not None:
            self._inflight.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._inflight
            self._inflight = None


def _union_box(result: CascadeResult) -> tuple[float, float, float, float] | None:
    """The smallest normalised box holding every person on the trigger frame.

    FR-M03-07 asks for a `bbox`, and FR-M05-02's keyframes draw it. Tier-2
    classifies the whole clip rather than a person, so the honest box is the
    region the people occupied — a fight is between people, not inside one.
    """
    if not result.people:
        return None
    boxes = [p.box for p in result.people]
    return (
        min(b.x1 for b in boxes),
        min(b.y1 for b in boxes),
        max(b.x2 for b in boxes),
        max(b.y2 for b in boxes),
    )


__all__ = ["PUBLISH_MODES", "LearnedPath", "Tier2Budget", "Tier2Outcome"]
