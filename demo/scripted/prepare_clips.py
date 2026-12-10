"""Step 1 of the build (DEMO ONLY): the acted phone clips -> camera-shaped clips, and the red crime box.

    (build_demo.ps1 runs it; then build_assets.py)

For each acted video in demo_config.json (nigraan-ai/testing-vedios):
  work/raw/aN.avi      a 640x360 window that follows the people (reframe.py)
  work/clips/aN.mp4    the same, for the reel builder
and for each crime clip, from the second the crime starts:
  work/tagged/aN_tag.avi   with the red box and "FIGHTING 94%" / "ROBBERY 92%" (tag_crime.py)
Skips what already exists, so it can be run again after an interruption.
"""
import json
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import CLIPS, TAGGED, VIDEOS, WORK  # noqa: E402

import reframe  # noqa: E402
import tag_crime  # noqa: E402

CFG = json.loads((Path(__file__).resolve().parent / "demo_config.json").read_text(encoding="utf8"))
RAW = WORK / "raw"


def to_mp4(src: Path, dst: Path) -> None:
    cap = cv2.VideoCapture(str(src))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    out = cv2.VideoWriter(str(dst), cv2.VideoWriter_fourcc(*"mp4v"), fps, (640, 360))
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        out.write(frame)
    out.release()


def main() -> None:
    for d in (RAW, CLIPS, TAGGED):
        d.mkdir(parents=True, exist_ok=True)
    missing = [name for name in CFG["videos"].values() if not (VIDEOS / name).exists()]
    if missing:
        raise SystemExit(f"These videos are missing from {VIDEOS}:\n  " + "\n  ".join(missing))
    for video, name in CFG["videos"].items():
        n = video[1:]
        raw, clip = RAW / f"a{n}.avi", CLIPS / f"a{n}.mp4"
        if not raw.exists():
            reframe.main(str(VIDEOS / name), str(raw))
        if not clip.exists():
            to_mp4(raw, clip)
            print("clip", clip.name)
    for crime in CFG["crimes"]:
        n = crime["video"][1:]
        tagged = TAGGED / f"a{n}_tag.avi"
        if not tagged.exists():
            label = f'{crime["label"]} {round(crime["confidence"] * 100)}%'
            tag_crime.main(str(RAW / f"a{n}.avi"), str(tagged), crime["starts_at"], label)
    print("clips ready in", WORK)


if __name__ == "__main__":
    main()
