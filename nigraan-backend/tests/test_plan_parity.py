"""The implementation plan states its version twice, and the two must agree.

**This guards a defect that ran for nine revisions without anybody noticing.**
`IMPLEMENTATION_PLAN.md` carries a version in its header block and another in
its closing line. Every revision from 3.42 to 3.50 bumped the footer and left
the header at **3.16**, dated a week earlier, with a `Status:` line describing
Phase 4 as the current frontier — while Phase 5 and 6 work was landing
underneath it.

The symptom is the one that makes this worth a test: **the file was correct
everywhere a writer looked and wrong in the first thing a reader sees.** Anyone
opening the plan to find out where the project stood got an answer that was
nine revisions stale, and nothing in the document contradicted it.

Same species as `test_ci_parity.py` and `test_compose_parity.py`: two places
state the same fact, nothing made them agree, and the disagreement is silent.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PLAN = ROOT / "docs" / "IMPLEMENTATION_PLAN.md"

HEADER_VERSION = re.compile(r"^> \*\*Version:\*\*\s*([\d.]+)\s*$", re.M)
HEADER_DATE = re.compile(r"^> \*\*Date:\*\*\s*(\d{4}-\d{2}-\d{2})\s*$", re.M)
FOOTER = re.compile(r"\*End of IMPLEMENTATION_PLAN\.md v([\d.]+) — (\d{4}-\d{2}-\d{2})\.\*")
#: The decision log's own numbering — `| **3.50** | **2026-09-18** | …`
LOG_ENTRY = re.compile(r"^\|\s*\*\*(\d+\.\d+)\*\*\s*\|\s*\*\*(\d{4}-\d{2}-\d{2})\*\*\s*\|", re.M)

#: Skipped inside the container, where only `nigraan-backend/` is mounted —
#: the same convention `test_compose_parity.py` uses. CI runs pytest against
#: the full checkout, which is where this actually guards.
needs_plan = pytest.mark.skipif(not PLAN.exists(), reason="plan not in this checkout")


def plan() -> str:
    return PLAN.read_text(encoding="utf-8")


@needs_plan
def test_the_header_and_footer_versions_agree():
    """**The check that would have caught nine revisions of drift.**"""
    body = plan()
    header = HEADER_VERSION.search(body)
    footer = FOOTER.search(body)

    assert header, "the plan should state a version in its header"
    assert footer, "the plan should state a version in its closing line"
    assert header.group(1) == footer.group(1), (
        f"header says v{header.group(1)} and the footer says v{footer.group(1)}; "
        "a reader opening the plan sees the header first"
    )


@needs_plan
def test_the_header_and_footer_dates_agree():
    body = plan()
    header = HEADER_DATE.search(body)
    footer = FOOTER.search(body)

    assert header and footer
    assert header.group(1) == footer.group(2), (
        f"header dated {header.group(1)}, footer dated {footer.group(2)}"
    )


@needs_plan
def test_the_decision_log_is_numbered_in_order():
    """The log's own sequence, checked as a sequence rather than as a number.

    **Not compared against the document version, which is a separate count.**
    The first draft asserted `version >= newest log entry` and failed: the
    header reads v3.37 while the newest record is 3.50, and both are correct —
    one numbers the document's revisions, the other numbers decisions. Asserting
    a relationship between them would have invented a rule the plan never had.

    `float` is wrong here too: `3.9` and `3.50` are dotted sequence numbers, so
    `float("3.9") > float("3.50")` gets the order backwards.
    """
    entries = LOG_ENTRY.findall(plan())
    assert entries, "the decision log should have entries"

    numbers = [tuple(int(part) for part in number.split(".")) for number, _ in entries]
    assert numbers == sorted(numbers), "decision-log entries should read in order"
    assert len(numbers) == len(set(numbers)), "two records share a number"


@needs_plan
def test_the_status_line_exists_and_names_a_phase():
    """A `Status:` that has stopped being edited is worse than none — it is the
    first thing a reader trusts. This cannot check that it is *true*, only that
    it is present and specific enough to be falsifiable.
    """
    body = plan()
    status = re.search(r"^> \*\*Status:\*\*(.+)$", body, re.M)
    assert status, "the plan should carry a Status line"
    assert re.search(r"Phase\s+\d", status.group(1)), (
        "the Status line should name which phases stand where"
    )


#: Tasks struck through in a phase table — `| ~~**5.7**~~ | …`
DONE_TASK = re.compile(r"\|\s*~~\*\*(\d+\.\d+[a-z]?)\*\*~~")


@needs_plan
def test_no_completed_task_is_still_described_as_remaining():
    """**The status line goes stale silently, and this is what catches it.**

    Version drift was caught by comparing two markers; a stale `Status:` has no
    second copy to disagree with, so it read *"Remaining Stage 2: 5.8, 5.7"*
    after both were struck through and nothing objected. The one mechanical
    check available is that a task the tables call done must not appear in the
    status line's remaining-work clause.

    It cannot verify the status is *true* — only that it does not contradict
    the tables it sits above. That is a lower bar than being right and a much
    higher one than nothing.
    """
    body = plan()
    done = set(DONE_TASK.findall(body))
    status = re.search(r"^> \*\*Status:\*\*(.+)$", body, re.M)
    assert status, "the plan should carry a Status line"

    marker = "Remaining after that:"
    if marker not in status.group(1):
        return  # phrased another way; nothing mechanical to check
    remaining = status.group(1).split(marker, 1)[1]

    contradictions = sorted(t for t in done if re.search(rf"\b{re.escape(t)}\b", remaining))
    assert not contradictions, (
        f"the status lists {contradictions} as remaining, but the phase tables "
        "strike them through as done"
    )
