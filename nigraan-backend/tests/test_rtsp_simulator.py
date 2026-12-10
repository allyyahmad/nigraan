"""The RTSP simulator — SW-10, NFR-MAI-7, plan task 2.6.

*"An RTSP simulator SHALL be available as a development fixture so no surface
requires physical camera access to build or test."* `TECH_STACK_REVIEW` §14.1
calls promoting it from demo-day fallback to everyday fixture the single largest
change of its kind, and R7 is why: if the pilot site is unavailable on defence
day, the backup should be a path the team has been using all along.

**The test that matters is `test_a_busy_camera_is_separable_from_a_quiet_one`.**
A simulator that serves seven streams of nothing satisfies "an RTSP endpoint
exists" and exercises no part of the gatekeeper — and that is not hypothetical:
the first version used ffmpeg's `drawbox`, which parses a moving-`x` expression
happily and then evaluates it **once at initialisation**. Every stream was a
still frame with a rectangle in it. Busy cameras measured 1.10 against 1.09 for
quiet ones. It looked completely fine.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import numpy as np
import pytest

from app.pipeline.motion_stack import MotionStackBuilder


def _rtsp_dir() -> Path:
    """Where the simulator's config lives, in the container and in a checkout.

    Inside the API container only `nigraan-backend` is the image root, so the
    repository's `rtsp/` is bind-mounted at `/srv/rtsp` (see docker-compose).
    Outside, it is two levels up from this file.
    """
    mounted = Path("/srv/rtsp")
    if mounted.is_dir():
        return mounted
    return Path(__file__).resolve().parents[2] / "rtsp"


RTSP_DIR = _rtsp_dir()
CONFIG = RTSP_DIR / "mediamtx.yml"
PUBLISH = RTSP_DIR / "publish.sh"

# Seeded cameras that are HEALTHY or DEGRADED, and therefore should be served.
SERVED = {"cam-01", "cam-02", "cam-03", "cam-04", "cam-05", "cam-06", "cam-07"}
# Seeded OFFLINE. Deliberately not served.
UNSERVED = {"cam-08"}


needs_files = pytest.mark.skipif(
    not CONFIG.is_file(),
    reason=f"{CONFIG} not present — the rtsp/ directory is not mounted here",
)


def _configured_paths() -> set[str]:
    text = CONFIG.read_text(encoding="utf-8")
    body = text.split("\npaths:", 1)[1]
    return set(re.findall(r"^  (cam-\d+):", body, re.M))


# ── Configuration ─────────────────────────────────────────────────────────────


@needs_files
def test_every_online_camera_has_a_stream():
    assert _configured_paths() == SERVED


@needs_files
def test_the_offline_camera_has_no_stream():
    """An offline camera should be a fact the system can observe, not a flag.

    Serving `cam-08` anyway would make the seed's `OFFLINE` status unfalsifiable
    — every health check would find a working stream behind it.
    """
    assert not (_configured_paths() & UNSERVED)


@needs_files
def test_streams_are_on_demand():
    """Seven idle x264 encoders is a strange standing cost for a fixture, and
    the edge box's CPU budget is a thing SC-2 measures."""
    text = CONFIG.read_text(encoding="utf-8")
    assert "runOnDemand:" in text
    assert "runOnInit:" not in text


@needs_files
def test_only_the_protocols_with_a_consumer_are_enabled():
    """MediaMTX serves HLS, WebRTC, SRT and RTMP by default. Each one that stays
    on needs a consumer, or it is a listening port for nothing.

    **RTSP** is what M02 ingests. **HLS** is what the operator's focused camera
    view needs — browsers cannot play RTSP, and M07-R1's mitigation for the
    stream-grid connection limit is *"HLS upgrade for the focused view"*
    (`TECH_STACK_REVIEW` §6.9 agrees). Nothing in the system speaks WebRTC, SRT
    or RTMP.
    """
    text = CONFIG.read_text(encoding="utf-8")
    assert "rtsp: yes" in text
    assert "hls: yes" in text, "the focused camera view has no transport"
    for protocol in ("webrtc", "srt", "rtmp"):
        assert f"{protocol}: no" in text, f"{protocol} is not disabled"


@needs_files
def test_a_real_clip_takes_precedence_over_the_synthetic_scene():
    """The route to demoing against real pilot footage (IDEA §R7) — drop a file
    in, change no configuration."""
    script = PUBLISH.read_text(encoding="utf-8")
    assert 'FIXTURE="/fixtures/${CAMERA}.mp4"' in script
    assert 'if [ -f "$FIXTURE" ]' in script


@needs_files
def test_fixture_clips_are_not_committed():
    """They are somebody's real CCTV: licensing, and people who did not consent
    to being in this repository."""
    ignore = RTSP_DIR / "fixtures" / ".gitignore"
    assert ignore.is_file()
    assert "*.mp4" in ignore.read_text(encoding="utf-8")


@needs_files
def test_the_generator_uses_overlay_rather_than_drawbox():
    """**Guards the bug this fixture set already had.**

    `drawbox` accepts `x='mod(t*80,700)-60'`, draws the box, and evaluates the
    expression once at init — producing a perfectly static frame. `overlay`
    re-evaluates per frame. If someone "simplifies" this back to `drawbox`,
    every stream silently becomes a still image and the gatekeeper has nothing
    to do.
    """
    script = PUBLISH.read_text(encoding="utf-8")
    assert "overlay=" in script
    assert "drawbox=" not in script


# ── Live ──────────────────────────────────────────────────────────────────────

RTSP_HOST = os.environ.get("RTSP_HOST", "rtsp:8554")


def _simulator_up() -> bool:
    import socket

    host, _, port = RTSP_HOST.partition(":")
    try:
        with socket.create_connection((host, int(port or 8554)), timeout=2):
            return True
    except OSError:
        return False


live = pytest.mark.skipif(not _simulator_up(), reason=f"no RTSP simulator at {RTSP_HOST}")


def _motion(camera: str, frames: int = 45) -> tuple[float, int]:
    """Mean short-baseline motion over a stream, via the real builder."""
    import cv2

    os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")
    capture = cv2.VideoCapture(f"rtsp://{RTSP_HOST}/{camera}", cv2.CAP_FFMPEG)
    if not capture.isOpened():
        return 0.0, 0

    builder, scores, seen = MotionStackBuilder(), [], 0
    try:
        while seen < frames:
            ok, frame = capture.read()
            if not ok:
                break
            seen += 1
            stack = builder.push(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))
            if stack is not None:
                scores.append(float(np.mean(stack[:, :, 1])))
    finally:
        capture.release()
    return (float(np.mean(scores)) if scores else 0.0), seen


@live
def test_a_stream_can_actually_be_decoded():
    """SW-10's whole claim: no surface needs a physical camera to be built."""
    _score, frames = _motion("cam-01", frames=20)
    assert frames >= 15, f"only {frames} frames decoded from cam-01"


#: The quiet camera these two tests measure against.
#:
#: **`cam-04`, and it used to be `cam-02`.** Any camera with a clip at
#: `rtsp/fixtures/<camera>.mp4` serves that clip instead of the synthetic scene,
#: and `cam-02` acquired one: `_probe_blur.py` needs a real face on it to prove
#: FR-M05-03 blurs anything. Real footage of a person is *busy* — measured at
#: 7.88 against 1.21 for a quiet synthetic camera — so the "quiet" reference
#: silently became a busy one and `busy > quiet * 2` started failing on any
#: machine that had run the blur probe.
#:
#: The failure was intermittent rather than flat, which is worse: the two
#: streams are sampled at different offsets, so it passed about one run in four
#: and read as flakiness. `cam-04` has no fixture role in any probe or test.
QUIET_CAMERA = "cam-04"


@live
def test_a_busy_camera_is_separable_from_a_quiet_one():
    """**The one that would have caught the static-frame bug.**

    A fixture set where every camera reads the same is a fixture set that
    exercises nothing, and it looks exactly like a working one.

    **Skipped, saying so, when the quiet camera plays real footage.** The
    comparison is between synthetic scenes; a real clip there is busy or quiet
    by whichever scene it is on when sampled, so the test passed or failed by
    the minute (seen 2026-12-09, with every camera serving a clip).
    """
    if (RTSP_DIR / "fixtures" / f"{QUIET_CAMERA}.mp4").exists():
        pytest.skip(
            f"rtsp/fixtures/{QUIET_CAMERA}.mp4 replaces the synthetic quiet scene; "
            "this compares synthetic scenes only"
        )
    busy, _ = _motion("cam-01")
    quiet, _ = _motion(QUIET_CAMERA)
    assert busy > quiet * 2, (
        f"cam-01 ({busy:.2f}) is not clearly busier than {QUIET_CAMERA} ({quiet:.2f}) — "
        "the fixture set does not exercise motion detection. Check whether "
        f"rtsp/fixtures/{QUIET_CAMERA}.mp4 exists: a clip there overrides the "
        "synthetic quiet scene, and real footage of a person is not quiet"
    )


@live
def test_a_quiet_camera_still_is_not_perfectly_still():
    """A mathematically perfect still frame flatters any motion detector; real
    sensors have noise and so should the fixture."""
    quiet, _ = _motion(QUIET_CAMERA)
    assert quiet > 0.0


@live
def test_the_offline_camera_cannot_be_opened():
    """`cam-08` is seeded OFFLINE; reading it must fail, not silently succeed."""
    _score, frames = _motion("cam-08", frames=5)
    assert frames == 0, "the OFFLINE camera served a stream"
