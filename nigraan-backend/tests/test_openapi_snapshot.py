"""The committed OpenAPI snapshot must be the schema the API actually serves.

The frontend's types (`nigraan-frontend/src/types/api.ts`) are generated from
`nigraan-frontend/src/types/openapi.json`, and the frontend's own test fails if
they fall behind it. This test is the other half: it fails when a route or a
model changes and the snapshot was not refreshed. Before it existed, the
committed types had drifted to 23 of the 34 live paths without anyone noticing.

Runs where the frontend tree is present: CI, which checks out the whole
repository. The stack's containers mount only the backend, so it skips there.
"""

from __future__ import annotations

import json
import pathlib

import pytest

from app.main import app

ROOT = pathlib.Path(__file__).resolve().parents[2]
SNAPSHOT = ROOT / "nigraan-frontend" / "src" / "types" / "openapi.json"

pytestmark = pytest.mark.skipif(
    not SNAPSHOT.exists(),
    reason="nigraan-frontend/ is not mounted in this environment; CI checks out the whole repository",
)


def _differences(live: dict, snap: dict) -> list[str]:
    lines = []
    live_paths, snap_paths = live.get("paths", {}), snap.get("paths", {})
    for path in sorted(set(live_paths) - set(snap_paths)):
        lines.append(f"  route added:   {path}")
    for path in sorted(set(snap_paths) - set(live_paths)):
        lines.append(f"  route removed: {path}")
    for path in sorted(set(live_paths) & set(snap_paths)):
        if live_paths[path] != snap_paths[path]:
            lines.append(f"  route changed: {path}")
    live_models = live.get("components", {}).get("schemas", {})
    snap_models = snap.get("components", {}).get("schemas", {})
    for name in sorted(set(live_models) | set(snap_models)):
        if live_models.get(name) != snap_models.get(name):
            lines.append(f"  model differs: {name}")
    return lines


def test_snapshot_is_the_schema_the_api_serves() -> None:
    live = app.openapi()
    snap = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    differences = _differences(live, snap)
    assert live == snap, "the OpenAPI snapshot is stale; run `make openapi`.\n" + "\n".join(
        differences or ["  (top-level metadata differs)"]
    )
