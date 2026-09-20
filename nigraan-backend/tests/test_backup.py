"""The nightly backup and its retention — FR-M13-08 and FR-M13-08a, task 6.7.

These cover the parts that can be asserted without a database: the redactor,
the retention arithmetic, and the mirror's two-way sync. The parts that *need*
one — `pg_dump`, `pg_restore`, decoding a restored clip — are the restore drill,
which is run against the live stack rather than mocked, because a mocked
`pg_restore` tests the mock.

**The retention tests drive a whole simulated year** rather than asserting on
three hand-placed directories. FR-M13-08's "7 daily and 4 weekly" is a rule
about a sequence, and the interesting failures — a Monday aging out of the
dailies and not being caught by the weeklies, or the two sets overlapping so
only 7 survive — only appear once the sequence is long enough for the two rules
to disagree.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.backup import service
from app.backup.service import (
    KEEP_DAILY,
    KEEP_WEEKLY,
    age_of_newest,
    is_secret,
    mirror_evidence,
    prune,
    redacted_settings,
    snapshots,
)

NOW = datetime(2026, 9, 15, 4, 0, tzinfo=timezone.utc)  # a Tuesday


def make_snapshots(root: Path, days: list[str]) -> None:
    for day in days:
        (root / day).mkdir(parents=True)
        (root / day / "nigraan.dump").write_bytes(b"x")


def dates_back(count: int, *, until: datetime = NOW) -> list[str]:
    return [(until - timedelta(days=n)).strftime("%Y-%m-%d") for n in range(count)]


# ── the redactor ──────────────────────────────────────────────────────────────


def test_credentials_are_redacted_from_the_config_export():
    """The export is written to a disk whose purpose is to be copied elsewhere."""
    exported = redacted_settings()
    for name in ("DATABASE_URL", "MINIO_ACCESS_KEY", "MINIO_SECRET_KEY", "REDIS_URL"):
        assert exported[name] == "***redacted***", f"{name} leaked into the export"


def test_the_keys_survive_even_though_the_values_do_not():
    """A key silently absent reads as a setting nobody uses, and the person
    rebuilding from this file needs to know it has to be supplied."""
    assert "DATABASE_URL" in redacted_settings()


def test_a_setting_that_merely_mentions_a_credential_is_not_one():
    """**Found by reading the first real export, not by reasoning.** An
    over-eager redactor blanked `ACCESS_TOKEN_EXPIRE_MINUTES` — which made the
    export less useful without making it any safer, because a token *lifetime*
    is not a token.
    """
    assert not is_secret("ACCESS_TOKEN_EXPIRE_MINUTES", 30)
    assert not is_secret("JWT_PRIVATE_KEY_PATH", "/run/secrets/jwt.pem")
    assert not is_secret("CLOUD_GENERATION_ENABLED", False)
    assert is_secret("POSTGRES_PASSWORD", "hunter2")
    assert is_secret("MINIO_SECRET_KEY", "minioadmin")


def test_an_empty_credential_is_not_redacted():
    """An unset optional credential should read as unset, not as configured —
    otherwise the export cannot distinguish "there is a key here you must
    supply" from "this feature is off"."""
    assert not is_secret("CLOUD_API_KEY", "")


def test_the_export_is_json_serialisable(tmp_path):
    """`model_dump` returns `Path` and enum values that `json.dumps` refuses;
    the failure would land at 04:00 in a Celery worker, which is the worst
    place to discover a serialisation problem."""
    written = service.export_config(tmp_path / "config.json")
    assert written > 0

    import json

    loaded = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
    assert loaded["DATABASE_URL"] == "***redacted***"


# ── retention ─────────────────────────────────────────────────────────────────


def test_the_last_seven_days_are_kept(tmp_path):
    make_snapshots(tmp_path, dates_back(20))
    prune(tmp_path, now=NOW)
    kept = snapshots(tmp_path)
    assert set(dates_back(KEEP_DAILY)) <= set(kept)


def test_four_mondays_survive_past_the_daily_window(tmp_path):
    """**The rule that does the work.** Keeping 7 dailies is trivial; the point
    of the weeklies is the failure a daily-only policy cannot survive — something
    wrong for a fortnight that nobody noticed.
    """
    make_snapshots(tmp_path, dates_back(60))
    prune(tmp_path, now=NOW)
    kept = snapshots(tmp_path)

    mondays = [d for d in kept if datetime.strptime(d, "%Y-%m-%d").weekday() == 0]
    assert len(mondays) == KEEP_WEEKLY, f"expected {KEEP_WEEKLY} weeklies, kept {mondays}"
    oldest = min(kept)
    assert (NOW - datetime.strptime(oldest, "%Y-%m-%d").replace(tzinfo=timezone.utc)).days >= 21, (
        "the weeklies should reach back about a month, not about a week"
    )


def test_nothing_older_than_the_two_rules_allow_is_kept(tmp_path):
    make_snapshots(tmp_path, dates_back(120))
    prune(tmp_path, now=NOW)
    assert len(snapshots(tmp_path)) <= KEEP_DAILY + KEEP_WEEKLY


def test_a_year_of_nightly_runs_converges(tmp_path):
    """Drive the real sequence: back up, prune, advance a day, repeat.

    A retention rule that is correct on a directory laid out by hand and wrong
    when applied incrementally is the shape of bug that shows up in month three,
    and a pruner that slowly deletes its own weeklies looks fine every single
    night.
    """
    day = NOW - timedelta(days=365)
    while day <= NOW:
        (tmp_path / day.strftime("%Y-%m-%d")).mkdir(exist_ok=True)
        prune(tmp_path, now=day)
        day += timedelta(days=1)

    kept = snapshots(tmp_path)
    assert len(kept) <= KEEP_DAILY + KEEP_WEEKLY
    mondays = [d for d in kept if datetime.strptime(d, "%Y-%m-%d").weekday() == 0]
    assert len(mondays) >= KEEP_WEEKLY - 1, f"weeklies eroded over a year: {sorted(kept)}"


def test_todays_snapshot_is_never_pruned(tmp_path):
    """A guard against arithmetic: whatever the rules compute, deleting the
    backup that has just been taken is never the right answer."""
    make_snapshots(tmp_path, [NOW.strftime("%Y-%m-%d")])
    prune(tmp_path, now=NOW)
    assert snapshots(tmp_path) == [NOW.strftime("%Y-%m-%d")]


def test_the_evidence_mirror_is_not_mistaken_for_a_snapshot(tmp_path):
    """It lives beside the dated directories, so `prune` must ignore it — a
    pruner that deleted the mirror would silently un-back-up every clip."""
    make_snapshots(tmp_path, dates_back(30))
    (tmp_path / "evidence").mkdir()
    prune(tmp_path, now=NOW)
    assert (tmp_path / "evidence").exists()


def test_the_age_of_the_newest_backup_is_reportable(tmp_path):
    assert age_of_newest(tmp_path, now=NOW) is None
    make_snapshots(tmp_path, [(NOW - timedelta(days=2)).strftime("%Y-%m-%d")])
    assert age_of_newest(tmp_path, now=NOW) == timedelta(days=2, hours=4)


# ── the evidence mirror — FR-M13-08a ──────────────────────────────────────────


class FakeObject:
    def __init__(self, name: str, size: int):
        self.object_name, self.size = name, size


class FakeStore:
    """A bucket in a dict. Records every read, so "incremental" can be measured
    rather than asserted."""

    def __init__(self, objects: dict[str, bytes]):
        self.objects = objects
        self.reads: list[str] = []

    def list_all(self):
        return [FakeObject(name, len(data)) for name, data in self.objects.items()]

    def get(self, key: str) -> bytes:
        self.reads.append(key)
        return self.objects[key]


def test_both_prefixes_are_mirrored(tmp_path):
    """A restore that recovered only the blurred copies would satisfy an
    operator and lose the originals an audited unmask exists to reach."""
    store = FakeStore({"evidence/a/clip.mp4": b"blurred", "restricted/a/clip.mp4": b"original"})
    copied, removed, _ = mirror_evidence(tmp_path, store)

    assert (copied, removed) == (2, 0)
    assert (tmp_path / "restricted/a/clip.mp4").read_bytes() == b"original"


def test_a_second_run_copies_nothing_new(tmp_path):
    """**The test the per-snapshot layout could not pass.** A fresh directory
    every night has nothing to compare against, so an "incremental" mirror would
    re-copy the whole estate up to eleven times per retention cycle."""
    store = FakeStore({"evidence/a.mp4": b"aaa", "evidence/b.mp4": b"bbb"})
    mirror_evidence(tmp_path, store)
    store.reads.clear()

    copied, _, _ = mirror_evidence(tmp_path, store)
    assert copied == 0
    assert store.reads == [], "an unchanged object should not be downloaded again"


def test_a_truncated_mirror_copy_is_repaired(tmp_path):
    """Skipping by size is what makes an interrupted copy self-healing rather
    than permanent."""
    store = FakeStore({"evidence/a.mp4": b"aaaaaaa"})
    mirror_evidence(tmp_path, store)
    (tmp_path / "evidence/a.mp4").write_bytes(b"aa")

    copied, _, _ = mirror_evidence(tmp_path, store)
    assert copied == 1
    assert (tmp_path / "evidence/a.mp4").read_bytes() == b"aaaaaaa"


def test_an_object_deleted_by_retention_leaves_the_mirror(tmp_path):
    """**FR-M05-04b's guarantee, held on both disks.** The retention sweep is
    the only thing in this system that deletes an object, and it deletes
    unblurred originals past 30 days. A mirror that only ever added would keep
    those originals for up to another 28 days on a disk built to be carried
    off-site — turning a retention guarantee into a retention claim.
    """
    store = FakeStore({"evidence/a.mp4": b"aaa", "restricted/a.mp4": b"secret"})
    mirror_evidence(tmp_path, store)
    assert (tmp_path / "restricted/a.mp4").exists()

    del store.objects["restricted/a.mp4"]  # the 03:30 sweep
    _, removed, _ = mirror_evidence(tmp_path, store)

    assert removed == 1
    assert not (tmp_path / "restricted/a.mp4").exists()
    assert (tmp_path / "evidence/a.mp4").exists(), "the blurred copy must survive"


def test_an_empty_listing_never_wipes_the_mirror(tmp_path):
    """**A bucket with nothing in it and a MinIO that failed to answer look
    identical from here**, and one of those two readings deletes every backup of
    every clip the estate has. The guard costs a stale mirror after a genuine
    emptying, which the next real listing corrects; omitting it costs everything.
    """
    store = FakeStore({"evidence/a.mp4": b"aaa"})
    mirror_evidence(tmp_path, store)

    store.objects.clear()
    _, removed, _ = mirror_evidence(tmp_path, store)

    assert removed == 0
    assert (tmp_path / "evidence/a.mp4").exists()


def test_emptied_directories_do_not_accumulate(tmp_path):
    store = FakeStore({"evidence/2026/09/a.mp4": b"aaa", "evidence/keep.mp4": b"k"})
    mirror_evidence(tmp_path, store)
    del store.objects["evidence/2026/09/a.mp4"]
    mirror_evidence(tmp_path, store)

    assert not (tmp_path / "evidence/2026").exists()


# ── run_backup's failure behaviour ────────────────────────────────────────────


def test_a_failed_dump_does_not_cost_the_config_export(tmp_path, monkeypatch):
    """**Each artefact is attempted independently.** A partial backup is worth a
    great deal more than none, and the result has to say which parts succeeded
    so a monitor can tell the difference."""
    monkeypatch.setattr(
        service,
        "dump_database",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("postgres is down")),
    )
    monkeypatch.setattr(service.settings, "BACKUP_EVIDENCE", False)

    result = service.run_backup(now=NOW, root=tmp_path)

    assert not result.ok
    assert any("postgres is down" in e for e in result.errors)
    assert result.config_bytes > 0, "the config export should not depend on the dump"


def test_a_backup_with_no_dump_is_not_ok(tmp_path, monkeypatch):
    """`ok` gates the Celery task's failure, and an empty dump is the one
    outcome that would otherwise file a green tick over an empty directory."""
    monkeypatch.setattr(service, "dump_database", lambda *a, **k: 0)
    monkeypatch.setattr(service.settings, "BACKUP_EVIDENCE", False)

    assert not service.run_backup(now=NOW, root=tmp_path).ok


def test_the_task_raises_when_the_backup_did_not_complete(tmp_path, monkeypatch):
    """A scheduled job whose breakage is invisible until the day it is needed
    must fail loudly; Celery marks it FAILURE rather than recording a summary
    nobody reads."""
    from app.tasks import backup_tasks

    monkeypatch.setattr(service, "dump_database", lambda *a, **k: 0)
    monkeypatch.setattr(service.settings, "BACKUP_EVIDENCE", False)
    monkeypatch.setattr(service.settings, "BACKUP_ROOT", str(tmp_path))

    with pytest.raises(RuntimeError, match="nightly backup failed"):
        backup_tasks.nightly_backup_task()


def test_the_nightly_backup_is_scheduled_after_the_retention_purge():
    """**The ordering is load bearing, so it is asserted rather than commented.**
    Backing up first would copy unblurred originals that the 03:30 sweep is
    about to destroy, and then hold them off-site for another retention cycle.
    """
    from app.tasks.celery_app import celery_app

    schedule = celery_app.conf.beat_schedule
    purge = schedule["purge-expired-originals"]["schedule"]
    backup = schedule["nightly-backup"]["schedule"]

    assert (min(backup.hour), min(backup.minute)) > (min(purge.hour), min(purge.minute)), (
        "the nightly backup must run after the retention purge, not before it"
    )


# ── the drill's safety guard ──────────────────────────────────────────────────


def test_the_drill_refuses_to_name_the_live_database():
    """The one thing a restore drill must never do. Asserted on the helper every
    connection goes through, so no path can skip it."""
    from app.backup import restore

    live = service.settings.DATABASE_URL.rsplit("/", 1)[-1].split("?")[0]
    with pytest.raises(RuntimeError, match="refuses"):
        restore._libpq_url(live)

    assert restore.SCRATCH_DB != live


def test_only_the_named_pg_restore_error_is_tolerated():
    """**The drill used to pass on any "errors ignored" line, and that was too
    generous.** `pg_dump` 17 against a server on 15 writes `SET
    transaction_timeout = 0`, which server 15 has never heard of; it is ignored,
    every table arrives, and `pg_restore` still exits 1. Tolerating that *by
    name* keeps the drill honest — a blanket tolerance would equally have passed
    a restore that dropped a table.
    """
    from app.backup.restore import _classify

    skew = (
        "pg_restore: error: could not execute query: ERROR:  unrecognized "
        'configuration parameter "transaction_timeout"'
        + chr(10)
        + "pg_restore: warning: errors ignored on restore: 1"
    )
    tolerable, fatal = _classify(skew)
    assert tolerable and not fatal

    real = (
        'pg_restore: error: could not execute query: ERROR:  relation "incidents" '
        "already exists" + chr(10) + "pg_restore: warning: errors ignored on restore: 1"
    )
    tolerable, fatal = _classify(real)
    assert fatal, "a restore that failed to create a table must not pass"


def test_the_mirror_does_not_double_a_path_segment():
    """MinIO keys already start with `evidence/`, so naming the mirror directory
    `evidence` too produced `/backups/evidence/evidence/<id>/clip.mp4`. Found by
    reading the first drill's output rather than the code."""
    from app.backup.service import EVIDENCE_DIRNAME

    assert EVIDENCE_DIRNAME not in ("evidence", "restricted")


def test_the_drill_reports_rather_than_raising_when_there_is_nothing_to_restore(tmp_path):
    from app.backup.restore import drill

    result = drill(root=tmp_path)
    assert not result.ok
    assert "no snapshots" in result.render()


# ── FR-M13-08a's clause: "can still play its clip" ────────────────────────────


def a_clip(path, frames: int = 60):
    """A real MP4, written with the encoder the pipeline itself uses."""
    import cv2
    import numpy as np

    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 15.0, (160, 120))
    rng = np.random.default_rng(0)
    for _ in range(frames):
        writer.write(rng.integers(0, 255, (120, 160, 3), dtype=np.uint8))
    writer.release()
    return path


def test_an_intact_clip_plays(tmp_path):
    from app.backup.restore import _decodes

    ok, detail = _decodes(a_clip(tmp_path / "clip.mp4"))
    assert ok, detail


def test_a_truncated_clip_does_not_pass_as_playable(tmp_path):
    """**The check this test exists for was green on a broken file.**

    Reading one frame proves a file is an MP4 and nothing more: a real clip cut
    to 3% of its bytes still opened, still reported its full frame count from
    the container header, and still handed back frame 1 — because frame 1 is
    inside the first few kilobytes. FR-M13-08a asks that a restored incident
    *can still play its clip*, and a clip that plays two frames of two hundred
    is not playing.

    **It has to be a real clip, and that is the whole difficulty.** A fixture
    written by `cv2.VideoWriter` puts its `moov` atom at the *end* of the file,
    so truncating one removes the index and OpenCV refuses to open it at all —
    a refusal for the wrong reason, which the *old, broken* check would also
    have produced. The test would have passed against the bug it exists to
    catch. The pipeline's own clips are faststart, with the index in front, and
    that is precisely why they decoded a frame and sailed through.

    So this reads an object the estate actually produced, and skips when there
    is none rather than pretending a synthetic one is equivalent.
    """
    from app.backup.restore import _decodes

    source = _an_estate_clip()
    if source is None:
        pytest.skip("no evidence objects to truncate")

    cut = tmp_path / "cut.mp4"
    cut.write_bytes(source[: len(source) // 20])

    ok, detail = _decodes(cut)
    assert not ok, f"a 5% clip passed as playable: {detail}"
    assert "truncated" in detail, f"refused, but for the wrong reason: {detail}"


def _an_estate_clip() -> bytes | None:
    """One real clip's bytes, or `None` when the stack is not up."""
    try:
        from app.evidence.storage import ObjectStore

        store = ObjectStore()
        for obj in store.list_all():
            if obj.object_name.endswith(".mp4"):
                return store.get(obj.object_name)
    except Exception:
        return None
    return None


def test_a_file_that_is_not_a_video_is_refused(tmp_path):
    from app.backup.restore import _decodes

    (tmp_path / "junk.mp4").write_bytes(b"x" * 100_000)
    ok, _ = _decodes(tmp_path / "junk.mp4")
    assert not ok


def test_a_missing_clip_is_refused_rather_than_crashing(tmp_path):
    from app.backup.restore import _decodes

    ok, _ = _decodes(tmp_path / "absent.mp4")
    assert not ok


# ── GET /admin/backups, against the running stack ─────────────────────────────

import os  # noqa: E402

import httpx  # noqa: E402

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")
PASSWORD = "nigraan-dev-1234"  # noqa: S105 — the seeded development password


def _reachable() -> bool:
    try:
        return httpx.get(E2E_URL.replace("/api/v1", "/health"), timeout=2.0).status_code == 200
    except Exception:
        return False


live = pytest.mark.skipif(not _reachable(), reason=f"no stack at {E2E_URL}")


def token(who: str) -> str:
    r = httpx.post(
        f"{E2E_URL}/auth/login",
        json={"email": f"{who}@nigraan.example", "password": PASSWORD},
        timeout=15,
    )
    r.raise_for_status()
    return r.json()["access_token"]


@live
def test_the_backup_status_is_admin_only():
    """The snapshot list is a map of what exists to steal."""
    for who, expected in (("admin", 200), ("operator", 403), ("guard", 403)):
        r = httpx.get(
            f"{E2E_URL}/admin/backups",
            headers={"Authorization": f"Bearer {token(who)}"},
            timeout=15,
        )
        assert r.status_code == expected, f"{who} got {r.status_code}"


@live
def test_the_status_says_how_stale_the_newest_backup_is():
    """**"Backups are configured" is not the useful fact.** An administrator
    needs the age, and a disk with nothing on it has to read as stale rather
    than as an empty list somebody is left to interpret."""
    r = httpx.get(
        f"{E2E_URL}/admin/backups",
        headers={"Authorization": f"Bearer {token('admin')}"},
        timeout=15,
    )
    r.raise_for_status()
    body = r.json()

    assert set(body) >= {"snapshots", "newest", "age_hours", "stale", "evidence_included"}
    if not body["snapshots"]:
        assert body["stale"] is True, "no backups at all must not read as healthy"
    else:
        assert body["age_hours"] is not None
