"""CI must install what the image installs.

**This exists because the two drifted and nobody noticed for a phase.** Plan
task 2.0 added the `pipeline` extra to `nigraan-backend/Dockerfile`; the CI
workflow kept installing `[dev]`. Locally every test passed — the container had
numpy. In CI, `test_pipeline_seams.py` and `test_rtsp_simulator.py` failed to
*collect*, taking 47 tests with them, including the BDR-002/BDR-003 assertions
that the learned classifier has exactly four classes.

A collection error is at least loud. The quieter version of the same problem is
what makes this worth a test: had those modules guarded their imports and
skipped, CI would have gone green while silently testing nothing — the failure
mode this project has already met in the mock layer, in `test_rate_limiting`'s
autouse fixture, and in a socket test that skipped every run.

Runs in a checkout (CI included, where `working-directory` is the backend and
the workflow is one level up). Skips inside the API image, which does not carry
the repository's `.github/`.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest


def _repo_root() -> Path | None:
    """The checkout root, if this is running in one."""
    for parent in Path(__file__).resolve().parents:
        if (parent / ".github" / "workflows" / "ci.yml").is_file():
            return parent
    return None


ROOT = _repo_root()
needs_checkout = pytest.mark.skipif(
    ROOT is None,
    reason="not a checkout — the image carries nigraan-backend, not .github/",
)


def _extras(text: str) -> set[str]:
    """Every extra named in a `pip install -e ".[a,b]"` line."""
    found: set[str] = set()
    for match in re.finditer(r'pip install -e "?\.\[([a-z,\s]+)\]"?', text):
        found |= {part.strip() for part in match.group(1).split(",") if part.strip()}
    return found


@needs_checkout
def test_ci_installs_the_same_extras_as_the_image():
    assert ROOT is not None
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    dockerfile = (ROOT / "nigraan-backend" / "Dockerfile").read_text(encoding="utf-8")

    ci = _extras(workflow)
    image = _extras(dockerfile)

    assert image, "no `pip install -e .[...]` found in the Dockerfile"
    assert ci, "no `pip install -e .[...]` found in the CI workflow"
    assert ci == image, (
        f"CI installs {sorted(ci)} but the image installs {sorted(image)}. "
        "Tests that pass locally will fail — or worse, silently skip — in CI."
    )


@needs_checkout
def test_the_pipeline_extra_is_installed_at_all():
    """`test_pipeline_seams.py` imports numpy at module scope, so without this
    extra it is a collection error rather than a skip."""
    assert ROOT is not None
    dockerfile = (ROOT / "nigraan-backend" / "Dockerfile").read_text(encoding="utf-8")
    assert "pipeline" in _extras(dockerfile), (
        "the image no longer installs the pipeline extra; every numpy-importing "
        "test will fail to collect"
    )


def test_numpy_is_importable_here():
    """The cheap direct check, which runs everywhere.

    If this fails, whatever installed this environment did not install the
    `pipeline` extra — and the two tests above will tell you which side drifted.
    """
    import numpy  # noqa: F401
