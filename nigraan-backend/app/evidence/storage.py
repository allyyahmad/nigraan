"""Where evidence is put, and what may be handed out — task 4.4, FR-M05-01/04a.

A thin wrapper over MinIO, and one safety property that is the reason it is a
class rather than three functions.

**The restricted prefix cannot be presigned by accident.** `EvidenceRecord`
keeps two objects: `clip_url`, the blurred copy an operator watches, and
`original_clip_url`, the unblurred one that FR-M05-04a says is reachable only
through an audited unmask. Those differ by a string prefix, so the difference
between a lawful request and a privacy breach is one substitution in a variable
name. `presign()` therefore refuses a restricted key outright; the unmask path
has to say `unmask=True` and, by doing so, say it on purpose — and the audit
log has something unambiguous to record.

**The MinIO SDK is synchronous.** Every call here blocks, so callers run them
through `asyncio.to_thread`. Wrapping each method in a coroutine that hides the
thread hop would make it look free, and uploading a two-megabyte clip on the
event loop is a quarter-second of every camera's frames arriving late.
"""

from __future__ import annotations

import logging
import uuid
from datetime import timedelta
from io import BytesIO

from minio import Minio
from minio.error import S3Error

from app.core.config import settings

log = logging.getLogger(__name__)

#: Everything an operator may be shown lives under here.
PUBLIC_PREFIX = "evidence"

#: …and everything that needs an audited unmask lives under here. A separate
#: prefix rather than a flag, so a bucket policy or a lifecycle rule can be
#: written against it without reading the database.
RESTRICTED_PREFIX = "restricted"

CLIP_CONTENT_TYPE = "video/mp4"
KEYFRAME_CONTENT_TYPE = "image/jpeg"


def clip_key(incident_id: uuid.UUID) -> str:
    """The blurred, operator-facing clip."""
    return f"{PUBLIC_PREFIX}/{incident_id}/clip.mp4"


def original_clip_key(incident_id: uuid.UUID) -> str:
    """The unblurred original. Never presigned without an explicit unmask."""
    return f"{RESTRICTED_PREFIX}/{incident_id}/original.mp4"


def keyframe_key(incident_id: uuid.UUID, index: int) -> str:
    """FR-M05-02's approach / act / aftermath, in that order — the blurred set.

    Numbered rather than named by offset: the offsets are fixed by FR-M05-02
    today but are the kind of thing that gets tuned, and a key called
    `minus10.jpg` would be a lie the moment somebody did.
    """
    return f"{PUBLIC_PREFIX}/{incident_id}/keyframe-{index}.jpg"


def restricted_keyframe_key(incident_id: uuid.UUID, index: int) -> str:
    """The same still before blurring.

    Written by task 4.4, which has no blur stage yet. An unblurred face under
    the operator-facing prefix would be presignable, and `is_blurred` defaults
    to `True` on the row — so the honest place for it is the prefix that cannot
    be handed out. Task 4.5 reads these, blurs them, and writes `keyframe_key`.
    """
    return f"{RESTRICTED_PREFIX}/{incident_id}/keyframe-{index}.jpg"


def is_restricted(key: str) -> bool:
    return key.startswith(f"{RESTRICTED_PREFIX}/")


def _signing_client(fallback: Minio) -> Minio:
    """The client used to *sign* URLs, which may address a different host.

    **A pre-signed URL is signed for a specific host, and the host the API uses
    is not the host a browser can reach.** Inside compose the API talks to
    `minio:9000`; a URL signed for that name is valid, correctly signed, and
    resolves nowhere in an operator's browser — the failure is invisible from
    every vantage point inside the network (drift item **D50**).

    Rewriting the host in the returned string does not work: an S3 v4 signature
    covers the host header, so a swapped URL fails authentication instead. The
    signature has to be produced by a client built for the public address.

    `region` is passed explicitly because `presigned_get_object` otherwise asks
    the server for the bucket's location first — a network call to an address
    this process may not be able to reach, which would turn a signing operation
    into a connection error.
    """
    public = settings.MINIO_PUBLIC_ENDPOINT.strip()
    if not public or public == settings.MINIO_ENDPOINT:
        return fallback
    log.info("pre-signed evidence URLs will be signed for %s", public)
    return Minio(
        public,
        access_key=settings.MINIO_ACCESS_KEY,
        secret_key=settings.MINIO_SECRET_KEY,
        secure=public.startswith("https://"),
        region="us-east-1",
    )


class ObjectStore:
    """The evidence bucket. One instance per process; the SDK pools connections."""

    def __init__(self, client: Minio | None = None, bucket: str | None = None) -> None:
        self._client = client or Minio(
            settings.MINIO_ENDPOINT,
            access_key=settings.MINIO_ACCESS_KEY,
            secret_key=settings.MINIO_SECRET_KEY,
            # Plain HTTP inside the compose network, which never leaves the
            # host. A real deployment terminates TLS at the gateway and points
            # MINIO_ENDPOINT at it; this flag follows the scheme rather than
            # being a separate thing to remember to change.
            secure=settings.MINIO_ENDPOINT.startswith("https://"),
        )
        self.bucket = bucket or settings.MINIO_BUCKET
        self._signer = self._client if client is not None else _signing_client(self._client)

    def ensure_bucket(self) -> None:
        """Create the bucket if `minio-init` has not.

        Duplicated on purpose. The compose one-shot covers `make demo`; this
        covers a test run, a fresh developer machine, and any deployment that
        did not read the compose file — and a missing bucket surfaces as a clip
        that vanished, which is the worst way to learn setup is incomplete.
        """
        if not self._client.bucket_exists(self.bucket):
            self._client.make_bucket(self.bucket)
            log.info("created evidence bucket %r", self.bucket)

    def put(self, key: str, data: bytes, content_type: str) -> str:
        """Upload and return the key. Blocking — call through `to_thread`."""
        self._client.put_object(
            self.bucket, key, BytesIO(data), length=len(data), content_type=content_type
        )
        log.info("stored %s (%.1f KB)", key, len(data) / 1024)
        return key

    def get(self, key: str) -> bytes:
        """Read an object back. Blocking."""
        response = None
        try:
            response = self._client.get_object(self.bucket, key)
            return response.read()
        finally:
            if response is not None:
                response.close()
                response.release_conn()

    def exists(self, key: str) -> bool:
        try:
            self._client.stat_object(self.bucket, key)
            return True
        except S3Error as err:
            if err.code in ("NoSuchKey", "NoSuchObject"):
                return False
            raise

    def presign(self, key: str, *, expires: timedelta | None = None, unmask: bool = False) -> str:
        """A time-limited URL for this object.

        Refuses the restricted prefix unless `unmask=True`. See the module note:
        the caller must name what it is doing, and what it names is what the
        audit log records.
        """
        if is_restricted(key) and not unmask:
            raise PermissionError(
                f"{key} is restricted evidence; presigning it requires an audited unmask "
                "(FR-M05-04a)"
            )
        return self._signer.presigned_get_object(
            self.bucket, key, expires=expires or timedelta(seconds=settings.EVIDENCE_URL_TTL)
        )

    def remove(self, key: str) -> None:
        self._client.remove_object(self.bucket, key)
