"""AI pipeline configuration — FR-M13-05, closing drift item **D39**.

**The problem this solves.** Gatekeeper thresholds were read from `settings` at
the moment a `Gatekeeper` was constructed, so changing one meant editing an
environment variable and restarting the pipeline — on a system whose whole
premise is that it keeps watching. FR-M13-05 requires these to apply **without a
service restart, within 5 seconds**, and FR-M03-05 says the same of the
aggregator's K and N in as many words: *"runtime-configurable via M13"*.

**One row, and the database enforces it.** A `CHECK (config_id = 1)` is cruder
than an application-level guard and strictly better: two rows here would mean
two pipelines disagreeing about what a threshold is, with no way to tell which
one an operator was looking at when they complained.

**Typed columns, not a key-value bag.** A `settings(key, value)` table would
accept `motion_min_ratio = 'banana'` and fail at 3 a.m. inside a frame loop.
Columns give range checks at the boundary, a schema that is the contract, and a
migration when the contract changes.

**Not every field has a consumer yet, and that is deliberate.** The gatekeeper
thresholds take effect today. Tier-1 confidence, the aggregator window, the
weapon rate, the low-light toggle and the Re-ID pair are stored and served but
reach nothing, because the components that read them are Phase 5 (tasks 5.4,
5.5, 5.9, 5.10). They are here so those tasks wire into an existing surface
rather than bolting configuration on afterwards — which is how `settings` came
to hold live thresholds in the first place. `AIConfig.live_fields()` names the
live set, so a caller never has to guess, and the admin surface can mark the
rest as pending rather than implying they do something.

**`frame_skip` is deliberately absent.** FR-M13-05 lists frame-skip stride, and
it already exists as `cameras.frame_skip` — **per camera**, which is the more
useful granularity: a busy gate and a quiet corridor do not want the same
stride. Duplicating it here would create two sources of truth for one number.
What was missing was not storage but *hot reload*, and the runner now applies a
changed `cameras.frame_skip` on the same `config:pipeline` message as everything
else.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, Integer, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base

#: The only legal primary key. Named rather than inlined so the migration, the
#: model and the loader cannot drift apart on what "the row" means.
SINGLETON_ID = 1


class AIConfig(Base):
    """The live AI pipeline configuration. Exactly one row, id 1."""

    __tablename__ = "ai_config"

    config_id: Mapped[int] = mapped_column(Integer, primary_key=True, default=SINGLETON_ID)

    # ── gatekeeper: these reach a running pipeline today ──────────────────────

    #: Bouncer 1. Below this fraction of changed pixels the frame is "still" and
    #: is dropped. Raising it quiets a camera pointed at a tree; raising it too
    #: far drops people walking at the far end of a corridor.
    motion_min_ratio: Mapped[float] = mapped_column(Float, default=0.02, nullable=False)
    #: Above this the whole frame changed — a light switch, auto-exposure, rain
    #: on the lens — which is not motion worth passing on.
    motion_max_ratio: Mapped[float] = mapped_column(Float, default=0.60, nullable=False)
    #: Bouncer 2, YOLOv8n person confidence. FR-M03-13 biases every gate towards
    #: recall, which is why this sits well below a typical 0.5.
    person_conf_threshold: Mapped[float] = mapped_column(Float, default=0.25, nullable=False)
    #: Bouncer 3, optical-flow chaos. Gates Tier-1 only — a calm person in a
    #: restricted zone still raises an Intrusion.
    chaos_threshold: Mapped[float] = mapped_column(Float, default=0.08, nullable=False)

    # ── stored, and inert until the components that read them exist ───────────

    #: Task 5.4. Tier-1's own score threshold, distinct from the gatekeeper's.
    #:
    #: **0.23 — Tier-1 v4's calibrated operating point**, from its
    #: `preprocessing.json`: the highest threshold keeping 95 % of reachable
    #: CCTV-validation events with K=3 of N=5 (FR-M03-13). It was 0.50, a
    #: placeholder from before any model existed (migration 024 moved it to v3's
    #: 0.10), and migration 029 moved v3's 0.10 to v4's 0.23.
    tier1_confidence: Mapped[float] = mapped_column(Float, default=0.23, nullable=False)
    #: Task 5.5, FR-M03-05: escalate to Tier-2 when K of the last N sampled
    #: frames are anomalous, over a 15-second per-camera window.
    #:
    #: **3 and 5, where FR-M03-05 says 8 and 10 — measured, not preferred, and
    #: recorded as drift item D59.** The requirement's defaults cannot be
    #: reached inside the window it specifies: `gatekeeper_metrics` puts the
    #: median camera at 114 frames per 5-minute bucket into Tier-1, which is
    #: **~6 samples per 15 seconds**, so N=10 never fills and K=8 is
    #: unreachable. Only the busiest cameras (~16 per window) could satisfy it.
    #: "Correcting" these to 8/10 would satisfy the SRS on paper and stop
    #: Tier-2 escalating on every ordinary camera.
    aggregator_k: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    aggregator_n: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    #: Task 5.9a, FR-M03-09: the weapon sub-detector runs on **one in this many
    #: Bouncer-2 passes** (default 3). Was `weapon_detector_fps`, a rate in
    #: frames per second the requirement never used — "1 in 3 B2 passes" is a
    #: duty cycle over frames that contain people, which a per-second rate
    #: cannot express. Migration 025, drift D64.
    weapon_detector_stride: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    #: FR-M03-01, task 5.12: CLAHE + gamma on dark frames, before MOG2. **On by
    #: default** (migration 026) — the enhancer acts only below the luminance
    #: threshold, so this is an administrator's override, not an opt-in.
    low_light_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    #: Task 5.10. Cosine similarity above which two appearance embeddings are
    #: taken to be the same person. Appearance only — never biometric.
    reid_similarity_threshold: Mapped[float] = mapped_column(Float, default=0.75, nullable=False)
    #: One embedding per track per this many seconds, to bound CPU (IDEA §7).
    reid_embedding_interval_seconds: Mapped[float] = mapped_column(
        Float, default=2.0, nullable=False
    )

    # ── assistant locality — FR-M12-12/13, drift item D21 ─────────────────────
    #
    # **Not part of FR-M13-05's list, and kept here anyway.** That list names
    # the gatekeeper and model knobs; this is where the assistant *generates*.
    # It lives on the same singleton because there is one AI configuration and
    # one admin page for it, and a second table holding a single boolean would
    # be a second place to look with nothing else in it.

    #: FR-M12-13's switch. **Off unless an admin turned it on**, in connected
    #: mode as well as partitioned — FR-M12-12 is explicit that reaching a cloud
    #: model is not a reason to use one.
    cloud_generation_enabled: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )

    # ── provenance ────────────────────────────────────────────────────────────

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    #: Who last changed it. Nullable because the seeded default row has no
    #: author — nobody chose it, it is what the code shipped with.
    updated_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)

    __table_args__ = (
        CheckConstraint(f"config_id = {SINGLETON_ID}", name="ck_ai_config_singleton"),
        # Ranges the API also enforces. Duplicated on purpose: the API is not the
        # only writer — a migration, a fixture or a psql session can reach this
        # table, and a threshold of 40.0 would silently stop a bouncer passing
        # anything at all.
        CheckConstraint(
            "motion_min_ratio >= 0 AND motion_min_ratio < motion_max_ratio "
            "AND motion_max_ratio <= 1",
            name="ck_ai_config_motion_ratios",
        ),
        CheckConstraint(
            "person_conf_threshold > 0 AND person_conf_threshold <= 1",
            name="ck_ai_config_person_conf",
        ),
        CheckConstraint("chaos_threshold >= 0 AND chaos_threshold <= 1", name="ck_ai_config_chaos"),
        CheckConstraint(
            "tier1_confidence >= 0 AND tier1_confidence <= 1", name="ck_ai_config_tier1"
        ),
        # K of N is meaningless when K exceeds N, and a K of 0 escalates on
        # nothing at all.
        CheckConstraint(
            "aggregator_k >= 1 AND aggregator_n >= 1 AND aggregator_k <= aggregator_n",
            name="ck_ai_config_k_of_n",
        ),
        CheckConstraint("weapon_detector_stride >= 1", name="ck_ai_config_weapon_stride"),
        CheckConstraint(
            "reid_similarity_threshold >= 0 AND reid_similarity_threshold <= 1",
            name="ck_ai_config_reid_similarity",
        ),
        CheckConstraint("reid_embedding_interval_seconds > 0", name="ck_ai_config_reid_interval"),
    )

    @staticmethod
    def live_fields() -> frozenset[str]:
        """Fields a change to which reaches a running pipeline right now.

        **Deliberately not called `applied_today`,** which is what the response
        schema calls the same list. `AIConfigOut` is built with
        `from_attributes=True`, so a field whose name matches an attribute on
        this class is populated *from that attribute* — and a method is not a
        list. It served the bound function to Pydantic and 500'd the endpoint.

        Everything else on this row is stored and served but reaches nothing
        until its Phase 5 component exists. Exposed so the admin surface can say
        which is which instead of implying every control does something.
        """
        return frozenset(
            {
                "motion_min_ratio",
                "motion_max_ratio",
                "person_conf_threshold",
                "chaos_threshold",
                # Task 5.12 — the enhancer reads it on the next frame.
                "low_light_enabled",
                # Tasks 5.4/5.5 — the learned path reads these per sample.
                "tier1_confidence",
                "aggregator_k",
                "aggregator_n",
                # Task 5.9a — the weapon branch reads it per Bouncer-2 pass.
                "weapon_detector_stride",
            }
        )


def default_row() -> dict[str, object]:
    """The seeded row, as a plain mapping.

    Used by the migration and by any test that needs a known starting point.
    Values match `app/core/config.py`'s defaults, so closing D39 changes where a
    threshold is read from and **not what it is** — a migration that also
    retuned the gatekeeper would make every before/after measurement useless.
    """
    return {
        "config_id": SINGLETON_ID,
        "motion_min_ratio": 0.02,
        "motion_max_ratio": 0.60,
        "person_conf_threshold": 0.25,
        "chaos_threshold": 0.08,
        "tier1_confidence": 0.23,
        "aggregator_k": 3,
        "aggregator_n": 5,
        "weapon_detector_stride": 3,
        "low_light_enabled": True,
        "reid_similarity_threshold": 0.75,
        "reid_embedding_interval_seconds": 2.0,
        "cloud_generation_enabled": False,
    }


__all__ = ["SINGLETON_ID", "AIConfig", "default_row"]
