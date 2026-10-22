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


# Since the lock file (O-28), both sides install the exact pins first and then
# the package itself without resolving anything else. Matched loosely enough to
# allow `python -m pip`, a line continuation or extra spaces.
_FROM_LOCK = re.compile(r"pip install\s+-r\s+requirements\.lock")
_PACKAGE_ONLY = re.compile(r"pip install\s+--no-deps\s+-e\s+\.")


def _install_steps(text: str) -> set[str]:
    steps: set[str] = set()
    if _FROM_LOCK.search(text):
        steps.add("requirements.lock")
    if _PACKAGE_ONLY.search(text):
        steps.add("--no-deps -e .")
    return steps


@needs_checkout
def test_ci_installs_the_same_way_as_the_image():
    assert ROOT is not None
    workflow = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    dockerfile = (ROOT / "nigraan-backend" / "Dockerfile").read_text(encoding="utf-8")

    expected = {"requirements.lock", "--no-deps -e ."}
    assert _install_steps(dockerfile) == expected, (
        "the image no longer installs the exact pins from requirements.lock and then the "
        "package alone"
    )
    assert _install_steps(workflow) == expected, (
        "CI does not install the way the image does. Tests that pass locally will fail, "
        "or worse, silently skip, in CI."
    )


@needs_checkout
def test_the_lock_carries_the_pipeline_and_dev_extras():
    """`test_pipeline_seams.py` imports numpy at module scope, so a lock compiled
    without the pipeline extra is a collection error rather than a skip; without
    the dev extra there is no pytest to run anything."""
    assert ROOT is not None
    lock = (ROOT / "nigraan-backend" / "requirements.lock").read_text(encoding="utf-8")
    assert "--extra=pipeline" in lock and "--extra=dev" in lock, (
        "requirements.lock was compiled without the pipeline or dev extra"
    )
    for pin in ("numpy==", "opencv-python-headless==", "onnxruntime==", "pytest=="):
        assert re.search(rf"^{re.escape(pin)}", lock, re.M), (
            f"{pin.rstrip('=')} is not pinned in the lock"
        )


def test_numpy_is_importable_here():
    """The cheap direct check, which runs everywhere.

    If this fails, whatever installed this environment did not install from the
    lock, and the two tests above will tell you which side drifted.
    """
    import numpy  # noqa: F401
