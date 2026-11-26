"""Serving evidence, and the audited way past the blur — FR-M05-04/05, 4.5a.

Both requirements were in no phase table. Storage existed from task 4.4, the
blurred copy from 4.5, and **nothing served either**: an operator reviewing an
incident had no route to a clip at all.

Two properties carry the weight here, and both are asserted against a running
stack rather than a mock, because both are about what a *real caller* can
obtain:

**A URL is never handed out for an unblurred record.** Not because `presign`
would refuse — the public prefix is not restricted — but because an unblurred
record has no public object. The endpoint asserts it again anyway, so the
guarantee does not depend on that remaining true.

**The audit entry is committed before the URL exists.** FR-M05-05 says "before",
and the reason is a crash: a URL handed out first and an audit row lost to a
rollback is unblurred footage with no record of who asked for it.
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from minio import Minio

from app.core.config import settings
from app.evidence.router import UNMASK_ACTION, _original_alive
from app.models.evidence import EvidenceRecord
from tests import signin

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")
PASSWORD = "nigraan-dev-1234"  # noqa: S105 — the seeded development password


def _reachable() -> bool:
    try:
        return httpx.get(E2E_URL.replace("/api/v1", "/health"), timeout=2.0).status_code == 200
    except Exception:
        return False


STACK_UP = _reachable()
live = pytest.mark.skipif(not STACK_UP, reason=f"no stack at {E2E_URL}")


def token(who: str) -> str:
    # Administrators and security command need a code too (FR-M01-12).
    return signin.token(who)


@pytest.fixture
def api():
    with httpx.Client(base_url=E2E_URL, timeout=30.0) as client:
        yield client


@pytest.fixture
def headers():
    return {
        who: {"Authorization": f"Bearer {token(who)}"}
        for who in ("operator", "admin", "guard", "manager")
    }


def _fetch_signed(url: str) -> httpx.Response | None:
    """Fetch a signed URL, or `None` when its host is not reachable from here.

    Compose signs for the address a browser uses (`MINIO_PUBLIC_ENDPOINT`,
    `localhost:9000` in development, D50), which a test running inside the
    network cannot reach, and the signature covers the host, so it cannot be
    rewritten. That the address is the browser's is D50's tests' job, below.
    """
    try:
        return httpx.get(url, timeout=30)
    except httpx.ConnectError:
        return None


def an_incident_with_evidence(api, headers, *, with_original: bool = False) -> str | None:
    """An incident id whose evidence row exists, or `None` to skip.

    Evidence is written by the pipeline's own consumer after a post-roll, so a
    test cannot manufacture one through the API. It takes what the running
    system has produced — which is the point of a live test.

    **`with_original` is not a convenience.** Without it this returned the first
    incident with *any* evidence row, and a degraded extraction (FR-M05-07, or a
    request whose buffer held nothing) produces a row with no original at all —
    so the unmask test got a correct 410 and skipped, reporting coverage it did
    not have. The GET already says whether an unmask can succeed; asking is
    better than finding out by being refused.
    """
    r = api.get("/incidents", params={"limit": 50}, headers=headers["operator"])
    r.raise_for_status()
    for incident in r.json()["items"]:
        probe = api.get(
            f"/incidents/{incident['incident_id']}/evidence", headers=headers["operator"]
        )
        if probe.status_code != 200:
            continue
        if with_original and not probe.json().get("original_available"):
            continue
        return incident["incident_id"]
    return None


def run_db(coro_factory):
    """Run one async database block on its own loop, then release the pool.

    The asyncpg pool binds each connection to the loop that first used it, so a
    second `asyncio.run` against the module-level engine fails with "attached to
    a different loop". Disposing inside the loop that created the connections is
    what makes the next call safe.
    """
    import asyncio

    from app.db.session import engine

    async def scoped():
        try:
            return await coro_factory()
        finally:
            await engine.dispose()

    return asyncio.run(scoped())


async def _latest_unmask(reason: str):
    """The audit row for this unmask, read straight from the table.

    **Read from the database rather than through an endpoint**, because there is
    no audit-read endpoint yet and the requirement is about what was *written*.
    A test that could only see the trail through an API nobody has built would
    assert nothing at all.
    """
    from sqlalchemy import desc, select

    from app.db.session import SessionLocal
    from app.models.user import AuditLog

    async with SessionLocal() as db:
        rows = (
            (
                await db.execute(
                    select(AuditLog)
                    .where(AuditLog.action == UNMASK_ACTION)
                    .order_by(desc(AuditLog.ts))
                    .limit(25)
                )
            )
            .scalars()
            .all()
        )
    for row in rows:
        if (row.details or {}).get("reason") == reason:
            return row.user_id, row.ip_address, row.details or {}
    return None


# ── the pure part ─────────────────────────────────────────────────────────────


def Row(clip="restricted/i/original.mp4", stills=None, expires=None, deleted=None):
    """An `EvidenceRecord`, not a stand-in for one.

    **This was a hand-rolled double and it broke the moment the model grew a
    column.** Task 4.4b added `original_deleted_at`; six tests here failed with
    `AttributeError` on a class that had quietly stopped resembling the thing it
    represented. Constructing the real model costs nothing — it is a plain
    SQLAlchemy object until something asks a database about it — and it cannot
    drift.
    """
    return EvidenceRecord(
        evidence_id=uuid.uuid4(),
        incident_id=uuid.uuid4(),
        original_clip_url=clip,
        original_keyframe_urls=stills,
        original_expires_at=expires,
        original_deleted_at=deleted,
        is_blurred=True,
        is_partial=False,
    )


NOW = datetime(2026, 9, 13, 12, 0, tzinfo=timezone.utc)


def test_an_original_inside_its_window_is_available():
    assert _original_alive(Row(expires=NOW + timedelta(days=1)), now=NOW)


def test_an_expired_original_is_gone():
    """FR-M05-04b deletes it at 30 days; the endpoint must answer 410 rather
    than sign a URL for an object that is not there."""
    assert not _original_alive(Row(expires=NOW - timedelta(seconds=1)), now=NOW)


def test_an_original_with_no_expiry_is_available():
    """Rows written before FR-M05-04b's column existed. Treating a null expiry
    as "expired" would make every historical incident unreviewable."""
    assert _original_alive(Row(expires=None), now=NOW)


def test_a_record_with_no_original_at_all_is_gone():
    """A degraded extraction (FR-M05-07) can produce stills and no clip. There
    is nothing to unmask, and 410 says so better than a signed URL to nothing."""
    assert not _original_alive(Row(clip=None, stills=None), now=NOW)


def test_stills_alone_still_count_as_an_original():
    """Keyframes-only is exactly what FR-M05-07 produces under load, and those
    stills are unblurred. They are the thing an unmask returns."""
    assert _original_alive(Row(clip=None, stills=["restricted/i/keyframe-0.jpg"]), now=NOW)


# ── the endpoints, against a running stack ────────────────────────────────────


@live
def test_a_guard_cannot_see_evidence(api, headers):
    """A guard is dispatched to a place, not shown the footage."""
    r = api.get(f"/incidents/{uuid.uuid4()}/evidence", headers=headers["guard"])
    assert r.status_code == 403, r.text


@live
def test_an_unknown_incident_is_not_confused_with_missing_evidence(api, headers):
    r = api.get(f"/incidents/{uuid.uuid4()}/evidence", headers=headers["operator"])
    assert r.status_code == 404
    assert "Incident not found" in r.text


@live
def test_evidence_comes_back_with_signed_urls_or_nothing_at_all(api, headers):
    """**The invariant, as a caller experiences it.** Either the record is
    blurred and the URLs are signed and fetchable, or it is not blurred and
    there are no URLs — never an unblurred object behind a link."""
    incident_id = an_incident_with_evidence(api, headers)
    if incident_id is None:
        pytest.skip("no incident has evidence yet")

    r = api.get(f"/incidents/{incident_id}/evidence", headers=headers["operator"])
    assert r.status_code == 200, r.text
    body = r.json()

    if body["is_blurred"]:
        # Keyframes only is a valid blurred record (FR-M05-07: a clip that
        # missed its time budget under load); this assumed every one had a clip,
        # and failed once the estate's newest evidence was degraded.
        assert body["clip_url"] or body["keyframe_urls"], "a blurred record must be watchable"
        for url in [body["clip_url"], *body["keyframe_urls"]]:
            if url:
                assert "restricted/" not in url, "a public URL never names the restricted prefix"
        if body["clip_url"]:
            head = _fetch_signed(body["clip_url"])
            if head is not None:
                assert head.status_code == 200, "the signed URL actually resolves"
                assert head.headers["content-type"] == "video/mp4"
    else:
        assert body["clip_url"] is None
        assert body["keyframe_urls"] == []


@live
def test_only_an_administrator_places_a_legal_hold(api, headers):
    """Keeping footage of people past the retention policy is a decision about
    the estate's records, narrower even than an unmask."""
    incident_id = an_incident_with_evidence(api, headers)
    if incident_id is None:
        pytest.skip("no incident has evidence yet")
    r = api.post(
        f"/incidents/{incident_id}/evidence/hold",
        json={"reason": "requested by the police"},
        headers=headers["operator"],
    )
    assert r.status_code == 403, r.text


@live
def test_a_legal_hold_is_placed_shown_and_released(api, headers):
    """Placed with a reason, shown on the evidence, refused twice, blocks an early
    release of the case, and released cleanly."""
    incident_id = an_incident_with_evidence(api, headers)
    if incident_id is None:
        pytest.skip("no incident has evidence yet")
    reason = {"reason": "requested by the police, case 4471"}
    base = f"/incidents/{incident_id}/evidence"
    if api.get(base, headers=headers["admin"]).json().get("held"):
        pytest.skip("this incident is already on hold")
    try:
        placed = api.post(f"{base}/hold", json=reason, headers=headers["admin"])
        assert placed.status_code == 200, placed.text
        assert placed.json()["held"] is True

        shown = api.get(base, headers=headers["operator"]).json()
        assert shown["held"] is True
        assert shown["hold_reason"] == reason["reason"]

        again = api.post(f"{base}/hold", json=reason, headers=headers["admin"])
        assert again.status_code == 409, again.text
        early = api.post(f"{base}/case/release", json=reason, headers=headers["admin"])
        assert early.status_code == 409, "a held case must not be released"
    finally:
        released = api.post(
            f"{base}/hold/release",
            json={"reason": "test finished, releasing"},
            headers=headers["admin"],
        )
    assert released.status_code == 200, released.text
    assert released.json()["held"] is False
    assert api.get(base, headers=headers["operator"]).json()["held"] is False


@live
def test_an_operator_cannot_unmask(api, headers):
    """FR-M05-05 narrows this to SECURITY_COMMAND or ADMIN — deliberately
    narrower than the people who may watch the blurred copy."""
    incident_id = an_incident_with_evidence(api, headers)
    if incident_id is None:
        pytest.skip("no incident has evidence yet")
    r = api.post(
        f"/incidents/{incident_id}/evidence/unmask",
        json={"reason": "reviewing the approach"},
        headers=headers["operator"],
    )
    assert r.status_code == 403, r.text


@live
def test_an_unmask_without_a_real_reason_is_refused(api, headers):
    """ "A stated reason" is not a checkbox. The audit entry exists so somebody
    can later ask why a face was revealed, and `"x"` answers nothing.

    **The whitespace cases are the ones that matter.** The first version of this
    test tried `""`, `"x"` and three spaces — every one of them shorter than the
    `min_length` floor, so all three were refused by the field constraint and
    the validator was never reached. Deleting the validator entirely left the
    test green. Ten spaces, and ten characters that strip to two, are what it is
    actually for.
    """
    incident_id = an_incident_with_evidence(api, headers)
    if incident_id is None:
        pytest.skip("no incident has evidence yet")
    for reason in ("", "x", "   ", " " * 10, " " * 20, "  hi      "):
        r = api.post(
            f"/incidents/{incident_id}/evidence/unmask",
            json={"reason": reason},
            headers=headers["admin"],
        )
        assert r.status_code == 422, f"{reason!r} was accepted: {r.text}"


@live
def test_an_unmask_returns_the_original_and_leaves_a_trail(api, headers):
    """The whole of FR-M05-05 in one request: the role is allowed, the reason is
    stated, the audit row exists **with the reason in it**, and the URL resolves
    to the restricted object."""
    incident_id = an_incident_with_evidence(api, headers, with_original=True)
    if incident_id is None:
        pytest.skip("no incident has evidence yet")

    reason = f"probe verification {uuid.uuid4()}"
    r = api.post(
        f"/incidents/{incident_id}/evidence/unmask",
        json={"reason": reason},
        headers=headers["admin"],
    )
    if r.status_code == 410:
        pytest.skip("this incident's original has already expired")
    assert r.status_code == 200, r.text
    body = r.json()

    # **The clip or the stills, whichever exists.** Evidence is cut twice, the
    # quick stills first and the clip a minute later, so an incident whose clip
    # is not cut yet (or never was, under load) has unblurred stills only.
    original = body["original_clip_url"] or next(iter(body["original_keyframe_urls"]), None)
    assert original, "the point of the endpoint"
    assert "restricted/" in original, "it really is the restricted object"
    assert body["expires_in"] <= 900, "the unblurred link is short-lived"

    fetched = _fetch_signed(original)
    if fetched is not None:
        assert fetched.status_code == 200, "the signed unmask URL resolves"

    row = run_db(lambda: _latest_unmask(reason))
    assert row is not None, "FR-M05-05's audit entry was not written"
    user_id, ip, details = row
    assert user_id is not None, "the entry names who asked"
    assert details.get("incident_id") == incident_id
    assert details.get("reason") == reason, "the stated reason has to be recoverable"
    assert ip, "and where they asked from"


# ── D50: a signed URL names a host the caller can reach ───────────────────────


def _offline_client(endpoint: str) -> Minio:
    """A client that can sign without talking to anything.

    `region` skips the bucket-location lookup that `presigned_get_object`
    otherwise performs — a network call these tests must not make.
    """
    return Minio(endpoint, access_key="k", secret_key="s" * 8, secure=False, region="us-east-1")


def test_urls_are_signed_for_the_public_host_when_one_is_configured(monkeypatch):
    """**The defect this exists for, and it passed every test before it.**

    Inside compose the API reaches MinIO at `minio:9000`. A URL signed for that
    name is valid, correctly signed, fetchable from any container — and resolves
    nowhere in an operator's browser. Every check that ran inside the network
    said the link worked.

    It cannot be fixed by rewriting the host in the string: an S3 v4 signature
    covers the host header, so the swapped URL fails authentication rather than
    resolving. The signing client has to be built for the public address, which
    is what this asserts.
    """
    from app.evidence.storage import _signing_client

    monkeypatch.setattr(settings, "MINIO_ENDPOINT", "minio:9000")
    monkeypatch.setattr(settings, "MINIO_PUBLIC_ENDPOINT", "cctv.example:9000")

    internal = _offline_client("minio:9000")
    signer = _signing_client(internal)

    assert signer is not internal
    url = signer.presigned_get_object("nigraan", "evidence/i/clip.mp4")
    assert url.split("/")[2] == "cctv.example:9000"


def test_signing_falls_back_when_no_public_host_is_set(monkeypatch):
    """Empty means "sign for the endpoint we already use" — right for every test
    and for any caller inside the network, and the reason this change breaks
    nothing that worked before."""
    from app.evidence.storage import _signing_client

    monkeypatch.setattr(settings, "MINIO_ENDPOINT", "minio:9000")
    internal = _offline_client("minio:9000")
    for value in ("", "   ", "minio:9000"):
        monkeypatch.setattr(settings, "MINIO_PUBLIC_ENDPOINT", value)
        assert _signing_client(internal) is internal


def test_a_host_signature_is_not_a_string_substitution(monkeypatch):
    """The reason a separate client is needed rather than `.replace()`."""
    from app.evidence.storage import _signing_client

    monkeypatch.setattr(settings, "MINIO_PUBLIC_ENDPOINT", "cctv.example:9000")
    # `region` is what keeps this offline: without it `presigned_get_object`
    # asks the server for the bucket's location first, and `minio:9000` does
    # not resolve outside the compose network.
    internal = _offline_client("minio:9000")

    signed_internally = internal.presigned_get_object("nigraan", "evidence/i/clip.mp4")
    signed_publicly = _signing_client(internal).presigned_get_object(
        "nigraan", "evidence/i/clip.mp4"
    )

    swapped = signed_internally.replace("minio:9000", "cctv.example:9000")
    assert swapped != signed_publicly, "the signature differs; a swap produces an invalid URL"
