"""The appearance embedder and its refusals — FR-M04-01/07, task 5.10.

There are no OSNet weights in this repository, so most of what can be tested
here is the behaviour around the model rather than the model: that a missing
file produces `None` and not a stub, that the head is removed before anything
is encoded, and that cosine similarity stays inside the range the
`person_sightings` check constraint enforces.

**The important test is structural.** `test_no_path_can_fabricate_an_embedding`
walks this module's AST and fails if any function could return a random or
constant vector. A reviewer reading `build_embedder` today can see it returns
`None`; that test is what stops somebody adding a "temporary" fallback in six
months when the weights still are not there and the demo is tomorrow.
"""

from __future__ import annotations

import ast
import pathlib

import numpy as np
import pytest

from app.pipeline.reid.embedder import (
    EMBEDDING_DIM,
    HEAD_FRACTION,
    Embedder,
    OSNetEmbedder,
    build_embedder,
    cosine,
    strip_head,
)

SOURCE = pathlib.Path("app/pipeline/reid/embedder.py")


# ── the refusal ───────────────────────────────────────────────────────────────


def test_without_weights_the_factory_returns_none(monkeypatch):
    """**`None`, not a stub.** A stub embedder would draw trails linking
    residents who have never met and put a cosine score beside the claim.

    **Arranged rather than assumed, since O-25.** This used to read
    `build_embedder() is None` against the ambient configuration, and it passed
    because there were no weights anywhere — so it was a reading of the
    deployment rather than an assertion about the factory. `make weights` now
    produces `osnet_x0_25.onnx` and `REID_MODEL_PATH` points at it, which would
    have turned this test red without anything being wrong. The same shape as
    the five tests task 4.8a invalidated at 3.30: closing a gap does not just
    add behaviour, it invalidates the tests written around its absence.
    """
    from app.core.config import settings

    monkeypatch.setattr(settings, "REID_MODEL_PATH", "/srv/models/does-not-exist.onnx")
    assert build_embedder() is None

    monkeypatch.setattr(settings, "REID_MODEL_PATH", "")
    assert build_embedder() is None, "an unset path must decline too"


def test_no_path_can_fabricate_an_embedding():
    """The guarantee, asserted against the code rather than the behaviour.

    A fallback that returns `np.random.rand(128)` or `np.zeros(128)` would look
    reasonable in review — the pipeline keeps running, trails appear, nothing
    crashes. It is the worst possible outcome for this module, so no such line
    may exist at all.
    """
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    forbidden = {"rand", "randn", "random", "random_sample", "zeros", "ones", "full", "empty"}

    offenders = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        if node.func.attr in forbidden:
            offenders.append(f"line {node.lineno}: np.{node.func.attr}(...)")

    assert not offenders, "no path in the embedder may manufacture a vector; found " + ", ".join(
        offenders
    )


def test_the_protocol_is_satisfied_by_the_real_class():
    assert issubclass(OSNetEmbedder, Embedder) or hasattr(OSNetEmbedder, "embed")


# ── FR-M04-07: no facial features ─────────────────────────────────────────────


def test_the_head_is_removed_before_anything_is_encoded():
    """*"Embeddings encode clothing, body shape and gait only."* That is a claim
    about **inputs**, and only the code feeding the model can keep it."""
    crop = np.zeros((200, 80, 3), dtype=np.uint8)
    body = strip_head(crop)
    assert body.shape[0] == 200 - int(200 * HEAD_FRACTION)


def test_a_tiny_crop_is_not_sliced_to_nothing():
    """A 2-pixel detection has no head to remove, and an empty array would reach
    `cv2.resize` as a crash in the pipeline."""
    tiny = np.zeros((4, 4, 3), dtype=np.uint8)
    assert strip_head(tiny).shape[0] == 4


def test_the_head_fraction_is_documented_and_not_zero():
    """A fraction of 0 would satisfy every other test here while feeding whole
    faces to the model."""
    assert 0.05 <= HEAD_FRACTION <= 0.3


# ── cosine, and the constraint it has to satisfy ──────────────────────────────


def test_identical_vectors_score_one():
    v = np.array([1.0, 2.0, 3.0])
    assert cosine(v, v) == pytest.approx(1.0)


def test_opposite_vectors_score_minus_one():
    v = np.array([1.0, 0.0])
    assert cosine(v, -v) == pytest.approx(-1.0)


def test_a_zero_vector_does_not_divide_by_zero():
    """A degenerate crop can produce one, and a `nan` written to
    `cosine_score` violates the check constraint at insert time — a pipeline
    crash caused by a maths edge case."""
    assert cosine(np.zeros(3), np.array([1.0, 2.0, 3.0])) == 0.0


def test_the_score_always_satisfies_the_database_constraint():
    """`ck_person_sightings_cosine_range` bounds the column to [-1, 1]. Floating
    point can put a dot product of unit vectors a hair outside that, and the
    insert then fails at 3am rather than here.
    """
    rng = np.random.default_rng(0)
    for _ in range(500):
        a = rng.normal(size=EMBEDDING_DIM)
        b = rng.normal(size=EMBEDDING_DIM)
        score = cosine(a / np.linalg.norm(a), b / np.linalg.norm(b))
        assert -1.0 <= score <= 1.0


def test_cosine_is_symmetric():
    rng = np.random.default_rng(1)
    a, b = rng.normal(size=16), rng.normal(size=16)
    assert cosine(a, b) == pytest.approx(cosine(b, a))


def test_the_dimension_is_a_recorded_deviation():
    """**512, where FR-M04-01 says 128.** Pinned because it is a deviation.

    A test asserting the requirement's literal number would have been the
    easier thing to write and would have locked in the weaker embedding. The
    measured reason is in `EMBEDDING_DIM`'s own comment and in
    `models/README.md`: 128 is OSNet-x0.25's channel count, the only way to
    emit it is to drop the `fc` BatchNorm that makes cosine meaningful, and
    doing so costs 2.7x of the separation margin.

    This value is load-bearing rather than cosmetic — `index.py` refuses any
    other width on every write — so a change here is a migration and has to
    be argued, which is what this test exists to force.
    """
    assert EMBEDDING_DIM == 512, (
        "changing the embedding width invalidates every stored vector and "
        "every cosine_score; see models/README.md before editing this"
    )
