"""Assistant request and response shapes — FR-M12-01/02.

**The response says what it did, not just what it found.** `template_id`,
`explanation` and `parameters` travel with every answer so an operator can see
which question was actually answered and over what period. A bare number with no
statement of the window it covers is the single easiest way for this feature to
mislead somebody — they will assume whichever period suits them.
"""

from __future__ import annotations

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


class CapabilitiesOut(BaseModel):
    capabilities: list[dict]
