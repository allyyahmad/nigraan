"""The automatic follow-up: who to follow without a click, and a verified incident's evidence kept.

Pure logic and a fake store, so this runs anywhere. The live path (a real bucket, a
real stream) was exercised against the demo stack.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import pytest

from app.evidence import preserve
from app.evidence.requests import ExtractionRequest
from app.pipeline.reid.subjects import contacts_of, suggest_subjects


@dataclass
class Person:
    bbox: list | None
    name: str = ""


def box(x: int, y: int, w: int = 60, h: int = 160) -> list:
    return [x, y, w, h]


# ── who to follow ─────────────────────────────────────────────────────────────


def test_nobody_in_frame_suggests_nobody():
    assert suggest_subjects([]) == []


def test_a_lone_person_is_suggested_and_says_why():
    only = Person(box(100, 100))
    [s] = suggest_subjects([only])
    assert s.sighting is only
    assert s.rank == 1 and s.contacts == 0
    assert "only person" in s.reason.lower()


def test_people_in_contact_are_chosen_over_a_bystander():
    a, b = Person(box(300, 200), "a"), Person(box(340, 210), "b")  # shoulder to shoulder
    bystander = Person(box(1200, 150), "far away")
    chosen = suggest_subjects([bystander, a, b], limit=3)
    assert {s.sighting.name for s in chosen} == {"a", "b"}
    assert all(s.contacts == 1 for s in chosen)
    assert [s.rank for s in chosen] == [1, 2]


def test_the_most_involved_person_ranks_first_and_the_limit_holds():
    middle = Person(box(400, 200), "middle")
    left, right = Person(box(350, 205), "left"), Person(box(450, 195), "right")
    far = Person(box(900, 200), "far")
    chosen = suggest_subjects([left, far, middle, right], limit=2)
    assert chosen[0].sighting.name == "middle"  # touched by both others
    assert chosen[0].contacts == 2
    assert len(chosen) == 2


def test_with_no_contact_the_nearest_to_the_camera_is_proposed_alone():
    small, big = Person(box(100, 100, 30, 80), "far"), Person(box(900, 100, 120, 320), "near")
    chosen = suggest_subjects([small, big])
    assert [s.sighting.name for s in chosen] == ["near"]
    assert "nearest the camera" in chosen[0].reason


def test_a_missing_box_never_crashes_the_choice():
    assert contacts_of([Person(None), Person(box(1, 1))]) == [0, 0]
    assert suggest_subjects([Person(None)])  # still proposes the one person


# ── the request carries the new flag, and old requests still decode ────────────


def _request(**extra) -> ExtractionRequest:
    now = datetime.now(timezone.utc)
    return ExtractionRequest(
        incident_id=uuid.uuid4(), camera_id=uuid.uuid4(), onset=now, not_before=now, **extra
    )


def test_stills_only_survives_the_stream():
    for flag in (True, False):
        r = _request(stills_only=flag)
        assert ExtractionRequest.from_fields(r.to_fields()).stills_only is flag


def test_a_request_written_before_the_flag_existed_is_a_full_clip():
    import json

    fields = _request().to_fields()
    body = json.loads(fields["payload"])
    del body["stills_only"]
    fields["payload"] = json.dumps(body)
    assert ExtractionRequest.from_fields(fields).stills_only is False


# ── the case folder ───────────────────────────────────────────────────────────


class FakeStore:
    def __init__(self, fail_on: str | None = None):
        self.copies: list[tuple[str, str]] = []
        self.fail_on = fail_on

    def copy(self, source: str, destination: str) -> None:
        if self.fail_on and self.fail_on in source:
            raise RuntimeError("storage unreachable")
        self.copies.append((source, destination))


@dataclass
class Row:
    clip_url: str | None = None
    keyframe_urls: list | None = None
    original_clip_url: str | None = None
    original_keyframe_urls: list | None = None
    original_expires_at: datetime | None = None
    original_deleted_at: datetime | None = None
    case_expires_at: datetime | None = None
    case_deleted_at: datetime | None = None
    is_blurred: bool = True
    uploaded_at: datetime = datetime(2026, 11, 18, 12, 0, tzinfo=timezone.utc)


def full_row(incident: str = "abc") -> Row:
    return Row(
        clip_url=f"evidence/{incident}/clip.mp4",
        keyframe_urls=[f"evidence/{incident}/keyframe-{n}.jpg" for n in range(3)],
        original_clip_url=f"restricted/{incident}/original.mp4",
        original_expires_at=datetime.now(timezone.utc) + timedelta(days=30),
    )


def test_case_key_moves_only_the_public_prefix():
    assert preserve.case_key("evidence/abc/clip.mp4") == "cases/abc/clip.mp4"
    assert preserve.case_key("restricted/abc/original.mp4") == "restricted/abc/original.mp4"
    assert preserve.case_key("cases/abc/clip.mp4") == "cases/abc/clip.mp4"


async def test_preserving_copies_the_blurred_objects_and_repoints_the_row():
    store, row = FakeStore(), full_row()
    assert await preserve.preserve_record(store, row) is True
    assert row.clip_url == "cases/abc/clip.mp4"
    assert row.keyframe_urls == [f"cases/abc/keyframe-{n}.jpg" for n in range(3)]
    assert len(store.copies) == 4
    assert preserve.is_preserved(row)


async def test_the_original_keeps_its_30_days_and_the_case_gets_a_year():
    """FR-M05-04b: being a case does not make faces worth keeping longer. Only
    a legal hold does. The blurred case copies are what a verified incident keeps."""
    store, row = FakeStore(), full_row()
    thirty = row.original_expires_at
    await preserve.preserve_record(store, row)
    assert row.original_clip_url == "restricted/abc/original.mp4"  # never moved or exposed
    assert row.original_expires_at == thirty
    assert row.case_expires_at > datetime.now(timezone.utc) + timedelta(days=360)


def test_a_released_case_goes_back_to_ninety_days_from_upload():
    row = full_row()
    row.uploaded_at = datetime.now(timezone.utc) - timedelta(days=10)
    assert preserve.normal_expiry(row) == row.uploaded_at + timedelta(days=90)
    old = full_row()
    old.uploaded_at = datetime.now(timezone.utc) - timedelta(days=200)
    now = datetime.now(timezone.utc)
    assert preserve.normal_expiry(old, now=now) == now, "past 90 days: tonight's sweep"


async def test_preserving_twice_does_nothing_the_second_time():
    store, row = FakeStore(), full_row()
    await preserve.preserve_record(store, row)
    store.copies.clear()
    assert await preserve.preserve_record(store, row) is False
    assert store.copies == []


async def test_a_failed_copy_leaves_the_row_pointing_at_what_exists():
    store, row = FakeStore(fail_on="keyframe-1"), full_row()
    assert await preserve.preserve_record(store, row) is False
    assert row.clip_url == "evidence/abc/clip.mp4"  # untouched: it is still there
    assert not preserve.is_preserved(row)


async def test_nothing_is_copied_for_a_record_with_no_blurred_copy():
    store = FakeStore()
    unblurred = Row(original_clip_url="restricted/abc/original.mp4", is_blurred=False)
    assert await preserve.preserve_record(store, unblurred) is False
    assert store.copies == []


def test_a_later_empty_row_does_not_hide_the_stills_written_earlier():
    stills = Row(keyframe_urls=["evidence/abc/keyframe-0.jpg"])
    stills.uploaded_at = datetime(2026, 11, 18, 12, 0, tzinfo=timezone.utc)
    empty = Row()
    empty.uploaded_at = datetime(2026, 11, 18, 12, 1, tzinfo=timezone.utc)
    assert preserve.best_record([stills, empty]) is stills
    assert preserve.best_record([empty]) is empty
    assert preserve.best_record([]) is None


def test_the_clip_row_beats_the_stills_row_when_it_has_content():
    stills = Row(keyframe_urls=["evidence/abc/keyframe-0.jpg"])
    stills.uploaded_at = datetime(2026, 11, 18, 12, 0, tzinfo=timezone.utc)
    clip = full_row()
    clip.uploaded_at = datetime(2026, 11, 18, 12, 1, tzinfo=timezone.utc)
    assert preserve.best_record([stills, clip]) is clip


@pytest.mark.parametrize(
    "status", ["VERIFIED", "DISPATCHED", "ACKNOWLEDGED", "ON_SCENE", "RESOLVED"]
)
def test_every_confirmed_status_counts_as_a_case(status):
    assert any(s.value == status for s in preserve.CASE_STATUSES)


@pytest.mark.parametrize("status", ["DETECTED", "PENDING_VERIFICATION", "DISMISSED"])
def test_unconfirmed_and_dismissed_incidents_are_not_cases(status):
    assert all(s.value != status for s in preserve.CASE_STATUSES)
