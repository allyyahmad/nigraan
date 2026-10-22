"""Test Connection — FR-M13-03, B3.

Before a camera is saved, the administrator can check that its address works:
the server opens the stream as the pipeline will (FFmpeg over TCP), waits for
one decoded frame, and answers with the picture and its size, or with what went
wrong in words a person can act on.

**The address is never echoed.** It carries the camera's user name and
password (FR-M02-05), so neither the answer nor the log repeats it; a failure
names the step that failed, never the URL.

**Only `rtsp://` and `rtsps://`.** This is an administrator's endpoint that
makes the server connect wherever it is told; limiting the scheme keeps it a
camera check rather than a general way to make the server fetch things.

Run in a worker thread with a deadline: `cv2.VideoCapture` blocks in C and a
camera that never answers would otherwise hold a request open indefinitely.
"""

from __future__ import annotations

import asyncio
import base64
import logging
from dataclasses import dataclass

log = logging.getLogger(__name__)

SCHEMES = ("rtsp://", "rtsps://")
#: FFmpeg's own open and read timeouts, then the request's overall deadline.
OPEN_TIMEOUT_MS = 6000
READ_TIMEOUT_MS = 6000
DEADLINE_S = 15.0
#: The preview is for recognising the view, not for evidence.
PREVIEW_WIDTH = 640

BAD_SCHEME = "Use a camera stream address starting rtsp:// or rtsps://."
NO_CONNECTION = (
    "Could not connect. Check the address, the user name and password in it, and that the "
    "camera is on the estate network."
)
NO_PICTURE = "Connected, but no picture arrived. Check the stream path at the end of the address."
TOO_SLOW = "The camera did not answer in time. Check that it is switched on and reachable."


@dataclass(frozen=True, slots=True)
class Probe:
    ok: bool
    message: str
    width: int | None = None
    height: int | None = None
    jpeg: bytes | None = None

    @property
    def snapshot(self) -> str | None:
        """The frame as a data URL, for an `<img>` in the form."""
        if self.jpeg is None:
            return None
        return "data:image/jpeg;base64," + base64.b64encode(self.jpeg).decode()


def _probe(url: str) -> Probe:
    import cv2

    capture = cv2.VideoCapture(
        url,
        cv2.CAP_FFMPEG,
        [
            cv2.CAP_PROP_OPEN_TIMEOUT_MSEC,
            OPEN_TIMEOUT_MS,
            cv2.CAP_PROP_READ_TIMEOUT_MSEC,
            READ_TIMEOUT_MS,
        ],
    )
    try:
        if not capture.isOpened():
            return Probe(False, NO_CONNECTION)
        frame = None
        # The first reads after opening can be empty while the decoder waits
        # for a key frame.
        for _ in range(25):
            ok, frame = capture.read()
            if ok and frame is not None:
                break
            frame = None
        if frame is None:
            return Probe(False, NO_PICTURE)
        height, width = frame.shape[:2]
        scale = PREVIEW_WIDTH / width if width > PREVIEW_WIDTH else 1.0
        preview = (
            cv2.resize(frame, (int(width * scale), int(height * scale))) if scale < 1 else frame
        )
        encoded, jpeg = cv2.imencode(".jpg", preview, [cv2.IMWRITE_JPEG_QUALITY, 80])
        return Probe(
            True,
            f"Connected. The camera sends {width} × {height}.",
            width=width,
            height=height,
            jpeg=jpeg.tobytes() if encoded else None,
        )
    finally:
        capture.release()


async def test_connection(url: str) -> Probe:
    url = url.strip()
    if not url.lower().startswith(SCHEMES):
        return Probe(False, BAD_SCHEME)
    try:
        return await asyncio.wait_for(asyncio.to_thread(_probe, url), DEADLINE_S)
    except TimeoutError:
        return Probe(False, TOO_SLOW)
    except Exception as err:  # noqa: BLE001 — any decoder failure is "could not connect"
        # The type only: the message may contain the address, and with it the password.
        log.info("camera connection test failed: %s", type(err).__name__)
        return Probe(False, NO_CONNECTION)
