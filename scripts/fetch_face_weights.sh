#!/bin/sh
# Fetch the face detector's weights — FR-M05-03, task 4.5.
#
# Runs *inside* a throwaway `python:3.11-slim` container (see `make weights`).
# Unlike Bouncer 2's, this needs no export step: OpenCV's `cv2.FaceDetectorYN`
# loads the graph directly, so all that happens here is a download and a
# checksum.
#
# **YuNet, not MediaPipe, and the reason is a hard conflict rather than taste.**
# The plan named MediaPipe; resolving it pulls `opencv-contrib-python` 5.0 —
# a *different major version* of the OpenCV the pipeline runs on, in the
# non-headless build that needs an X stack this image does not have — plus
# matplotlib and an audio library. Two `cv2` distributions in one environment
# is broken by the OpenCV project's own account. YuNet ships inside the OpenCV
# already installed and costs 233 KB.
#
# **No fine-tuning.** YuNet is trained on WIDER FACE, which is the task: find
# faces at CCTV scale, in the open, at an angle. Nothing about this estate makes
# its faces a different distribution.
set -e

cd /out
python - <<'PY'
import hashlib
import pathlib
import urllib.request

# OpenCV's own model zoo. The file is stored with git-lfs, so the `raw.` host
# returns a pointer file of about 130 bytes rather than the graph — hence the
# `media.` endpoint, and hence the size check below.
URL = (
    "https://media.githubusercontent.com/media/opencv/opencv_zoo/main/"
    "models/face_detection_yunet/face_detection_yunet_2023mar.onnx"
)

target = pathlib.Path("face_detection_yunet_2023mar.onnx")
if not target.exists():
    urllib.request.urlretrieve(URL, target)

payload = target.read_bytes()
if len(payload) < 100_000:
    raise SystemExit(
        f"{target} is {len(payload)} bytes — that is a git-lfs pointer, not a model"
    )

print(f"source     {URL}")
print(f"model      {target.name}  {len(payload):,} bytes")
print(f"sha256     {hashlib.sha256(payload).hexdigest()}")
PY
