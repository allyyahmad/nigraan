"""Compare Re-ID weights using chunks of the same clips as different "cameras".

Positives: a person tracked across a clip, early chunk against late chunk (at least
4 s apart). The late chunk is shown twice: as is (same feed), and through a simulated
different camera (colour cast, gamma, blur, lower resolution).
Negatives: people from different videos, so certainly different people.
Tracks are from an IoU tracker, so a small share of positives may be identity swaps.
"""

# ruff: noqa: S101, S310, UP031 — a measuring script: asserts are its checks, URLs are pinned above.
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
from app.pipeline.gatekeeper.bouncer2_person import build_person_detector
from app.pipeline.reid.embedder import OSNetEmbedder

VIDS = Path("D:/8th semester/nigraan/nigraan-ai/testing-vedios")
CACHE = Path(sys.argv[1])
MODELS = dict(a.split("=", 1) for a in sys.argv[2:])
rng = np.random.default_rng(7)


def iou(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    i = w * h
    return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i)


def tracks_of(video):
    det = build_person_detector()
    cap = cv2.VideoCapture(str(VIDS / f"{video}.mp4"))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    step = max(1, int(round(fps / 5)))
    i = 0
    live = []
    done = []
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        if i % step == 0:
            t = i / fps
            H, W = fr.shape[:2]
            boxes = []
            for p in det.detect(fr):
                if p.confidence < 0.4:
                    continue
                b = (p.box.x1 * W, p.box.y1 * H, p.box.x2 * W, p.box.y2 * H)
                if (b[3] - b[1]) < 40 or (b[2] - b[0]) < 12:
                    continue
                boxes.append(b)
            used = set()
            nxt = []
            for tr in live:
                best, bi = 0.3, None
                for j, b in enumerate(boxes):
                    if j not in used and iou(tr["last"], b) > best:
                        best, bi = iou(tr["last"], b), j
                if bi is not None:
                    used.add(bi)
                    tr["last"] = boxes[bi]
                    tr["seen"] = t
                    x1, y1, x2, y2 = (int(v) for v in boxes[bi])
                    tr["crops"].append((t, fr[max(0, y1) : y2, max(0, x1) : x2].copy()))
                    nxt.append(tr)
                elif t - tr["seen"] < 0.6:
                    nxt.append(tr)
                else:
                    done.append(tr)
            for j, b in enumerate(boxes):
                if j not in used:
                    x1, y1, x2, y2 = (int(v) for v in b)
                    nxt.append(
                        {
                            "last": b,
                            "seen": t,
                            "crops": [(t, fr[max(0, y1) : y2, max(0, x1) : x2].copy())],
                        }
                    )
            live = nxt
        i += 1
    done += live
    return [
        tr["crops"]
        for tr in done
        if tr["crops"][-1][0] - tr["crops"][0][0] >= 4 and min(c[1].size for c in tr["crops"]) > 0
    ]


def other_camera(crop, seed):
    """A different feed: colour cast, exposure, softness, resolution."""
    r = np.random.default_rng(seed)
    x = crop.astype(np.float32) / 255
    x = x * r.uniform(0.75, 1.25, 3)
    x = np.clip(x, 0, 1) ** r.uniform(0.7, 1.4)
    x = (np.clip(x, 0, 1) * 255).astype(np.uint8)
    h, w = x.shape[:2]
    s = r.uniform(0.6, 0.85)
    x = cv2.resize(
        cv2.resize(x, (max(4, int(w * s)), max(4, int(h * s))), interpolation=cv2.INTER_AREA),
        (w, h),
    )
    return cv2.GaussianBlur(x, (3, 3), 0)


sets = {}
for v in [f"test{i}" for i in range(1, 9)]:
    ts = tracks_of(v)
    sets[v] = ts
    print(v, "tracks of 4 s or more:", len(ts), "crops", sum(len(t) for t in ts), flush=True)

samples = []  # (video, track, chunk, crop)
for v, ts in sets.items():
    for k, tr in sorted(enumerate(ts), key=lambda kt: -len(kt[1]))[:25]:
        a = tr[0][0]
        b = tr[-1][0]
        early = [c for t, c in tr if t <= a + (b - a) * 0.35]
        late = [c for t, c in tr if t >= a + (b - a) * 0.65]
        for chunk, cs in (("early", early), ("late", late)):
            for c in [cs[i] for i in np.linspace(0, len(cs) - 1, min(5, len(cs))).astype(int)]:
                samples.append((v, k, chunk, c))
print("samples", len(samples), flush=True)


def auc(pos, neg):
    all_ = np.concatenate([pos, neg])
    ranks = all_.argsort().argsort() + 1
    return (ranks[: len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


results = {}
for name, path in MODELS.items():
    emb = OSNetEmbedder(Path(path))
    t0 = time.perf_counter()
    V = np.stack([emb.embed(s[3]) for s in samples])
    ms = (time.perf_counter() - t0) / len(samples) * 1000
    W = np.stack([emb.embed(other_camera(s[3], i)) for i, s in enumerate(samples)])
    V = V / np.linalg.norm(V, axis=1, keepdims=True)
    W = W / np.linalg.norm(W, axis=1, keepdims=True)
    vids = np.array([s[0] for s in samples])
    trk = np.array([f"{s[0]}/{s[1]}" for s in samples])
    chk = np.array([s[2] for s in samples])
    early = np.where(chk == "early")[0]
    pos_same, pos_cam, neg_same, neg_cam = [], [], [], []
    for i in early:
        late = (trk == trk[i]) & (chk == "late")
        if late.any():
            pos_same.append(float((V[late] @ V[i]).max()))
            pos_cam.append(float((W[late] @ V[i]).max()))
        other = vids != vids[i]
        # The same "best match in a crowd" a search sees: scores of the top lookalike.
        neg_same.append(float((V[other] @ V[i]).max()))
        neg_cam.append(float((W[other] @ V[i]).max()))
    pos_same, pos_cam, neg_same, neg_cam = map(np.array, (pos_same, pos_cam, neg_same, neg_cam))
    all_pairs_neg = (W @ V[early].T)[np.ix_(np.arange(len(samples)), np.arange(len(early)))]
    mask = vids[:, None] != vids[early][None, :]
    pair_neg = all_pairs_neg[mask]
    print(f"\n=== {name}: {ms:.0f} ms per crop, {Path(path).stat().st_size / 1e6:.1f} MB")
    print(
        "  true person, later chunk, as different camera: p10 %.3f median %.3f p90 %.3f"
        % tuple(np.percentile(pos_cam, [10, 50, 90]))
    )
    print(
        "  best lookalike among other videos:             p10 %.3f median %.3f p90 %.3f"
        % tuple(np.percentile(neg_cam, [10, 50, 90]))
    )
    print(
        f"  AUC, best-true vs best-lookalike: {auc(pos_cam, neg_cam):.3f} (same feed {auc(pos_same, neg_same):.3f})"
    )
    print(
        f"  true person beats best lookalike: {(pos_cam > neg_cam[: len(pos_cam)]).mean():.1%} of searches"
    )
    rows = []
    for fp in (0.01, 0.05):
        thr = float(np.quantile(neg_cam, 1 - fp))
        rows.append(
            {
                "lookalike_rate": fp,
                "threshold": round(thr, 3),
                "true_found_other_camera": round(float((pos_cam >= thr).mean()), 3),
                "true_found_same_feed": round(float((pos_same >= thr).mean()), 3),
            }
        )
        print(
            f"  threshold {thr:.3f} (lookalike in {fp:.0%} of searches): finds true person {(pos_cam >= thr).mean():.1%} other camera, {(pos_same >= thr).mean():.1%} same feed"
        )
    results[name] = {
        "ms": ms,
        "auc_camera": auc(pos_cam, neg_cam),
        "auc_same": auc(pos_same, neg_same),
        "rows": rows,
        "pos_cam_median": float(np.median(pos_cam)),
        "neg_cam_median": float(np.median(neg_cam)),
    }
    Path(str(CACHE)).write_text(json.dumps(results, indent=1))
print("\nDONE")
