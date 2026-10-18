"""Running the estate — B4, B5; FR-M13-06, FR-M13-07, FR-M13-09, FR-M10-09b.

Live against the stack: the plain status every role may read, the
administrator's service health, and the audit log browser with its CSV.
"""

from __future__ import annotations

import csv
import io
import os
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from tests import signin

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")


def _reachable() -> bool:
    try:
        return httpx.get(E2E_URL.replace("/api/v1", "/health"), timeout=2.0).status_code == 200
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _reachable(), reason=f"no stack at {E2E_URL}")


@pytest.fixture
async def client():
    async with httpx.AsyncClient(base_url=E2E_URL, timeout=60) as c:
        yield c


def _bearer(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def test_every_role_reads_the_plain_status_and_nobody_anonymous(client):
    assert (await client.get("/system/status")).status_code == 401
    for who in ("operator", "manager"):
        status = (
            await client.get("/system/status", headers=_bearer(await signin.alogin(client, who)))
        ).json()
        assert status["cameras"]["total"] >= status["cameras"]["watching"] >= 0
        assert isinstance(status["detection"]["running"], bool)
        assert status["storage"]["total_bytes"] > status["storage"]["free_bytes"] > 0


async def test_service_health_is_the_administrators(client):
    operator = _bearer(await signin.alogin(client, "operator"))
    assert (await client.get("/admin/health", headers=operator)).status_code == 403
    health = (
        await client.get("/admin/health", headers=_bearer(await signin.alogin(client, "admin")))
    ).json()
    names = {s["name"]: s for s in health["services"]}
    for name in (
        "Database",
        "Message broker",
        "Detection pipeline",
        "Scheduler",
        "Incident triage",
        "Evidence storage",
    ):
        assert name in names, name
        assert names[name]["state"] in {"ok", "down", "unknown"} and names[name]["detail"]
    assert names["Database"]["state"] == "ok", "it answered this very request"
    assert health["disk_total_bytes"] > health["disk_free_bytes"] > 0


async def test_the_audit_log_filters_pages_and_exports(client):
    admin = _bearer(await signin.alogin(client, "admin"))
    me = (await client.get("/auth/me", headers=admin)).json()["user_id"]
    since = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()

    page = (
        await client.get(
            "/admin/audit-logs",
            headers=admin,
            params={"action": "LOGIN", "actor": me, "since": since, "limit": 5},
        )
    ).json()
    assert page["total"] >= 1 and 1 <= len(page["items"]) <= 5
    assert all(i["action"] == "LOGIN" and i["actor_id"] == me for i in page["items"])
    assert page["items"][0]["actor_name"] == "Sana Malik"
    stamps = [i["ts"] for i in page["items"]]
    assert stamps == sorted(stamps, reverse=True), "newest first"

    assert "LOGIN" in (await client.get("/admin/audit-logs/actions", headers=admin)).json()

    exported = await client.get(
        "/admin/audit-logs/export",
        headers=admin,
        params={"action": "LOGIN", "actor": me, "since": since},
    )
    assert exported.status_code == 200 and exported.headers["content-type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(exported.text)))
    assert rows[0][:2] == ["time (UTC)", "action"] and len(rows) - 1 >= page["total"] - 1

    # The export leaves the system, so it is audited too.
    latest = (
        await client.get(
            "/admin/audit-logs", headers=admin, params={"action": "AUDIT_LOG_EXPORTED", "limit": 1}
        )
    ).json()["items"][0]
    assert latest["actor_id"] == me and latest["details"]["action"] == "LOGIN"

    operator = _bearer(await signin.alogin(client, "operator"))
    assert (await client.get("/admin/audit-logs", headers=operator)).status_code == 403
