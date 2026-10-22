"""Frames for the console's camera grid — FR-M07-01, risk M07-R1.

The grid needs at least five frames a second per tile, and a grid of HLS
streams runs into the browser's six connections per server: with seven tiles
playing, an operator's verify waited behind video segments and never left the
browser (found in F3's first browser run). So the grid does not stream HLS.
The pipeline, which already holds each camera's newest decoded frame, sends a
small JPEG of it five times a second over Redis pub/sub, and the API forwards
it on the socket the console already has open: one connection, whatever the
grid's size. The focused view, one camera, keeps HLS at full quality.

**Only what someone watches.** The API marks a camera watched
(`live:watch:{id}`, ten seconds, renewed by the page every five) and the
pipeline encodes only those; with no console open this costs nothing.
"""

from __future__ import annotations

import asyncio
import logging
import uuid

import cv2

log = logging.getLogger(__name__)

FPS = 5
WIDTH = 320
QUALITY = 60
WATCH_TTL_SECONDS = 10


def watch_key(camera_id: uuid.UUID | str) -> str:
    return f"live:watch:{camera_id}"


def channel(camera_id: uuid.UUID | str) -> str:
    return f"live:{camera_id}"


def encode(image) -> bytes | None:
    """A grid-sized JPEG of a frame."""
    height, width = image.shape[:2]
    if width > WIDTH:
        image = cv2.resize(
            image, (WIDTH, int(height * WIDTH / width)), interpolation=cv2.INTER_AREA
        )
    ok, jpeg = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, QUALITY])
    return jpeg.tobytes() if ok else None


def _encode_all(frames: list[tuple[uuid.UUID, object]]) -> list[tuple[uuid.UUID, bytes]]:
    out = []
    for camera_id, image in frames:
        jpeg = encode(image)
        if jpeg:
            out.append((camera_id, jpeg))
    return out


async def publish_loop(redis, pipelines: dict) -> None:
    """Five times a second, a frame of every watched camera, until cancelled.

    One worker-thread call encodes every watched camera, and each round sleeps
    only what is left of its fifth of a second: encoding one camera at a time
    and then sleeping a fixed 0.2 s gave 1.2 frames a second per tile on a
    loaded machine, against FR-M07-01's five.
    """
    loop = asyncio.get_running_loop()
    watched: list[uuid.UUID] = []
    tick = 0
    while True:
        started = loop.time()
        try:
            if tick % FPS == 0:
                ids = list(pipelines)
                marks = await redis.mget([watch_key(i) for i in ids]) if ids else []
                watched = [i for i, mark in zip(ids, marks, strict=True) if mark]
            frames = []
            for camera_id in watched:
                pipeline = pipelines.get(camera_id)
                frame = pipeline.latest_frame() if pipeline else None
                if frame is not None:
                    frames.append((camera_id, frame.image))
            if frames:
                encoded = await asyncio.to_thread(_encode_all, frames)
                pipe = redis.pipeline(transaction=False)
                for camera_id, jpeg in encoded:
                    pipe.publish(channel(camera_id), jpeg)
                await pipe.execute()
        except asyncio.CancelledError:
            raise
        except Exception:
            # A dropped frame is nothing; a dead loop is a frozen grid.
            log.exception("could not publish live frames")
        tick += 1
        await asyncio.sleep(max(0.0, 1 / FPS - (loop.time() - started)))
