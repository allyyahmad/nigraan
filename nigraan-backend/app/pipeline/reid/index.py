"""The embedding index — FR-M04-03, task 5.10.

> Store embeddings in a Redis-backed index keyed by `{camera_id, timestamp,
> person_uuid}` with cosine-similarity search. **A dedicated vector-database
> module is NOT required at this data volume.** The index SHALL have a bounded
> retention.

**The requirement's own arithmetic is why this is a sorted set and a scan
rather than a vector database.** Eight cameras, at most one embedding per
tracked person per two seconds, a handful of people in frame: a busy hour is a
few thousand 512-float vectors. FR-M04-04 searches thirty minutes of that —
low thousands of dot products, which numpy does in a single matrix multiply in
under a millisecond. Faiss or a pgvector extension would add an index to
maintain, a dependency to install and a failure mode to learn, and would not be
measurably faster until the estate is an order of magnitude larger.

**Retention is the part that is easy to get wrong.** Redis `TTL` expires
individual keys but leaves their ids in the sorted index, so the index grows
forever while the vectors behind it vanish — a search that returns a thousand
candidates and can load two. So the sorted set is trimmed by score on every
write: one `ZREMRANGEBYSCORE` per sighting keeps the index and the vectors
expiring together.

**Vectors live here and nowhere else.** Migration 015 records why Postgres holds
sightings but no embedding: FR-M04-09 purges after 90 days and FR-M04-07's
*"zero face vectors stored"* audit is easier to hold when there is exactly one
place a vector can be. This module is that place.
"""

from __future__ import annotations

import base64
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import numpy as np

from app.core.config import settings
from app.pipeline.reid.embedder import EMBEDDING_DIM

log = logging.getLogger(__name__)

#: One sorted set per camera, scored by unix timestamp, so a 30-minute window
#: is a `ZRANGEBYSCORE` and expiry is a `ZREMRANGEBYSCORE`.
INDEX_KEY = "reid:index:{camera_id}"
#: The vector itself. Keyed by sighting rather than by person: a person has many
#: embeddings over time, and averaging them into one centroid would quietly
#: merge two people the first time the tracker swapped a pair.
VECTOR_KEY = "reid:vec:{sighting_id}"
#: Every camera with an index, so a search reads one set instead of `SCAN`ning
#: the whole keyspace (sessions, streams and every vector) once per sighting.
CAMERAS_KEY = "reid:cameras"

#: FR-M04-03's bounded retention. Deliberately shorter than the 90 days
#: FR-M04-09 gives `person_sightings`: the *trail* is drawn from Postgres rows,
#: and the vectors are only needed while new sightings might still match them.
#: Holding 90 days of vectors in Redis would cost memory for a lookback no
#: requirement asks for.
DEFAULT_TTL = timedelta(hours=6)


@dataclass(slots=True, frozen=True)
class Candidate:
    """One indexed sighting, and how well it matched."""

    sighting_id: uuid.UUID
    camera_id: uuid.UUID
    ts: datetime
    score: float


def _unix(moment: datetime) -> float:
    return moment.timestamp()


def _as_bytes(vector: np.ndarray) -> bytes:
    """float32, base64, so a 512-D embedding is 2.7 KB rather than 4 KB.

    The precision lost is far below the resolution of a cosine threshold
    expressed to two decimal places. At 512 dimensions the halving matters
    more than it did at 128: a busy hour's few thousand vectors is a few
    megabytes in Redis, not a few hundred kilobytes.

    **Base64, because the services' Redis clients decode replies as text.**
    The pipeline and the API both open Redis with `decode_responses=True`, and
    raw float32 bytes are not UTF-8: every search failed on `MGET` with a
    `UnicodeDecodeError`, so after the first sighting every one was dropped
    ("could not record a sighting", 1,276 times in five minutes of the demo)
    and no trail could be drawn. The tests passed because their client did not
    decode. ASCII survives either kind of client.
    """
    return base64.b64encode(np.asarray(vector, dtype=np.float32).tobytes())


def _from_bytes(raw: bytes | str) -> np.ndarray:
    return np.frombuffer(base64.b64decode(raw), dtype=np.float32)


class EmbeddingIndex:
    """Redis-backed storage and cosine search over recent embeddings."""

    def __init__(self, redis, *, ttl: timedelta | None = None) -> None:
        self._redis = redis
        self.ttl = ttl or DEFAULT_TTL
        #: Vectors already read, by sighting. **A stored vector never changes**,
        #: so it is fetched and decoded once. Without this, every search pulled
        #: every vector in the window across Redis and decoded it, so a search's
        #: cost grew with the index: measured in the demo at 1.5 s per sighting
        #: after one minute and 26 s after five, which stalled the camera's
        #: frame loop and broke Tier-2's clip. Pruned to the window on each
        #: search, so it holds what the index holds.
        self._cache: dict[uuid.UUID, np.ndarray] = {}

    async def add(
        self,
        *,
        sighting_id: uuid.UUID,
        camera_id: uuid.UUID,
        ts: datetime,
        vector: np.ndarray,
    ) -> None:
        """Index one embedding, and drop whatever has aged out of this camera.

        **The trim is not a nightly job.** Expiring with the write keeps the
        index and the vectors in step; a separate sweep would leave a window in
        which `search` returns ids whose vectors have already expired.
        """
        if vector.shape[-1] != EMBEDDING_DIM:
            raise ValueError(f"expected {EMBEDDING_DIM}-D embedding, got {vector.shape[-1]}")

        index = INDEX_KEY.format(camera_id=camera_id)
        cutoff = _unix(ts - self.ttl)

        pipe = self._redis.pipeline()
        pipe.sadd(CAMERAS_KEY, str(camera_id))
        pipe.zadd(index, {str(sighting_id): _unix(ts)})
        pipe.zremrangebyscore(index, "-inf", cutoff)
        pipe.set(
            VECTOR_KEY.format(sighting_id=sighting_id),
            _as_bytes(vector),
            ex=int(self.ttl.total_seconds()),
        )
        await pipe.execute()
        self._cache[sighting_id] = np.asarray(vector, dtype=np.float32)

    async def search(
        self,
        vector: np.ndarray,
        *,
        within: timedelta,
        now: datetime | None = None,
        threshold: float | None = None,
        cameras: list[uuid.UUID] | None = None,
        limit: int = 200,
    ) -> list[Candidate]:
        """Cosine search across cameras — FR-M04-04's *"all cameras"* sweep.

        Returns candidates at or above `threshold`, newest first. The default
        threshold is FR-M04-04's 0.75, and it is deliberately high: **a missed
        link loses a segment of a trail, a wrong one puts an innocent person at
        an incident.**
        """
        floor = settings.REID_SIMILARITY_THRESHOLD if threshold is None else threshold
        moment = now or datetime.now(timezone.utc)
        since = _unix(moment - within)

        targets = cameras if cameras is not None else await self._cameras()
        ids: list[tuple[uuid.UUID, uuid.UUID, float]] = []
        for camera_id in targets:
            key = INDEX_KEY.format(camera_id=camera_id)
            rows = await self._redis.zrangebyscore(key, since, "+inf", withscores=True)
            for member, score in rows:
                raw = member.decode() if isinstance(member, bytes) else member
                ids.append((uuid.UUID(raw), camera_id, float(score)))

        if not ids:
            return []

        # **This search's own references, taken before it waits.** One index is
        # shared by every camera's recorder and by concurrent trail requests;
        # another search that prunes the cache while this one awaits Redis
        # would otherwise silently drop vectors from this one's results.
        have = {s: self._cache[s] for s, _, _ in ids if s in self._cache}
        missing = [s for s, _, _ in ids if s not in have]
        if missing:
            raw = await self._redis.mget([VECTOR_KEY.format(sighting_id=s) for s in missing])
            for sighting_id, value in zip(missing, raw, strict=True):
                if value:
                    have[sighting_id] = self._cache[sighting_id] = _from_bytes(value)
        live = {s for s, _, _ in ids}
        if len(self._cache) > 2 * len(live) + 64:
            self._cache = {s: v for s, v in self._cache.items() if s in live}

        # **One matrix multiply, not a loop of dot products.** The vectors are
        # unit-norm on the way out of the embedder, so this is cosine directly.
        keep = [(i, have[s]) for i, (s, _, _) in enumerate(ids) if s in have]
        if not keep:
            return []
        matrix = np.stack([v for _, v in keep])
        query = np.asarray(vector, dtype=np.float32)
        norm = float(np.linalg.norm(query))
        if norm > 0:
            query = query / norm
        scores = np.clip(matrix @ query, -1.0, 1.0)

        out = [
            Candidate(
                sighting_id=ids[position][0],
                camera_id=ids[position][1],
                ts=datetime.fromtimestamp(ids[position][2], tz=timezone.utc),
                score=float(score),
            )
            for (position, _), score in zip(keep, scores, strict=True)
            if score >= floor
        ]
        out.sort(key=lambda c: c.ts, reverse=True)
        return out[:limit]

    async def vector_for(self, sighting_id: uuid.UUID) -> np.ndarray | None:
        """One stored embedding, or `None` once it has aged out.

        **A trail is drawn from what was recorded at the time.** Recomputing the
        vector would need the crop, the crop would need the frame, and the frame
        is long gone — so a trail requested after the index TTL has no query to
        search with, and says so rather than inventing one.
        """
        raw = await self._redis.get(VECTOR_KEY.format(sighting_id=sighting_id))
        return _from_bytes(raw) if raw else None

    async def _cameras(self) -> list[uuid.UUID]:
        """Every camera with a live index.

        `scan_iter` rather than `keys`: `KEYS` blocks Redis for the duration,
        and Redis is also the broker carrying every detection event.
        """
        found: list[uuid.UUID] = []
        for member in await self._redis.smembers(CAMERAS_KEY):
            name = member.decode() if isinstance(member, bytes) else member
            try:
                found.append(uuid.UUID(name))
            except ValueError:  # pragma: no cover — a stray member is not fatal
                log.warning("ignoring malformed Re-ID camera %s", name)
        if found:
            return found
        # An index written before `CAMERAS_KEY` existed: find it the slow way.
        async for key in self._redis.scan_iter(match=INDEX_KEY.format(camera_id="*")):
            name = key.decode() if isinstance(key, bytes) else key
            try:
                found.append(uuid.UUID(name.rsplit(":", 1)[-1]))
            except ValueError:  # pragma: no cover — a stray key is not fatal
                log.warning("ignoring malformed Re-ID index key %s", name)
        return found

    async def size(self, camera_id: uuid.UUID) -> int:
        return int(await self._redis.zcard(INDEX_KEY.format(camera_id=camera_id)))


__all__ = [
    "CAMERAS_KEY",
    "DEFAULT_TTL",
    "INDEX_KEY",
    "VECTOR_KEY",
    "Candidate",
    "EmbeddingIndex",
]
