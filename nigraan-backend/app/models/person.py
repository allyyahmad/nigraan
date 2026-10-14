"""`Person` and `PersonSighting` — M04's identities and where they were seen.

Task 5.10, migration 015, and the tables that closed the reopened half of drift
item **D24**.

**A "person" here is an appearance cluster, not a human being, and the
distinction is the whole ethical weight of this module.** Nigraan never learns
who anyone is: FR-M04-07 forbids facial features outright, so an identity is a
run of sightings that looked like each other — clothing, body shape, gait. Two
identities can be one person who changed a jacket, and one identity can be two
people dressed alike. FR-M04-10's manual unlink exists because the second
mistake happens.

Naming the column `person_id` is therefore a small lie that FR-M04-04a spends
its whole text correcting: *"the subject of a trail SHALL be chosen
explicitly"*, because a detection frame holds several people and "the suspect's
embedding" is not well defined. Nothing in this module should read as a claim
about identity.

**The embeddings are not here.** FR-M04-03 keeps the 128-dimensional vectors in
a Redis index with bounded retention; migration 015 records why at length. What
Postgres holds is the trail — where and when — which outlives the index and is
what an operator actually reads.
"""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, ForeignKey, Index, String, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Person(Base):
    """One appearance cluster, with the window it was seen across."""

    __tablename__ = "persons"

    person_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )

    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    #: Maintained on every sighting rather than derived, because FR-M04-09's
    #: 90-day purge reads it and a `MAX(ts)` over the sightings of every
    #: identity is the wrong shape of query for a nightly job.
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )

    sightings: Mapped[list["PersonSighting"]] = relationship(
        back_populates="person", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        CheckConstraint("last_seen >= first_seen", name="ck_persons_window"),
        Index("ix_persons_last_seen", text("last_seen DESC")),
    )


class PersonSighting(Base):
    """One appearance of one identity on one camera at one moment — FR-M04-05."""

    __tablename__ = "person_sightings"

    sighting_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )

    person_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("persons.person_id", ondelete="CASCADE"), nullable=False
    )
    camera_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("cameras.camera_id", ondelete="CASCADE"), nullable=False
    )

    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    snapshot_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)

    #: `[x, y, w, h]` in the frame the crop came from. JSONB rather than four
    #: columns to match `zones.polygon` and the other list-valued columns in
    #: this schema; nothing queries inside it.
    bbox: Mapped[list | None] = mapped_column(JSONB(none_as_null=True), nullable=True)

    #: **NULL for the sighting that created the identity**, because there was
    #: nothing to compare it against. `0.0` would read as "no resemblance",
    #: which is a different and false claim — and it is the value a careless
    #: `float(score or 0)` would write.
    cosine_score: Mapped[float | None] = mapped_column(Float, nullable=True)

    is_new_identity: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )

    #: Set when this sighting is part of a trail drawn for an incident. A
    #: resolved incident may be purged long before the sighting; the sighting is
    #: still a true record, so the FK is `SET NULL` rather than `CASCADE`.
    incident_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.incident_id", ondelete="SET NULL"), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()"), nullable=False
    )

    person: Mapped[Person] = relationship(back_populates="sightings")

    __table_args__ = (
        CheckConstraint(
            "cosine_score IS NULL OR (cosine_score >= -1.0 AND cosine_score <= 1.0)",
            name="ck_person_sightings_cosine_range",
        ),
        CheckConstraint(
            "(is_new_identity AND cosine_score IS NULL) "
            "OR (NOT is_new_identity AND cosine_score IS NOT NULL)",
            name="ck_person_sightings_new_identity_has_no_score",
        ),
        Index("ix_person_sightings_person_ts", "person_id", "ts"),
        Index("ix_person_sightings_camera_ts", "camera_id", text("ts DESC")),
        Index("ix_person_sightings_incident", "incident_id"),
    )
