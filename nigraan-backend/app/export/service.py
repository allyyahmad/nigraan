"""The active-learning export — FR-M10-09/09a/09b, task 5.11, closing **D22**.

**There was no export module at all.** The 2026-09-16 audit found FR-M10-09,
09a and 09b with no code, no partial implementation, and nothing on the API
surface pointing at the absence. `SCOPE_v2.md` §9 meanwhile asserted that
"every exported clip is a blurred copy" — of an export nobody had built.

Three requirements, and each forbids a different plausible shortcut.

**FR-M10-09 — three label sources, and dismissals alone are prohibited:**

> Exporting dismissals alone is prohibited, as it **biases the resulting model
> toward precision and away from recall**.

This is the one worth making structural. Dismissals are abundant — 134 here
against 65 missed detections — arrive continuously, and need no extra work from
anybody, so an export built the easy way is *almost entirely negatives*. Train
on that and the model learns to say "nothing happened", which scores well on
every metric except the one the system exists for. `build_export` **refuses**
rather than warning: `bias_guard` raises, and a test walks the call to prove it
cannot be bypassed.

**FR-M10-09a — blurred copies, never originals**, and the requirement states
the failure it prevents better than a comment could:

> A nightly job pulling originals would build an indefinitely-retained
> unblurred archive that silently defeats the 30-day retention policy on
> originals — the export would become the largest privacy exposure in the
> system, created by a background task nobody watches.

So this module reads only the public blurred column, and a test walks its
AST to prove the restricted one is never referenced — by name, so the check
cannot be satisfied by an alias.

**FR-M10-09b — 180 days, bounded, and its size reported**, for the reason
FR-M13-08 gives about backups: an unbounded nightly writer on the database's
disk is a slow-motion outage.
"""

from __future__ import annotations

import json
import logging
import shutil
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.evidence import EvidenceRecord
from app.models.incident import Incident
from app.models.metrics import MissedDetection

log = logging.getLogger(__name__)

#: FR-M10-09b. Longer than the 30 days originals get, and deliberately so:
#: these are blurred copies, and a training set that expires mid-experiment is
#: worse than useless. Bounded all the same.
KEEP_DAYS = 180

#: The three label sources FR-M10-09 names. Written out rather than inferred so
#: that "which sources does this export contain?" is answered by a constant and
#: not by reading a query.
NEGATIVE = "dismissal"
POSITIVE = "missed_detection"
VERIFICATION = "guard_outcome"
SOURCES = (NEGATIVE, POSITIVE, VERIFICATION)


class BiasedExportError(RuntimeError):
    """Raised when an export would contain only negatives — FR-M10-09."""


@dataclass(slots=True)
class Sample:
    """One labelled clip, ready for retraining."""

    source: str
    incident_id: uuid.UUID | None
    camera_id: uuid.UUID | None
    at: datetime
    label: str
    #: **Always the blurred public copy.** FR-M10-09a; see the module note.
    clip_url: str | None

    def as_row(self) -> dict:
        return {
            "source": self.source,
            "incident_id": str(self.incident_id) if self.incident_id else None,
            "camera_id": str(self.camera_id) if self.camera_id else None,
            "at": self.at.isoformat(),
            "label": self.label,
            "clip_url": self.clip_url,
        }


@dataclass(slots=True)
class ExportResult:
    directory: Path
    counts: dict[str, int] = field(default_factory=dict)
    bytes_written: int = 0
    pruned: list[str] = field(default_factory=list)

    @property
    def total(self) -> int:
        return sum(self.counts.values())


def bias_guard(counts: dict[str, int]) -> None:
    """FR-M10-09's prohibition, enforced rather than advised.

    **Refuses, and does not merely warn.** A warning in a nightly job's log is
    a warning nobody reads, and the resulting model is wrong in a direction
    that looks like success: fewer alerts, higher precision, and a system that
    has quietly learned to miss crimes.

    A run with nothing in it at all is not biased — it is empty, which is a
    different and harmless thing.
    """
    if not any(counts.values()):
        return
    if counts.get(NEGATIVE, 0) and not (counts.get(POSITIVE, 0) or counts.get(VERIFICATION, 0)):
        raise BiasedExportError(
            f"export would contain {counts[NEGATIVE]} dismissals and no positives or "
            "verifications; FR-M10-09 prohibits exporting dismissals alone because it "
            "biases the model toward precision and away from recall"
        )


async def collect_dismissals(db: AsyncSession, since: datetime, until: datetime) -> list[Sample]:
    """Negatives: incidents an operator judged not to be a crime.

    **Both ends of the window.** The first version bounded only `since`, so
    `now` named the output directory and nothing else — asking for one day
    in 2018 exported the entire estate. A test asked for an empty window and
    got 243 samples.
    """
    rows = (
        await db.execute(
            select(Incident, EvidenceRecord.clip_url)
            .join(EvidenceRecord, EvidenceRecord.incident_id == Incident.incident_id, isouter=True)
            .where(
                Incident.dismissal_reason.is_not(None),
                Incident.detection_time >= since,
                Incident.detection_time <= until,
            )
        )
    ).all()
    return [
        Sample(
            source=NEGATIVE,
            incident_id=incident.incident_id,
            camera_id=incident.camera_id,
            at=incident.detection_time,
            label=incident.dismissal_reason.value,
            clip_url=clip_url,
        )
        for incident, clip_url in rows
    ]


async def collect_missed(db: AsyncSession, since: datetime, until: datetime) -> list[Sample]:
    """Positives: what the system failed to raise and a human reported.

    **The scarcest and most valuable source.** Every one costs an operator the
    effort of reporting something the system did not show them, which is why
    FR-M10-09 will not let the export proceed without them.
    """
    rows = (
        (
            await db.execute(
                select(MissedDetection).where(
                    MissedDetection.event_ts >= since, MissedDetection.event_ts <= until
                )
            )
        )
        .scalars()
        .all()
    )
    return [
        Sample(
            source=POSITIVE,
            incident_id=None,
            camera_id=row.camera_id,
            at=row.event_ts,
            label=row.crime_class.value if row.crime_class else "UNCLASSIFIED",
            clip_url=row.clip_url,
        )
        for row in rows
    ]


async def collect_outcomes(db: AsyncSession, since: datetime, until: datetime) -> list[Sample]:
    """Verification: what a guard found when they arrived.

    Labels **both** directions — `REAL_INCIDENT` confirms a true positive,
    `NOTHING_FOUND` a false one — which is why FR-M10-09 counts this as its own
    source rather than folding it into the other two.
    """
    rows = (
        await db.execute(
            select(Incident, EvidenceRecord.clip_url)
            .join(EvidenceRecord, EvidenceRecord.incident_id == Incident.incident_id, isouter=True)
            .where(
                Incident.guard_outcome.is_not(None),
                Incident.detection_time >= since,
                Incident.detection_time <= until,
            )
        )
    ).all()
    return [
        Sample(
            source=VERIFICATION,
            incident_id=incident.incident_id,
            camera_id=incident.camera_id,
            at=incident.detection_time,
            label=incident.guard_outcome.value,
            clip_url=clip_url,
        )
        for incident, clip_url in rows
    ]


async def build_export(
    db: AsyncSession, *, root: Path | None = None, now: datetime | None = None, days: int = 30
) -> ExportResult:
    """Assemble one export. Raises `BiasedExportError` rather than skewing.

    Writes JSONL — one sample per line, appendable and streamable — beside a
    `manifest.json` recording the counts, so "what is in this export?" is
    answerable without reading a million lines.
    """
    moment = now or datetime.now(timezone.utc)
    since = moment - timedelta(days=days)
    base = Path(root or settings.EXPORT_ROOT) / moment.strftime("%Y-%m-%d")

    samples = (
        await collect_dismissals(db, since, moment)
        + await collect_missed(db, since, moment)
        + await collect_outcomes(db, since, moment)
    )
    counts = {source: sum(1 for s in samples if s.source == source) for source in SOURCES}

    # **Before anything is written.** A half-written biased export on disk is a
    # dataset somebody will find and use.
    bias_guard(counts)

    base.mkdir(parents=True, exist_ok=True)
    lines = "\n".join(json.dumps(s.as_row()) for s in samples)
    target = base / "samples.jsonl"
    target.write_text(lines + ("\n" if lines else ""), encoding="utf-8")
    (base / "manifest.json").write_text(
        json.dumps(
            {
                "generated_at": moment.isoformat(),
                "window_days": days,
                "counts": counts,
                "total": len(samples),
                "blurred_only": True,
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    result = ExportResult(directory=base, counts=counts)
    result.bytes_written = sum(f.stat().st_size for f in base.iterdir() if f.is_file())
    result.pruned = prune(Path(root or settings.EXPORT_ROOT), now=moment)
    log.info("active-learning export: %s, %d bytes", counts, result.bytes_written)
    return result


def prune(root: Path, *, now: datetime | None = None, keep_days: int = KEEP_DAYS) -> list[str]:
    """FR-M10-09b's bounded retention."""
    moment = now or datetime.now(timezone.utc)
    if not root.exists():
        return []
    cutoff = (moment - timedelta(days=keep_days)).strftime("%Y-%m-%d")
    removed = []
    for path in sorted(root.iterdir()):
        if not path.is_dir() or not _is_stamp(path.name):
            continue
        if path.name < cutoff:
            shutil.rmtree(path, ignore_errors=True)
            removed.append(path.name)
    return removed


def total_bytes(root: Path | None = None) -> int:
    """FR-M10-09b: *"its total size SHALL be reported in the M13 status page"*."""
    base = Path(root or settings.EXPORT_ROOT)
    if not base.exists():
        return 0
    return sum(f.stat().st_size for f in base.rglob("*") if f.is_file())


def _is_stamp(name: str) -> bool:
    try:
        datetime.strptime(name, "%Y-%m-%d")  # noqa: DTZ007 — a date, not a moment
    except ValueError:
        return False
    return True


__all__ = [
    "KEEP_DAYS",
    "NEGATIVE",
    "POSITIVE",
    "SOURCES",
    "VERIFICATION",
    "BiasedExportError",
    "ExportResult",
    "Sample",
    "bias_guard",
    "build_export",
    "prune",
    "total_bytes",
]
