"""FR-M13-05 driven end to end: does a threshold change reach a running pipeline?

The requirement is *"changes SHALL apply without service restart within 5
seconds"*, and that is a claim about two processes and a Redis channel between
them. A unit test can prove `Gatekeeper.retune` mutates a float; only this can
prove an operator's PATCH reaches the cascade decoding frames in another
container, and how long it took.

Run **on the host**, where `docker logs` is reachable:

    DATABASE_URL=postgresql+asyncpg://nigraan:nigraan@localhost:5432/nigraan \
    REDIS_URL=redis://localhost:6379/0 \
    .venv/Scripts/python -m tests._probe_ai_config
"""

from __future__ import annotations

import asyncio
import sys
import time

import httpx
from sqlalchemy import desc, select

from app.db.session import SessionLocal
from app.models.ai_config import SINGLETON_ID, AIConfig
from app.models.user import AuditLog

API = "http://localhost:8000/api/v1"
PW = "nigraan-dev-1234"  # noqa: S105 — the seeded development password
CONFIG = f"{API}/admin/ai-config"

_http = httpx.AsyncClient(timeout=60)
fails: list[str] = []


def check(condition, label):
    print(("  [ok] " if condition else "  [!!] ") + label, flush=True)
    if not condition:
        fails.append(label)


def note(text):
    print("  ... " + text, flush=True)


def heading(text):
    print("\n== " + text + " ==", flush=True)


async def auth(who: str) -> dict[str, str]:
    r = await _http.post(
        f"{API}/auth/login", json={"email": f"{who}@nigraan.example", "password": PW}
    )
    r.raise_for_status()
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def stored() -> AIConfig | None:
    async with SessionLocal() as db:
        return (
            await db.execute(select(AIConfig).where(AIConfig.config_id == SINGLETON_ID))
        ).scalar_one_or_none()


async def main() -> None:
    admin = await auth("admin")
    operator = await auth("operator")

    # ── the surface ───────────────────────────────────────────────────────────
    heading("the configuration is served (FR-M13-05)")
    r = await _http.get(CONFIG, headers=admin)
    check(r.status_code == 200, f"GET /admin/ai-config -> {r.status_code}")
    body = r.json()
    note(
        f"motion {body['motion_min_ratio']}-{body['motion_max_ratio']} · "
        f"person {body['person_conf_threshold']} · chaos {body['chaos_threshold']}"
    )
    check(
        set(body["applied_today"])
        == {"motion_min_ratio", "motion_max_ratio", "person_conf_threshold", "chaos_threshold"},
        "it says which fields actually reach the pipeline, rather than implying all of them do",
    )
    check(
        "aggregator_k" in body and "aggregator_k" not in body["applied_today"],
        "and the Phase 5 fields are served but honestly marked as not yet live",
    )

    # ── who may change it ─────────────────────────────────────────────────────
    heading("only an admin may change a threshold")
    denied = await _http.patch(CONFIG, json={"chaos_threshold": 0.5}, headers=operator)
    check(denied.status_code == 403, f"an operator is refused -> {denied.status_code}")

    # ── validation ────────────────────────────────────────────────────────────
    heading("values that would break the cascade are refused")
    bad = await _http.patch(CONFIG, json={"motion_min_ratio": 1.5}, headers=admin)
    check(bad.status_code == 422, f"out of range -> {bad.status_code}")

    # The one a per-field validator cannot catch: legal on its own, illegal
    # against the row it merges into.
    current = await stored()
    crossing = await _http.patch(
        CONFIG, json={"motion_min_ratio": current.motion_max_ratio + 0.1}, headers=admin
    )
    check(
        crossing.status_code == 422,
        f"a min above the *stored* max -> {crossing.status_code} (not a 500 from Postgres)",
    )
    check(
        "motion_max_ratio" in str(crossing.json().get("detail", "")),
        "and the message names both sides, so the operator knows what to change",
    )

    empty = await _http.patch(CONFIG, json={}, headers=admin)
    check(empty.status_code == 422, f"an empty patch -> {empty.status_code}")

    # ── the claim itself ──────────────────────────────────────────────────────
    heading("a change reaches the running pipeline within 5 s")
    before = await stored()
    # Nudge rather than replace, and put it back at the end: this is running
    # against the live estate, and leaving the gate wide open would quietly
    # change what every camera detects.
    target = 0.11 if abs(before.chaos_threshold - 0.11) > 1e-6 else 0.13
    note(f"chaos_threshold {before.chaos_threshold} -> {target}")

    sent = time.monotonic()
    r = await _http.patch(CONFIG, json={"chaos_threshold": target}, headers=admin)
    check(r.status_code == 200, f"PATCH -> {r.status_code}")
    check(r.json()["chaos_threshold"] == target, "the response carries the new value")

    row = await stored()
    check(row.chaos_threshold == target, "and it is persisted")
    check(row.updated_by is not None, "with the admin who changed it recorded")

    # The pipeline is a different container. It logs on apply; that line is the
    # only honest observable from here, and its timestamp is the measurement.
    applied = await wait_for_pipeline(target, deadline=10.0)
    elapsed = time.monotonic() - sent
    if applied is None:
        check(False, "the pipeline never reported applying it within 10 s")
    else:
        note(f"pipeline applied it {elapsed:.2f}s after the request returned")
        check(elapsed <= 5.0, f"within FR-M13-05's 5 s budget ({elapsed:.2f}s)")
        check(applied, "and the value it logged is the value that was set")

    # ── audit ─────────────────────────────────────────────────────────────────
    heading("the change is on the record")
    async with SessionLocal() as db:
        entry = (
            await db.execute(
                select(AuditLog)
                .where(AuditLog.action == "AI_CONFIG_CHANGED")
                .order_by(desc(AuditLog.ts))
                .limit(1)
            )
        ).scalar_one_or_none()
    check(entry is not None, "an AI_CONFIG_CHANGED row was written")
    if entry:
        details = entry.details or {}
        check(entry.user_id is not None, "naming who changed it")
        check(entry.ip_address is not None, "and where from")
        check(
            details.get("after", {}).get("chaos_threshold") == target,
            "recording what it became",
        )
        check(
            "chaos_threshold" in details.get("before", {}),
            "and what it was — the question asked after a missed incident",
        )

    # ── put it back ───────────────────────────────────────────────────────────
    heading("restoring the estate")
    restore = await _http.patch(
        CONFIG, json={"chaos_threshold": before.chaos_threshold}, headers=admin
    )
    check(restore.status_code == 200, f"restored to {before.chaos_threshold}")

    await _http.aclose()
    print("\n" + "=" * 60)
    if fails:
        print(f"FAILED ({len(fails)}):")
        for f in fails:
            print("  - " + f)
        sys.exit(1)
    print("all checks passed")


async def wait_for_pipeline(target: float, deadline: float) -> bool | None:
    """Watch for the pipeline's apply line. `None` if it never came.

    **The log is the observable, and deliberately.** Re-reading the row would
    prove the API wrote it, which the caller has already checked; only the other
    container saying it applied the value proves *delivery*, which is what
    FR-M13-05 is a claim about. So this probe must run on the host, where
    `docker logs` is reachable — inside the api container there is no socket and
    this returns `None`.
    """
    import subprocess

    end = time.monotonic() + deadline
    while time.monotonic() < end:
        try:
            # Off the loop: this probe is timing a 5-second budget, and blocking
            # it inside the very coroutine doing the measuring would inflate the
            # number it reports.
            out = await asyncio.to_thread(
                subprocess.run,  # noqa: S603 — fixed argv, no shell
                # `docker` by name: its path differs across Docker Desktop,
                # Linux packages and CI runners, and this is a probe, not a
                # privileged service.
                ["docker", "logs", "--since", "20s", "nigraan-pipeline-1"],  # noqa: S607
                capture_output=True,
                text=True,
                timeout=5,
            )
            haystack = out.stdout + out.stderr
        except Exception:
            return None
        for line in haystack.splitlines():
            if "AI config applied" in line and f"chaos {target:.3f}" in line:
                return True
        await asyncio.sleep(0.25)
    return None


asyncio.run(main())
