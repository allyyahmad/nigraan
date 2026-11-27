"""`GET /incidents/{id}/trail` against the running stack — FR-M04-04/04a.

The endpoint's most important property is what it **refuses**: there is no way
to ask for a trail without naming whose trail it is. That is FR-M04-04a, and it
is enforced by the contract rather than by a check inside the handler — a
required query parameter with no default, so FastAPI rejects the request before
any code runs and the OpenAPI schema says so too.
"""

from __future__ import annotations

import os
import uuid
from datetime import timedelta

import httpx
import pytest

from tests import signin

E2E_URL = os.environ.get("NIGRAAN_E2E_URL", "http://api:8000/api/v1")
PASSWORD = "nigraan-dev-1234"  # noqa: S105 — the seeded development password


def _reachable() -> bool:
    try:
        return httpx.get(E2E_URL.replace("/api/v1", "/health"), timeout=2.0).status_code == 200
    except Exception:
        return False


live = pytest.mark.skipif(not _reachable(), reason=f"no stack at {E2E_URL}")


def token(who: str) -> str:
    # Administrators and security command need a code too (FR-M01-12).
    return signin.token(who)


def headers(who: str) -> dict:
    return {"Authorization": f"Bearer {token(who)}"}


def an_incident() -> str:
    body = httpx.get(f"{E2E_URL}/incidents?limit=1", headers=headers("operator"), timeout=20).json()
    items = body["items"] if isinstance(body, dict) else body
    if not items:
        pytest.skip("no incidents to draw a trail for")
    return items[0]["incident_id"]


# ── FR-M04-04a: the subject is named, or there is no trail ────────────────────


@live
def test_a_trail_cannot_be_requested_without_naming_a_subject():
    """**The refusal this endpoint exists for.** A single endpoint that guessed
    would be easier to build and easier to use, and it would hand an operator a
    trail they did not choose — in a fight, quite possibly the victim's."""
    r = httpx.get(
        f"{E2E_URL}/incidents/{an_incident()}/trail", headers=headers("operator"), timeout=20
    )
    assert r.status_code == 422, "the subject must be required by the contract, not by a check"


@live
def test_the_requirement_is_visible_in_the_openapi_schema():
    """A client generating types from the schema should be unable to express a
    request without a subject."""
    spec = httpx.get(E2E_URL.replace("/api/v1", "/openapi.json"), timeout=20).json()
    operation = spec["paths"]["/api/v1/incidents/{incident_id}/trail"]["get"]
    subject = next(p for p in operation["parameters"] if p["name"] == "subject_sighting_id")
    assert subject["required"] is True


@live
def test_candidates_are_offered_so_the_operator_can_choose():
    r = httpx.get(
        f"{E2E_URL}/incidents/{an_incident()}/trail/candidates",
        headers=headers("operator"),
        timeout=20,
    )
    assert r.status_code == 200
    assert isinstance(r.json(), list)


@live
def test_an_empty_candidate_list_is_the_honest_answer():
    """Empty is a real answer, whether or not there are weights.

    Written when there were none (`build_embedder()` declined, nothing was
    written, and the surface had to say "no candidates" rather than hide the
    feature or invent one). **O-25 exported them**, so the list may now fill —
    and the requirement is unchanged either way: whatever comes back is either
    empty or made of real sightings. The assertion already said that; only the
    docstring claimed today's estate had no model.
    """
    r = httpx.get(
        f"{E2E_URL}/incidents/{an_incident()}/trail/candidates",
        headers=headers("operator"),
        timeout=20,
    )
    assert r.json() == [] or all("sighting_id" in c for c in r.json())


# ── who may read a movement history ───────────────────────────────────────────


@live
@pytest.mark.parametrize(
    ("who", "expected"),
    [("operator", 200), ("admin", 200), ("guard", 403), ("manager", 403)],
)
def test_a_trail_is_operator_and_above(who: str, expected: int):
    """**A trail is a movement history of somebody who has not been accused of
    anything.** A field guard gets the incident and its evidence, not a map of
    a resident's afternoon."""
    r = httpx.get(
        f"{E2E_URL}/incidents/{an_incident()}/trail/candidates",
        headers=headers(who),
        timeout=20,
    )
    assert r.status_code == expected


# ── the shapes ────────────────────────────────────────────────────────────────


@live
def test_an_unknown_incident_is_a_404():
    r = httpx.get(
        f"{E2E_URL}/incidents/{uuid.uuid4()}/trail/candidates",
        headers=headers("operator"),
        timeout=20,
    )
    assert r.status_code == 404


@live
def test_an_unknown_subject_is_a_404():
    r = httpx.get(
        f"{E2E_URL}/incidents/{an_incident()}/trail",
        params={"subject_sighting_id": str(uuid.uuid4())},
        headers=headers("operator"),
        timeout=20,
    )
    assert r.status_code == 404


# ── the trail itself, with a sighting made for the purpose ────────────────────


@live
async def test_a_trail_for_a_real_sighting_reads_correctly():
    """End to end: record a sighting on the incident's camera, then ask for its
    trail through the API the operator uses."""
    import numpy as np
    import redis.asyncio as aioredis
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.config import settings
    from app.models.incident import Incident
    from app.pipeline.reid.embedder import EMBEDDING_DIM
    from app.pipeline.reid.index import EmbeddingIndex
    from app.pipeline.reid.recorder import SightingRecorder

    class Fixed:
        def embed(self, crop):  # noqa: ARG002
            v = np.random.default_rng(77).normal(size=EMBEDDING_DIM)
            return v / np.linalg.norm(v)

    incident_id = an_incident()
    engine = create_async_engine(settings.DATABASE_URL, poolclass=NullPool)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    client = aioredis.from_url(settings.REDIS_URL)
    # Set before the `try`, so a failure ahead of the recording cleans up
    # nothing instead of raising a second error over the first.
    ids: list = []
    try:
        async with factory() as session:
            incident = (
                await session.execute(
                    select(Incident).where(Incident.incident_id == uuid.UUID(incident_id))
                )
            ).scalar_one()
            camera_id, at = incident.camera_id, incident.detection_time

        recorder = SightingRecorder(
            camera_id,
            embedder=Fixed(),
            index=EmbeddingIndex(client, ttl=timedelta(days=1)),
            session_factory=factory,
        )
        # Textured, so the crop passes the recorder's contrast check; a black
        # frame is skipped as a blank patch and records nothing.
        textured = np.random.default_rng(7).integers(0, 256, size=(480, 640, 3), dtype=np.uint8)
        ids = await recorder.observe(textured, [(10.0, 10.0, 60.0, 150.0)], at=at)
        assert ids, "the sighting should have been recorded"

        # An async client inside an async test: ruff's ASYNC210 is right that a
        # blocking `httpx.get` here would stall the event loop the recorder is
        # sharing, and the loop is exactly what this test is exercising.
        async with httpx.AsyncClient(timeout=20) as api:
            r = await api.get(
                f"{E2E_URL}/incidents/{incident_id}/trail",
                params={"subject_sighting_id": str(ids[0])},
                headers=headers("operator"),
            )
            suggested = await api.get(
                f"{E2E_URL}/incidents/{incident_id}/trail/suggested", headers=headers("operator")
            )
        assert r.status_code == 200, r.text
        body = r.json()

        # FR-M04-04a: suggested, each with a preview of their route, and never
        # followed until the operator picks one.
        assert suggested.status_code == 200, suggested.text
        suggestions = suggested.json()
        assert suggestions, "the person recorded at the alert should be suggested"
        assert all(s["route"] and s["route"]["cameras"] >= 1 for s in suggestions)

        assert body["subject_sighting_id"] == str(ids[0])
        assert any(p["is_subject"] for p in body["points"]), "the subject belongs on its own trail"
        assert body["threshold"] > 0
        assert body["summary"], "a trail always says something, even if it is 'nothing found'"
    finally:
        # **Remove what this test wrote — it runs against the estate.**
        #
        # The `finally` used to close the client and the engine and leave the
        # rows behind. Found on 2026-09-20 with **303 sightings and 80
        # persons** accumulated across three days of runs, in a table nothing
        # had ever written a real sighting into: `build_embedder()` has
        # returned `None` in every deployment there has ever been. The estate
        # said the trail feature had been running for days.
        #
        # Bounded by the ids this test created rather than truncating: a
        # fixture that empties a production table is a worse bug than the one
        # it fixes. The person goes only if no sighting anywhere still refers
        # to it, and production never writes one without a sighting in the
        # same transaction — so an orphan is this test's by construction.
        from sqlalchemy import delete as sql_delete
        from sqlalchemy import text as sql_text

        from app.models.person import PersonSighting
        from app.pipeline.reid.index import INDEX_KEY, VECTOR_KEY

        try:
            async with factory() as session:
                await session.execute(
                    sql_delete(PersonSighting).where(PersonSighting.sighting_id.in_(ids))
                )
                await session.execute(
                    sql_text(
                        "DELETE FROM persons p WHERE NOT EXISTS "
                        "(SELECT 1 FROM person_sightings s WHERE s.person_id = p.person_id)"
                    )
                )
                await session.commit()

            key = INDEX_KEY.format(camera_id=camera_id)
            members = await client.zrange(key, 0, -1)
            if members:
                await client.delete(
                    *[
                        VECTOR_KEY.format(sighting_id=m.decode() if isinstance(m, bytes) else m)
                        for m in members
                    ]
                )
            await client.delete(key)
        finally:
            await client.aclose()
            await engine.dispose()
