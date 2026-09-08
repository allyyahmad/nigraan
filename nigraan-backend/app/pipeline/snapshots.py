"""Where M03 leaves a still frame and M07 picks it up — FR-M07-09, closes D35.

Its own module, tiny, so the API can name the key without importing the runner
— and with it OpenCV, Shapely and eight cameras' worth of machinery — to read
one string.

**Redis, not the database or a shared disk.** A frame is worthless in a minute
and there are eight of them; a TTL expresses that exactly, where a table would
need a sweeper and a volume would need a quota.
"""

from __future__ import annotations

import uuid

#: One JPEG per camera, refreshed on the pipeline heartbeat.
SNAPSHOT_KEY = "pipeline:snapshot:{camera_id}"

#: Comfortably longer than the heartbeat interval, so a snapshot is only ever
#: absent because the pipeline is not running or the camera has no frame —
#: never because the two timers drifted.
SNAPSHOT_TTL = 60

#: 80 is visually lossless for a 640x360 still and about a third the bytes of
#: 95. The editor draws polygons on it; it is not evidence.
SNAPSHOT_QUALITY = 80


def snapshot_key(camera_id: uuid.UUID | str) -> str:
    return SNAPSHOT_KEY.format(camera_id=camera_id)
