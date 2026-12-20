"""Each dataset clip in real_config.json -> a 640x360, 15 fps camera tile (cropped to 16:9, or with black bars where the models scored that better). Skips existing."""
import json
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import TILES, VIDEOS  # noqa: E402

W, H, FPS = 640, 360, 15
CFG = json.loads((Path(__file__).resolve().parent / "real_config.json").read_text(encoding="utf8"))


def tile(src: Path, dst: Path, fit: str) -> None:
    cap = cv2.VideoCapture(str(src))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    out = cv2.VideoWriter(str(dst), cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    t, n = 0.0, 0
    while True:
        ok, f = cap.read()
        if not ok:
            break
        if n / fps + 1e-6 >= t:            # resample to 15 fps
            h, w = f.shape[:2]
            if fit == "bars":
                # Aspect kept, black side bars.
                s = min(W / w, H / h)
                nw, nh = int(round(w * s)), int(round(h * s))
                canvas = np.zeros((H, W, 3), np.uint8)
                x, y = (W - nw) // 2, (H - nh) // 2
                canvas[y:y + nh, x:x + nw] = cv2.resize(f, (nw, nh), interpolation=cv2.INTER_CUBIC)
                out.write(canvas)
            else:
                # Crop to fill: the full width, top and bottom trimmed to 16:9.
                ch = min(h, int(w * 9 / 16))
                y = (h - ch) // 2
                out.write(cv2.resize(f[y:y + ch], (W, H), interpolation=cv2.INTER_CUBIC))
            t += 1 / FPS
        n += 1
    out.release()


if __name__ == "__main__":
    TILES.mkdir(parents=True, exist_ok=True)
    # How each clip fills the tile: whichever the models scored best on it (real_config.json "fit").
    fits = {p["clip"]: p.get("fit", "crop") for p in CFG["playlist"]} | {name: "crop" for name in CFG["filler"]}
    for name, fit in sorted(fits.items()):
        dst = TILES / (Path(name).stem + ".mp4")
        if not dst.exists():
            tile(VIDEOS / name, dst, fit)
            print("tile", dst.name, fit)
