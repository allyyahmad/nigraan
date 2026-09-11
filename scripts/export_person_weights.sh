#!/bin/sh
# Export Bouncer 2's weights — FR-M03-08.
#
# Runs *inside* a throwaway `python:3.11-slim` container (see `make weights`).
# Torch and ultralytics are installed here and discarded with the container;
# nothing lands on the host but the 12 MB `.onnx`. The backend never imports
# either — it runs the exported graph through ONNX Runtime, which it already
# depends on.
#
# **No fine-tuning.** YOLOv8n is COCO-pretrained and class 0 is `person`, which
# is all Bouncer 2 asks of it (plan §3), and why this stage is not GPU work.
#
# Checksums are printed so they can be compared against `models/README.md`.
# This file becomes the person detector in a security product; the export is
# reproducible on purpose.
set -e

pip install --quiet --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
pip install --quiet --no-cache-dir ultralytics onnx onnxslim

# ultralytics depends on `opencv-python`, which needs an X stack this slim image
# does not have. Swap it for the headless build the backend itself uses.
pip uninstall --quiet -y opencv-python
pip install --quiet --no-cache-dir "opencv-python-headless>=4.10,<5.0"

cd /out
python - <<'PY'
import hashlib
import pathlib
import urllib.request

# Ultralytics' own assets release, not a third-party mirror.
URL = "https://github.com/ultralytics/assets/releases/download/v8.3.0/yolov8n.pt"

checkpoint = pathlib.Path("yolov8n.pt")
if not checkpoint.exists():
    urllib.request.urlretrieve(URL, checkpoint)

print(f"source     {URL}")
print(f"checkpoint {checkpoint.name}  {checkpoint.stat().st_size:,} bytes")
print(f"sha256     {hashlib.sha256(checkpoint.read_bytes()).hexdigest()}")

from ultralytics import YOLO

model = YOLO(str(checkpoint))
print(f"classes    {len(model.names)}, class 0 = {model.names[0]!r}")

# opset 12 and a fixed 640 input, matching `nigraan-ai`'s `export_onnx`. No
# `nms=True`: the raw graph is what the research package produces, and
# `decode_predictions` applies suppression itself so the two cannot disagree.
model.export(format="onnx", imgsz=640, simplify=True, opset=12)

exported = pathlib.Path("yolov8n.onnx")
print(f"exported   {exported.name}  {exported.stat().st_size:,} bytes")
print(f"sha256     {hashlib.sha256(exported.read_bytes()).hexdigest()}")
PY

rm -f /out/yolov8n.pt
