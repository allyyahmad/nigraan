"""Which of an incident's evidence rows the operator is shown."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.evidence.preserve import best_record

NOW = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)


def row(minutes, *, clip=None, stills=("k0",)):
    return SimpleNamespace(
        uploaded_at=NOW + timedelta(minutes=minutes),
        is_blurred=True,
        clip_url=clip,
        keyframe_urls=list(stills),
    )


def test_a_later_stills_only_row_does_not_hide_the_preview_clip():
    preview, degraded_full = row(0, clip="evidence/x/clip.mp4"), row(1)
    assert best_record([preview, degraded_full]) is preview


def test_the_full_clip_replaces_the_preview():
    preview, full = row(0, clip="evidence/x/clip.mp4"), row(1, clip="evidence/x/clip.mp4")
    assert best_record([preview, full]) is full


def test_stills_are_used_when_no_row_has_a_clip():
    first, later = row(0), row(1)
    assert best_record([first, later]) is later


def test_nothing_at_all_gives_none():
    assert best_record([]) is None
