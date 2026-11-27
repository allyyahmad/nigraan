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
from minio.commonconfig import ENABLED, Filter
from minio.error import S3Error
from minio.lifecycleconfig import Expiration, LifecycleConfig, Rule

from app.core.config import settings

log = logging.getLogger(__name__)

#: Everything an operator may be shown lives under here.
PUBLIC_PREFIX = "evidence"

#: …and everything that needs an audited unmask lives under here. A separate
#: prefix rather than a flag, so a bucket policy or a lifecycle rule can be
#: written against it without reading the database.
RESTRICTED_PREFIX = "restricted"

#: FR-M05-08's rule id. Stable, so re-applying replaces rather than accumulates.
LIFECYCLE_RULE_ID = "nigraan-public-evidence-expiry"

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
    host, secure = public_endpoint(settings.MINIO_PUBLIC_ENDPOINT)
    if not host or host == settings.MINIO_ENDPOINT:
        return fallback
    log.info(
        "pre-signed evidence URLs will be signed for %s://%s", "https" if secure else "http", host
    )
    return Minio(
        host,
        access_key=settings.MINIO_ACCESS_KEY,
        secret_key=settings.MINIO_SECRET_KEY,
        secure=secure,
        region="us-east-1",
    )


def public_endpoint(value: str) -> tuple[str, bool]:
    """`MINIO_PUBLIC_ENDPOINT` as `(host[:port], https?)`.

    **The scheme is accepted, then removed.** The setting names an address a
    browser uses, so `https://app.example` is the natural way to write it; the
    MinIO client takes a bare host and refused that value outright, so evidence
    links over HTTPS (the public tunnel) never worked. A bare host is plain
    HTTP, as on the LAN.
    """
    text = value.strip().rstrip("/")
    if text.startswith("https://"):
        return text.removeprefix("https://"), True
    if text.startswith("http://"):
        return text.removeprefix("http://"), False
    return text, False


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

    def ensure_lifecycle(self) -> bool:
        """Expire the operator-facing copies after 90 days — FR-M05-08.

        Returns whether the rule had to be written.

        **Only the public prefix, and the omission is the design.** A bucket
        lifecycle deletes *silently*: the object disappears and nothing records
        that it did. For the blurred copies that is exactly right — FR-M05-08
        asks for a storage policy and there is nothing sensitive to account for.
        For `restricted/` it would violate FR-M05-04b, which requires that the
        destruction of unblurred footage **be logged**. That prefix belongs to
        the audited sweep in `app/evidence/retention.py`, and giving the bucket
        a second, quieter way to remove the same objects would mean the audit
        trail and the storage disagreed about what happened.

        **Incident metadata is untouched.** FR-M05-08 keeps the PostgreSQL rows
        indefinitely; only the bytes expire. An incident whose clip has aged out
        is still an incident, and still countable in the analytics.
        """
        wanted = Rule(
            ENABLED,
            rule_filter=Filter(prefix=f"{PUBLIC_PREFIX}/"),
            rule_id=LIFECYCLE_RULE_ID,
            expiration=Expiration(days=settings.EVIDENCE_RETENTION_DAYS),
        )
        if self._lifecycle_matches(wanted):
            return False
        # **This replaces the bucket's whole lifecycle configuration**, which is
        # defensible because the application creates and owns this bucket, and
        # is the safe direction: a rule left by anything else could carry no
        # prefix filter at all and would then expire `restricted/` silently.
        self._client.set_bucket_lifecycle(self.bucket, LifecycleConfig([wanted]))
        log.info(
            "evidence lifecycle: %s/ expires after %d days (FR-M05-08)",
            PUBLIC_PREFIX,
            settings.EVIDENCE_RETENTION_DAYS,
        )
        return True

    def _lifecycle_matches(self, wanted: Rule) -> bool:
        """Whether the bucket already carries exactly this rule.

        Checked rather than blindly written, so a restart does not rewrite the
        bucket's configuration on every boot — and so the log line above means
        "this changed" rather than "this ran".
        """
        try:
            current = self._client.get_bucket_lifecycle(self.bucket)
        except S3Error:
            return False
        if current is None:
            return False
        for rule in current.rules:
            if rule.rule_id != wanted.rule_id:
                continue
            return (
                rule.status == wanted.status
                and rule.rule_filter is not None
                and rule.rule_filter.prefix == wanted.rule_filter.prefix
                and rule.expiration is not None
                and rule.expiration.days == wanted.expiration.days
            )
        return False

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

    def copy(self, source: str, destination: str) -> None:
        """Copy one object inside the bucket, server side. Blocking."""
        from minio.commonconfig import CopySource

        self._client.copy_object(self.bucket, destination, CopySource(self.bucket, source))
        log.info("copied %s -> %s", source, destination)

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

    def list_all(self):
        """Every object in the bucket, as MinIO's own listing objects.

        Added for FR-M13-08a's nightly evidence mirror. Recursive and
        unfiltered: a backup that walked only the public prefix would restore
        the blurred copies and lose the originals an audited unmask exists to
        reach, which is the half a reviewer would ask for.
        """
        return self._client.list_objects(self.bucket, recursive=True)

    def remove(self, key: str) -> None:
        self._client.remove_object(self.bucket, key)
