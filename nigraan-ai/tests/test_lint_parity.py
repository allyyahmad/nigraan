"""The two Python packages in this repository must be linted the same way.

`nigraan-ai/pyproject.toml` exists to close **O-26**: this package had no
linter at all while `nigraan-backend` had been linted and format-checked since
Phase 1. Copying the backend's rules fixed that *once*. This test is what keeps
it fixed — without it, the next rule added to the backend leaves the evaluation
harness, the code computing every accuracy number this project reports, one
rule behind, and nothing says so.

**The divergences below are deliberate and enumerated.** A difference that is
not on this list fails, which is the point: drift should require a decision,
not an omission.
"""

from __future__ import annotations

import pathlib
import sys

import pytest

BACKEND = pathlib.Path(__file__).resolve().parents[2] / "nigraan-backend" / "pyproject.toml"
AI = pathlib.Path(__file__).resolve().parents[1] / "pyproject.toml"

# `tomllib` is standard library from 3.11. CI pins 3.11 for this job, so this
# test runs there; the skip only covers an older local interpreter.
needs_tomllib = pytest.mark.skipif(
    sys.version_info < (3, 11), reason="tomllib needs 3.11; CI runs this job on 3.11"
)

# Keys allowed to differ, each with the reason it does.
ALLOWED = {
    # Both packages extend-exclude something; *what* differs. The backend excludes
    # `alembic/versions` (generated migrations), this package excludes
    # `notebooks` (Kaggle transcripts). Neither path exists on the other side.
    ("tool.ruff", "extend-exclude"),
}


def _load(path: pathlib.Path) -> dict:
    import tomllib

    with open(path, "rb") as fh:
        return tomllib.load(fh)


def _ruff(doc: dict) -> dict:
    return doc.get("tool", {}).get("ruff", {})


@needs_tomllib
def test_both_packages_are_configured():
    """A missing file here is the O-26 regression itself, not a skip."""
    assert BACKEND.exists(), f"backend pyproject missing at {BACKEND}"
    assert AI.exists(), f"this package's ruff config is the whole point of O-26: {AI}"


@needs_tomllib
@pytest.mark.parametrize("key", ["line-length", "target-version"])
def test_the_basics_match(key):
    """Different line lengths across one repository means every cross-package
    move reformats a file and the diff buries the change inside it."""
    backend, ai = _ruff(_load(BACKEND)), _ruff(_load(AI))
    assert ai.get(key) == backend.get(key), (
        f"{key}: backend={backend.get(key)!r} ai={ai.get(key)!r} — "
        "copy the backend's value or record the divergence in ALLOWED"
    )


@needs_tomllib
def test_the_same_rules_are_selected():
    """**The drift that actually happens.** Somebody adds a rule family to the
    backend — the package they are working in — and this one keeps passing."""
    backend = set(_ruff(_load(BACKEND)).get("lint", {}).get("select", []))
    ai = set(_ruff(_load(AI)).get("lint", {}).get("select", []))
    assert ai == backend, (
        f"selected rules differ — only in backend: {sorted(backend - ai)}, "
        f"only in nigraan-ai: {sorted(ai - backend)}"
    )


@needs_tomllib
def test_the_same_rules_are_ignored():
    """An ignore added on one side is the quieter half of the same drift: the
    rule is still selected here, so this package fails on code the backend
    accepts, and the fix looks like a lint error rather than a config gap."""
    backend = set(_ruff(_load(BACKEND)).get("lint", {}).get("ignore", []))
    ai = set(_ruff(_load(AI)).get("lint", {}).get("ignore", []))
    assert ai == backend, (
        f"ignored rules differ — only in backend: {sorted(backend - ai)}, "
        f"only in nigraan-ai: {sorted(ai - backend)}"
    )


@needs_tomllib
def test_per_file_ignores_match_except_where_recorded():
    backend = _ruff(_load(BACKEND)).get("lint", {}).get("per-file-ignores", {})
    ai = _ruff(_load(AI)).get("lint", {}).get("per-file-ignores", {})
    section = "tool.ruff.lint.per-file-ignores"

    shared = (set(backend) | set(ai)) - {k for s, k in ALLOWED if s == section}
    for pattern in sorted(shared):
        assert backend.get(pattern) == ai.get(pattern), (
            f"{section} disagrees on {pattern!r}: "
            f"backend={backend.get(pattern)!r} ai={ai.get(pattern)!r}"
        )


@needs_tomllib
def test_every_recorded_divergence_still_exists():
    """**A list of exceptions nobody prunes stops describing anything.** If a
    divergence has been resolved, this fails so the entry is removed rather
    than left to excuse a future difference it was never about.
    """
    backend, ai = _ruff(_load(BACKEND)), _ruff(_load(AI))
    present = {
        ("tool.ruff", "extend-exclude"): (
            "extend-exclude" in backend
            and "extend-exclude" in ai
            and backend["extend-exclude"] != ai["extend-exclude"]
        ),
    }
    for entry in ALLOWED:
        assert present.get(entry), (
            f"{entry} is recorded as a deliberate divergence but no longer differs — "
            "remove it from ALLOWED"
        )
