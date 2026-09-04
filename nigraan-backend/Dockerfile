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

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# libgomp1     — onnxruntime's OpenMP runtime; `import onnxruntime` fails without it.
# libglib2.0-0 — opencv-python-headless links glib even with no GUI support compiled in.
# curl         — the HEALTHCHECK below. ~250 KB, and without it Compose cannot
#                distinguish "container started" from "application is serving".
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      libgomp1 \
      libglib2.0-0 \
      curl \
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
# pyproject.toml is the single source of dependency truth here. requirements.txt
# still exists and duplicates it — see nigraan-backend/README.md.
COPY pyproject.toml ./
COPY app/__init__.py ./app/__init__.py
RUN python -m pip install --upgrade pip \
 && python -m pip install -e ".[dev]"

# ── Application layer ─────────────────────────────────────────────────────────
COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY tests ./tests

# Nothing in this image writes outside /srv: Postgres, Redis and MinIO each own
# their own named volume inside their own container.
RUN useradd --create-home --uid 10001 nigraan \
 && chown -R nigraan:nigraan /srv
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
