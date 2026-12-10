"""Assistant request and response shapes — FR-M12-01/02.

**The response says what it did, not just what it found.** `template_id`,
`explanation` and `parameters` travel with every answer so an operator can see
which question was actually answered and over what period. A bare number with no
statement of the window it covers is the single easiest way for this feature to
mislead somebody — they will assume whichever period suits them.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500)

    @field_validator("question")
    @classmethod
    def _stripped(cls, value: str) -> str:
        """Whitespace only is not a question, and `min_length` alone accepts it."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("ask something")
        return cleaned


class AnswerOut(BaseModel):
    #: `QUERY`, `NARRATION`, `BRIEFING` or `UNKNOWN`.
    intent: str
    template_id: str | None = None
    #: Plain English: which question this was read as, over which period, with
    #: which filters.
    explanation: str
    columns: list[str] = Field(default_factory=list)
    rows: list[dict] = Field(default_factory=list)
    row_count: int = 0
    #: The values that were bound. Returned as well as logged so the answer can
    #: be checked without reading `assistant_queries`.
    parameters: dict = Field(default_factory=dict)
    #: Present only when the intent was not recognised — FR-M12-01's capability
    #: summary, rather than a guessed answer.
    capabilities: list[dict] | None = None


class UsageOut(BaseModel):
    """FR-M12-08's limit, as the reader stands against it. Reading it costs nothing."""

    used: int
    limit: int
    #: Seconds until the hour's window starts again; `None` when nothing is used.
    resets_in: int | None = None


class CapabilitiesOut(BaseModel):
    capabilities: list[dict]


class GenerationInfo(BaseModel):
    """FR-M12-05's two required disclosures, on every generated response.

    The requirement asks for an **expected-duration indicator** and for the
    no-interactive-chat limitation to be *stated in the UI*. Both travel with
    the payload rather than living in front-end copy, so a client cannot show a
    stale promise about a model it is not running.
    """

    #: Which narrator produced this — rules or the on-device model.
    generated_by: str
    #: Why, in one sentence. "No model is installed" and "the model failed" read
    #: identically on screen otherwise.
    reason: str
    #: The last measured generation time, seeded before anything is measured.
    expected_seconds: float
    #: FR-M12-05's stated limitation, verbatim from one place.
    limitation: str


class NarrationOut(BaseModel):
    """FR-M12-03's output, and who produced it.

    `generated_by` names the narrator so a reader can tell a deterministic
    rendering from a model's prose. Task 6.3 adds a second implementation, and
    an operator reviewing a report should know which one wrote it — the model's
    version reads better and is, for that reason, easier to over-trust.
    """

    incident_id: uuid.UUID
    narrative: str
    generated_by: str
    generation: GenerationInfo | None = None


class BriefingOut(BaseModel):
    briefing: str
    generated_at: datetime
    generation: GenerationInfo | None = None
    #: `True` when this is the briefing Beat generated at the shift boundary —
    #: the shared document. `False` means it was computed for this reader just
    #: now, so another reader may see different numbers a minute later.
    scheduled: bool


class ReportFigure(BaseModel):
    """One headline number, already worded: "4 min 10 s", not 250."""

    label: str
    value: str
    note: str | None = None


class ReportSection(BaseModel):
    """A table, with its words for when there is nothing to show."""

    title: str
    columns: list[str]
    rows: list[list[str]]
    empty: str = "None."


class ReportOut(BaseModel):
    """A fixed report (the Reports tab): a day, a camera, or one incident.

    Worked out from the record with fixed queries and fixed sentences, like
    every other answer here; no model writes any of it (FR-M12-05).
    """

    kind: str
    title: str
    period: str
    summary: str
    figures: list[ReportFigure]
    sections: list[ReportSection]
    generated_at: datetime
    incident_id: uuid.UUID | None = None
