"""`requirements.lock` must agree with `pyproject.toml` — O-28.

`pyproject.toml` declares ranges; CI and the image install the exact versions in
`requirements.lock`. Before the lock existed, a range was all anything had, and
it meant "whatever is newest today": CI met SQLAlchemy 2.1 the week it shipped
while the stack's images, built weeks apart, sat on three different 2.0
releases. Same code, different libraries, different results — and the suite was
green throughout, because it only ran where nothing had moved.

**The way a lock goes wrong is quietly.** Somebody adds a dependency to
`pyproject.toml`, forgets `make lock`, and the build installs the old lock —
where the new package is simply absent — so the first sign is an
`ImportError` in an environment nobody is watching. These tests make that a red
build at the commit that caused it.
"""

from __future__ import annotations

import pathlib
import re

import pytest
from packaging.requirements import Requirement

# **Not a plain `import tomllib`.** The backend declares `requires-python =
# ">=3.10"` and `tomllib` joined the standard library in 3.11, so a top-level
# import would break collection of the whole suite on 3.10 — ruff flagged it
# by refusing to sort it with the standard library. CI runs 3.11, so the checks
# run there; an older interpreter skips them and says why.
tomllib = pytest.importorskip(
    "tomllib", reason="tomllib is standard library from Python 3.11; CI runs 3.11"
)

BACKEND = pathlib.Path(__file__).resolve().parents[1]
PYPROJECT = BACKEND / "pyproject.toml"
LOCK = BACKEND / "requirements.lock"

#: The extras CI and the Dockerfile install. `assistant` is deliberately not
#: locked: it pulls a native LLM runtime that neither installs.
LOCKED_EXTRAS = ("dev", "pipeline")

pytestmark = pytest.mark.skipif(
    not LOCK.exists(),
    reason="requirements.lock is not present in this image; rebuild after `make lock`",
)


def _normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _pins() -> dict[str, str]:
    pins: dict[str, str] = {}
    for line in LOCK.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = re.match(r"^([A-Za-z0-9_.\-]+)==([^\s;\\]+)", line)
        assert match, f"requirements.lock has a line that is not an exact pin: {line!r}"
        pins[_normalise(match.group(1))] = match.group(2)
    return pins


def _declared() -> list[Requirement]:
    project = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]
    specs = list(project["dependencies"])
    for extra in LOCKED_EXTRAS:
        specs += project["optional-dependencies"][extra]
    return [Requirement(s) for s in specs]


def test_the_lock_is_parsed_at_all():
    """An empty parse would make the checks below pass vacuously."""
    assert len(_pins()) >= 50


def test_every_declared_dependency_is_pinned():
    """**The forgotten `make lock`.** A dependency added to `pyproject.toml`
    and absent from the lock is not installed by CI or the image at all."""
    pins = _pins()
    missing = [str(r) for r in _declared() if _normalise(r.name) not in pins]
    assert not missing, (
        f"declared in pyproject.toml but not in requirements.lock: {missing}. "
        "Run `make lock` and commit the result."
    )


def test_every_pin_satisfies_its_declared_range():
    """A range tightened in `pyproject.toml` without re-locking leaves the lock
    pinning a version the project no longer claims to support."""
    pins = _pins()
    outside = [
        f"{r.name}=={pins[_normalise(r.name)]} does not satisfy '{r.specifier}'"
        for r in _declared()
        if _normalise(r.name) in pins and pins[_normalise(r.name)] not in r.specifier
    ]
    assert not outside, "\n".join(outside)


def test_greenlet_is_pinned_because_the_asyncio_extra_needs_it():
    """**The dependency that started O-28, pinned by name.**

    `sqlalchemy[asyncio]` is what pulls greenlet in, and since SQLAlchemy 2.1
    nothing else does. `--strip-extras` writes the lock without extras, so the
    lock is only correct if greenlet appears in it as its own pin.
    """
    assert "greenlet" in _pins()
