"""The picture of each sighting, so the operator can choose a subject.

> **FR-M04-04a** — The evidence panel SHALL present the person crops detected
> in the triggering frame and the operator SHALL select one.

Without a picture the choice is blind: the trail tab listed "Person 1" to
"Person 68" as grey boxes, which is a choice between names nobody can see.
`person_sightings.snapshot_url` has existed since migration 015 and nothing
filled it.

**Face-blurred, or not stored at all.** An operator sees evidence only with
faces blurred (FR-M05-04), and a person crop is evidence of the same kind, so
it goes through the same YuNet blur first. Without a face model there is no
crop: a missing model costs the picture, never the privacy guarantee — the rule
`build_face_blurrer()` already applies to clips. The embedding itself never
sees a face either way (`strip_head`, FR-M04-07).

**Blocking, so the recorder calls it through `asyncio.to_thread`,** and one
lock around the detector, which several cameras' recordings share.
"""

from __future__ import annotations

import logging
import threading
import uuid

import cv2
import numpy as np

from app.evidence.faces import FaceBlurrer
from app.evidence.storage import ObjectStore

log = logging.getLogger(__name__)

#: Big enough to recognise clothing on a 1080p console, small enough to cost
#: a few kilobytes per sighting.
MAX_HEIGHT = 256
QUALITY = 80


def crop_key(sighting_id: uuid.UUID) -> str:
    return f"reid/{sighting_id}.jpg"


class CropStore:
    """Blur, encode and upload one sighting's crop."""

    def __init__(self, store: ObjectStore, blurrer: FaceBlurrer | None) -> None:
        self._store = store
        self._blurrer = blurrer
        self._lock = threading.Lock()

    @property
    def enabled(self) -> bool:
        return self._blurrer is not None

    def save(self, sighting_id: uuid.UUID, crop: np.ndarray) -> str | None:
        """The object key, or `None` when nothing could be stored safely."""
        if self._blurrer is None:
            return None
        height, width = crop.shape[:2]
        if height > MAX_HEIGHT:
            crop = cv2.resize(
                crop,
                (max(1, int(width * MAX_HEIGHT / height)), MAX_HEIGHT),
                interpolation=cv2.INTER_AREA,
            )
        with self._lock:
            blurred, _ = self._blurrer.apply(crop)
        ok, jpeg = cv2.imencode(".jpg", blurred, [cv2.IMWRITE_JPEG_QUALITY, QUALITY])
        if not ok:
            return None
        return self._store.put(crop_key(sighting_id), jpeg.tobytes(), "image/jpeg")


__all__ = ["CropStore", "crop_key"]
