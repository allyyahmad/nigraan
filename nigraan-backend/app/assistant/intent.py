"""Which skill, which template, which slots — FR-M12-01 and FR-M12-02.

**Deterministic, and that is the design rather than a shortcut.** FR-M12-05 is
explicit that templated queries execute *"with no model involvement at all"*
when the link is down, so the no-model path cannot be a degraded fallback bolted
on later — it has to be the primary implementation, with a model able to improve
*selection* on top of it. A resolver that only works when a 2 GB model is loaded
would fail the partition requirement on the day it matters.

So this module answers three questions with rules:

1. **Which skill?** (FR-M12-01) — a templated query, a narration, a briefing, or
   none of them. "None" returns the capability summary rather than a guess.
2. **Which template?** — scored keyword overlap against a closed set.
3. **Which slots?** — a date window, a crime class, a camera, a status, a limit.

**Nothing here produces SQL.** It produces a `template_id` and a dict of slot
*values*. See `templates.py` for why that distinction is the whole of BDR-005.

**The seam for a model is `TemplateResolver`.** Task 6.3 adds an implementation
that asks the local model to pick the template and fill the slots; it returns
the same two things this one does, and is checked against the same closed set,
so a model that hallucinates a template name is rejected rather than executed.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Protocol, runtime_checkable

from app.assistant.templates import TEMPLATES
from app.models.incident import CrimeClass, IncidentStatus


class Skill(str, Enum):
    """FR-M12-01's three skills, plus the honest fourth answer."""

    QUERY = "QUERY"
    NARRATION = "NARRATION"
    BRIEFING = "BRIEFING"
    #: Not an error. FR-M12-01: *"Unrecognised intents SHALL return a capability
    #: summary with example prompts rather than attempting a free-form answer."*
    UNKNOWN = "UNKNOWN"


#: How strong a template's keyword overlap must be before it is chosen at all.
#: Below this the question is answered with the capability summary. Guessing a
#: template produces a confident, precise, wrong answer — which is worse than
#: saying "I can answer these things" — and an operator only has to be misled
#: once to stop trusting the feature.
MIN_SCORE = 2

_NARRATION_HINTS = (
    "narrate",
    "describe",
    "what happened",
    "summarise incident",
    "summarize incident",
    "report on",
)
_BRIEFING_HINTS = ("briefing", "handover", "overnight", "brief me", "shift summary")

#: Words that carry no signal about which template is meant. Left in, they give
#: every template the same score and the highest-listed one always wins.
_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "at",
        "by",
        "did",
        "do",
        "does",
        "for",
        "from",
        "had",
        "has",
        "have",
        "how",
        "in",
        "is",
        "it",
        "many",
        "me",
        "much",
        "of",
        "on",
        "or",
        "our",
        "show",
        "that",
        "the",
        "there",
        "to",
        "was",
        "we",
        "were",
        "what",
        "when",
        "which",
        "who",
        "with",
    }
)


@dataclass(frozen=True, slots=True)
class Resolution:
    """What the router decided, and why — the 'why' is logged and shown."""

    skill: Skill
    template_id: str | None = None
    slots: dict[str, object] = field(default_factory=dict)
    score: int = 0
    #: Plain English, shown to the user beside the answer. An assistant that
    #: cannot say which question it thought it was answering is one an operator
    #: cannot correct.
    explanation: str = ""


@runtime_checkable
class TemplateResolver(Protocol):
    """The seam a model-backed resolver implements at task 6.3.

    Whatever fills this returns a `Resolution` naming a template **from the
    closed set**; the service validates the id against `TEMPLATES` regardless of
    who produced it, so a model is never trusted to have named a real one.
    """

    def resolve(
        self, question: str, *, cameras: dict[str, uuid.UUID] | None = None
    ) -> Resolution: ...


def _words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _STOPWORDS]


# ── slots ─────────────────────────────────────────────────────────────────────


def window_for(question: str, *, now: datetime | None = None) -> tuple[datetime, datetime, str]:
    """The date range a question asks about, and how to describe it.

    **A window is always returned.** FR-M12-02 lists date range as a slot and
    every template requires it; a question that names no period gets the last
    seven days rather than an unbounded scan. The description is returned so the
    answer can say *"in the last 7 days"* — an operator reading a number without
    its period will assume whichever one suits them.
    """
    moment = now or datetime.now(timezone.utc)
    today = moment.replace(hour=0, minute=0, second=0, microsecond=0)
    text = question.lower()

    if "yesterday" in text:
        return today - timedelta(days=1), today, "yesterday"
    if "today" in text or "so far today" in text:
        return today, today + timedelta(days=1), "today"
    if "last night" in text or "overnight" in text:
        return today - timedelta(hours=12), today + timedelta(hours=6), "overnight"
    if "last week" in text or "past week" in text:
        return today - timedelta(days=7), today + timedelta(days=1), "the last 7 days"
    if "last month" in text or "past month" in text:
        return today - timedelta(days=30), today + timedelta(days=1), "the last 30 days"
    if "this month" in text:
        start = today.replace(day=1)
        return start, today + timedelta(days=1), "this month"

    explicit = re.search(r"last (\d{1,3}) (day|days|week|weeks|hour|hours)", text)
    if explicit:
        count = int(explicit.group(1))
        unit = explicit.group(2)
        if unit.startswith("hour"):
            return moment - timedelta(hours=count), moment, f"the last {count} hours"
        days = count * (7 if unit.startswith("week") else 1)
        # Bounded: "last 100000 days" is not a question, it is a table scan.
        days = min(days, 365)
        return today - timedelta(days=days), today + timedelta(days=1), f"the last {days} days"

    return today - timedelta(days=7), today + timedelta(days=1), "the last 7 days"


def crime_class_in(question: str) -> str | None:
    """A crime class named in the question, or `None`.

    Matched against the enum rather than a word list, so a class added to
    `CrimeClass` is understood here without a second place to update — and a
    word that is not a class can never reach a query.
    """
    text = question.lower()
    for member in CrimeClass:
        if member.value.lower() in text:
            return member.value
    # The words people actually use, mapped onto the four learned classes.
    for word, member in (
        ("fight", CrimeClass.FIGHTING),
        ("brawl", CrimeClass.FIGHTING),
        ("assault", CrimeClass.ASSAULT),
        ("robbery", CrimeClass.ROBBERY),
        ("theft", CrimeClass.ROBBERY),
        ("shoot", CrimeClass.SHOOTING),
        ("intrusion", CrimeClass.INTRUSION),
        ("trespass", CrimeClass.INTRUSION),
    ):
        if word in text:
            return member.value
    return None


def status_in(question: str) -> str | None:
    text = question.lower()
    for member in IncidentStatus:
        if member.value.lower().replace("_", " ") in text or member.value.lower() in text:
            return member.value
    return None


def camera_in(question: str, cameras: dict[str, uuid.UUID] | None) -> uuid.UUID | None:
    """A camera named in the question, matched against real camera names.

    **Longest name first.** "Main gate — entry" and "Main gate — exit" share a
    prefix, and matching the shorter one first would answer a question about the
    exit with the entry's numbers and never mention it.
    """
    if not cameras:
        return None
    text = question.lower()
    for name in sorted(cameras, key=len, reverse=True):
        if name.lower() in text:
            return cameras[name]
    return None


def limit_in(question: str, *, default: int = 10) -> int:
    # `\d+`, not `\d{1,3}`: bounding the *match* rather than the value meant
    # "top 100000" did not match at all and fell back to the default, so the cap
    # below — the thing actually protecting the query — was dead code for
    # exactly the input it exists for. Found by the test that asserts the cap.
    found = re.search(r"\b(?:top|first)\s+(\d+)\b", question.lower())
    if not found:
        return default
    # Capped rather than trusted: this reaches a LIMIT clause, and "top 100000"
    # is a way to ask for the whole table one word at a time.
    return max(1, min(int(found.group(1)), 100))


# ── the router ────────────────────────────────────────────────────────────────


class KeywordResolver:
    """Rules, no model — the implementation FR-M12-05 requires to exist."""

    def resolve(self, question: str, *, cameras: dict[str, uuid.UUID] | None = None) -> Resolution:
        text = (question or "").strip()
        if not text:
            return Resolution(Skill.UNKNOWN, explanation="The question was empty.")

        lowered = text.lower()

        # Skill first (FR-M12-01). Narration and briefing are checked before the
        # query skill because "summarise incident 4f2a" contains counting words
        # too, and a question about one incident is not an analytics query.
        if any(hint in lowered for hint in _BRIEFING_HINTS):
            return Resolution(
                Skill.BRIEFING,
                explanation="Read as a request for a shift briefing.",
            )
        if any(hint in lowered for hint in _NARRATION_HINTS):
            return Resolution(
                Skill.NARRATION,
                explanation="Read as a request to narrate a specific incident.",
            )

        best, best_score = None, 0
        asked = set(_words(lowered))
        for template in TEMPLATES.values():
            vocabulary = set(_words(template.description))
            for example in template.examples:
                vocabulary |= set(_words(example))
            score = len(asked & vocabulary)
            if score > best_score:
                best, best_score = template, score

        if best is None or best_score < MIN_SCORE:
            return Resolution(
                Skill.UNKNOWN,
                score=best_score,
                explanation=(
                    "No template matched this closely enough to answer it without "
                    "guessing. Here is what I can answer."
                ),
            )

        start, end, period = window_for(text)
        slots: dict[str, object] = {}
        if "start" in best.slots:
            slots["start"] = start
        if "end" in best.slots:
            slots["end"] = end
        if "crime_class" in best.slots:
            slots["crime_class"] = crime_class_in(text)
        if "status" in best.slots:
            slots["status"] = status_in(text)
        if "camera_id" in best.slots:
            slots["camera_id"] = camera_in(text, cameras)
        if "zone_id" in best.slots:
            slots["zone_id"] = None
        if "limit" in best.slots:
            slots["limit"] = limit_in(text)

        named = [
            k for k, v in slots.items() if v is not None and k not in ("start", "end", "limit")
        ]
        detail = f" filtered by {', '.join(named)}" if named else ""
        return Resolution(
            skill=Skill.QUERY,
            template_id=best.template_id,
            slots=slots,
            score=best_score,
            explanation=f"{best.description}, over {period}{detail}.",
        )


__all__ = [
    "MIN_SCORE",
    "KeywordResolver",
    "Resolution",
    "Skill",
    "TemplateResolver",
    "camera_in",
    "crime_class_in",
    "limit_in",
    "status_in",
    "window_for",
]
