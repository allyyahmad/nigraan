"""The REAL-model demo's four-camera reel (demo/real/README.md). Run make_tiles.py first.

    (build_real.ps1 runs both)

Each camera plays its dataset clips at the times in real_config.json, with normal footage between them,
and the four 640x360 tiles go into one 1280x720 reel (work/quad/quad.mp4) that ONE player cuts into
cam-01, cam-02, cam-03 and cam-08, so the cameras share a clock. Nothing here decides anything: the
deployed models watch these cameras live and raise whatever they detect.
"""
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import QUAD, TILES  # noqa: E402

W, H, FPS = 640, 360, 15
CFG = json.loads((Path(__file__).resolve().parent / "real_config.json").read_text(encoding="utf8"))
LOOP = CFG["loop_seconds"]
CAMS = ["cam-01", "cam-02", "cam-03", "cam-08"]


def tile_of(name: str) -> Path:
    return TILES / (Path(name).stem + ".mp4")


def duration(path: Path) -> float:
    c = cv2.VideoCapture(str(path))
    d = c.get(cv2.CAP_PROP_FRAME_COUNT) / (c.get(cv2.CAP_PROP_FPS) or FPS)
    c.release()
    return d


def segments(cam: str, salt: int) -> list[tuple[float, float, Path]]:
    items = sorted((p for p in CFG["playlist"] if p["camera"] == cam), key=lambda p: p["at"])
    segs, t, f = [], 0.0, salt
    for p in items + [{"at": LOOP, "clip": None}]:
        while t < p["at"] - 0.05:
            path = tile_of(CFG["filler"][f % len(CFG["filler"])])
            f += 1
            end = min(t + duration(path), p["at"])
            segs.append((t, end, path))
            t = end
        if p["clip"]:
            path = tile_of(p["clip"])
            end = min(p["at"] + duration(path), LOOP)
            segs.append((p["at"], end, path))
            t = end
    return segs


class Tile:
    def __init__(self, cam: str, salt: int):
        self.segs = segments(cam, salt)
        self.cap, self.seg, self.k = None, None, 0
        self.last = np.zeros((H, W, 3), np.uint8)

    def frame(self, t: float) -> np.ndarray:
        seg = next((s for s in self.segs if s[0] <= t < s[1]), None)
        if seg is None:
            return self.last
        if seg is not self.seg:
            if self.cap:
                self.cap.release()
            self.cap, self.seg = cv2.VideoCapture(str(seg[2])), seg
        ok, f = self.cap.read()          # tiles are 15 fps, like the reel: one frame per tick
        if ok:
            self.last = f
        return self.last


def main() -> None:
    QUAD.mkdir(parents=True, exist_ok=True)
    tiles = [Tile(c, i * 2) for i, c in enumerate(CAMS)]
    for c, tile in zip(CAMS, tiles, strict=True):
        print(c, CFG["cameras"][c], [(round(a), round(b), p.stem) for a, b, p in tile.segs])
    raw = QUAD / "quad.avi"
    writer = cv2.VideoWriter(str(raw), cv2.VideoWriter_fourcc(*"MJPG"), FPS, (2 * W, 2 * H))
    for k in range(int(LOOP * FPS)):
        f = [tile.frame(k / FPS) for tile in tiles]
        writer.write(np.vstack([np.hstack(f[:2]), np.hstack(f[2:])]))
    writer.release()
    subprocess.run(["docker", "run", "--rm", "--entrypoint", "ffmpeg", "-v", f"{QUAD.as_posix()}:/w",
                    "bluenviron/mediamtx:1.11.3-ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                    "-i", "/w/quad.avi", "-an", "-c:v", "libx264", "-threads", "2", "-preset", "veryfast", "-crf", "20",
                    "-g", "15", "-bf", "0", "-pix_fmt", "yuv420p", "-t", str(LOOP), "-movflags", "+faststart",
                    "/w/quad.mp4"], check=True)
    raw.unlink()
    print("reel done:", QUAD / "quad.mp4")


if __name__ == "__main__":
    main()
