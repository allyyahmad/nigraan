"""What the evidence endpoints hand back — FR-M05-04/05, task 4.5a.

**No schema here carries a storage key.** The operator surface gets URLs that
expire; the keys stay server-side. A key is not a secret on its own, but handing
one out invites a client to construct its sibling — `restricted/{id}/original.mp4`
is one substitution away from `evidence/{id}/clip.mp4`, and the whole point of
FR-M05-04a is that the restricted object is reachable only through an audited
request.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class EvidenceOut(BaseModel):
    """The operator-facing view of one incident's evidence.

    `clip_url` and `keyframe_urls` are **pre-signed and time-limited**
    (FR-M05-04), not storage keys — a caller cannot keep one and come back
    tomorrow.

    They are `None`/empty whenever `is_blurred` is false, and that is the
    invariant rather than an accident of the data: an unblurred record has no
    operator-facing object, so there is nothing to sign.
    """

    model_config = ConfigDict(from_attributes=True)

    evidence_id: uuid.UUID
    incident_id: uuid.UUID
    clip_url: str | None = None
    keyframe_urls: list[str] = Field(default_factory=list)
    #: Whether a blurred copy exists. False means the clip was never blurred —
    #: no model file, or the blur failed — and nothing here is presentable.
    is_blurred: bool
    #: Whether the footage itself is incomplete (short buffer, undecodable
    #: frames). Distinct from `degraded`, which is not stored on the row.
    is_partial: bool
    #: The clip is the instant preview (the seconds already buffered when the alert
    #: fired), not the full clip. The full clip replaces it about a minute later;
    #: a page that shows a preview keeps asking until this turns false.
    clip_is_preview: bool = False
    event_onset_time: datetime | None = None
    uploaded_at: datetime
    #: When the *unblurred* original is deleted (FR-M05-04b). Surfaced so an
    #: operator can see that an unmask is still possible before asking for one.
    original_expires_at: datetime | None = None
    #: Whether an unmask would succeed right now. Saves a reviewer making an
    #: audited request only to be told the object is gone.
    original_available: bool = False
    #: Saved to the case folder: kept past the 90-day expiry because the incident was
    #: verified (see `app/evidence/preserve.py`).
    preserved: bool = False
    #: When the case copies are deleted, unless a legal hold stops it.
    case_expires_at: datetime | None = None
    #: An administrator's legal hold: nothing of this incident's footage is deleted
    #: until it is released.
    held: bool = False
    hold_at: datetime | None = None
    hold_reason: str | None = None


class UnmaskRequest(BaseModel):
    """FR-M05-05's "stated reason", which is the whole point of the endpoint.

    **A minimum length, because "a stated reason" is not a checkbox.** The audit
    entry exists so a committee can later ask why a bystander's face was
    revealed; `"x"` satisfies a non-empty check and answers nothing. Ten
    characters is roughly "CCTV review" — low enough not to obstruct a
    legitimate request, high enough that the field cannot be clicked through.
    """

    reason: str = Field(min_length=10, max_length=1000)

    @field_validator("reason")
    @classmethod
    def _must_say_something(cls, value: str) -> str:
        """Ten spaces satisfies `min_length` and states nothing.

        The length check runs on the raw string, so whitespace passes it. Strip
        first, then require the same floor — and store the stripped form, since
        the audit entry is what somebody reads back.
        """
        stripped = value.strip()
        if len(stripped) < 10:
            raise ValueError("state a reason of at least 10 characters")
        return stripped


class HoldOut(BaseModel):
    """A legal hold's state after a change, and what the change did."""

    incident_id: uuid.UUID
    held: bool
    hold_at: datetime | None = None
    hold_reason: str | None = None
    #: For a release of the case: how many evidence rows went back to 90 days.
    released_records: int = 0


class UnmaskOut(BaseModel):
    """The unblurred original, behind a shorter-lived URL than the public copy.

    **Shorter on purpose.** FR-M05-04b already establishes that the original is
    the larger liability — it expires in 30 days against the blurred copy's 90.
    The same reasoning applies to the link: a URL that outlives the review it
    was requested for is an unaudited second copy.
    """

    incident_id: uuid.UUID
    original_clip_url: str | None = None
    original_keyframe_urls: list[str] = Field(default_factory=list)
    expires_in: int
    #: Echoed back so the caller can see what was written to the audit log
    #: against their name.
    reason: str
