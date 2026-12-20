"""Where everything is, relative to this repository (DEMO ONLY).

    REPO     the repository root
    BACKEND  nigraan-backend (its .venv runs every script here)
    MODELS   models/ (yolov8n.onnx, face_detection_yunet_2023mar.onnx, osnet_x0_25_msmt17.onnx)
    VIDEOS   nigraan-ai/testing-vedios (the acted clips and the normal footage; not in git)
    WORK     demo/scripted/work (built videos, crops, keys, logs; not in git)
"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
BACKEND = REPO / "nigraan-backend"
MODELS = Path(os.environ.get("NIGRAAN_MODELS", REPO / "models"))
VIDEOS = Path(os.environ.get("NIGRAAN_TEST_VIDEOS", REPO / "nigraan-ai" / "testing-vedios"))
WORK = Path(os.environ.get("NIGRAAN_DEMO_WORK", HERE / "work"))
CLIPS = WORK / "clips"      # the acted clips reframed to 640x360 (a1.mp4 ... a7.mp4)
TAGGED = WORK / "tagged"    # the two crime clips with the red box and tag (a1_tag.avi, a3_tag.avi)
OUT = WORK / "out"          # crops, tracks, evidence videos, the built reel
QUAD = WORK / "quad"        # what the video server plays (quad.mp4)

if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
