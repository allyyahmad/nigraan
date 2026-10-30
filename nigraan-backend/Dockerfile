# syntax=docker/dockerfile:1
# Runtime image for both the API and the Celery worker.
#
# One image, two commands. The worker needs the same dependency set and the same
# application code as the API, so a second Dockerfile would only create a way
# for the two to drift.
#
# Python 3.11 matches .github/workflows/ci.yml and the local venvs. A mismatch
# here would let a dependency resolve to a different version inside the
# container than in the tests that gate the merge.
FROM python:3.11-slim

# PIP_DEFAULT_TIMEOUT / PIP_RETRIES: pip's defaults are a 15 s socket timeout
# and 5 retries, which give up partway through on a slow link and fail the whole
# build. Raised because this has already happened once.
#
# There is deliberately no PIP_NO_CACHE_DIR here. It is the usual idiom for
# keeping images small, but it would defeat the cache mount below — and the
# mount keeps the image exactly as small anyway, because a cache mount is not
# part of any layer.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_DEFAULT_TIMEOUT=120 \
    PIP_RETRIES=10

# libgomp1     — onnxruntime's OpenMP runtime; `import onnxruntime` fails without it.
# libglib2.0-0 — opencv-python-headless links glib even with no GUI support compiled in.
# curl         — the HEALTHCHECK below. ~250 KB, and without it Compose cannot
#                distinguish "container started" from "application is serving".
# postgresql-client — FR-M13-08's nightly `pg_dump` (task 6.7). **This lands
#                client 17 against a server on 15**, which the comment here
#                first claimed would be 15 for 15 — `python:3.11-slim` tracks
#                Debian trixie now, not bookworm. That direction is the
#                supported one (a newer pg_dump reads an older server, and
#                writes a dump that newer tools restore), and the drill exists
#                to find out rather than to assume. Pinning both to 15 via
#                apt.postgresql.org is the change to make if a restore ever
#                disagrees — which is a thing to learn from a drill at 09:00,
#                not from a recovery at 3am.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      libgomp1 \
      libglib2.0-0 \
      curl \
      postgresql-client \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /srv

# ── Dependency layer, cached independently of application code ────────────────
#
# `pip install -e .` needs the package importable at install time, but copying
# all of app/ first would invalidate this layer on every source edit and
# reinstall onnxruntime (~200 MB) each time. pyproject.toml plus a bare
# app/__init__.py is enough for setuptools to discover the `app` package and
# write the editable path hook; the real sources arrive in the next layer and
# are found through that hook at runtime.
#
# **`pyproject.toml` declares the ranges; `requirements.lock` pins the exact
# versions, and the image installs the pins (O-28).** Until 2026-10-14 the image
# installed straight from the ranges, so each build froze whatever was newest on
# the day its cached layer was made. Six images built weeks apart ended up on
# three different SQLAlchemy releases, and CI — resolving fresh on every run —
# met SQLAlchemy 2.1 the week it shipped while the stack stayed on 2.0. Same
# code, different libraries, different results. requirements.txt still exists
# and duplicates the ranges by hand — see nigraan-backend/README.md.
COPY pyproject.toml requirements.lock ./
COPY app/__init__.py ./app/__init__.py
# The cache mount is what stops every rebuild re-downloading the whole
# dependency set. It lives in the builder, never in the image, so wheels are
# reused across builds while the layer stays exactly as small as before.
#
# This matters more than it looks. Any edit to pyproject.toml invalidates this
# layer, and a cold re-download on a slow link is measured in tens of minutes.
# **`pipeline` is installed from plan task 2.0.** It was left out through Phase 1
# because nothing imported it — opencv, onnxruntime and the numpy they pull in
# are ~190 MB, and every rebuild was downloading all of it to support seven empty
# `__init__.py` files. Task 2.5 (`MotionStackBuilder`) is the first code that
# actually needs numpy, so it goes back in here rather than at the top of the
# phase. The libGL and glib packages installed above were always waiting for it.
#
# Two steps: the pinned set first, then the project itself with `--no-deps`, so
# nothing outside the lock can be resolved in behind it.
#
# **Then precompile every module's bytecode, here, while the build is still
# root — measured as the floor under O-13's slow health probe.** The official
# `python:3.11-slim` image strips all `.pyc` files to save space, this image
# sets `PYTHONDONTWRITEBYTECODE=1`, and it runs as the non-root `nigraan` user
# who could not write a cache anyway. So every Python process compiled the
# standard library from source, every time it started — and the editable
# install's import hook pulls in `pathlib`, `re`, `collections` and
# `contextlib` on *every* start, so even `python -c pass` paid for it. Measured
# in the worker image, best of three:
#
#     bare start                0.99 s  ->  0.27 s
#     import redis              4.17 s  ->  1.48 s
#     the health-probe import   3.67 s  ->  1.38 s
#     import celery_app         5.20 s  ->  2.20 s
#
# for +20 MB and ~20 s of build. It surfaced when four services went unhealthy
# on a loaded host: they were working, but their probes compiled the standard
# library before they could answer, and timed out. `/usr/local/lib` rather than
# a versioned path, so a minor-version bump of the base image stays covered.
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install --upgrade pip \
 && python -m pip install -r requirements.lock \
 && python -m pip install --no-deps -e . \
 && python -m compileall -q -j 0 /usr/local/lib

# ── Application layer ─────────────────────────────────────────────────────────
COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY tests ./tests

# Two directories outside /srv are written by this image, and both are named
# volumes that must arrive owned by uid 10001 — see the note on /run/secrets
# below, which is the same mechanism for the same reason. Postgres, Redis and
# MinIO each own their own volume inside their own container.
RUN useradd --create-home --uid 10001 nigraan \
 && chown -R nigraan:nigraan /srv \
 # /run/secrets holds the JWT keypair. It is created here, owned by the
 # non-root user, because Docker initialises a new named volume from the
 # image's directory at that path — ownership included. Without this the
 # volume arrives owned by root and `keys-init`, which runs as uid 10001,
 # cannot write the key it exists to generate.
 #
 # In production this is covered by Docker's own secrets tmpfs instead, so
 # nothing here affects a real deployment.
 && mkdir -p /run/secrets \
 && chown nigraan:nigraan /run/secrets \
 && chmod 700 /run/secrets \
 # /backups is FR-M13-08's secondary disk, and it needs exactly the same
 # treatment — which was learnt the same way, by running the backup and
 # watching all three artefacts fail with EACCES against a root-owned volume.
 # The pattern was already written down eight lines above; applying it to the
 # second volume was the step that got missed.
 #
 # 700: the dump carries resident names and the mirror carries footage of
 # them. Nothing but this user has any business reading either.
 && mkdir -p /backups \
 && chown nigraan:nigraan /backups \
 && chmod 700 /backups \
 # /exports is FR-M10-09b's active-learning export, and it needed exactly
 # the same treatment — **which I discovered by repeating the mistake**. The
 # note above was written for /backups in task 6.7 and did not generalise
 # into a habit: the volume mounted root-owned and the worker could not
 # write a training set. Any new named volume this image writes to belongs
 # here.
 #
 # 700: the export is blurred footage of residents. Blurred is not public.
 && mkdir -p /exports \
 && chown nigraan:nigraan /exports \
 && chmod 700 /exports
USER nigraan

EXPOSE 8000

# No HEALTHCHECK here, deliberately.
#
# This image runs in two roles: uvicorn serving HTTP, and a Celery worker that
# listens on no port at all. An image-level healthcheck is inherited by both,
# so any probe written here is wrong for one of them — an HTTP check against
# :8000 leaves the worker permanently `unhealthy` and blocks `up --wait`.
#
# The image does not know which role it has been given, so it does not assert
# one. docker-compose.yml defines a probe per service alongside the command
# that determines what "healthy" means.

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
