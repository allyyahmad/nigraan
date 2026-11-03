"""FR-M04-04a's pictures: a sighting's crop, face-blurred, or none at all."""

import uuid

import numpy as np

from app.pipeline.reid.crops import MAX_HEIGHT, CropStore, crop_key


class FakeStore:
    def __init__(self):
        self.put_calls = []

    def put(self, key, data, content_type):
        self.put_calls.append((key, data, content_type))
        return key


class FakeBlurrer:
    def __init__(self):
        self.seen = []

    def apply(self, image):
        self.seen.append(image.shape)
        return np.zeros_like(image), 1


def a_crop(height=120, width=50):
    return np.full((height, width, 3), 200, dtype=np.uint8)


def test_a_crop_is_blurred_before_it_is_stored():
    store, blurrer = FakeStore(), FakeBlurrer()
    sighting = uuid.uuid4()
    key = CropStore(store, blurrer).save(sighting, a_crop())

    assert key == crop_key(sighting)
    assert blurrer.seen == [(120, 50, 3)]
    (stored_key, data, content_type) = store.put_calls[0]
    assert stored_key == key and content_type == "image/jpeg"
    assert data[:2] == b"\xff\xd8"  # a JPEG, of the blurred image


def test_without_a_face_model_nothing_is_stored():
    """A missing model costs the picture, never the privacy guarantee."""
    store = FakeStore()
    assert CropStore(store, None).save(uuid.uuid4(), a_crop()) is None
    assert store.put_calls == []


def test_a_tall_crop_is_scaled_down_before_blurring():
    blurrer = FakeBlurrer()
    CropStore(FakeStore(), blurrer).save(uuid.uuid4(), a_crop(height=900, width=300))
    assert blurrer.seen[0][0] == MAX_HEIGHT
