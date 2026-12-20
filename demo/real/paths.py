"""Where everything is for the REAL-model demo (demo/real), relative to this repository."""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
BACKEND = REPO / "nigraan-backend"
VIDEOS = Path(os.environ.get("NIGRAAN_TEST_VIDEOS", REPO / "nigraan-ai" / "testing-vedios"))
WORK = Path(os.environ.get("NIGRAAN_REAL_WORK", HERE / "work"))
TILES = WORK / "tiles"      # each dataset clip as a 640x360 camera tile (aspect kept)
QUAD = WORK / "quad"        # the four-camera reel the video server plays

if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))
