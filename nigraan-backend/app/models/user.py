import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Enum, Float, Index, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, enum_values


class Language(str, enum.Enum):
    """UI language. BO-7 — the guard app ships Urdu.

    A property of the person, not the device, so a guard signing in on a
    replacement handset keeps their language.
    """

    EN = "EN"
    UR = "UR"


class UserRole(str, enum.Enum):
    OPERATOR = "OPERATOR"
    SECURITY_COMMAND = "SECURITY_COMMAND"
    FIELD_GUARD = "FIELD_GUARD"
    ADMIN = "ADMIN"
    SOCIETY_MANAGER = "SOCIETY_MANAGER"


class DutyStatus(str, enum.Enum):
    """Where a guard is in their shift — FR-M11-03, closing drift item **D33**.

    **Three states, not a boolean**, because FR-M11-03's toggle has three and
    the middle one carries real dispatch meaning: `ON_SCENE` is a guard who is
    on shift *and already at an incident*. Collapsing that into "on duty" is how
    the second alert of the night gets sent to the person handling the first.

    FR-M11-05 says "a guard already handling an incident must be able to
    decline", so `ON_SCENE` is not excluded from assignment outright — it is
    ranked below `ON_DUTY`. Being offered work you can refuse is the
    requirement; being the *default* pick while someone free stands idle is not.
    """

    OFF_DUTY = "OFF_DUTY"
    ON_DUTY = "ON_DUTY"
    ON_SCENE = "ON_SCENE"


class User(Base):
    __tablename__ = "users"

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="userrole", values_callable=enum_values), nullable=False
    )
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    # The person's staff number and their ID across the system (FR-M13-02a,
    # migration 021): assigned by the database when the account is created, in
    # order, never reused or changed. Role-neutral, `NG-0007`, because a role
    # can change and an ID must not.
    badge_number: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, server_default=text("next_staff_number()")
    )
    fcm_token: Mapped[str | None] = mapped_column(String(512), nullable=True)
    language: Mapped[Language] = mapped_column(
        Enum(Language, name="language", values_callable=enum_values),
        default=Language.EN,
        server_default="EN",
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_login: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # ── Account administration (B2, migration 020) ───────────────────────────
    # Set when an administrator sets or resets the password, so they never know
    # anyone's real one: until it is changed, the server allows nothing else
    # (FR-M01-19).
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false"), nullable=False
    )
    # An administrator's lock, apart from `locked_until`: that one is the
    # automatic lockout after wrong passwords and expires by itself; this lasts
    # until an administrator or the console unlock lifts it.
    locked_by_admin_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # ── Second factor (FR-M01-12, migration 022) ──────────────────────────────
    # The authenticator secret, encrypted with the same Fernet key as camera
    # credentials (`app/core/crypto.py`); set once enrolment is confirmed with a
    # code, and cleared by an administrator's or the console's reset.
    totp_secret_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    totp_enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # SHA-256 of each unused recovery code; one is removed when it is used.
    totp_recovery_hashes: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb")
    )

    @property
    def totp_enabled(self) -> bool:
        return self.totp_enabled_at is not None

    # ── Duty and position (D33) ───────────────────────────────────────────────
    # **The gap that blocked six requirements across three modules.** FR-M06-02a
    # and FR-M06-04a both dispatch "to the nearest **on-duty** guard";
    # FR-M08-02/03/04 draw guard badges, assign from them and pre-select the
    # nearest; FR-M07-16 does the same from the operator surface. None of it
    # could be built while `USER` had neither a shift state nor a position, and
    # `find_nearest_on_duty_guard` returned `None` unconditionally as a result.
    duty_status: Mapped[DutyStatus] = mapped_column(
        Enum(DutyStatus, name="dutystatus", values_callable=enum_values),
        default=DutyStatus.OFF_DUTY,
        server_default=DutyStatus.OFF_DUTY.value,
        nullable=False,
    )
    duty_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # The most recent GPS ping (FR-M08-02, every 30 s). **The latest fix only,
    # not a history table**: dispatch asks "who is nearest *now*", and eight
    # guards pinging twice a minute would write 23 000 rows a day to answer a
    # question that only ever reads the last one. A movement trail, if M08's
    # heatmap ever wants one, is a different table with a different retention.
    last_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Separate from `duty_changed_at` because a position goes stale on its own
    # schedule: a guard can be eight hours into a shift and have last pinged
    # forty minutes ago, and "nearest" must not be computed from that.
    last_position_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Dispatch only ever asks "who is on shift", and on an estate whose staff
    # are mostly operators, managers and admins that is a small slice of an
    # already small table. **Partial**, so the off-duty majority costs nothing
    # to carry — and declared here rather than only in migration 009, because
    # `alembic check` is what caught the same omission on migration 007.
    __table_args__ = (
        Index(
            "ix_users_on_duty",
            "duty_status",
            postgresql_where=text("duty_status <> 'OFF_DUTY'"),
        ),
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"

    log_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        server_default=text("gen_random_uuid()"),
    )
    # nullable FK — anonymous actions allowed
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)
    ts: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )
    # See `EvidenceRecord.keyframe_urls`: a Python `None` stored as JSON
    # `null` satisfies `IS NOT NULL`, which makes an absent value look present.
    details: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
