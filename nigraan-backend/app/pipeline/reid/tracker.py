"""A lightweight IoU tracker, and the rate bound it exists to make possible.

FR-M04-02, and the requirement states its own reason:

> **Bound embedding extraction cost**: maintain a lightweight IoU tracker per
> camera and extract at most **one embedding per tracked person per 2 seconds**
> (configurable). Extracting an embedding from every crop of every frame is
> prohibitive.

**The tracker is not here to track.** Nothing downstream reads a track id — the
trail in FR-M04-04 is assembled from *sightings* by cosine similarity, across
cameras, long after the fact. The tracker exists so that the same person walking
through one camera for thirty seconds costs **fifteen embeddings rather than
three hundred**, and that is its whole job. Judging it as a tracker would be
judging it against a requirement nobody wrote: identity swaps between two people
who cross are cheap here, because the embeddings are still of *somebody* in the
frame and the cosine index sorts out who later.

That framing decides the design. IoU association with a greedy match is
famously weak under occlusion, and a Kalman filter or a re-identification-based
tracker would beat it — while spending exactly the CPU this stage exists to
save. **The cheap tracker is the point, not a compromise.**

**Per camera, deliberately.** Track ids from different cameras never meet;
cross-camera association is the cosine index's job (FR-M04-04) and doing it
twice, once badly, would be worse than not doing it here at all.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

#: FR-M04-02's default. Configurable per the requirement, and exposed through
#: `ai_config` as `reid_embedding_interval_s` — one of the fields **O-11**
#: records as stored, served, and reaching nothing until this task lands.
DEFAULT_INTERVAL_S = 2.0

#: Boxes below this overlap are treated as different people. 0.3 is low for a
#: tracker and right for this one: **a missed association costs one extra
#: embedding, a wrong one costs nothing at all**, so the threshold leans towards
#: continuing an existing track rather than opening a new one.
DEFAULT_IOU_THRESHOLD = 0.3

#: How long a track survives without being seen. Two seconds is one full
#: interval, so a person who flickers out for a frame and returns does not pay
#: for a second embedding.
DEFAULT_MAX_AGE_S = 2.0

Box = tuple[float, float, float, float]  # x, y, w, h


def iou(a: Box, b: Box) -> float:
    """Intersection over union of two `(x, y, w, h)` boxes."""
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    left, top = max(ax, bx), max(ay, by)
    right, bottom = min(ax + aw, bx + bw), min(ay + ah, by + bh)

    overlap = max(0.0, right - left) * max(0.0, bottom - top)
    if overlap <= 0.0:
        return 0.0
    union = aw * ah + bw * bh - overlap
    return overlap / union if union > 0 else 0.0


@dataclass(slots=True)
class Track:
    """One person being followed on one camera."""

    track_id: int
    box: Box
    first_seen: float
    last_seen: float
    #: When this track last yielded an embedding. `None` means never, which is
    #: why a brand-new track is always due — see `due`.
    last_embedded: float | None = None
    embeddings: int = 0

    def due(self, now: float, interval: float) -> bool:
        return self.last_embedded is None or (now - self.last_embedded) >= interval


@dataclass(slots=True)
class Assignment:
    """One detection, matched to a track, with the rate decision already made."""

    track_id: int
    box: Box
    should_embed: bool
    is_new_track: bool


@dataclass(slots=True)
class IoUTracker:
    """Per-camera greedy IoU association with a per-track embedding clock.

    **Construct one per camera.** Sharing an instance across cameras would
    associate a person on the north gate with a different person standing in the
    same part of the frame at the east gate — the boxes are in frame
    coordinates, and two cameras' frames are not the same space.
    """

    interval_s: float = DEFAULT_INTERVAL_S
    iou_threshold: float = DEFAULT_IOU_THRESHOLD
    max_age_s: float = DEFAULT_MAX_AGE_S

    _tracks: dict[int, Track] = field(default_factory=dict)
    _next_id: int = 1

    def update(self, boxes: list[Box], *, now: float | None = None) -> list[Assignment]:
        """Associate this frame's boxes with tracks and say which to embed.

        **Greedy by descending IoU, not first-come.** Iterating detections in
        order and taking the first track over the threshold lets an early,
        poorly-overlapping detection claim a track that a later one matches far
        better — and the loser then opens a spurious track, which costs an
        embedding immediately. Sorting every candidate pair once is a few
        microseconds and removes the whole class.
        """
        moment = time.monotonic() if now is None else now
        self._expire(moment)

        pairs = sorted(
            (
                (iou(track.box, box), track_id, index)
                for track_id, track in self._tracks.items()
                for index, box in enumerate(boxes)
            ),
            key=lambda pair: (-pair[0], pair[1], pair[2]),
        )

        taken_tracks: set[int] = set()
        taken_boxes: set[int] = set()
        matched: dict[int, int] = {}  # box index -> track id
        for score, track_id, index in pairs:
            if score < self.iou_threshold:
                break
            if track_id in taken_tracks or index in taken_boxes:
                continue
            taken_tracks.add(track_id)
            taken_boxes.add(index)
            matched[index] = track_id

        out: list[Assignment] = []
        for index, box in enumerate(boxes):
            track_id = matched.get(index)
            if track_id is None:
                track = Track(self._next_id, box, first_seen=moment, last_seen=moment)
                self._tracks[track.track_id] = track
                self._next_id += 1
                is_new = True
            else:
                track = self._tracks[track_id]
                track.box = box
                track.last_seen = moment
                is_new = False

            should = track.due(moment, self.interval_s)
            if should:
                track.last_embedded = moment
                track.embeddings += 1

            out.append(
                Assignment(
                    track_id=track.track_id,
                    box=box,
                    should_embed=should,
                    is_new_track=is_new,
                )
            )
        return out

    def retune(self, *, interval_s: float) -> None:
        """Change the rate bound in place — FR-M13-05's hot reload.

        In place rather than by rebuilding, for the reason `Gatekeeper.retune`
        records: a rebuilt tracker loses every track, and a cold tracker treats
        every person in frame as new, so the next frame pays a full round of
        embeddings. Changing a threshold should not cost a CPU spike.
        """
        self.interval_s = max(0.0, interval_s)

    def _expire(self, now: float) -> None:
        stale = [i for i, t in self._tracks.items() if now - t.last_seen > self.max_age_s]
        for track_id in stale:
            del self._tracks[track_id]

    @property
    def live(self) -> int:
        return len(self._tracks)


__all__ = [
    "DEFAULT_INTERVAL_S",
    "DEFAULT_IOU_THRESHOLD",
    "DEFAULT_MAX_AGE_S",
    "Assignment",
    "Box",
    "IoUTracker",
    "Track",
    "iou",
]
