"""Destroying the unblurred originals, and saying so — FR-M05-04b, task 4.4b.

Task 4.4 wrote `original_expires_at` on every row and **nothing read it**: the
estate accumulated unblurred footage behind an expiry column that was
decoration. The privacy story — kept briefly, under audit, then destroyed — was
two-thirds built, and the missing third is the part that protects anybody.

Three properties are worth reading first.

**Order.** The object is deleted before the row forgets where it was. Clearing
first and failing the delete leaves bytes in the bucket with nothing pointing at
them: unreachable through the API, invisible to the next sweep, still there.

**Idempotence.** `original_deleted_at` is what makes a swept record stop being a
candidate. Without it the sweep re-finds every row it has already cleared, every
night, forever.

**The three states.** Deleted-on-policy, never-produced, and still-here are
different answers, and FR-M05-05's 410 must not confuse the first two. An
extraction that degraded to keyframes-only (FR-M05-07) routinely produces a row
with no original at all — reporting that as "deleted, expired on the 13th"
invents a destruction that never happened.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.core.config import settings
from app.evidence.retention import DELETION_ACTION, keys_of, purge_record
from app.evidence.router import _never_had_an_original, _original_alive
from app.models.evidence import EvidenceRecord

NOW = datetime(2026, 10, 13, 3, 30, tzinfo=timezone.utc)


def a_record(**over) -> EvidenceRecord:
    base = {
        "evidence_id": uuid.uuid4(),
        "incident_id": uuid.uuid4(),
        "original_clip_url": "restricted/i/original.mp4",
        "original_keyframe_urls": [f"restricted/i/keyframe-{n}.jpg" for n in range(3)],
        "original_expires_at": NOW - timedelta(days=1),
        "original_deleted_at": None,
        "is_blurred": True,
        "is_partial": False,
    }
    return EvidenceRecord(**(base | over))


class FakeStore:
    def __init__(self, fail_on: str | None = None) -> None:
        self.removed: list[str] = []
        self.fail_on = fail_on

    def remove(self, key: str) -> None:
        if key == self.fail_on:
            raise RuntimeError("storage is unreachable")
        self.removed.append(key)


class FakeSession:
    """Records what was added; `audit_log` flushes, so that must be a no-op."""

    def __init__(self) -> None:
        self.added: list = []

    def add(self, obj) -> None:
        self.added.append(obj)

    async def flush(self) -> None:
        pass

    def audits(self) -> list:
        return [o for o in self.added if getattr(o, "action", None) == DELETION_ACTION]


# ── what gets deleted ─────────────────────────────────────────────────────────


def test_every_restricted_object_on_the_record_is_collected():
    """The clip *and* the three stills. FR-M05-04a puts both under the
    restricted prefix, and a sweep that took only the clip would leave three
    unblurred faces behind."""
    assert len(keys_of(a_record())) == 4


def test_a_record_with_only_stills_still_yields_them():
    """What FR-M05-07's degraded path produces: keyframes and no clip."""
    assert keys_of(a_record(original_clip_url=None)) == [
        f"restricted/i/keyframe-{n}.jpg" for n in range(3)
    ]


@pytest.mark.asyncio
async def test_purging_removes_the_objects_and_clears_the_row():
    record, store, db = a_record(), FakeStore(), FakeSession()

    removed = await purge_record(db, store, record, now=NOW)

    assert removed == 4
    assert len(store.removed) == 4
    assert record.original_clip_url is None
    assert record.original_keyframe_urls is None
    assert record.original_deleted_at == NOW


@pytest.mark.asyncio
async def test_the_object_goes_before_the_row_is_cleared():
    """**The ordering that matters.** Clearing the row first and then failing
    the delete leaves bytes in the bucket that nothing points at — unreachable
    through the API, invisible to the next sweep, and still there."""
    record = a_record()
    store = FakeStore(fail_on="restricted/i/keyframe-1.jpg")

    with pytest.raises(RuntimeError):
        await purge_record(FakeSession(), store, record, now=NOW)

    assert record.original_clip_url is not None, "the row still knows where the rest is"
    assert record.original_deleted_at is None, "and is not marked as handled"


@pytest.mark.asyncio
async def test_the_deletion_is_logged_per_record_not_per_sweep():
    """FR-M05-04b: "their deletion SHALL be logged". The question an audit
    answers is *what happened to this incident's footage*, and a line saying
    "deleted 143 originals" cannot answer it."""
    record, db = a_record(), FakeSession()

    await purge_record(db, FakeStore(), record, now=NOW)

    (entry,) = db.audits()
    assert entry.details["incident_id"] == str(record.incident_id)
    assert len(entry.details["keys"]) == 4
    assert entry.user_id is None, "the policy did this; inventing an actor would be worse"


# ── the three states an unmask can meet ───────────────────────────────────────


def test_a_live_original_is_available():
    assert _original_alive(a_record(original_expires_at=NOW + timedelta(days=1)), now=NOW)
    assert not _never_had_an_original(a_record())


def test_a_swept_record_reads_as_deleted_not_as_absent():
    """**The distinction the whole column exists for.** After the sweep the URLs
    are null — identical to a record that never had an original — and the only
    thing telling them apart is the deletion timestamp."""
    swept = a_record(original_clip_url=None, original_keyframe_urls=None, original_deleted_at=NOW)
    assert not _original_alive(swept, now=NOW)
    assert not _never_had_an_original(swept), "this footage was destroyed; say so"


def test_a_degraded_record_reads_as_absent_not_as_deleted():
    """FR-M05-07 produces this routinely. Reporting "deleted, expired on the
    13th" for footage that never existed invents a destruction."""
    degraded = a_record(original_clip_url=None, original_keyframe_urls=None)
    assert not _original_alive(degraded, now=NOW)
    assert _never_had_an_original(degraded)


def test_a_deleted_record_is_gone_even_if_its_expiry_is_in_the_future():
    """An early deletion — a manual purge, a shortened policy — is still a
    deletion. Trusting the expiry date over the deletion mark would hand out a
    URL for an object that is not there."""
    early = a_record(
        original_clip_url=None,
        original_keyframe_urls=None,
        original_expires_at=NOW + timedelta(days=30),
        original_deleted_at=NOW,
    )
    assert not _original_alive(early, now=NOW)


def test_an_expired_but_unswept_record_is_refused_before_the_sweep_runs():
    """The promise is about the date, not about when the cron fires. Between
    expiry and 03:30 the object is still in the bucket, and an unmask must
    still be refused."""
    due = a_record(original_expires_at=NOW - timedelta(minutes=1))
    assert not _original_alive(due, now=NOW)
    assert not _never_had_an_original(due), "it is still on the record; not absent"


# ── the phantom deletion ──────────────────────────────────────────────────────
#
# JSON `null` is not SQL NULL. SQLAlchemy's JSON types default to
# `none_as_null=False`, so a Python `None` is stored as the JSON *value* `null`:
# it reads back as `None`, and in SQL it satisfies `IS NOT NULL`. The sweep's
# "does this row still have something to delete" filter matched 10 rows that had
# nothing, and each would have been marked deleted and audited as a destruction
# that never happened — in the one artefact whose whole value is being true.


@pytest.mark.asyncio
async def test_a_record_with_nothing_stored_is_never_audited_as_deleted():
    """**The defect, as a property.** An audit trail that records destructions
    which did not occur is worse than no audit trail, because it is believed."""
    empty = a_record(original_clip_url=None, original_keyframe_urls=None)
    db, store = FakeSession(), FakeStore()

    removed = await purge_record(db, store, empty, now=NOW)

    assert removed == 0
    assert store.removed == []
    assert db.audits() == [], "nothing was destroyed, so nothing may be logged as destroyed"


@pytest.mark.asyncio
async def test_a_record_with_nothing_stored_is_not_marked_deleted():
    """Marking it would make FR-M05-05 answer "deleted under the retention
    policy" for footage that was never produced — the exact confusion
    `original_deleted_at` was added to prevent."""
    empty = a_record(original_clip_url=None, original_keyframe_urls=None)

    await purge_record(FakeSession(), FakeStore(), empty, now=NOW)

    assert empty.original_deleted_at is None
    assert _never_had_an_original(empty), "it still reads as never-produced"


@pytest.mark.asyncio
async def test_an_empty_list_of_stills_is_also_nothing():
    """`[]` is a third way to say "no stills", and it arrives from a different
    route than `None` — a degraded extraction that wrote the column before the
    list was populated."""
    empty = a_record(original_clip_url=None, original_keyframe_urls=[])
    db = FakeSession()

    assert await purge_record(db, FakeStore(), empty, now=NOW) == 0
    assert db.audits() == []


def test_a_deletion_mark_overrides_everything_else_on_the_row():
    """**Deleted wins, whatever the rest of the row says.**

    The sweep clears the URLs and sets the mark together, so a record that is
    marked deleted *and* still names objects should not exist — which is exactly
    why the check has to come first. A half-applied manual purge, a restore from
    a stale backup, a future policy that marks before it clears: in every one of
    them the row names objects that are gone, and trusting the URLs hands out a
    signed link to nothing.

    Written this way because the first version of this test used a record with
    no URLs, where the *next* check returns False anyway — deleting the
    deletion check entirely left it green.
    """
    contradictory = a_record(
        original_expires_at=NOW + timedelta(days=30),  # not due
        original_deleted_at=NOW,  # but gone
    )
    assert contradictory.original_clip_url is not None, "the row still names objects"
    assert not _original_alive(contradictory, now=NOW), "and they are gone regardless"


# ── FR-M05-08: the blurred copies expire too, by a different mechanism ────────


def test_the_lifecycle_covers_the_public_prefix_only():
    """**The omission is the design.** A bucket lifecycle deletes silently. For
    the blurred copies that is exactly right. For `restricted/` it would violate
    FR-M05-04b, which requires that destroying unblurred footage **be logged** —
    and would give the bucket a second, quieter way to remove the same objects
    the audited sweep is accounting for.
    """
    from app.evidence import storage

    store = object.__new__(storage.ObjectStore)
    store.bucket = "nigraan"
    captured: dict = {}

    class FakeClient:
        def get_bucket_lifecycle(self, bucket):
            return None

        def set_bucket_lifecycle(self, bucket, config):
            captured["rules"] = config.rules

    store._client = FakeClient()
    assert store.ensure_lifecycle() is True

    (rule,) = captured["rules"]
    assert rule.rule_filter.prefix == f"{storage.PUBLIC_PREFIX}/"
    assert storage.RESTRICTED_PREFIX not in rule.rule_filter.prefix
    assert rule.expiration.days == settings.EVIDENCE_RETENTION_DAYS


def test_the_lifecycle_is_not_rewritten_when_it_already_matches():
    """A restart must not rewrite the bucket's configuration, so that the log
    line means "this changed" rather than "this ran"."""
    from minio.commonconfig import ENABLED, Filter
    from minio.lifecycleconfig import Expiration, LifecycleConfig, Rule

    from app.evidence import storage

    existing = LifecycleConfig(
        [
            Rule(
                ENABLED,
                rule_filter=Filter(prefix=f"{storage.PUBLIC_PREFIX}/"),
                rule_id=storage.LIFECYCLE_RULE_ID,
                expiration=Expiration(days=settings.EVIDENCE_RETENTION_DAYS),
            )
        ]
    )

    class FakeClient:
        def get_bucket_lifecycle(self, bucket):
            return existing

        def set_bucket_lifecycle(self, bucket, config):  # pragma: no cover
            raise AssertionError("an unchanged lifecycle must not be rewritten")

    store = object.__new__(storage.ObjectStore)
    store.bucket = "nigraan"
    store._client = FakeClient()

    assert store.ensure_lifecycle() is False


def test_a_lifecycle_with_the_wrong_horizon_is_replaced():
    """A rule left behind by an earlier policy is worse than none: it looks
    configured and expires evidence on somebody else's schedule."""
    from minio.commonconfig import ENABLED, Filter
    from minio.lifecycleconfig import Expiration, LifecycleConfig, Rule

    from app.evidence import storage

    stale = LifecycleConfig(
        [
            Rule(
                ENABLED,
                rule_filter=Filter(prefix=f"{storage.PUBLIC_PREFIX}/"),
                rule_id=storage.LIFECYCLE_RULE_ID,
                expiration=Expiration(days=7),
            )
        ]
    )
    written: dict = {}

    class FakeClient:
        def get_bucket_lifecycle(self, bucket):
            return stale

        def set_bucket_lifecycle(self, bucket, config):
            written["days"] = config.rules[0].expiration.days

    store = object.__new__(storage.ObjectStore)
    store.bucket = "nigraan"
    store._client = FakeClient()

    assert store.ensure_lifecycle() is True
    assert written["days"] == settings.EVIDENCE_RETENTION_DAYS


def test_a_disabled_rule_is_replaced_rather_than_accepted():
    """**The quietest way for FR-M05-08 to be false.** A rule with the right id,
    the right prefix and the right horizon, switched off: `get_bucket_lifecycle`
    returns it, every field matches, and nothing ever expires. Someone
    inspecting the bucket sees a 90-day policy and believes it.
    """
    from minio.commonconfig import DISABLED, Filter
    from minio.lifecycleconfig import Expiration, LifecycleConfig, Rule

    from app.evidence import storage

    switched_off = LifecycleConfig(
        [
            Rule(
                DISABLED,
                rule_filter=Filter(prefix=f"{storage.PUBLIC_PREFIX}/"),
                rule_id=storage.LIFECYCLE_RULE_ID,
                expiration=Expiration(days=settings.EVIDENCE_RETENTION_DAYS),
            )
        ]
    )
    written: dict = {}

    class FakeClient:
        def get_bucket_lifecycle(self, bucket):
            return switched_off

        def set_bucket_lifecycle(self, bucket, config):
            written["status"] = config.rules[0].status

    store = object.__new__(storage.ObjectStore)
    store.bucket = "nigraan"
    store._client = FakeClient()

    assert store.ensure_lifecycle() is True
    assert written["status"] == "Enabled"


def test_an_unfiltered_rule_is_replaced_not_trusted():
    """**A rule with no filter applies to the whole bucket** — including
    `restricted/`, whose unblurred originals would then be deleted silently by
    storage while the audited sweep believed it was the only thing removing
    them. Accepting such a rule as "already configured" is the worst outcome,
    because it leaves it in place.
    """
    from minio.commonconfig import ENABLED
    from minio.lifecycleconfig import Expiration, LifecycleConfig, Rule

    from app.evidence import storage

    whole_bucket = LifecycleConfig(
        [
            Rule(
                ENABLED,
                rule_id=storage.LIFECYCLE_RULE_ID,
                expiration=Expiration(days=settings.EVIDENCE_RETENTION_DAYS),
            )
        ]
    )
    written: dict = {}

    class FakeClient:
        def get_bucket_lifecycle(self, bucket):
            return whole_bucket

        def set_bucket_lifecycle(self, bucket, config):
            written["prefix"] = config.rules[0].rule_filter.prefix

    store = object.__new__(storage.ObjectStore)
    store.bucket = "nigraan"
    store._client = FakeClient()

    assert store.ensure_lifecycle() is True, "an unfiltered rule must not pass as a match"
    assert written["prefix"] == f"{storage.PUBLIC_PREFIX}/"


# ── the case folder ───────────────────────────────────────────────────────────


def a_case(**over) -> EvidenceRecord:
    return a_record(
        clip_url="cases/i/clip.mp4",
        keyframe_urls=["cases/i/keyframe-0.jpg", "cases/i/keyframe-1.jpg"],
        case_expires_at=NOW - timedelta(days=1),
        case_deleted_at=None,
        **over,
    )


def test_only_case_copies_are_collected_for_the_case_sweep():
    from app.evidence.retention import case_keys_of

    record = a_case()
    record.keyframe_urls = [*record.keyframe_urls, "evidence/i/keyframe-9.jpg"]
    assert case_keys_of(record) == [
        "cases/i/clip.mp4",
        "cases/i/keyframe-0.jpg",
        "cases/i/keyframe-1.jpg",
    ]


@pytest.mark.asyncio
async def test_purging_a_case_removes_its_copies_and_logs_it():
    """A year after verification the case copies go, audited like an original."""
    from app.evidence.retention import CASE_DELETION_ACTION, purge_case

    store, db, record = FakeStore(), FakeSession(), a_case()
    removed = await purge_case(db, store, record, now=NOW)
    assert removed == 3
    assert store.removed == ["cases/i/clip.mp4", "cases/i/keyframe-0.jpg", "cases/i/keyframe-1.jpg"]
    assert record.clip_url is None and record.keyframe_urls is None
    assert record.case_deleted_at == NOW
    assert [o.action for o in db.added if hasattr(o, "action")] == [CASE_DELETION_ACTION]
    # The original is the other sweep's, on its own 30 days.
    assert record.original_clip_url == "restricted/i/original.mp4"


@pytest.mark.asyncio
async def test_a_failed_case_delete_leaves_the_row_due_again():
    from app.evidence.retention import purge_case

    store, db, record = FakeStore(fail_on="cases/i/keyframe-0.jpg"), FakeSession(), a_case()
    with pytest.raises(RuntimeError):
        await purge_case(db, store, record, now=NOW)
    assert record.case_deleted_at is None
    assert record.clip_url == "cases/i/clip.mp4"
