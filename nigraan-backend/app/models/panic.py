"""PanicAlert — a guard pressing the button, and where they were.

FR-M11-07, and another of drift item **D24**'s seven missing ERD entities.

**The row exists separately from the incident it raises, and that is the point.**
The incident is the response: it is triaged, dispatched, resolved and eventually
aged out by a retention policy. This row is the *fact that a guard called for
help*, with the position they called from, and it outlives all of that. When
somebody later asks how often the night shift needed help and from where, the
incident table cannot answer — incidents get dismissed, reopened, merged and
deleted, and a panic press is none of those things.
"""

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Enum, Float, ForeignKey, Index, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, enum_values


class PanicSource(str, enum.Enum):
    """What pressed it. `MOBILE` today; a fixed panic button is foreseeable."""

    MOBILE = "MOBILE"
    WEB = "WEB"


class PanicAlert(Base):
    __tablename__ = "panic_alerts"

    panic_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    # RESTRICT, not CASCADE: deactivating an account must not erase the record
    # that its holder once called for help.
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False
    )
    # The incident this raised. Nullable because the row is written **first** —
    # if incident creation then fails, the fact that somebody pressed the button
    # must still survive.
    incident_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("incidents.incident_id", ondelete="SET NULL"), nullable=True
    )

    # Where they were. Nullable because a handset indoors may have no fix, and
    # a panic press with no position is still a panic press — refusing it for
    # want of a GPS lock is the worst possible time to be strict.
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lng: Mapped[float | None] = mapped_column(Float, nullable=True)

    source: Mapped[PanicSource] = mapped_column(
        Enum(PanicSource, name="panicsource", values_callable=enum_values),
        default=PanicSource.MOBILE,
        server_default=PanicSource.MOBILE.value,
        nullable=False,
    )
    #: The client's idempotency key. A guard pressing twice, or an offline queue
    #: replaying (FR-M11-08), must not raise two CRITICAL incidents.
    client_action_id: Mapped[str | None] = mapped_column(String(255), nullable=True, unique=True)

    ts: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (Index("ix_panic_alerts_user_ts", "user_id", text("ts DESC")),)
