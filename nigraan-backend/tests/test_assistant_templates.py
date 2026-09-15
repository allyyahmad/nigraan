"""The assistant's query skill — FR-M12-01/02/07/08, BDR-005.

BDR-005 traded an NL→SQL agent for a closed set of pre-written statements, and
the return on that trade is one sentence in the risk register: R9 drops from
High to Low because *"the escape class does not exist"* rather than being
filtered. That is a claim about the code, and a claim about code that nothing
checks is a comment.

So the first section below does not test behaviour at all. It **walks the AST**
of `templates.py` and fails if any `sql=` is anything other than a plain string
constant — no f-string, no `%`, no `+`, no `.format()`. A future contributor who
needs "just one dynamic column" cannot have it without turning the suite red,
which is the only durable form this guarantee takes.
"""

from __future__ import annotations

import ast
import pathlib
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app.assistant.intent import (
    KeywordResolver,
    Resolution,
    Skill,
    crime_class_in,
    limit_in,
    status_in,
    window_for,
)
from app.assistant.service import validated
from app.assistant.templates import SLOT_NAMES, TEMPLATES, capability_summary
from app.models.incident import CrimeClass

TEMPLATES_SOURCE = pathlib.Path("app/assistant/templates.py")


# ── BDR-005: the model never composes SQL ─────────────────────────────────────


def test_every_template_sql_is_a_literal_constant():
    """**The one to read first.**

    Not "the SQL looks safe" — *the SQL cannot be built*. Any interpolation at
    all, even from a trusted source, reintroduces the class BDR-005 eliminated,
    and it would be introduced by someone reasonable solving a real problem.
    """
    tree = ast.parse(TEMPLATES_SOURCE.read_text(encoding="utf-8"))
    offenders: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.keyword) or node.arg != "sql":
            continue
        value = node.value
        if not (isinstance(value, ast.Constant) and isinstance(value.value, str)):
            offenders.append(f"line {value.lineno}: {type(value).__name__}")
    assert not offenders, f"template SQL must be a plain string constant: {offenders}"


def test_no_template_sql_contains_a_format_placeholder():
    """Belt to the AST check's braces: a literal can still carry `{}` or `%s`
    and be `.format()`-ed by a caller somewhere else."""
    for template in TEMPLATES.values():
        assert "{" not in template.sql, f"{template.template_id} carries a format brace"
        assert "%s" not in template.sql, f"{template.template_id} carries a printf slot"
        assert "';" not in template.sql, f"{template.template_id} carries a statement break"


def test_the_registry_cannot_be_written_to():
    """A `dict` here would let any import point add a statement, skipping the
    review that is the whole of BDR-005's safety argument."""
    with pytest.raises(TypeError):
        TEMPLATES["evil"] = None  # type: ignore[index]


def test_templates_are_frozen_after_import():
    """`FrozenInstanceError` specifically: a frozen dataclass raises that, and
    accepting any exception would also pass if the attribute simply did not
    exist — which is how a renamed field turns a real guarantee into a green
    tick."""
    import dataclasses

    template = next(iter(TEMPLATES.values()))
    with pytest.raises(dataclasses.FrozenInstanceError):
        template.sql = "SELECT 1"  # type: ignore[misc]


def test_every_declared_slot_is_a_known_slot():
    """A slot outside this set cannot be validated by `service.validated`, so it
    would reach the database unchecked."""
    for template in TEMPLATES.values():
        unknown = set(template.slots) - SLOT_NAMES
        assert not unknown, f"{template.template_id} declares unknown slots {unknown}"


def test_every_bind_marker_in_the_sql_is_a_declared_slot():
    """The inverse, and the one that actually bites: a `:foo` in the statement
    that is not in `slots` is never bound, and the query fails at runtime with a
    missing-parameter error rather than at import."""
    import re

    for template in TEMPLATES.values():
        markers = set(re.findall(r"(?<!:):([a-z_]+)\b", template.sql))
        undeclared = markers - set(template.slots)
        assert not undeclared, f"{template.template_id} binds undeclared {undeclared}"


def test_every_declared_slot_is_actually_used():
    """The other direction: a declared slot that appears nowhere in the SQL is a
    value the caller thinks is filtering and is not."""
    for template in TEMPLATES.values():
        for slot in template.slots:
            assert f":{slot}" in template.sql, (
                f"{template.template_id} declares {slot} but never binds it"
            )


def test_every_template_reads_and_never_writes():
    """FR-M12-06 grants SELECT only as defence in depth; this is the first
    depth. A template that wrote would fail against that role at runtime — in
    production, on a Tuesday."""
    forbidden = ("insert ", "update ", "delete ", "drop ", "alter ", "truncate ", "grant ")
    for template in TEMPLATES.values():
        lowered = " ".join(template.sql.lower().split())
        assert lowered.lstrip().startswith("select"), f"{template.template_id} is not a SELECT"
        for word in forbidden:
            assert word not in lowered, f"{template.template_id} contains {word.strip()!r}"


def test_every_template_bounds_its_scan():
    """An unbounded scan is fine in a demo and takes the database out in month
    six, when `incidents` has a year of rows behind it."""
    for template in TEMPLATES.values():
        if not template.slots:
            continue  # camera_health reads a table with one row per camera
        assert "start" in template.slots and "end" in template.slots, (
            f"{template.template_id} has slots but no time window"
        )


# ── FR-M12-01: routing, and refusing to guess ─────────────────────────────────


@pytest.mark.parametrize(
    "question,expected",
    [
        ("how many incidents last week", "incident_count"),
        ("which camera saw the most incidents last week", "incidents_by_camera"),
        ("what kinds of incident did we have last month", "incidents_by_class"),
        ("what is still open", "open_incidents"),
        ("what is our dismissal rate this month", "dismissal_rate"),
        ("what time of day do we get the most incidents", "busiest_hours"),
    ],
)
def test_a_question_routes_to_the_template_it_means(question, expected):
    resolution = KeywordResolver().resolve(question)
    assert resolution.skill is Skill.QUERY
    assert resolution.template_id == expected


@pytest.mark.parametrize(
    "question",
    ["what is the weather", "who won the match", "", "   ", "asdfgh"],
)
def test_an_unrecognised_question_returns_the_capability_summary_not_a_guess(question):
    """FR-M12-01 in as many words. A confident, precise, wrong answer is worse
    than "here is what I can answer" — an operator only has to be misled once."""
    resolution = KeywordResolver().resolve(question)
    assert resolution.skill is Skill.UNKNOWN
    assert resolution.template_id is None


def test_narration_and_briefing_are_routed_away_from_the_query_skill():
    """ "summarise incident 4f2a" contains counting words; a question about one
    incident is not an analytics query."""
    assert KeywordResolver().resolve("brief me on the night shift").skill is Skill.BRIEFING
    assert KeywordResolver().resolve("narrate incident 4f2a").skill is Skill.NARRATION


def test_the_resolution_explains_itself():
    """An assistant that cannot say which question it thought it was answering
    is one an operator cannot correct."""
    resolution = KeywordResolver().resolve("how many fights last week")
    assert resolution.explanation
    assert "7 days" in resolution.explanation


def test_the_capability_summary_matches_the_registry():
    """The chips a user is shown come from here; if they drift from the
    templates, the examples stop working."""
    assert {c["template_id"] for c in capability_summary()} == set(TEMPLATES)


# ── slots ─────────────────────────────────────────────────────────────────────


def test_a_question_with_no_period_still_gets_a_bounded_window():
    start, end, described = window_for("how many incidents")
    assert end > start
    assert (end - start) <= timedelta(days=8)
    assert described


@pytest.mark.parametrize(
    "question,days",
    [("yesterday", 1), ("last week", 8), ("last month", 31), ("last 3 days", 4)],
)
def test_named_periods_are_understood(question, days):
    start, end, _ = window_for(f"how many incidents {question}")
    assert (end - start) <= timedelta(days=days)


def test_an_absurd_period_is_capped_rather_than_scanned():
    start, end, _ = window_for("how many incidents last 100000 days")
    assert (end - start) <= timedelta(days=366)


def test_the_words_people_use_map_onto_the_four_learned_classes():
    assert crime_class_in("how many fights") == CrimeClass.FIGHTING.value
    assert crime_class_in("any theft last week") == CrimeClass.ROBBERY.value
    assert crime_class_in("trespassing") == CrimeClass.INTRUSION.value
    assert crime_class_in("how many incidents") is None


def test_a_status_is_recognised_and_an_invented_one_is_not():
    assert status_in("show me dismissed incidents") == "DISMISSED"
    assert status_in("show me sparkling incidents") is None


def test_a_limit_is_capped():
    assert limit_in("top 5 cameras") == 5
    assert limit_in("top 100000 cameras") == 100
    assert limit_in("cameras") == 10


# ── FR-M12-02: validation treats the resolution as untrusted ──────────────────


def window() -> dict:
    now = datetime.now(timezone.utc)
    return {"start": now - timedelta(days=1), "end": now}


def test_a_template_id_that_does_not_exist_is_refused():
    """Task 6.3 lets a model propose the id. A model that invents one must be
    refused here rather than reaching a lookup that happens to miss."""
    with pytest.raises(HTTPException) as err:
        validated(Resolution(Skill.QUERY, template_id="../../etc/passwd", slots=window()))
    assert err.value.status_code == 422


def test_a_crime_class_outside_the_enum_is_refused():
    with pytest.raises(HTTPException) as err:
        validated(
            Resolution(
                Skill.QUERY,
                template_id="incident_count",
                slots={**window(), "crime_class": "Fighting'; DROP TABLE incidents;--"},
            )
        )
    assert err.value.status_code == 422


def test_a_camera_id_that_is_not_a_uuid_is_refused():
    with pytest.raises(HTTPException) as err:
        validated(
            Resolution(
                Skill.QUERY,
                template_id="incident_count",
                slots={**window(), "camera_id": "1 OR 1=1"},
            )
        )
    assert err.value.status_code == 422


def test_a_missing_window_is_refused_rather_than_defaulted_in_the_service():
    """The resolver supplies a default window; the service does not invent one.
    Two places deciding the same default is how they come to disagree."""
    with pytest.raises(HTTPException) as err:
        validated(Resolution(Skill.QUERY, template_id="incident_count", slots={}))
    assert err.value.status_code == 422


def test_a_valid_resolution_binds_every_declared_slot():
    template, bound = validated(
        Resolution(Skill.QUERY, template_id="incident_count", slots=window())
    )
    assert set(bound) == set(template.slots)


def test_a_uuid_supplied_as_a_string_is_coerced_not_rejected():
    """A model, or a client, will send a uuid as text. Accepting it as a *uuid*
    is different from accepting arbitrary text."""
    camera = uuid.uuid4()
    _, bound = validated(
        Resolution(
            Skill.QUERY,
            template_id="incident_count",
            slots={**window(), "camera_id": str(camera)},
        )
    )
    assert bound["camera_id"] == camera
