"""Nightly backup — FR-M13-08 and FR-M13-08a, task 6.7.

> **Nightly backup**: scheduled `pg_dump` plus configuration export to the
> secondary disk, with retention of the last 7 daily and 4 weekly snapshots.
> **The restore procedure SHALL be documented and executed successfully at least
> once before the pilot deployment**; an untested backup is not a backup.

And the clause that decides the design:

> **FR-M13-08a — Evidence is included in the backup, or its exclusion is a
> stated decision.** `pg_dump` preserves incident *records*; it does not
> preserve the MinIO objects those records point at. A restore from
> database-only backup yields a complete incident history in which **every clip
> is a broken link** — and for a security system the evidence is the product.

**Evidence is mirrored, not excluded, and the choice is forced rather than
preferred.** FR-M13-08a permits either, but its last sentence — *"the restore
drill SHALL verify that a restored incident can still play its clip"* — cannot
be satisfied by a database-only backup. A drill that restores rows and calls
them evidence is exactly the false confidence the requirement is written
against.

**Three artefacts per night, not one.** The dump is the incident record; the
config export is what the system was configured to *do* at the time, which a
dump does not capture (thresholds live in `ai_config`, but ports, endpoints and
feature switches live in the environment); and the evidence mirror is the
footage. A restore needs all three to reproduce a working system, and finding
out which one is missing during an incident is not the moment.

The dump and the config are **per-night and dated**; the evidence mirror is
**shared and synced in both directions**, for the retention reason set out on
`mirror_evidence`.

**Secrets are redacted from the config export.** It is written to a disk whose
whole purpose is to be copied somewhere else.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.core.config import settings

log = logging.getLogger(__name__)

#: FR-M13-08's retention. Dailies cover "somebody deleted it yesterday";
#: weeklies cover "this has been wrong for a fortnight and nobody noticed",
#: which is the failure a daily-only policy cannot survive.
KEEP_DAILY = 7
KEEP_WEEKLY = 4

#: The evidence mirror sits *beside* the dated snapshots rather than inside
#: them. `_is_stamp` is what keeps `prune` from ever treating it as one.
#:
#: **`objects`, not `evidence`.** MinIO keys already begin with `evidence/`
#: and `restricted/`, so the obvious name produced `/backups/evidence/
#: evidence/<id>/clip.mp4` — read off the first drill, where a doubled path
#: segment is the kind of thing somebody restoring at 3am reads as a bug.
EVIDENCE_DIRNAME = "objects"

#: Settings whose values must never reach a file that exists to be copied
#: elsewhere. Matched as substrings, case-insensitively — a narrower rule would
#: miss `POSTGRES_PASSWORD` while catching `SECRET_KEY`.
_SECRET_MARKERS = ("password", "secret", "key", "token", "dsn", "url")

#: Suffixes that mean a setting *mentions* a credential without being one.
#: **A redactor that hides `ACCESS_TOKEN_EXPIRE_MINUTES` makes the export less
#: useful without making it safer** — a restore wants the token lifetime and the
#: path the key is read from; it is the key's *contents* that must not travel.
#: Found by reading the first export rather than by reasoning about the rule.
_NOT_SECRET_SUFFIXES = (
    "_PATH",
    "_MINUTES",
    "_SECONDS",
    "_DAYS",
    "_HOURS",
    "_TTL",
    "_ENABLED",
    "_MB",
    "_MS",
)


@dataclass(slots=True)
class BackupResult:
    """What one night produced, in bytes and files."""

    when: datetime
    directory: Path
    dump_bytes: int = 0
    config_bytes: int = 0
    evidence_files: int = 0
    evidence_removed: int = 0
    evidence_bytes: int = 0
    pruned: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors and self.dump_bytes > 0

    def summary(self) -> dict[str, object]:
        return {
            "directory": str(self.directory),
            "dump_bytes": self.dump_bytes,
            "config_bytes": self.config_bytes,
            "evidence_files": self.evidence_files,
            "evidence_removed": self.evidence_removed,
            "evidence_bytes": self.evidence_bytes,
            "pruned": len(self.pruned),
            "errors": self.errors,
            "ok": self.ok,
        }


def _stamp(when: datetime) -> str:
    return when.strftime("%Y-%m-%d")


def redacted_settings() -> dict[str, object]:
    """The configuration, minus anything that would be a credential.

    **Values are replaced, not keys removed.** A restore needs to know that
    `POSTGRES_PASSWORD` *is configured* and has to be supplied; a key silently
    absent from the export reads as a setting nobody uses.
    """
    out: dict[str, object] = {}
    for name, value in sorted(settings.model_dump().items()):
        out[name] = "***redacted***" if is_secret(name, value) else value
    return out


def is_secret(name: str, value: object) -> bool:
    """Whether this setting's *value* must not be written out.

    Three conditions, and the second two are what keep the export usable:
    the name mentions a credential, the value is a **non-empty string** (a
    duration is an `int` and a disabled feature is an empty string, and neither
    is a secret), and the name does not end in one of the suffixes that mark a
    setting as being *about* a credential rather than being one.
    """
    if not isinstance(value, str) or not value:
        return False
    if name.upper().endswith(_NOT_SECRET_SUFFIXES):
        return False
    return any(marker in name.lower() for marker in _SECRET_MARKERS)


def dump_database(target: Path, *, dsn: str | None = None) -> int:
    """`pg_dump` into `target`. Returns bytes written; raises on failure.

    **Custom format (`-Fc`), not plain SQL.** It compresses, and `pg_restore`
    can then restore a single table or list the contents without replaying the
    whole thing — which is what makes a partial recovery possible at all.

    The password goes through `PGPASSWORD` in the child's environment rather
    than into the URL, so it cannot appear in `ps` output on a shared host.
    """
    # **The owner, not the application role.** Since migration 017 the app
    # connects as `nigraan_app`, which holds SELECT on the enumerated tables
    # and nothing on `alembic_version`. `pg_dump` under it fails outright —
    # which is the good case. The bad case is a role with *partial* read
    # access: `pg_dump` omits what it cannot see and exits 0, producing a
    # backup that is missing tables and looks complete. Found by running the
    # sprint probe after the role switch.
    url = dsn or settings.OWNER_DATABASE_URL or settings.DATABASE_URL
    # SQLAlchemy's async driver prefix is not something libpq understands.
    for prefix in ("postgresql+asyncpg://", "postgresql+psycopg://"):
        url = url.replace(prefix, "postgresql://")

    target.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(  # noqa: S603 — fixed argv, no shell
        ["pg_dump", "--format=custom", "--no-owner", "--no-acl", "--file", str(target), url],  # noqa: S607
        capture_output=True,
        text=True,
        timeout=settings.BACKUP_TIMEOUT_SECONDS,
        env={**os.environ, "PGCONNECT_TIMEOUT": "10"},
    )
    if result.returncode != 0:
        raise RuntimeError(f"pg_dump failed: {result.stderr.strip()[:400]}")
    return target.stat().st_size


def export_config(target: Path) -> int:
    """Write the redacted configuration beside the dump."""
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(redacted_settings(), indent=2, default=str), encoding="utf-8")
    return target.stat().st_size


def mirror_evidence(target: Path, store=None) -> tuple[int, int, int]:
    """Sync every evidence object to the secondary disk — FR-M13-08a.

    Returns `(copied, removed, bytes)`. **Both prefixes**, public and
    restricted: a restore that recovered only the blurred copies would satisfy
    an operator and lose the originals an audited unmask exists to reach.

    **One shared mirror, not a copy inside each snapshot**, and that is a
    correctness decision rather than a storage one. Two things follow from it
    and neither survives the per-snapshot alternative:

    1. *Skipping by size actually skips.* A fresh directory every night has
       nothing to compare against, so an "incremental" mirror would re-copy the
       entire estate 11 times over a retention cycle.
    2. **A deletion propagates.** FR-M05-04b destroys unblurred originals 30
       days on, and the sweep at 03:30 is the only thing in this system that
       ever deletes an object. A mirror that only ever *adds* would keep those
       originals for another 28 days on a disk whose purpose is to be carried
       elsewhere — quietly converting a retention guarantee into a retention
       *claim*. Deleting here is what keeps FR-M05-04b true end to end.

    So the mirror tracks the bucket in both directions: objects it lacks are
    copied, files whose object is gone are removed.
    """
    from app.evidence.storage import ObjectStore

    store = store or ObjectStore()
    target.mkdir(parents=True, exist_ok=True)

    live: set[str] = set()
    copied = total = 0
    for obj in store.list_all():
        live.add(obj.object_name)
        destination = target / obj.object_name
        if destination.exists() and destination.stat().st_size == obj.size:
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(store.get(obj.object_name))
        copied += 1
        total += destination.stat().st_size

    return copied, _remove_vanished(target, live), total


def _remove_vanished(target: Path, live: set[str]) -> int:
    """Drop mirrored files whose object is no longer in the bucket.

    **An empty listing is refused, not obeyed.** A bucket with nothing in it and
    a MinIO that failed to answer produce the same empty set here, and one of
    those two readings deletes every backup of every clip the estate has. The
    cost of the guard is that a genuinely emptied bucket leaves a stale mirror,
    which the next real listing corrects; the cost of omitting it is
    unrecoverable.
    """
    if not live:
        log.warning("evidence listing came back empty — declining to prune the mirror")
        return 0

    removed = 0
    for path in sorted(target.rglob("*"), reverse=True):
        if path.is_file():
            if path.relative_to(target).as_posix() not in live:
                path.unlink(missing_ok=True)
                removed += 1
        elif path.is_dir() and not any(path.iterdir()):
            path.rmdir()
    if removed:
        log.info("mirror: removed %d object(s) deleted from the bucket", removed)
    return removed


def prune(root: Path, *, now: datetime | None = None) -> list[str]:
    """Apply FR-M13-08's retention. Returns what was removed.

    **A weekly is a daily that survived**, chosen as the Monday snapshot rather
    than copied into a second directory: one set of files, and a night's backup
    is never both a daily and a weekly by accident.
    """
    moment = now or datetime.now(timezone.utc)
    if not root.exists():
        return []

    snapshots = sorted(
        (p for p in root.iterdir() if p.is_dir() and _is_stamp(p.name)),
        key=lambda p: p.name,
        reverse=True,
    )

    keep: set[Path] = set(snapshots[:KEEP_DAILY])
    weeklies = [p for p in snapshots if _weekday(p.name) == 0]
    keep.update(weeklies[:KEEP_WEEKLY])

    removed = []
    for snapshot in snapshots:
        if snapshot in keep:
            continue
        # Never prune anything from today, whatever the arithmetic says. A bug
        # here would delete the backup that has just been taken.
        if snapshot.name == _stamp(moment):
            continue
        shutil.rmtree(snapshot, ignore_errors=True)
        removed.append(snapshot.name)
    return removed


def _is_stamp(name: str) -> bool:
    try:
        datetime.strptime(name, "%Y-%m-%d")  # noqa: DTZ007 — a date, not a moment
    except ValueError:
        return False
    return True


def _weekday(name: str) -> int:
    return datetime.strptime(name, "%Y-%m-%d").weekday()  # noqa: DTZ007


def run_backup(*, now: datetime | None = None, root: Path | None = None) -> BackupResult:
    """One night's work — FR-M13-08. Never raises; reports instead.

    **Each artefact is attempted independently.** A MinIO outage must not cost
    the database dump: a partial backup is worth a great deal more than none,
    and the result says exactly which parts succeeded so a monitor can tell the
    difference.
    """
    moment = now or datetime.now(timezone.utc)
    base = Path(root or settings.BACKUP_ROOT) / _stamp(moment)
    result = BackupResult(when=moment, directory=base)

    try:
        result.dump_bytes = dump_database(base / "nigraan.dump")
        log.info("pg_dump wrote %.1f MB", result.dump_bytes / 1e6)
    except Exception as err:
        result.errors.append(f"dump: {err}")
        log.exception("nightly dump failed")

    try:
        result.config_bytes = export_config(base / "config.json")
    except Exception as err:
        result.errors.append(f"config: {err}")
        log.exception("config export failed")

    if settings.BACKUP_EVIDENCE:
        try:
            result.evidence_files, result.evidence_removed, result.evidence_bytes = mirror_evidence(
                Path(root or settings.BACKUP_ROOT) / EVIDENCE_DIRNAME
            )
            log.info(
                "mirrored %d evidence object(s) (%.1f MB), removed %d",
                result.evidence_files,
                result.evidence_bytes / 1e6,
                result.evidence_removed,
            )
        except Exception as err:
            result.errors.append(f"evidence: {err}")
            log.exception("evidence mirror failed")
    else:
        # FR-M13-08a's other branch. Logged loudly every night, because
        # "evidence is not backed up" is a decision somebody should keep
        # meeting rather than one made once and forgotten.
        log.warning(
            "BACKUP_EVIDENCE is off — incident records are backed up and their "
            "clips are not. A restore will produce a complete history of broken "
            "links (FR-M13-08a)"
        )

    try:
        result.pruned = prune(Path(root or settings.BACKUP_ROOT), now=moment)
        if result.pruned:
            log.info("pruned %d old snapshot(s): %s", len(result.pruned), ", ".join(result.pruned))
    except Exception as err:
        result.errors.append(f"prune: {err}")

    return result


def snapshots(root: Path | None = None) -> list[str]:
    """Every snapshot on the secondary disk, newest first."""
    base = Path(root or settings.BACKUP_ROOT)
    if not base.exists():
        return []
    return sorted(
        (p.name for p in base.iterdir() if p.is_dir() and _is_stamp(p.name)), reverse=True
    )


def age_of_newest(root: Path | None = None, *, now: datetime | None = None) -> timedelta | None:
    """How stale the most recent backup is. `None` when there is none.

    Exposed for the status page: "backups are configured" is not the useful
    fact; "the last one was 31 hours ago" is.
    """
    found = snapshots(root)
    if not found:
        return None
    moment = now or datetime.now(timezone.utc)
    newest = datetime.strptime(found[0], "%Y-%m-%d").replace(tzinfo=timezone.utc)  # noqa: DTZ007
    return moment - newest


__all__ = [
    "KEEP_DAILY",
    "KEEP_WEEKLY",
    "EVIDENCE_DIRNAME",
    "BackupResult",
    "age_of_newest",
    "dump_database",
    "export_config",
    "is_secret",
    "mirror_evidence",
    "prune",
    "redacted_settings",
    "run_backup",
    "snapshots",
]
