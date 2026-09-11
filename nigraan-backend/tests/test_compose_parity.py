"""`make restart` must restart everything that runs the code being changed.

This guards a defect that has landed twice, both times costing a debugging
session: `make restart` listed `api worker` long after `triage` and `beat` were
added, so a fix was verified against a container still executing the previous
version of the file. The symptom is the worst kind — the tests pass, the code
is right, and the running system disagrees.

Same species as `test_ci_parity.py`: two places state the same fact, nothing
made them agree, and the disagreement is silent.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "docker-compose.yml"
MAKEFILE = ROOT / "Makefile"

SOURCE_MOUNT = "./nigraan-backend/app:/srv/app"


def bind_mounting_services() -> tuple[set[str], set[str]]:
    """`(long-running, one-shot)` services that mount the backend source.

    One-shot containers — `restart: "no"` — are separated out because they run
    to completion at `up` and there is nothing to restart. They still need the
    mount, which is a different bug: `keys-init` ran the code baked into the
    image and invoked a module that existed on disk and not in the container.
    """
    text = COMPOSE.read_text(encoding="utf-8")
    mounting: set[str] = set()
    one_shot: set[str] = set()
    current: str | None = None
    for line in text.splitlines():
        # Two-space indent under `services:` is a service name.
        if match := re.match(r"^  ([a-z][a-z0-9-]*):\s*$", line):
            current = match.group(1)
        elif current and SOURCE_MOUNT in line:
            mounting.add(current)
        elif current and re.match(r'^    restart:\s*"?no"?\s*$', line):
            one_shot.add(current)
    return mounting - one_shot, mounting & one_shot


def restart_target_services() -> set[str]:
    text = MAKEFILE.read_text(encoding="utf-8")
    match = re.search(r"^restart:\n\t\$\(COMPOSE\) restart (.+)$", text, re.MULTILINE)
    assert match, "the Makefile has no `restart` target in the expected shape"
    return set(match.group(1).split())


@pytest.mark.skipif(not COMPOSE.exists(), reason="compose file not in this checkout")
def test_restart_covers_every_service_running_the_source():
    mounting, _ = bind_mounting_services()
    restarted = restart_target_services()

    assert mounting, "found no service bind-mounting the backend source — parser drift"
    missing = mounting - restarted
    assert not missing, (
        f"`make restart` does not restart {sorted(missing)}, which run the bind-mounted "
        f"source. A change to app/ would be live in some containers and not others."
    )


@pytest.mark.skipif(not COMPOSE.exists(), reason="compose file not in this checkout")
def test_restart_names_no_service_that_does_not_exist():
    """A typo in the list silently restarts nothing under that name."""
    text = COMPOSE.read_text(encoding="utf-8")
    declared = set(re.findall(r"^  ([a-z][a-z0-9-]*):\s*$", text, re.MULTILINE))
    unknown = restart_target_services() - declared
    assert not unknown, f"`make restart` names services compose does not define: {sorted(unknown)}"


@pytest.mark.skipif(not COMPOSE.exists(), reason="compose file not in this checkout")
def test_every_backend_service_mounts_the_source():
    """Including the one-shots.

    `keys-init` ran `python -m app.core.crypto` from the image while the module
    existed only on disk, because it was the one backend service without the
    mount. A container running a *different* version of the code than every
    other container is the same defect as `make restart` missing a service, and
    it fails at `up` rather than in a way anyone would connect to the edit.
    """
    text = COMPOSE.read_text(encoding="utf-8")
    backend: set[str] = set()
    current: str | None = None
    for line in text.splitlines():
        if match := re.match(r"^  ([a-z][a-z0-9-]*):\s*$", line):
            current = match.group(1)
        elif current and "context: ./nigraan-backend" in line:
            backend.add(current)

    long_running, one_shot = bind_mounting_services()
    mounting = long_running | one_shot
    assert backend, "found no service built from the backend context — parser drift"
    missing = backend - mounting
    assert not missing, (
        f"{sorted(missing)} build from the backend image but do not mount its source, "
        f"so they run whatever was baked in at build time."
    )
