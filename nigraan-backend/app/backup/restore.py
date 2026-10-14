"""The restore drill — FR-M13-08's second sentence, task 6.7.

> *"The restore procedure SHALL be documented and executed successfully at
> least once before the pilot deployment."*

**This module exists because the requirement says *executed*.** A backup that
has never been restored is a hypothesis; the whole reason FR-M13-08 spells this
out is that the failure mode of backups is silent — a dump that has been written
nightly for six months and cannot be read is indistinguishable, right up to the
morning it matters, from one that can.

And FR-M13-08a settles what "successfully" has to mean here:

> *"the restore drill SHALL verify that a restored incident can still play its
> clip"*

So the drill does not stop at *"`pg_restore` exited 0"*. It restores into a
scratch database, reads a real incident out of it, follows that incident's
`clip_url` to the mirrored object, and **decodes the video** — because a clip
that restores as 900 KB of something that is not an MP4 passes every check short
of opening it.

**Nothing here can touch the live database.** The drill refuses to run against
it by name, every statement goes to a scratch database it created itself, and
that database is dropped in a `finally` — a drill that leaves debris behind is
one people stop running.
"""

from __future__ import annotations

import logging
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from app.backup.service import EVIDENCE_DIRNAME, snapshots
from app.core.config import settings

log = logging.getLogger(__name__)

#: The database the drill builds and destroys. Never the live one — `_libpq_url`
#: asserts that rather than trusting the name to stay distinctive.
SCRATCH_DB = "nigraan_restore_drill"


@dataclass(slots=True)
class Step:
    name: str
    ok: bool
    detail: str = ""


@dataclass(slots=True)
class DrillResult:
    snapshot: str
    steps: list[Step] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return bool(self.steps) and all(step.ok for step in self.steps)

    def add(self, name: str, ok: bool, detail: str = "") -> bool:
        self.steps.append(Step(name, ok, detail))
        return ok

    def render(self) -> str:
        lines = [f"restore drill — snapshot {self.snapshot}"]
        for step in self.steps:
            lines.append(f"  [{'ok' if step.ok else 'FAIL'}] {step.name}: {step.detail}")
        lines.append(f"  => {'PASSED' if self.ok else 'FAILED'}")
        return "\n".join(lines)


def _libpq_url(database: str | None = None) -> str:
    """The configured DSN, in a dialect libpq understands, optionally pointed at
    a different database.

    **The guard lives here** rather than in the caller, so every path that can
    reach a connection passes through it: asking for the live database by name
    is refused outright.
    """
    # Owner: the drill creates and drops a scratch database, which the
    # application role deliberately cannot do (NOCREATEDB).
    url = settings.OWNER_DATABASE_URL or settings.DATABASE_URL
    for prefix in ("postgresql+asyncpg://", "postgresql+psycopg://"):
        url = url.replace(prefix, "postgresql://")
    parts = urlsplit(url)
    live = parts.path.lstrip("/")

    if database is None:
        return url
    if database == live:
        raise RuntimeError(f"the restore drill refuses to operate on the live database ({live!r})")
    return urlunsplit(parts._replace(path=f"/{database}"))


def _run(argv: list[str], *, timeout: int | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 — fixed argv, no shell
        argv,
        capture_output=True,
        text=True,
        timeout=timeout or settings.BACKUP_TIMEOUT_SECONDS,
        env={**os.environ, "PGCONNECT_TIMEOUT": "10"},
    )


def _sql(database: str, statement: str) -> str:
    """One statement, tuples-only, against the scratch database."""
    result = _run(
        [
            "psql",
            "--no-psqlrc",
            "--quiet",
            "--tuples-only",
            "--no-align",
            "--dbname",
            _libpq_url(database),
            "--command",
            statement,
        ],
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip()[:300])
    return result.stdout.strip()


def _recreate_scratch(name: str) -> None:
    """Drop and create, through the maintenance database.

    `DROP ... WITH (FORCE)` because a drill that failed part-way can leave a
    session attached, and the next attempt then fails for a reason that has
    nothing to do with the backup — the most misleading possible outcome for a
    check whose entire job is to be trusted.
    """
    admin = _libpq_url("postgres")
    statements = (f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)', f'CREATE DATABASE "{name}"')
    for statement in statements:
        result = _run(["psql", "--no-psqlrc", "--quiet", "--dbname", admin, "--command", statement])
        if result.returncode != 0:
            raise RuntimeError(f"{statement.split()[0]}: {result.stderr.strip()[:300]}")


def _drop_scratch(name: str) -> None:
    _run(
        [
            "psql",
            "--no-psqlrc",
            "--quiet",
            "--dbname",
            _libpq_url("postgres"),
            "--command",
            f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)',
        ],
        timeout=60,
    )


#: The one `pg_restore` error this deployment expects, and why it is tolerated.
#:
#: **Measured, not assumed.** `python:3.11-slim` tracks Debian trixie, which
#: ships `postgresql-client` **17** — against a `postgres:15-alpine` server. A
#: newer `pg_dump` reading an older server is the supported direction and the
#: dump is complete, but pg_dump 17 writes `SET transaction_timeout = 0` into
#: its prologue and server 15 has never heard of that parameter. It is ignored,
#: `pg_restore` exits 1, and every table arrives intact — the first drill proved
#: that with 1,634 incidents and a clip that decoded.
#:
#: Tolerating it by name rather than tolerating *"errors ignored"* is the whole
#: point: a blanket tolerance would pass a restore that had dropped a table.
#: Debian has no `postgresql-client-15`; pinning means adding apt.postgresql.org
#: to the image, which is the fix if this list ever needs a second entry.
_TOLERATED = ("unrecognized configuration parameter",)


def _classify(stderr: str) -> tuple[list[str], list[str]]:
    """Split `pg_restore`'s complaints into the expected and the alarming."""
    tolerable: list[str] = []
    fatal: list[str] = []
    for line in stderr.splitlines():
        if "pg_restore: error:" not in line:
            continue
        (tolerable if any(m in line for m in _TOLERATED) else fatal).append(line.strip())
    return tolerable, fatal


def _decodes(path: Path) -> tuple[bool, str]:
    """Whether the mirrored clip is a video that plays **to the end**.

    **Decoded in full, not opened.** Three versions of this check were wrong
    before the fourth, and each failed more quietly than the last:

    - Checking the file size proves bytes arrived, not that they are an MP4.
    - Opening the file and reading one frame proves it is an MP4 — and passes a
      **truncated** one, which was measured rather than reasoned about: a clip
      cut to 20 KB of 717 KB still opened, still reported `201 frames` from the
      container header, and still handed back frame 1, because frame 1 is
      inside the first 20 KB. The check went green on a file with 3% of the
      footage in it.

    So this decodes every frame and compares the count against the header's
    claim. FR-M13-08a asks that a restored incident *"can still play its clip"*,
    and a clip that plays five frames of two hundred is not playing.

    The tolerance is 10%, and what it does and does not catch was measured on a
    real 201-frame clip: cut to 3% of its bytes it decodes 2 frames and fails,
    at 50% it decodes 100 and fails, at 95% it decodes 183 and **passes**. So
    this catches truncation, not the loss of the last second — which is the
    right place to draw the line, because container metadata is an estimate for
    some encoders and a nightly false alarm is how a check stops being read.
    The mirror's own size comparison covers a partial copy anyway; this exists
    for a source object that was already damaged.
    """
    import cv2

    capture = cv2.VideoCapture(str(path))
    try:
        if not capture.isOpened():
            return False, "OpenCV could not open the file"

        claimed = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        decoded = 0
        first = None
        while True:
            ok, frame = capture.read()
            if not ok or frame is None:
                break
            if first is None:
                first = frame
            decoded += 1

        if first is None:
            return False, "opened but yielded no frame"

        height, width = first.shape[:2]
        size = f"{width}x{height}, {decoded}/{claimed} frames, {path.stat().st_size / 1e3:.0f} KB"
        if claimed > 0 and decoded < claimed * 0.9:
            return False, f"truncated — {size}"
        return True, size
    finally:
        capture.release()


def drill(
    snapshot: str | None = None, *, root: Path | None = None, scratch: str = SCRATCH_DB
) -> DrillResult:
    """Restore a snapshot into a scratch database and play one of its clips.

    Returns a `DrillResult` rather than raising, so a failing step is reported
    beside the ones that passed — *which* part of a restore is broken is the
    whole content of the answer.
    """
    base = Path(root or settings.BACKUP_ROOT)
    available = snapshots(base)
    chosen = snapshot or (available[0] if available else "")
    result = DrillResult(snapshot=chosen or "(none)")

    if not chosen:
        result.add("find a snapshot", False, f"no snapshots under {base}")
        return result

    dump = base / chosen / "nigraan.dump"
    config = base / chosen / "config.json"
    if not result.add(
        "the snapshot has a dump",
        dump.exists() and dump.stat().st_size > 0,
        f"{dump} ({dump.stat().st_size / 1e6:.1f} MB)" if dump.exists() else f"{dump} missing",
    ):
        return result

    result.add(
        "the snapshot has a config export",
        config.exists(),
        f"{config.stat().st_size} bytes" if config.exists() else "missing",
    )

    try:
        _recreate_scratch(scratch)
        result.add("create a scratch database", True, scratch)
    except Exception as err:
        result.add("create a scratch database", False, str(err))
        return result

    try:
        restore = _run(
            ["pg_restore", "--no-owner", "--no-acl", "--dbname", _libpq_url(scratch), str(dump)]
        )
        tolerable, fatal = _classify(restore.stderr)
        result.add(
            "pg_restore the dump",
            restore.returncode == 0 or not fatal,
            "; ".join(fatal)[:300] if fatal else (tolerable or ["clean"])[0][:200],
        )

        # **One literal statement rather than a loop interpolating table names.**
        # Nothing here takes user input, so the loop was safe — and it still put
        # an f-string into a SQL statement, which is the exact shape BDR-005
        # spends `app/assistant/` forbidding. Silencing the lint would have
        # been a hole in a rule whose value comes from having no exceptions.
        row = _sql(
            scratch,
            "SELECT (SELECT count(*) FROM incidents), "
            "(SELECT count(*) FROM evidence_records), "
            "(SELECT count(*) FROM cameras), "
            "(SELECT count(*) FROM users), "
            "(SELECT count(*) FROM audit_logs)",
        )
        names = ("incidents", "evidence_records", "cameras", "users", "audit_logs")
        counts = dict(zip(names, (int(v) for v in row.split("|")), strict=True))
        result.add(
            "the tables came back",
            counts["incidents"] > 0 and counts["cameras"] > 0,
            ", ".join(f"{k}={v}" for k, v in counts.items()),
        )

        # FR-M13-08a's clause. The *restored* row chooses the object — reading
        # the key out of the scratch database is what makes this a test of the
        # backup rather than of the live system sitting next to it.
        key = _sql(
            scratch,
            "SELECT e.clip_url FROM evidence_records e "
            "JOIN incidents i ON i.incident_id = e.incident_id "
            "WHERE e.clip_url IS NOT NULL ORDER BY e.uploaded_at DESC LIMIT 1",
        )
        if not result.add("a restored incident names a clip", bool(key), key or "no evidence rows"):
            return result

        clip = base / EVIDENCE_DIRNAME / key
        if not result.add("the clip is on the secondary disk", clip.exists(), str(clip)):
            return result

        ok, detail = _decodes(clip)
        result.add("the restored clip plays", ok, detail)
        return result
    except Exception as err:
        result.add("drill", False, f"{type(err).__name__}: {err}")
        return result
    finally:
        _drop_scratch(scratch)


__all__ = ["SCRATCH_DB", "DrillResult", "Step", "drill"]
