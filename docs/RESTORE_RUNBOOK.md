# Backup and restore runbook — FR-M13-08 / FR-M13-08a

**Status:** drill executed and passed, 2026-09-15 — see [§6](#6-drill-record).

FR-M13-08 asks for two things and it is easy to deliver only the first:

> Scheduled `pg_dump` plus configuration export to the secondary disk, with
> retention of the last 7 daily and 4 weekly snapshots. **The restore procedure
> SHALL be documented and executed successfully at least once before the pilot
> deployment.**

This file is the documentation half. `app/backup/restore.py` is the execution
half, and it is written to be run rather than read — a procedure nobody has
followed is a draft.

---

## 1. What is backed up, and what that costs

Three artefacts, and the third is the one most systems omit.

| Artefact | Where | Why it exists |
|---|---|---|
| `nigraan.dump` | `/backups/<YYYY-MM-DD>/` | `pg_dump --format=custom`. Incidents, evidence *records*, cameras, users, audit log |
| `config.json` | `/backups/<YYYY-MM-DD>/` | The running configuration with credentials redacted. A dump does not capture it: thresholds live in `ai_config`, but ports, endpoints and feature switches live in the environment |
| `objects/` | `/backups/objects/` | The MinIO objects, under their own keys (`evidence/…`, `restricted/…`). **Shared across snapshots, not copied into each** |

**Evidence is mirrored, not excluded.** FR-M13-08a permits either, but its last
clause — *"the restore drill SHALL verify that a restored incident can still
play its clip"* — cannot be satisfied by a database-only backup. A restore from
one yields a complete incident history in which every clip is a broken link,
and for a security system the evidence is the product.

**The mirror is shared and syncs in both directions.** Two consequences, and
both are the reason for the layout:

- A nightly run copies the day's new clips. Inside a dated snapshot the
  skip-by-size check would have nothing to compare against, so an "incremental"
  mirror would re-copy the entire estate up to 11 times per retention cycle.
- **A deletion propagates.** FR-M05-04b destroys unblurred originals 30 days on,
  and the 03:30 sweep is the only thing in this system that ever deletes an
  object. A mirror that only added would keep those originals for up to another
  28 days on a disk whose purpose is to be carried off-site — quietly turning a
  retention guarantee into a retention *claim*.

An empty listing from MinIO is refused rather than obeyed: an empty bucket and a
failed listing look identical from the mirror's side, and one of those readings
deletes every backup of every clip.

### Schedule

```
03:30  purge-expired-originals   FR-M05-04b — destroy originals past 30 days
04:00  nightly-backup            FR-M13-08  — dump, export, mirror, prune
06:00  shift-briefing            FR-M12-04
```

**The half-hour gap is load bearing**, for the retention reason above. It is
asserted in `tests/test_backup.py`, not just commented here.

### A version skew the first drill found

`python:3.11-slim` tracks Debian trixie, which ships **`postgresql-client` 17**
— against a `postgres:15-alpine` server. That is the supported direction (a
newer `pg_dump` reads an older server), but `pg_dump` 17 writes
`SET transaction_timeout = 0` into its prologue and server 15 has never heard of
that parameter. So every restore prints:

```
pg_restore: error: could not execute query: ERROR:  unrecognized configuration parameter "transaction_timeout"
pg_restore: warning: errors ignored on restore: 1
```

**It is benign and it is not ignored.** The drill tolerates that error *by name*
rather than tolerating "errors ignored", because a blanket tolerance would
equally have passed a restore that dropped a table. Debian has no
`postgresql-client-15`; if this list ever needs a second entry, the fix is to
add `apt.postgresql.org` to the image and pin the client to the server's major
version.

### Retention

7 daily, 4 weekly. A weekly is the Monday snapshot that survived the daily
window — one set of files, so a night is never accidentally both. Today's
snapshot is never pruned whatever the arithmetic says.

---

## 2. Running a backup by hand

```bash
docker compose exec worker python -m app.backup run     # take a snapshot now
docker compose exec worker python -m app.backup list    # what is on the disk
```

`run` exits non-zero if the dump is empty or any artefact failed. The scheduled
task raises on the same condition, so Celery records FAILURE rather than filing
a green tick over an empty directory.

---

## 3. Running the drill

```bash
docker compose exec worker python -m app.backup drill            # newest snapshot
docker compose exec worker python -m app.backup drill 2026-09-15 # a specific one
```

It restores into a scratch database called `nigraan_restore_drill`, reads a real
incident out of it, follows that incident's `clip_url` to the mirrored object,
and **decodes the video with OpenCV, all the way to the end**, comparing the
frame count against the container's claim. Opening the file and reading one
frame is not enough and that was measured: a real clip cut to 3% of its bytes
still opened, still reported its full frame count, and still returned frame 1.

**It cannot touch the live database.** `_libpq_url` refuses the live database by
name, every statement goes to the scratch database, and that database is dropped
in a `finally` — a drill that leaves debris behind is one people stop running.

Exit code 0 means every step passed. Any failing step is printed beside the ones
that passed, because *which* part of a restore is broken is the whole answer.

---

## 4. Recovering for real

The drill proves the artefacts are good. This is what to do with them when the
estate is actually gone.

### 4.1 Database

```bash
# 1. Stop everything that writes. The pipeline will keep detecting and keep
#    failing to persist, which is noisy but harmless; the API must not be
#    serving reads from a half-restored schema.
docker compose stop api worker beat pipeline triage

# 2. Recreate the database. --clean on an existing one leaves anything the
#    dump does not mention, which is how a "restore" silently keeps stale rows.
docker compose exec postgres psql -U nigraan -d postgres \
  -c 'DROP DATABASE IF EXISTS nigraan WITH (FORCE)' \
  -c 'CREATE DATABASE nigraan'

# 3. Restore. --no-owner because the dump was taken that way; role warnings on
#    stderr are about provenance, not about whether the data arrived. The owner
#    login comes from the worker's own settings, so this works whatever
#    password .env gave the database.
docker compose exec worker sh -c 'pg_restore --no-owner --no-acl \
  --dbname "$(echo "$OWNER_DATABASE_URL" | sed s/+asyncpg//)" \
  /backups/<YYYY-MM-DD>/nigraan.dump'

# 4. Confirm before starting anything.
docker compose exec postgres psql -U nigraan -d nigraan \
  -c 'SELECT count(*) FROM incidents' -c 'SELECT count(*) FROM cameras'
```

**Do not run `alembic upgrade head` before the restore.** The dump carries the
schema *and* the `alembic_version` row. Migrating an empty database first and
then restoring produces a conflict on every table; restore first, then migrate
if the code is newer than the dump.

### 4.2 Evidence

```bash
# mc is not in the backend image; the mirror is plain files, so the bucket is
# refilled with the MinIO client in a throwaway minio-init container, which
# already has MinIO's credentials (from .env) and the bucket's name.
docker compose run --rm --no-deps -v nigraan_backups:/backups:ro \
  --entrypoint sh minio-init -c 'mc mirror --overwrite /backups/objects "local/$BUCKET"'
```

Then verify a clip end to end rather than trusting the count: open an incident
in the operator view and press play. `MINIO_PUBLIC_ENDPOINT` must be set for the
browser to reach presigned URLs — a clip that plays from inside the network and
not from a browser is [D50](IMPLEMENTATION_PLAN.md), and it is easy to re-create
during a restore.

### 4.3 Configuration

`config.json` is a **reference, not an input**. Redacted values read
`***redacted***`; the keys are preserved precisely so a rebuild knows which
secrets have to be supplied. Compare it against `.env` and fill in the four
credentials: `DATABASE_URL`, `REDIS_URL`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`.

### 4.4 Restart

```bash
docker compose up -d
docker compose ps          # every service healthy
curl -fsS localhost:8000/health
```

---

## 5. What this does not cover

Stated rather than discovered, per BDR-005's habit:

- **The secondary disk is a named Docker volume.** In this deployment that is
  the same physical disk as `pgdata`, which defeats the point of a secondary
  disk entirely. A real deployment binds `backups:` to a different device or an
  off-site target; the code is indifferent to which, because it writes to a
  path. **This is the single largest gap in the backup story and it is a
  deployment decision, not a code change.**
- **No off-site copy.** A society office fire takes the estate and its backups
  together. `rsync` of `/backups` to anywhere else closes this and is out of
  scope for the FYP deployment.
- **No encryption at rest.** The dump contains resident names and the mirror
  contains footage of them. On a volume that is meant to be carried off-site,
  that matters; `gpg --symmetric` over the snapshot directory is the smallest
  fix and is not implemented.
- **No verification that the backup is restorable on a *different* host.** The
  drill runs in the container that wrote the dump, so it shares the Postgres
  major version. That is the common case and not the disaster case.

---

## 6. Drill record

| When | Snapshot | Result | What it restored |
|---|---|---|---|
| 2026-09-15 09:12 UTC | `2026-09-15` | **PASSED** | 1,647 incidents · 82 evidence records · 8 cameras · 5 users · 18,262 audit rows, from a 1.3 MB dump. A restored incident's clip decoded **201/201 frames at 640x360** |

Executed with `python -m app.backup drill` inside the `worker` container, against
the snapshot the nightly task had just written. Every step passed; the one
`pg_restore` error is the documented version skew above.

**Three things the first drills found, none of which reading the code would
have:**

1. **The backup could not write at all.** `/backups` is a named Docker volume,
   which Docker initialises from the image's directory at that path — ownership
   included. The image did not create it, so the volume arrived owned by `root`
   and every artefact failed with `EACCES` under uid 10001. The Dockerfile had
   already written this lesson down eight lines earlier, for `/run/secrets`;
   applying it to the second volume was the step that got missed.
2. **`/backups/evidence/evidence/<id>/clip.mp4`.** MinIO keys already begin with
   `evidence/`, so the obvious directory name doubled a path segment. Renamed to
   `objects/` — a cosmetic thing that is not cosmetic at 3am.
3. **The clip check passed on a broken clip.** Opening a file and reading one
   frame proves it is an MP4, nothing more: a real clip cut to 3% of its bytes
   still opened, still reported `201 frames` from the container header, and
   still handed back frame 1 — because frame 1 is inside the first 20 KB. The
   check now decodes to the end and compares the count. Measured, not reasoned
   about: 3% fails at 2/201, 50% fails at 100/201, 95% passes at 183/201.

### Re-running it

The drill is safe to run at any time — it builds and drops its own scratch
database, and refuses the live one by name. It is worth re-running whenever the
Postgres image, the base image or the evidence schema changes, which are the
three things that would break a restore silently.

**In development, restart the worker after changing backup code.** The API runs
under `uvicorn --reload`; a Celery worker does not, and holds the modules it
imported at start. A rename that had already landed in the source was still
mirroring to the old path until `docker compose restart worker`.
