"""Build everything the scripted demo plays and shows, from demo_config.json (DEMO ONLY, local).

    (build_demo.ps1 runs it, after prepare_clips.py)

Writes to paths.out:
  track_<video>.json   the black-jacket man's box, frame by frame, inside each suspect window
                       (found with the project's own YOLO + OSNet against a reference crop)
  crops/*.jpg          face-blurred person crops: the people in each crime frame, and the suspect
                       twice per window (these become the Re-ID sightings and their thumbnails)
  manifest.json        what each crop is, its box and its time
  evidence_v1.mp4 ...  the whole crime video, faces blurred, for the evidence panel
  quad.mp4             the four cameras as one 2x2 reel (cut into cam-01/02/03/08 by quad_publish.sh)
  check_*.jpg          contact sheets to eyeball the tracking
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from paths import CLIPS, MODELS, OUT, TAGGED, VIDEOS  # noqa: E402

CFG = json.loads((HERE / "demo_config.json").read_text(encoding="utf8"))
# The Re-ID weights trained for people (MSMT17); the plain export (`make weights`) if those are absent.
_reid = MODELS / "osnet_x0_25_msmt17.onnx"
os.environ.setdefault("REID_MODEL_PATH", str(_reid if _reid.exists() else MODELS / "osnet_x0_25.onnx"))
os.environ.setdefault("FACE_MODEL_PATH", str(MODELS / "face_detection_yunet_2023mar.onnx"))

from app.evidence.faces import build_face_blurrer  # noqa: E402
from app.pipeline.gatekeeper.bouncer2_person import OnnxPersonDetector  # noqa: E402
from app.pipeline.reid.embedder import OSNetEmbedder, cosine, strip_head  # noqa: E402

FPS = 15
W, H = 640, 360

(OUT / "crops").mkdir(parents=True, exist_ok=True)
DET = OnnxPersonDetector(MODELS / "yolov8n.onnx", confidence=0.30)
EMB = OSNetEmbedder(Path(os.environ["REID_MODEL_PATH"]))
BLUR = build_face_blurrer()
assert BLUR is not None, "face blurrer did not load"
YELLOW = (0, 215, 255)


def clip_path(video: str) -> Path:
    return CLIPS / f"a{video[1:]}.mp4"


def frame_at(path: Path, seconds: float) -> np.ndarray:
    cap = cv2.VideoCapture(str(path))
    cap.set(cv2.CAP_PROP_POS_MSEC, seconds * 1000)
    ok, frame = cap.read()
    cap.release()
    assert ok, f"no frame at {seconds}s in {path}"
    return cv2.resize(frame, (W, H))


def people(frame: np.ndarray) -> list[tuple[int, int, int, int]]:
    out = []
    for p in DET.detect(frame):
        b = p.box
        out.append((int(b.x1 * W), int(b.y1 * H), int(b.x2 * W), int(b.y2 * H)))
    return out


def embed(frame: np.ndarray, box) -> np.ndarray:
    x1, y1, x2, y2 = box
    return EMB.embed(strip_head(frame[max(0, y1):y2, max(0, x1):x2]))


def iou(a, b) -> float:
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    both = w * h
    return both / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - both)


def save_crop(frame, box, name) -> str:
    x1, y1, x2, y2 = box
    pw, ph = int((x2 - x1) * 0.12), int((y2 - y1) * 0.06)
    crop = frame[max(0, y1 - ph):min(H, y2 + ph), max(0, x1 - pw):min(W, x2 + pw)].copy()
    blurred, _ = BLUR.apply(crop)
    path = OUT / "crops" / f"{name}.jpg"
    cv2.imwrite(str(path), blurred, [cv2.IMWRITE_JPEG_QUALITY, 92])
    return path.name


# 1. The reference: the largest person in the reference frame.
s = CFG["suspect"]
ref_frame = frame_at(clip_path(s["reference"]["video"]), s["reference"]["at"])
ref_box = max(people(ref_frame), key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
REF = embed(ref_frame, ref_box)
print("reference box", ref_box)

# 2. Track him inside each window, one box per output frame (15 fps): start from the seed (a point on
#    him), then follow frame to frame by overlap, falling back to his look in this same video.
def detect_at(cap, src_fps, k):
    cap.set(cv2.CAP_PROP_POS_FRAMES, round(k / FPS * src_fps))
    ok, frame = cap.read()
    if not ok:
        return None, []
    frame = cv2.resize(frame, (W, H))
    return frame, [b for b in people(frame) if (b[3] - b[1]) >= 24]


tracks: dict[str, dict[int, list[int]]] = {}
anchors: dict[str, list[int]] = {}
for video, (a, b) in s["windows"].items():
    cap = cv2.VideoCapture(str(clip_path(video)))
    src_fps = cap.get(cv2.CAP_PROP_FPS)
    lo, hi = int(a * FPS), int(b * FPS)
    track: dict[int, list[int]] = {}
    anchors[video] = []
    for t0, sx, sy in s["seeds"][video]:
        k0 = min(max(int(t0 * FPS), lo), hi)
        frame, boxes = detect_at(cap, src_fps, k0)
        inside = [bx for bx in boxes if bx[0] - 6 <= sx <= bx[2] + 6 and bx[1] - 6 <= sy <= bx[3] + 6]
        if not inside:
            print(f"  !! seed {video}@{t0}s: nobody at ({sx},{sy})")
            continue
        seed = min(inside, key=lambda bx: ((bx[0] + bx[2]) / 2 - sx) ** 2 + ((bx[1] + bx[3]) / 2 - sy) ** 2)
        track[k0] = list(seed)
        anchors[video].append(k0)
        for direction in (1, -1):
            prev, k, lost = seed, k0 + direction, 0
            while lo <= k <= hi and lost <= 8:
                if k in track and k != k0:
                    break                      # met the track from another anchor
                frame, boxes = detect_at(cap, src_fps, k)
                best = max(boxes, key=lambda bx: iou(bx, prev)) if boxes else None
                size = lambda bx: (bx[2] - bx[0]) * (bx[3] - bx[1])
                if best is not None and iou(best, prev) >= (0.25 if lost == 0 else 0.15) and 0.55 <= size(best) / size(prev) <= 1.8:
                    track[k] = list(best)
                    prev, lost = best, 0
                else:
                    lost += 1
                k += direction
    # Where he is out of the picture (demo_config.json), no box, whatever the tracker latched onto.
    for lo_s, hi_s in s.get("out_of_frame", {}).get(video, []):
        track = {k: b for k, b in track.items() if not lo_s * FPS <= k <= hi_s * FPS}
    tracks[video] = dict(sorted(track.items()))
    (OUT / f"track_{video}.json").write_text(json.dumps(tracks[video]))
    print(f"track {video}: {len(track)} of {hi - lo + 1} frames")

# 3. Crops: the people at each crime's moment, and the suspect twice per window.
manifest = {"crimes": {}, "suspect": {}}
for crime in CFG["crimes"]:
    v = crime["video"]
    at = s["in_crime"]["at"] if v == s["in_crime"]["video"] else crime.get("people_at", crime["starts_at"])
    frame = frame_at(clip_path(v), at)
    for extra in (0.5, 1.0, -0.5, 1.5, 2.0):   # a frame where the detector finds them
        if people(frame):
            break
        at = (s["in_crime"]["at"] if v == s["in_crime"]["video"] else crime["starts_at"]) + extra
        frame = frame_at(clip_path(v), at)
    entries = []
    sims = []
    for n, box in enumerate(people(frame)):
        if (box[3] - box[1]) < 30:
            continue
        sims.append(cosine(embed(frame, box), REF))
        entries.append({"file": save_crop(frame, box, f"{v}_person{n}"), "bbox": [box[0], box[1], box[2] - box[0], box[3] - box[1]],
                        "offset": at - crime["starts_at"]})
    if v == s["in_crime"]["video"] and entries:
        # The suspect is the person at the configured point; the closest look-alike only if none is given.
        point = s["in_crime"].get("point")
        if point:
            px, py = point
            pick = min(range(len(entries)), key=lambda i: (entries[i]["bbox"][0] + entries[i]["bbox"][2] / 2 - px) ** 2
                                                           + (entries[i]["bbox"][1] + entries[i]["bbox"][3] / 2 - py) ** 2)
        else:
            pick = int(np.argmax(sims))
        entries[pick]["suspect"] = True
    for e, sim in zip(entries, sims):
        e["similarity"] = round(float(sim), 3)
    manifest["crimes"][v] = entries
    print(f"crime {v}: {len(entries)} people, similarity to the suspect {[e['similarity'] for e in entries]}")

for video, (a, b) in s["windows"].items():
    track = tracks[video]
    keys = sorted(track)
    picks = []
    for k0 in (anchors[video] * 2)[:2]:
        near = [k for k in keys if abs(k - k0) <= FPS and k not in picks] or [k0]
        picks.append(max(near, key=lambda k: (track[k][3] - track[k][1]) - 0.3 * abs(k - k0)))
    entries = []
    for i, k in enumerate(picks):
        frame = frame_at(clip_path(video), k / FPS)
        box = track[k]
        entries.append({"file": save_crop(frame, box, f"{video}_suspect{i}"), "bbox": [box[0], box[1], box[2] - box[0], box[3] - box[1]],
                        "at": round(k / FPS, 2)})
    manifest["suspect"][video] = entries
(OUT / "manifest.json").write_text(json.dumps(manifest, indent=1))

# 4. A contact sheet of the tracking, to check it is him.
tiles = []
for video, track in tracks.items():
    keys = sorted(track)
    for k in (keys[0], keys[len(keys) // 2], keys[-1]):
        f = frame_at(clip_path(video), k / FPS)
        x1, y1, x2, y2 = track[k]
        cv2.rectangle(f, (x1, y1), (x2, y2), YELLOW, 2)
        cv2.putText(f, f"{video} {k / FPS:.1f}s", (8, 26), 0, 0.8, (255, 255, 255), 2)
        tiles.append(f)
cv2.imwrite(str(OUT / "check_track.jpg"), np.vstack([np.hstack(tiles[i:i + 3]) for i in range(0, len(tiles), 3)]))

if os.environ.get("TRACK_ONLY"):
    sys.exit(0)

# 5. The evidence: each crime video whole, faces blurred.
def ffmpeg(args: list[str]) -> None:
    subprocess.run(["docker", "run", "--rm", "--entrypoint", "ffmpeg", "-v", f"{OUT.as_posix()}:/w",
                    "bluenviron/mediamtx:1.11.3-ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args], check=True)


for crime in CFG["crimes"]:
    v = crime["video"]
    if (OUT / f"evidence_{v}.mp4").exists():
        continue
    src = cv2.VideoCapture(str(TAGGED / f"a{v[1:]}_tag.avi"))
    fps = src.get(cv2.CAP_PROP_FPS)
    raw = OUT / f"evidence_{v}.avi"
    out = cv2.VideoWriter(str(raw), cv2.VideoWriter_fourcc(*"MJPG"), fps, (W, H))
    while True:
        ok, frame = src.read()
        if not ok:
            break
        blurred, _ = BLUR.apply(cv2.resize(frame, (W, H)))
        out.write(blurred)
    out.release()
    ffmpeg(["-i", f"/w/{raw.name}", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", f"/w/evidence_{v}.mp4"])
    raw.unlink()
    print("evidence", v, "done")


# 6. The reel: four 640x360 tiles in one 1280x720 picture, LOOP seconds at 15 fps.
LOOP = CFG["loop_seconds"]
CAMS = ["cam-01", "cam-02", "cam-03", "cam-08"]
tv = VIDEOS


def duration(path: Path) -> float:
    c = cv2.VideoCapture(str(path))
    d = c.get(cv2.CAP_PROP_FRAME_COUNT) / c.get(cv2.CAP_PROP_FPS)
    c.release()
    return d


def segments(cam: str, salt: int) -> list[dict]:
    """The camera's loop: its playlist videos at their times, normal footage between."""
    items = sorted((p for p in CFG["playlist"] if p["camera"] == cam), key=lambda p: p["at"])
    segs, t, f = [], 0.0, salt
    for p in items + [{"at": LOOP, "video": None}]:
        while t < p["at"] - 0.05:
            path = tv / CFG["filler"][f % len(CFG["filler"])]
            use = (f - salt) // len(CFG["filler"])   # how many times this camera has already shown this clip
            f += 1
            length = min(duration(path), p["at"] - t)
            # A repeat is mirrored, so every moment of a camera's loop is different footage (the director
            # finds its place in the loop by matching the picture).
            segs.append({"start": t, "end": t + length, "path": path, "video": None, "flip": use % 2 == 1})
            t += length
        if p["video"]:
            v = p["video"]
            path = (TAGGED / f"a{v[1:]}_tag.avi") if any(c["video"] == v for c in CFG["crimes"]) else clip_path(v)
            end = min(p["at"] + duration(path), LOOP)
            segs.append({"start": p["at"], "end": end, "path": path, "video": v})
            t = end
    return segs


class Tile:
    def __init__(self, cam: str, salt: int):
        self.segs = segments(cam, salt)
        self.cap, self.seg, self.last = None, None, np.zeros((H, W, 3), np.uint8)

    def frame(self, t: float) -> np.ndarray:
        seg = next((s for s in self.segs if s["start"] <= t < s["end"]), None)
        if seg is None:
            return self.last
        if seg is not self.seg:
            if self.cap:
                self.cap.release()
            self.cap, self.seg, self.pos = cv2.VideoCapture(str(seg["path"])), seg, -1.0
            self.fps = self.cap.get(cv2.CAP_PROP_FPS)
        local = t - seg["start"]
        while self.pos < local - 0.5 / self.fps:
            ok, f = self.cap.read()
            if not ok:
                return self.last
            self.pos = self.cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
            self.last = cv2.resize(f, (W, H))
            if seg.get("flip"):
                self.last = cv2.flip(self.last, 1)
        frame = self.last.copy()
        track = tracks.get(seg["video"] or "")
        if track:
            box = track.get(str(round(local * FPS))) or track.get(round(local * FPS))
            if box:
                x1, y1, x2, y2 = box
                cv2.rectangle(frame, (x1, y1), (x2, y2), YELLOW, 2)
                cv2.putText(frame, "Person of interest", (x1, max(14, y1 - 6)), 0, 0.5, YELLOW, 2)
        return frame


tiles = [Tile(c, i * 2) for i, c in enumerate(CAMS)]
for c, tile in zip(CAMS, tiles):
    print(c, [(round(s["start"], 1), round(s["end"], 1), s["video"] or s["path"].stem) for s in tile.segs])
raw = OUT / "quad.avi"
writer = cv2.VideoWriter(str(raw), cv2.VideoWriter_fourcc(*"MJPG"), FPS, (2 * W, 2 * H))
for k in range(int(LOOP * FPS)):
    t = k / FPS
    f = [tile.frame(t) for tile in tiles]
    writer.write(np.vstack([np.hstack(f[:2]), np.hstack(f[2:])]))
writer.release()
ffmpeg(["-i", "/w/quad.avi", "-an", "-c:v", "libx264", "-threads", "2", "-preset", "veryfast", "-crf", "20", "-g", "15", "-bf", "0",
        "-pix_fmt", "yuv420p", "-t", str(LOOP), "-movflags", "+faststart", "/w/quad.mp4"])
raw.unlink()
print("reel done:", OUT / "quad.mp4")
