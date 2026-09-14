"""Build a fixture clip that actually contains a face.

The synthetic scenes `publish.sh` generates use a 56x140 grey rectangle for a
person, which has no face in it — so the face blur has never had anything to
remove, and `no face survives` has been passing against frames that never had
one. This composites a real, high-confidence face onto a moving subject so the
whole chain (RTSP -> decode -> ring buffer -> extract -> blur -> store) runs on
footage where the blur has something to do.

Encoded with PyAV: `cv2.VideoWriter` cannot write H.264 in this image (D48).
"""

import urllib.request

import av
import cv2
import numpy as np

from app.evidence.faces import build_face_blurrer

W, H, FPS, SECONDS = 640, 360, 10, 60

src = urllib.request.urlopen(
    "https://raw.githubusercontent.com/opencv/opencv/4.x/samples/data/lena.jpg", timeout=30
).read()
photo = cv2.imdecode(np.frombuffer(src, np.uint8), cv2.IMREAD_COLOR)

# Crop to the head so the subject is a person, not a floating portrait.
box = build_face_blurrer().detect(photo)[0]
pad = int(box.width * 0.45)
y0, y1 = max(0, box.y - pad), min(photo.shape[0], box.y + box.height + pad)
x0, x1 = max(0, box.x - pad), min(photo.shape[1], box.x + box.width + pad)
# 190 px, not the 96 that looked right: at FACE_DETECT_WIDTH=320 a 640-wide
# frame is halved before detection, and a head below ~140 px here is simply not
# found. Measured, not guessed — see the size sweep in the phase 4 notes.
HEAD_W = 190
HEAD_H = int(HEAD_W * (y1 - y0) / (x1 - x0))
head = cv2.resize(photo[y0:y1, x0:x1], (HEAD_W, HEAD_H))
print(f"head crop {x1 - x0}x{y1 - y0} -> {HEAD_W}x{HEAD_H}")

rng = np.random.default_rng(7)
container = av.open("/srv/face-fixture.mp4", mode="w")
stream = container.add_stream("libx264", rate=FPS)
stream.width, stream.height, stream.pix_fmt = W, H, "yuv420p"
stream.options = {"preset": "veryfast", "tune": "zerolatency", "g": "20", "b": "600k"}

for n in range(FPS * SECONDS):
    t = n / FPS
    frame = np.full((H, W, 3), (38, 33, 30), np.uint8)
    frame = cv2.add(frame, rng.integers(0, 7, (H, W, 3), dtype=np.uint8))  # sensor noise
    # A subject walking left to right, drifting as they go — same motion the
    # synthetic scene uses, so the gatekeeper sees what it already expects.
    x = int((t * 70) % (W + 2 * HEAD_W)) - HEAD_W
    y = 30 + int(14 * np.sin(t / 5))
    cv2.rectangle(frame, (x - 20, y + HEAD_H), (x + HEAD_W + 20, H), (200, 198, 190), -1)  # body
    sx, sy = max(0, x), max(0, y)
    ex, ey = min(W, x + HEAD_W), min(H, y + HEAD_H)
    if ex > sx and ey > sy:  # the head, clipped at the frame edges
        frame[sy:ey, sx:ex] = head[sy - y : ey - y, sx - x : ex - x]
    for packet in stream.encode(av.VideoFrame.from_ndarray(frame, format="bgr24")):
        container.mux(packet)

for packet in stream.encode():
    container.mux(packet)
container.close()

# Prove the face survives the encode before anything downstream relies on it.
blurrer = build_face_blurrer()
with av.open("/srv/face-fixture.mp4") as c:
    hits = [
        len(blurrer.detect(f.to_ndarray(format="bgr24")))
        for i, f in enumerate(c.decode(video=0))
        if i % 50 == 0
    ]
print(f"encoded {FPS * SECONDS} frames; faces per sampled frame: {hits}")
print("detectable in", sum(1 for h in hits if h), "of", len(hits), "sampled frames")
