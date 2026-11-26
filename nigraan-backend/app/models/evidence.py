"""EvidenceRecord — the clip and keyframes kept for an incident.

Closes drift item **D17**, and part of **D24**: D17 asks for three columns on a
table that had never been created, so the table arrives with them already
present rather than being altered a moment after it exists.

Two properties of this table carry real weight:

**The blurred copy and the original are separate objects, and both are stored.**
An earlier design kept only the blurred copy while still offering an audited
unmask — which had nothing to return. `clip_url` is the blurred,
operator-facing object; `original_clip_url` points into a restricted prefix
that is never presigned by default and is only reachable through the audited
unmask path (FR-M05-04a). The active-learning export reads `clip_url`, never
`original_clip_url` (FR-M10-09a/09b) — otherwise the nightly job quietly
accumulates an unexpiring unblurred archive and defeats the retention policy.

**The window is anchored to `event_onset_time`, not to incident creation.**
Detection lags the event by several seconds, so a clip centred on the moment
the incident row was written can open after the event is over. `event_onset_time`
is the first anomalous sample of the escalating run (FR-M03-05a), and it is
recorded here so the anchor survives independently of the incident row.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, String, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class EvidenceRecord(Base):
    __tablename__ = "evidence_records"

    evidence_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    incident_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("incidents.incident_id", ondelete="CASCADE"),
        nullable=False,
    )

    # Blurred, operator-facing. The only object the export and the UI touch.
    clip_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)

    # A JSON array of blurred keyframe URLs. JSONB rather than ARRAY(Text) to
    # match the other list-valued columns in this schema (`zones.polygon`,
    # `zones.active_schedule`, `audit_logs.details`); nothing queries inside it.
    #
    # **`none_as_null=True`, and it is not a detail.** SQLAlchemy's JSON types
    # default to `none_as_null=False`, which stores Python `None` as the JSON
    # *value* `null` rather than SQL NULL — so `IS NULL` is false, `IS NOT NULL`
    # is **true**, and a column that reads as `None` in Python matches every
    # "has something" filter in SQL. Task 4.4b's retention sweep found 10 rows
    # that way and would have audited each as a deletion that never happened.
    # See migration 008.
    keyframe_urls: Mapped[list | None] = mapped_column(JSONB(none_as_null=True), nullable=True)

    # Restricted prefix. Never presigned by default; reachable only through the
    # audited unmask, which is why it is a separate column rather than a flag
    # on the blurred one.
    original_clip_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)

    # The same three stills before blurring. FR-M05-04a names only
    # `original_clip_url` and means both, and FR-M05-05's unmask returns *the
    # original* — which is three stills as well as a clip. Added at task 4.5
    # (migration 006), because 4.4 had nowhere to put them and parked them in
    # `keyframe_urls`, the column documented above as holding the blurred set.
    original_keyframe_urls: Mapped[list | None] = mapped_column(
        JSONB(none_as_null=True), nullable=True
    )

    # Set by the retention sweep when the original is actually removed
    # (task 4.4b). **Not derivable from `original_expires_at`**: once the sweep
    # nulls the URLs, a swept row and a row whose extraction never produced an
    # original look identical, and FR-M05-05's 410 would quote an expiry date
    # for footage that never existed. See migration 007.
    original_deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Deliberately shorter than the blurred copy's retention. The unblurred
    # original is the higher-risk artefact, so it expires first and its expiry
    # is explicit rather than derived from `uploaded_at` by a policy that could
    # later be edited in one place and not the other.
    original_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # The case folder (`app/evidence/preserve.py`): when the blurred copies under
    # `cases/` are deleted, and when they were. Null on a record that was never
    # a case. A legal hold on the incident overrides the date.
    case_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    case_deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # First anomalous sample of the run this evidence belongs to — what the
    # clip window is centred on. See the module docstring.
    event_onset_time: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    is_blurred: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # True when the buffer could not supply the full pre-roll — the clip is
    # real but shorter than the window asked for. Surfaced rather than hidden,
    # because a reviewer must not read a truncated clip as the whole event.
    is_partial: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Not in SRS_v2 §7.4, which predates this table. Evidence is always fetched
    # by incident, and the retention sweep scans by expiry.
    __table_args__ = (
        Index("ix_evidence_records_incident", "incident_id"),
        Index("ix_evidence_records_original_expiry", "original_expires_at"),
        # The retention sweep's index (migration 007). **Partial**, because the
        # sweep only ever asks for rows it has not already handled, and an index
        # that keeps every swept row makes the estate's whole history the cost
        # of finding one night's work.
        Index(
            "ix_evidence_records_sweep",
            "original_expires_at",
            postgresql_where=text("original_deleted_at IS NULL"),
        ),
    )
