# Nigraan — one entry point for the whole stack.
#
# Start here:  make demo
#
# Requirements: Docker Desktop running, and GNU Make. On Windows:
#   winget install ezwinports.make
# then open a new terminal.
#
# ── A note on how this file is written ────────────────────────────────────────
# Every recipe is a single command, and multi-step targets are expressed as
# make dependencies rather than shell logic. That is deliberate: it means make
# behaves identically whether it picks up sh (Git Bash, WSL, Linux) or cmd.exe
# (PowerShell, cmd) as its shell, so there is no SHELL override here and no
# hidden requirement that /bin/sh exist. Resist adding a recipe with pipes,
# conditionals or && to this file — put it in a Python script and call that.
#
# Two consequences for `echo`, both learned the hard way:
#
#   - A bare `echo` with no argument prints a blank line under sh but the
#     literal "ECHO is off." under cmd. So there are no blank-line echoes here;
#     spacing uses a line of dashes instead.
#   - A quoted string keeps its spacing under sh but prints the quote marks
#     themselves under cmd. So nothing is quoted, which in turn means sh word-
#     splitting collapses runs of spaces — column alignment survives under cmd
#     and degrades to single spaces under sh. Readable in both, which is the
#     bar; do not try to align these with quotes.

COMPOSE := docker compose
# Demo mode (docker-compose.demo.yml): the same stack as deployed. `.env.demo`
# holds what only the demo uses, real email first; development never reads it.
DEMO_COMPOSE := docker compose --env-file .env --env-file .env.demo --env-file .env.lan -f docker-compose.yml -f docker-compose.demo.yml --profile public
# The laptop's Wi-Fi address, found again on every start (scripts/lan_address.py).
LAN_ADDRESS := python scripts/lan_address.py --write .env.lan

.DEFAULT_GOAL := help

.PHONY: help setup lock openapi openapi-schema demo up down stop restart ps logs migrate downgrade revision \
        demo-up dev-up demo-reset-real demo-cameras demo-check demo-run keys seed reseed demo-reset unlock locked reset-password reset-totp empty-estate test test-changed lint shell psql redis ping urls clean nuke

# ── Everyday ──────────────────────────────────────────────────────────────────

help:
	@echo Nigraan - make targets
	@echo ------------------------------------------------------------------
	@echo EVERYDAY
	@echo setup     set up this machine in one step - python scripts/setup.py works without make
	@echo demo      start the stack, run migrations, print URLs
	@echo up        build and start everything, wait until healthy
	@echo down      stop and remove containers, keep the data
	@echo ps        show service status and health
	@echo logs      follow logs from all services
	@echo restart   restart just api and worker, after a config change
	@echo demo-up   demo mode: built console on :8080, no reload, DEBUG off, real email from .env.demo
	@echo dev-up    back to development: reload, DEBUG on, Mailpit
	@echo demo-reset-real  the recorded demo's estate: the real cameras in .env.demo, history, an empty queue
	@echo demo-cameras  only update the real cameras' addresses from .env.demo
	@echo demo-check  the pre-flight check: services, cameras, phones' address, guards, email, load
	@echo demo-run    the demo's chapters one by one, checking each worked - scripts/demo_run.py
	@echo ------------------------------------------------------------------
	@echo DATABASE
	@echo migrate   alembic upgrade head
	@echo keys      generate the JWT signing keypair if absent
	@echo seed      load demo data - no-op if the database already has any
	@echo reseed    wipe the seeded data and load it again
	@echo empty-estate  wipe everything but the administrator - the F2 demo's start
	@echo demo-reset  a clean estate with 90 days of history, for a demo or rehearsal
	@echo downgrade alembic downgrade by one revision
	@echo revision  autogenerate a migration - make revision M=describe_it
	@echo psql      open a psql prompt
	@echo unlock    clear a lockout without logging in - make unlock EMAIL=a@b.c
	@echo locked    list accounts currently locked or delayed
	@echo reset-password  a temporary password without logging in - make reset-password EMAIL=a@b.c
	@echo reset-totp  forget an account's authenticator - make reset-totp EMAIL=a@b.c
	@echo ------------------------------------------------------------------
	@echo CHECKS
	@echo test      pytest inside the api container
	@echo test-changed  only the tests the uncommitted change can affect - BASE=main for the branch
	@echo lint      ruff check inside the api container
	@echo ping      round-trip a task through the Celery worker
	@echo openapi   refresh the API schema snapshot and the frontend types from it
	@echo ------------------------------------------------------------------
	@echo SHELLS AND CLEANUP
	@echo shell     bash prompt inside the api container
	@echo redis     redis-cli prompt
	@echo clean     down, plus remove orphaned containers
	@echo nuke      DESTROYS the database, evidence and Redis AOF
	@echo ------------------------------------------------------------------
	@echo JavaScript packages are not containerised. Use pnpm run verify.

# One step on a new machine: tools checked, models restored from the team's zip
# and checked, settings, packages, the stack. scripts/setup.py --help for more.
setup:
	python scripts/setup.py

demo: up migrate seed urls

up:
	$(COMPOSE) up -d --build --wait

down:
	$(COMPOSE) down

# Demo mode, for recording and presenting. Builds the console, then lays
# docker-compose.demo.yml over the stack: no reload, DEBUG off, the built console
# served on :8080, and real email from .env.demo. `make dev-up` undoes it.
# Waits for the services the consoles need, not for the pipeline: it reports
# healthy only while a camera streams, and a phone camera not yet started would
# make every start look like a failure.
demo-up:
	pnpm -C nigraan-frontend build
	$(LAN_ADDRESS)
	$(DEMO_COMPOSE) up -d
	$(DEMO_COMPOSE) up -d --wait api worker triage web
	@echo ------------------------------------------------------------------
	@echo Demo mode is up. Console on this laptop: http://localhost:8080
	@python scripts/lan_address.py
	@echo Then: make demo-reset for a clean estate.

# The recorded demo's estate: the real cameras named in .env.demo
# (DEMO_CAMERA_1_URL, DEMO_CAMERA_2_URL), a switched-off camera for recorded
# footage, ninety days of closed history, and an empty queue.
# The pipeline and triage stop first: running, they publish a last detection
# for a camera the reset has just replaced, and it lands in the empty queue.
demo-reset-real:
	$(LAN_ADDRESS)
	$(DEMO_COMPOSE) stop pipeline triage
	$(DEMO_COMPOSE) run --rm api python -m app.demo_reset --yes --real
	$(DEMO_COMPOSE) up -d
	@echo The pipeline reports healthy once a real camera streams: start IP Webcam on the phones.

# A phone's address changed: rewrite the real cameras' addresses, nothing else.
demo-cameras:
	$(LAN_ADDRESS)
	$(DEMO_COMPOSE) up -d api
	$(DEMO_COMPOSE) run --rm api python -m app.demo_reset --cameras

# The demo's conductor (scripts/demo_run.py). Standard-library Python, so
# `python scripts/demo_run.py` works the same without make.
demo-check:
	python scripts/demo_run.py --check

demo-run:
	python scripts/demo_run.py

dev-up:
	$(COMPOSE) --profile public stop web
	$(COMPOSE) up -d
	$(COMPOSE) up -d --wait api worker triage
	@echo Development mode is up. Console: http://127.0.0.1:5173 with pnpm -C nigraan-frontend dev

stop:
	$(COMPOSE) stop

# **Every service that runs application code**, not just the two that existed
# when this target was written.
#
# The API runs uvicorn with `--reload` and picks up an edit on its own. The
# worker, the triage consumer and Beat do not — and `docker compose up -d` will
# not recreate a container whose *configuration* is unchanged, so editing
# consumer code and running `up -d` leaves the old code running. That has
# silently produced two wrong test results: task 2.9's escalation tasks were
# "unregistered" against a worker that predated them, and a zone event took the
# default priority against a consumer that predated the per-zone lookup.
# Every service that bind-mounts the backend source, so a code change is live
# everywhere it runs. **This list has been wrong before**: it said `api worker`
# long after `triage` and `beat` existed, so a fix was verified against a
# process still executing the previous version, twice. `test_compose_parity.py`
# now fails if a bind-mounting service is missing from it.
# Export Bouncer 2's weights. FR-M03-08 needs a ground point from a person
# detection, so without this no Intrusion can fire — and the funnel says so,
# reporting `PERSON` passing 0 of N.
#
# The work is in `scripts/export_person_weights.sh` and
# `scripts/export_reid_weights.sh`, run inside throwaway containers so torch
# never touches the host. Checksums in `models/README.md`.
#
# The Re-ID export is last because it is the one that can fail on purpose: it
# refuses to write a graph containing any parameter that did not come from the
# checkpoint, so a broken run leaves no `osnet_x0_25.onnx` rather than an
# `osnet_x0_25.onnx` full of noise.
weights:
	docker run --rm -v "$(CURDIR)/models:/out" -v "$(CURDIR)/scripts:/scripts:ro" python:3.11-slim sh /scripts/export_person_weights.sh
	docker run --rm -v "$(CURDIR)/models:/out" -v "$(CURDIR)/scripts:/scripts:ro" python:3.11-slim sh /scripts/fetch_face_weights.sh
	docker run --rm -v "$(CURDIR)/models:/out" -v "$(CURDIR)/scripts:/scripts:ro" python:3.11-slim sh /scripts/export_reid_weights.sh
	@echo
	@echo "Compare the checksums above against models/README.md before trusting the files."

# **Refresh the backend's lock file (O-28).** Resolved inside python:3.11-slim,
# not on the host: the pins must be the ones Linux and Python 3.11 resolve,
# because that is what CI and the image install. Existing pins are kept unless
# a package is named for upgrade, so adding one dependency does not drag every
# other version forward with it:
#
#     make lock                                       # add new deps, keep the rest
#     make lock UPGRADE="--upgrade-package fastapi"
#     make lock UPGRADE=--upgrade                     # a deliberate full upgrade
#
# Run the full suite against the result before committing it — upgrading on
# purpose, with the suite run against it, is the whole point.
lock:
	docker run --rm -v "$(CURDIR)/nigraan-backend:/src" -w /src python:3.11-slim sh -c "pip install -q pip-tools && pip-compile --quiet --extra=dev --extra=pipeline --strip-extras --output-file=requirements.lock $(UPGRADE) pyproject.toml"

# **Refresh the frontend's API types (FRONTEND_PLAN.md F1).** The schema is
# dumped from the running api container, which mounts the live backend code,
# into a committed snapshot; the types are generated from that file, not from a
# server. A backend test fails when the API changes and the snapshot does not,
# and a frontend test fails when the types fall behind the snapshot. Run this
# after changing a route or a response model, and commit both files.
openapi: openapi-schema
	pnpm -C nigraan-frontend types:api

openapi-schema:
	$(COMPOSE) exec -T api python -m app.openapi_snapshot > nigraan-frontend/src/types/openapi.json

restart:
	$(COMPOSE) restart api worker triage beat pipeline

ps:
	$(COMPOSE) ps

logs:
	$(COMPOSE) logs -f --tail=100

# ── Database ──────────────────────────────────────────────────────────────────
#
# `run --rm` rather than `exec`, so these work whether or not the stack is
# already up: compose starts the healthy-postgres dependency if it needs to.

migrate:
	$(COMPOSE) run --rm api alembic upgrade head

downgrade:
	$(COMPOSE) run --rm api alembic downgrade -1

revision:
	$(COMPOSE) run --rm api alembic revision --autogenerate -m "$(M)"

# D14: RS256 needs an RSA private key before the API can issue a token.
# Idempotent — regenerating would invalidate every access token in flight.
# `up` runs this automatically via the keys-init service; this target is for
# generating a pair by hand.
keys:
	$(COMPOSE) run --rm api python -m app.auth.keys ensure

# Idempotent, so `demo` stays safe to run twice: a second seed is a no-op.
seed:
	$(COMPOSE) run --rm api python -m app.seed

reseed:
	$(COMPOSE) run --rm api python -m app.seed --reset

# B16: the F2 demo's start, one administrator and nothing configured. Wipes
# everything, as reseed does; `make reseed` brings the full demo data back.
empty-estate:
	$(COMPOSE) run --rm api python -m app.seed --empty

# The final demo's start: six cameras, eight people, 90 days of closed
# incidents and an empty queue the live pipeline fills (app/demo_reset.py).
# The consumers restart, because their streams and groups were removed.
demo-reset:
	$(COMPOSE) run --rm api python -m app.demo_reset --yes
	$(COMPOSE) restart api worker beat triage pipeline

# FR-M01-05: recovery must not depend on the thing that is broken. If the
# control room is locked out the administrator is too, so the unlock path is
# a console command whose authorisation is shell access to the edge server.
unlock:
	$(COMPOSE) run --rm api python -m app.unlock $(EMAIL)

locked:
	$(COMPOSE) run --rm api python -m app.unlock --list

# FR-M01-05a: the same for a forgotten password. The accounts screen resets
# anyone's but the administrator's own, so the last administrator's is reset
# here, by whoever holds the server.
reset-password:
	$(COMPOSE) run --rm api python -m app.reset_password $(EMAIL)

# FR-M01-12: a lost phone. The accounts screen resets anyone's authenticator
# but the administrator's own; this resets any, from the server.
reset-totp:
	$(COMPOSE) run --rm api python -m app.reset_totp $(EMAIL)

psql:
	$(COMPOSE) exec postgres psql -U nigraan -d nigraan

# ── Checks ────────────────────────────────────────────────────────────────────

# **Batched, and not as a convenience.** A single `pytest` run is SIGKILLed by
# the OOM killer at roughly 80% of the suite and reports nothing — and piped
# through `tail`, which is what anyone does with 1,283 progress dots, the shell
# reports the pipeline's exit code and a killed run looks green. The script
# bounds each process and treats exit 137 as its own loud outcome. Measured: 402
# tests in one process pass, 464 are killed, and no single file leaks.
test:
	python scripts/run_tests.py

# Only the tests the uncommitted change can affect (BASE=main for the branch);
# anything shared by everything still runs the whole suite. See the script.
test-changed:
	python scripts/select_tests.py --run --base $(or $(BASE),HEAD)

lint:
	$(COMPOSE) run --rm api ruff check .

ping:
	$(COMPOSE) exec worker celery -A app.tasks.celery_app inspect ping

# ── Shells ────────────────────────────────────────────────────────────────────

shell:
	$(COMPOSE) exec api bash

redis:
	$(COMPOSE) exec redis redis-cli

# ── Information ───────────────────────────────────────────────────────────────

urls:
	@echo ------------------------------------------------------------------
	@echo Nigraan is up.
	@echo API docs        http://localhost:8000/docs
	@echo API health      http://localhost:8000/health
	@echo MinIO console   http://localhost:9001   MINIO_ACCESS_KEY / MINIO_SECRET_KEY in .env (default minioadmin)
	@echo Postgres        localhost:5432          POSTGRES_USER / POSTGRES_PASSWORD in .env (default nigraan)
	@echo Redis           localhost:6379
	@echo ------------------------------------------------------------------
	@echo Sign in as operator@nigraan.example  password nigraan-dev-1234
	@echo Five accounts exist, one per role - make seed prints them all.

# ── Cleanup ───────────────────────────────────────────────────────────────────

clean:
	$(COMPOSE) down --remove-orphans

# Separate from `clean`, and named to be hard to type by accident: -v deletes
# the pgdata, redisdata and miniodata volumes. Every incident, every piece of
# evidence and the Redis append-only file go with them.
nuke:
	$(COMPOSE) down -v --remove-orphans
