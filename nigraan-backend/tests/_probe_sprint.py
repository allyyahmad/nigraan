"""Drive everything this sprint built, against the running stack.

Not a test suite. `pytest` proves the units behave; this proves the **system**
does — every surface reached over HTTP or through the real Celery task, against
the real Postgres, Redis and MinIO, in the order an operator or an evaluator
would actually touch them.

The distinction has paid for itself repeatedly in this project: task 6.7's
backup could not write a byte and every unit test passed; 5.10's recorder took
down every camera's detection with a `TypeError` while its 74 tests were green.
Both were found by running.

    docker compose exec api python tests/_probe_sprint.py

Prints one line per check and exits non-zero if any fails.
"""

from __future__ import annotations

import os
import subprocess
import sys
import uuid
from datetime import datetime, timedelta, timezone

import httpx

#: Reachable from any container on the compose network. **Run this from the
#: `worker`**, not the `api`: `/backups` and `/exports` are mounted read-only in
#: the API by design — writing a backup or a training set is the worker's job —
#: so a probe that runs the nightly tasks has to live where they run.
#: The first attempt ran in `api` and failed with `Read-only file system`, which
#: is the mounts working, not a defect.
BASE = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")
PASSWORD = "nigraan-dev-1234"  # noqa: S105 — the seeded development password

RESULTS: list[tuple[bool, str, str]] = []


def check(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((ok, name, detail))
    print(f"  [{'ok  ' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    return ok


def token(who: str) -> str:
    r = httpx.post(
        f"{BASE}/auth/login",
        json={"email": f"{who}@nigraan.example", "password": PASSWORD},
        timeout=20,
    )
    r.raise_for_status()
    return r.json()["access_token"]


def head(who: str) -> dict:
    return {"Authorization": f"Bearer {token(who)}"}


def run(*args: str) -> tuple[int, str]:
    proc = subprocess.run(args, capture_output=True, text=True, timeout=600)  # noqa: S603
    return proc.returncode, (proc.stdout + proc.stderr)


# ── the core the sprint must not have broken ──────────────────────────────────


def probe_core() -> None:
    print("\nCORE — the paths every task in this sprint sits on top of")

    r = httpx.get(f"{BASE.replace('/api/v1', '')}/health", timeout=20)
    check("health responds", r.status_code == 200)

    ops = head("operator")
    r = httpx.get(f"{BASE}/incidents?limit=3", headers=ops, timeout=30)
    body = r.json() if r.status_code == 200 else {}
    items = body.get("items", body) if isinstance(body, dict) else body
    check("incidents list", r.status_code == 200, f"{len(items)} returned")

    if items:
        iid = items[0]["incident_id"]
        r = httpx.get(f"{BASE}/incidents/{iid}/evidence", headers=ops, timeout=30)
        check("evidence for an incident", r.status_code in (200, 404), f"HTTP {r.status_code}")

    r = httpx.get(f"{BASE}/incidents", headers={"Authorization": "Bearer nonsense"}, timeout=20)
    check("a bad token is refused", r.status_code == 401, f"HTTP {r.status_code}")


# ── 6.7 — backup and the restore drill ────────────────────────────────────────


def probe_backup() -> None:
    print("\n6.7 — nightly backup and the restore drill (FR-M13-08/08a)")

    code, out = run("python", "-m", "app.backup", "run")
    check("a backup runs", code == 0, out.strip().splitlines()[-1][:60] if out else "")

    code, out = run("python", "-m", "app.backup", "drill")
    passed = "PASSED" in out
    decoded = next((line.strip() for line in out.splitlines() if "clip plays" in line), "")
    check("the restore drill passes", code == 0 and passed, decoded[:80])

    r = httpx.get(f"{BASE}/admin/backups", headers=head("admin"), timeout=30)
    body = r.json() if r.status_code == 200 else {}
    check(
        "backup status is reported",
        r.status_code == 200 and not body.get("stale", True),
        f"age {body.get('age_hours')}h",
    )
    r = httpx.get(f"{BASE}/admin/backups", headers=head("operator"), timeout=20)
    check("backup status is ADMIN-only", r.status_code == 403)


# ── 5.11 — the active-learning export ─────────────────────────────────────────


def probe_export() -> None:
    print("\n5.11 — active-learning export (FR-M10-09/09a/09b), closing D22")

    from app.tasks.export_tasks import build_active_learning_export_task

    summary = build_active_learning_export_task()
    counts = summary["counts"]
    check(
        "all three label sources present",
        all(counts.get(k, 0) > 0 for k in ("dismissal", "missed_detection", "guard_outcome")),
        str(counts),
    )

    from pathlib import Path

    rows = Path(summary["directory"]) / "samples.jsonl"
    body = rows.read_text(encoding="utf-8") if rows.exists() else ""
    check("no restricted object in the export", "restricted/" not in body, f"{len(body)} bytes")

    from app.export.service import BiasedExportError, bias_guard

    try:
        bias_guard({"dismissal": 99, "missed_detection": 0, "guard_outcome": 0})
        check("an all-negative export is refused", False, "the guard did not fire")
    except BiasedExportError:
        check("an all-negative export is refused", True)

    r = httpx.get(f"{BASE}/admin/exports", headers=head("admin"), timeout=30)
    body = r.json() if r.status_code == 200 else {}
    check("export size is reported", r.status_code == 200, f"{body.get('total_mb')} MB")


# ── 5.10 — Re-ID ──────────────────────────────────────────────────────────────


def probe_reid() -> None:
    print("\n5.10 — Re-ID trail (FR-M04-01…07)")

    ops = head("operator")
    body = httpx.get(f"{BASE}/incidents?limit=1", headers=ops, timeout=30).json()
    items = body.get("items", body) if isinstance(body, dict) else body
    if not items:
        check("an incident to draw a trail for", False, "none found")
        return
    iid = items[0]["incident_id"]

    r = httpx.get(f"{BASE}/incidents/{iid}/trail/candidates", headers=ops, timeout=30)
    check("trail candidates", r.status_code == 200, f"{len(r.json())} candidates")

    r = httpx.get(f"{BASE}/incidents/{iid}/trail", headers=ops, timeout=30)
    check("a trail without a subject is refused", r.status_code == 422, "FR-M04-04a")

    r = httpx.get(
        f"{BASE}/incidents/{iid}/trail",
        params={"subject_sighting_id": str(uuid.uuid4())},
        headers=ops,
        timeout=30,
    )
    check("an unknown subject is a 404", r.status_code == 404)

    r = httpx.get(f"{BASE}/incidents/{iid}/trail/candidates", headers=head("guard"), timeout=20)
    check("a trail is operator-and-above", r.status_code == 403)

    from app.pipeline.reid.embedder import build_embedder

    check(
        "no weights means no stub embedder",
        build_embedder() is None,
        "declines rather than inventing vectors (O-25)",
    )


# ── 5.5 — the K-of-N aggregator ───────────────────────────────────────────────


async def probe_aggregator() -> None:
    print("\n5.5 — K-of-N escalation window (FR-M03-05/05a)")

    import redis.asyncio as aioredis

    from app.core.config import settings
    from app.pipeline.tier1.aggregator import EscalationWindow

    client = aioredis.from_url(settings.REDIS_URL)
    window = EscalationWindow(client, uuid.uuid4())
    now = datetime.now(timezone.utc)
    try:
        await window.clear()
        verdicts = [
            await window.record(anomalous=True, at=now + timedelta(seconds=i), k=3, n=5)
            for i in range(3)
        ]
        final = verdicts[-1]
        check(
            "K of N escalates against real Redis", final.escalate, f"{final.anomalous_in_window}/3"
        )
        check(
            "the onset is the run's first sample",
            final.onset is not None and abs((final.onset - now).total_seconds()) < 1,
            "FR-M03-05a",
        )
        check("the window is consumed on escalation", await window.depth() == 0)
    finally:
        await window.clear()
        await client.aclose()


# ── 5.8 — shadow mode ─────────────────────────────────────────────────────────


def probe_shadow() -> None:
    print("\n5.8 — shadow mode and the SC-9 rate (FR-M10-06/07)")

    code, out = run("python", "-m", "app.shadow_report", "--hours", "24")
    measured = "shadow alerts over" in out
    check(
        "the SC-9 report renders",
        measured or "Nothing was measured" in out,
        out.splitlines()[-1][:70] if out else "",
    )
    if measured:
        check(
            "a missed SC-9 exits non-zero",
            code == 1,
            "so a dry run can be checked by a script",
        )


# ── 5.7 — the evaluation harness ──────────────────────────────────────────────


def probe_matching() -> None:
    print("\n5.7 — event-level matching (SRS §9.1)")

    sys.path.insert(0, "/srv/_ai")
    try:
        from evaluation.matching import Event, match
        from evaluation.report import ThreeSetReport
    except ImportError:
        check("evaluation harness importable", False, "nigraan-ai not mounted in this container")
        return

    truth = [Event("Fighting", 10, 20)]
    spam = [Event("Fighting", 10 + i * 0.5, 20 + i * 0.5) for i in range(20)]
    score = match(spam, truth).classes["Fighting"]
    check(
        "one-to-one holds",
        (score.true_positives, score.false_positives) == (1, 19),
        "20 predictions over one event = 1 TP, 19 FP",
    )
    check(
        "no combined figure exists", not hasattr(ThreeSetReport({}), "overall_f1"), "EVAL_PLAN §2"
    )


def main() -> int:
    import asyncio

    print("=" * 74)
    print("SPRINT PROBE — everything built this sprint, against the running stack")
    print("=" * 74)

    probe_core()
    probe_backup()
    probe_export()
    probe_reid()
    asyncio.run(probe_aggregator())
    probe_shadow()
    probe_matching()

    failed = [name for ok, name, _ in RESULTS if not ok]
    print("\n" + "=" * 74)
    print(f"{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
    if failed:
        print("FAILED: " + ", ".join(failed))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
