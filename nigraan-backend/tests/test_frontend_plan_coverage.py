"""`docs/FRONTEND_PLAN.md` must place every requirement and every route — 6.0.

The frontend restructure is the largest single piece of the project, and the
risk with a plan that size is not a wrong decision but a missing one: a
requirement nobody wrote down, discovered after the screen that should have
satisfied it has shipped. So completeness is checked here rather than trusted.

**Every requirement, not just the visual ones.** The matrix covers all 247 IDs
in `SRS_v2.md`, each placed in a phase or marked `n/a` with its reason. That
removes the judgement about *which* requirements count as frontend, which is
exactly where one slips through. Generating the first version this way found
eight M10 model-performance requirements the hand-written roadmap had missed.

**Every route.** A new endpoint cannot land without the plan saying which
screen uses it, or that none does.

Runs where the repository's `docs/` is present — CI, which checks out the whole
tree. The stack's containers mount only the backend, so it skips there and
says why.
"""

from __future__ import annotations

import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRS = ROOT / "docs" / "SRS_v2.md"
PLAN = ROOT / "docs" / "FRONTEND_PLAN.md"

pytestmark = pytest.mark.skipif(
    not (SRS.exists() and PLAN.exists()),
    reason="docs/ is not mounted in this environment; CI checks out the whole repository",
)

REQUIREMENT_ID = re.compile(r"^(?:FR-M\d+|NFR-[A-Z]+)-\d+[a-z]?$")
PHASES = {f"F{i}" for i in range(10)}
STATUSES = {"todo", "in progress", "done", "n/a", "deferred"}
BLOCKED = re.compile(r"^needs B\d+$")


def _section(doc: str, number: int) -> str:
    """The body of `## <number>.` up to the next level-two heading."""
    match = re.search(rf"^## {number}\. .*?$(.*?)(?=^## |\Z)", doc, re.M | re.S)
    assert match, f"FRONTEND_PLAN.md has no section {number}"
    return match.group(1)


def _rows(section: str, width: int) -> list[list[str]]:
    rows = []
    for line in section.splitlines():
        if not line.startswith("| ") or set(line.replace("|", "").strip()) <= {"-", " "}:
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells and cells[0] in {"ID", "Route", "Item"}:
            continue
        assert len(cells) == width, f"expected {width} cells, got {len(cells)}: {line}"
        rows.append(cells)
    return rows


def _srs_ids() -> list[str]:
    srs = SRS.read_text(encoding="utf-8")
    return re.findall(r"^\| \*\*((?:FR-M\d+|NFR-[A-Z]+)-\d+[a-z]?)\*\*", srs, re.M)


def _requirement_rows() -> list[list[str]]:
    return _rows(_section(PLAN.read_text(encoding="utf-8"), 8), 6)


def _endpoint_rows() -> list[list[str]]:
    return _rows(_section(PLAN.read_text(encoding="utf-8"), 9), 4)


def _backend_items() -> set[str]:
    rows = _rows(_section(PLAN.read_text(encoding="utf-8"), 7), 5)
    return {r[0].strip("*") for r in rows}


# ── requirements ────────────────────────────────────────────────────────────


def test_the_srs_is_parsed_at_all():
    """A regex that matched nothing would make every check below pass."""
    ids = _srs_ids()
    assert len(ids) >= 200, f"only {len(ids)} requirement IDs parsed from the SRS"
    assert len(ids) == len(set(ids)), "the SRS defines an ID twice"


def test_every_srs_requirement_is_in_the_matrix():
    """**The check that makes the plan complete by construction.**"""
    placed = {r[0] for r in _requirement_rows()}
    missing = [i for i in _srs_ids() if i not in placed]
    assert not missing, (
        f"{len(missing)} SRS requirement(s) are not placed in FRONTEND_PLAN.md §8: "
        f"{missing}. Add a row with a phase and surface, or n/a with the reason."
    )


def test_the_matrix_lists_nothing_the_srs_does_not_define():
    """A typo, or a requirement since removed from the SRS, would otherwise
    sit in the plan looking like work."""
    defined = set(_srs_ids())
    unknown = [r[0] for r in _requirement_rows() if r[0] not in defined]
    assert not unknown, f"§8 lists IDs the SRS does not define: {unknown}"


def test_each_requirement_appears_once():
    ids = [r[0] for r in _requirement_rows()]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    assert not duplicates, f"§8 lists these more than once: {duplicates}"


def test_every_row_is_a_requirement_id():
    bad = [r[0] for r in _requirement_rows() if not REQUIREMENT_ID.match(r[0])]
    assert not bad, f"§8 rows whose first cell is not a requirement ID: {bad}"


# ── routes ──────────────────────────────────────────────────────────────────


def _live_routes() -> set[str]:
    from app.main import app

    return {
        f"{method.upper()} {path.replace('/api/v1', '')}"
        for path, operations in app.openapi()["paths"].items()
        for method in operations
    }


def test_every_api_route_is_in_the_endpoint_matrix():
    """A route added to the backend must say which screen uses it, or that
    none does — the section 7 work lands its routes here as it goes."""
    listed = {r[0].strip("`") for r in _endpoint_rows()}
    missing = sorted(_live_routes() - listed)
    assert not missing, f"routes missing from FRONTEND_PLAN.md §9: {missing}"


def test_the_endpoint_matrix_lists_no_route_that_no_longer_exists():
    listed = {r[0].strip("`") for r in _endpoint_rows()}
    stale = sorted(listed - _live_routes())
    assert not stale, f"§9 lists routes the API no longer serves: {stale}"


# ── vocabulary, so the matrices stay machine-readable ───────────────────────


@pytest.mark.parametrize("which", ["requirements", "endpoints"])
def test_phases_and_statuses_use_the_vocabulary(which):
    if which == "requirements":
        rows = [(r[0], r[3], r[5]) for r in _requirement_rows()]
    else:
        rows = [(r[0], r[1], r[3]) for r in _endpoint_rows()]

    problems = []
    for key, phase, status in rows:
        tokens = [t.strip() for t in phase.split(",")]
        if tokens == ["—"]:
            if status not in {"n/a", "deferred"}:
                problems.append(f"{key}: phase '—' but status '{status}'")
        elif not set(tokens) <= PHASES:
            problems.append(f"{key}: unknown phase '{phase}'")
        elif status in {"n/a", "deferred"}:
            problems.append(f"{key}: status '{status}' needs phase '—'")
        if status not in STATUSES and not BLOCKED.match(status):
            problems.append(f"{key}: unknown status '{status}'")
    assert not problems, "\n".join(problems)


def test_blocked_rows_name_a_backend_item_that_exists():
    """`needs B7` must point at a row in §7, or the dependency is invented."""
    items = _backend_items()
    dangling = [
        f"{r[0]} -> {r[5]}"
        for r in _requirement_rows()
        if BLOCKED.match(r[5]) and r[5].split()[-1] not in items
    ]
    assert not dangling, f"rows blocked on backend items §7 does not define: {dangling}"
