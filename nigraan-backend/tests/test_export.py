"""The active-learning export — FR-M10-09/09a/09b, task 5.11, closing **D22**.

Two of these are structural, and they are the ones that matter. FR-M10-09
prohibits exporting dismissals alone and FR-M10-09a prohibits touching the
unblurred originals; both are the kind of rule that a future contributor breaks
by accident while solving a real problem, so neither is left to convention.
"""

from __future__ import annotations

import ast
import json
import pathlib
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.export.service import (
    KEEP_DAYS,
    NEGATIVE,
    POSITIVE,
    VERIFICATION,
    BiasedExportError,
    bias_guard,
    build_export,
    prune,
    total_bytes,
)

NOW = datetime(2026, 9, 18, 3, 0, tzinfo=timezone.utc)
SOURCE = pathlib.Path("app/export/service.py")


@pytest.fixture
def session_factory(requires_stack):
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.config import settings

    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


# ── FR-M10-09: dismissals alone are prohibited ────────────────────────────────


def test_an_export_of_only_dismissals_is_refused():
    """**The bias the requirement names, made impossible rather than
    discouraged.**

    Dismissals are abundant, arrive continuously and cost nobody any effort, so
    an export built the easy way is almost entirely negatives. Train on that and
    the model learns to say "nothing happened" — which scores well on every
    metric except the one the system exists for.
    """
    with pytest.raises(BiasedExportError, match="dismissals alone|prohibits"):
        bias_guard({NEGATIVE: 134, POSITIVE: 0, VERIFICATION: 0})


def test_a_single_positive_is_enough_to_permit_the_export():
    """The rule is about *direction*, not balance. A skewed export is a dataset
    problem for whoever trains on it; an all-negative one is a trap."""
    bias_guard({NEGATIVE: 134, POSITIVE: 1, VERIFICATION: 0})
    bias_guard({NEGATIVE: 134, POSITIVE: 0, VERIFICATION: 1})


def test_an_empty_export_is_not_a_biased_one():
    """Nothing to export is harmless; refusing it would turn a quiet week into
    a failing nightly job."""
    bias_guard({NEGATIVE: 0, POSITIVE: 0, VERIFICATION: 0})


def test_the_guard_runs_before_anything_is_written():
    """**A half-written biased export on disk is a dataset somebody will find
    and use.** Asserted against the source order rather than by behaviour,
    because the behaviour is "a file does not exist", which is also what a
    crash produces.
    """
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    build = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "build_export"
    )

    guard = [
        n.lineno
        for n in ast.walk(build)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "bias_guard"
    ]
    writes = [
        n.lineno
        for n in ast.walk(build)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and n.func.attr in {"write_text", "mkdir"}
    ]

    assert guard, "build_export must call the bias guard"
    assert writes, "build_export must write something"
    assert max(guard) < min(writes), (
        f"the guard runs at line {max(guard)} and the first write at {min(writes)}"
    )


# ── FR-M10-09a: blurred copies only ───────────────────────────────────────────


def test_the_export_cannot_read_an_unblurred_original():
    """**The privacy rule, asserted against the code.**

    The requirement states the failure better than a comment could: a nightly
    job pulling originals builds an indefinitely-retained unblurred archive
    that silently defeats the 30-day retention on originals, created by a
    background task nobody watches. So the column name may not appear at all.
    """
    source = SOURCE.read_text(encoding="utf-8")
    offenders = [
        line
        for line in source.splitlines()
        if "original_clip_url" in line or "original_keyframe_urls" in line
    ]
    assert not offenders, f"the export must never read an original: {offenders}"


def test_every_sample_carries_the_blurred_url_field():
    from app.export.service import Sample

    sample = Sample(
        source=NEGATIVE,
        incident_id=uuid.uuid4(),
        camera_id=uuid.uuid4(),
        at=NOW,
        label="ANIMAL_VEHICLE",
        clip_url="evidence/abc/clip.mp4",
    )
    row = sample.as_row()
    assert row["clip_url"].startswith("evidence/"), "the public prefix, not `restricted/`"


# ── FR-M10-09b: bounded retention and a reportable size ───────────────────────


def test_exports_older_than_the_retention_are_removed(tmp_path):
    for day in ("2026-01-01", "2026-09-01", "2026-09-18"):
        (tmp_path / day).mkdir()
    removed = prune(tmp_path, now=NOW)
    assert "2026-01-01" in removed
    assert (tmp_path / "2026-09-18").exists()


def test_the_retention_is_the_documented_default():
    assert KEEP_DAYS == 180


def test_a_stray_directory_is_not_mistaken_for_an_export(tmp_path):
    (tmp_path / "scratch").mkdir()
    prune(tmp_path, now=NOW)
    assert (tmp_path / "scratch").exists()


def test_the_total_size_is_reportable(tmp_path):
    """FR-M10-09b: *"its total size SHALL be reported in the M13 status page"*.
    An unbounded nightly writer on the database's disk is a slow-motion
    outage."""
    assert total_bytes(tmp_path) == 0
    day = tmp_path / "2026-09-18"
    day.mkdir()
    (day / "samples.jsonl").write_text("x" * 500, encoding="utf-8")
    assert total_bytes(tmp_path) == 500


# ── against the estate's own data ─────────────────────────────────────────────


async def test_an_export_of_the_real_estate_has_all_three_sources(session_factory, tmp_path):
    """The live database holds dismissals, missed detections and guard
    outcomes in both directions — so a real export must pass the guard.

    **Today, not `NOW`.** The estate's history is written relative to the day
    it is reset (`make demo-reset`, ninety days back from then), so a window
    ending at this module's fixed date stops covering it a week later."""
    async with session_factory() as session:
        result = await build_export(
            session, root=tmp_path, now=datetime.now(timezone.utc), days=3650
        )

    assert result.counts[NEGATIVE] > 0, "dismissals"
    assert result.counts[POSITIVE] > 0, "missed detections — the scarce source"
    assert result.counts[VERIFICATION] > 0, "guard outcomes"
    assert result.total == sum(result.counts.values())


async def test_the_manifest_says_what_is_in_the_export(session_factory, tmp_path):
    """*"What is in this export?"* must be answerable without reading a million
    JSONL lines."""
    async with session_factory() as session:
        result = await build_export(session, root=tmp_path, now=NOW, days=3650)

    manifest = json.loads((result.directory / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["counts"] == result.counts
    assert manifest["blurred_only"] is True


async def test_no_exported_row_points_at_a_restricted_object(session_factory, tmp_path):
    """**FR-M10-09a checked against the output, not only the source.** The AST
    test proves the column is never read; this proves nothing `restricted/`
    reached the file by another route."""
    async with session_factory() as session:
        result = await build_export(session, root=tmp_path, now=NOW, days=3650)

    body = (result.directory / "samples.jsonl").read_text(encoding="utf-8")
    assert "restricted/" not in body, "an unblurred object reached the export"


async def test_a_narrow_window_still_produces_a_valid_export(session_factory, tmp_path):
    """A window with nothing in it must not fail — a quiet week is not an
    error, and the guard treats empty as harmless rather than biased."""
    async with session_factory() as session:
        result = await build_export(session, root=tmp_path, now=NOW - timedelta(days=3000), days=1)
    assert result.total == 0
    assert (result.directory / "manifest.json").exists()
