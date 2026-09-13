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
