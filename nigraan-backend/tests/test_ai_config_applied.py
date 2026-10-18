"""Saved and applied are different claims — F2 scene 6, FR-M13-05.

Live against the stack: a real change to a setting is answered as saved, and
the running pipeline, which re-reads the row on `config:pipeline` and then
records the version it applied, makes `GET /admin/ai-config` say it is applied
within FR-M13-05's five seconds. The value is put back afterwards.
"""

from __future__ import annotations

import asyncio
import os

import httpx
import pytest

from tests import signin

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")


def _running() -> bool:
    """The API, and a pipeline whose heartbeat it can see."""
    try:
        with httpx.Client(base_url=E2E_URL, timeout=10) as client:
            headers = {"Authorization": f"Bearer {signin.token('admin')}"}
            return client.get("/admin/ai-config", headers=headers).json()["pipeline_running"]
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _running(), reason="needs the stack with its pipeline running")


async def test_a_change_is_applied_by_the_running_pipeline_within_five_seconds():
    async with httpx.AsyncClient(base_url=E2E_URL, timeout=30) as client:
        tokens = await signin.alogin(client, "admin")
        client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
        before = (await client.get("/admin/ai-config")).json()
        original = before["chaos_threshold"]
        changed = round(original + 0.01, 4)
        try:
            saved = (
                await client.patch("/admin/ai-config", json={"chaos_threshold": changed})
            ).json()
            assert saved["chaos_threshold"] == changed
            for _ in range(25):
                now = (await client.get("/admin/ai-config")).json()
                if now["pipeline_current"]:
                    break
                await asyncio.sleep(0.2)
            else:
                pytest.fail("the running pipeline did not apply the change within five seconds")
            assert now["updated_at"] != before["updated_at"], "a real change moved the version"
            assert now["pipeline_applied_at"] >= saved["updated_at"]
        finally:
            await client.patch("/admin/ai-config", json={"chaos_threshold": original})
