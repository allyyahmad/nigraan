"""Reading `ai_config` into the running pipeline — FR-M13-05, closing **D39**.

The API owns the table; this is the pipeline's side of the seam. It reads the
row and hands back an **immutable snapshot** rather than the ORM instance:

- An `AIConfig` loaded in one session and held by the runner for hours is a
  detached instance, and touching an unloaded attribute on one raises inside a
  frame loop rather than at the point of the mistake.
- The runner keeps its copy across reloads and compares against it. A mutable
  object shared with whatever loaded it makes "did this change?" unanswerable.

**A missing row is not an error.** `get()` falls back to the shipped defaults and
logs it. The alternative is a pipeline that refuses to start because a migration
has not run yet, on a system whose entire job is to keep watching — and the
defaults are the same numbers `app/core/config.py` has always used, so falling
back changes nothing about how the cascade behaves.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai_config import SINGLETON_ID, AIConfig

log = logging.getLogger(__name__)


#: Which version of `ai_config` the running pipeline has applied, and when:
#: `{"version": <the row's updated_at>, "at": <when it was applied>}`. Read by
#: `GET /admin/ai-config` so the page can say a change has taken effect rather
#: than only that it was saved (F2 scene 6).
APPLIED_KEY = "pipeline:ai_config_applied"


async def acknowledge(redis, session) -> None:
    """Record that the pipeline now runs the stored configuration."""
    version = await session.scalar(
        select(AIConfig.updated_at).where(AIConfig.config_id == SINGLETON_ID)
    )
    await redis.set(
        APPLIED_KEY,
        json.dumps(
            {
                "version": version.isoformat() if version else None,
                "at": datetime.now(timezone.utc).isoformat(),
            }
        ),
    )


@dataclass(frozen=True, slots=True)
class AIConfigSnapshot:
    """One read of `ai_config`, safe to hold and to compare."""

    motion_min_ratio: float
    motion_max_ratio: float
    person_conf_threshold: float
    chaos_threshold: float
    tier1_confidence: float
    aggregator_k: int
    aggregator_n: int
    weapon_detector_stride: int
    low_light_enabled: bool
    reid_similarity_threshold: float
    reid_embedding_interval_seconds: float

    @classmethod
    def defaults(cls) -> AIConfigSnapshot:
        """What the code ships with — identical to `app/core/config.py`."""
        from app.models.ai_config import default_row

        # **Filtered to this dataclass's own fields, not just minus the key.**
        # `ai_config` is one row shared by the pipeline and the assistant, and
        # it grew `cloud_generation_enabled` for FR-M12-12 — a setting the
        # cascade has no business knowing. Splatting the whole row raised
        # `TypeError` on every pipeline start the moment that column existed.
        # Naming what the snapshot wants makes the next such addition a no-op
        # here rather than an outage.
        mine = set(cls.__dataclass_fields__)
        return cls(**{k: v for k, v in default_row().items() if k in mine})  # type: ignore[arg-type]

    @classmethod
    def of(cls, row: AIConfig) -> AIConfigSnapshot:
        return cls(
            motion_min_ratio=row.motion_min_ratio,
            motion_max_ratio=row.motion_max_ratio,
            person_conf_threshold=row.person_conf_threshold,
            chaos_threshold=row.chaos_threshold,
            tier1_confidence=row.tier1_confidence,
            aggregator_k=row.aggregator_k,
            aggregator_n=row.aggregator_n,
            weapon_detector_stride=row.weapon_detector_stride,
            low_light_enabled=row.low_light_enabled,
            reid_similarity_threshold=row.reid_similarity_threshold,
            reid_embedding_interval_seconds=row.reid_embedding_interval_seconds,
        )

    @property
    def gatekeeper(self) -> dict[str, float | bool]:
        """What `Gatekeeper.retune` applies — the four gate thresholds and the
        low-light toggle (FR-M03-01, task 5.12) — ready to splat into it."""
        return {
            "motion_min_ratio": self.motion_min_ratio,
            "motion_max_ratio": self.motion_max_ratio,
            "person_conf_threshold": self.person_conf_threshold,
            "chaos_threshold": self.chaos_threshold,
            "low_light_enabled": self.low_light_enabled,
        }


async def load_ai_config(session: AsyncSession) -> AIConfigSnapshot:
    """Read the single row, or fall back to the shipped defaults.

    **Neither a missing row nor a missing table is fatal**, and the second case
    is the one that actually happens: during a deploy the pipeline container can
    start before `alembic upgrade` has run, and an exception here becomes a
    crash loop on a service whose whole job is to keep watching. Found exactly
    that way — the first `docker compose up` after this table was added left the
    pipeline restarting with `UndefinedTableError` while every other service was
    healthy.

    The fallback costs nothing: the defaults are the same numbers
    `app/core/config.py` has always used, so a pipeline running on them behaves
    exactly as it did before this table existed. The next `config:pipeline`
    message re-reads and picks up the real row.
    """
    try:
        # **A SAVEPOINT, not a plain rollback.** The statement poisons the
        # transaction either way and something has to undo it — but
        # `session.rollback()` expires *every* object in the session, including
        # rows the caller loaded before calling this. The first version did
        # exactly that and detached the runner's `cameras` list underneath it:
        # `load_cameras` succeeded, this failed, and `camera.frame_skip` two
        # lines later raised `DetachedInstanceError`. A savepoint unwinds only
        # this query. Same reasoning as the notification outbox's duplicate
        # handling.
        async with session.begin_nested():
            row = (
                await session.execute(select(AIConfig).where(AIConfig.config_id == SINGLETON_ID))
            ).scalar_one_or_none()
    except SQLAlchemyError as err:
        log.warning(
            "could not read ai_config (%s); using the shipped defaults. "
            "If this is UndefinedTable, migration 012 has not run yet",
            type(err).__name__,
        )
        return AIConfigSnapshot.defaults()

    if row is None:
        log.warning(
            "no ai_config row; using the shipped defaults. Migration 012 seeds it — "
            "this means it has not run, not that the pipeline is misconfigured"
        )
        return AIConfigSnapshot.defaults()
    return AIConfigSnapshot.of(row)


__all__ = ["AIConfigSnapshot", "load_ai_config"]
