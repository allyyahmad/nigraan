"""Build the Tier-2 v5 training notebook (a real "Normal" class) from v4-merged."""

import ast
import copy
import json
import sys

src_path, out = sys.argv[1], sys.argv[2]
nb = json.load(open(src_path, encoding="utf-8"))
v5 = copy.deepcopy(nb)
for c in v5["cells"]:
    if c["cell_type"] == "code" and "pip install" not in "".join(c["source"]):
        c["outputs"] = []
        c["execution_count"] = None


def get(i):
    return "".join(v5["cells"][i]["source"])


def put(i, s):
    v5["cells"][i]["source"] = s.splitlines(keepends=True)


def rep(i, old, new):
    s = get(i)
    if old not in s:
        raise ValueError(f"cell {i}: expected text not found: {old[:60]!r}")
    put(i, s.replace(old, new, 1))


put(
    0,
    """# Nigraan Tier-2 — VideoMAE Temporal Classifier Training (v5: a real "Normal" class)

**v5 is v4-merged with one change: normal footage is a class of its own.** v4 trained ordinary footage toward
"equal probabilities", so a low confidence was the only way the model could say *nothing is happening*. Deployed,
that was not enough: Tier-1 passes most normal footage on (90 % of it at its 0.10 threshold), Tier-2 must then pick
Fight/Assault, Robbery or Shooting, and a busy road came out as "Robbery 0.6". The backend now silences answers
below 0.65 (D66), but the model itself still cannot say "normal".

## What v5 changes
1. **`Normal` is the 4th class.** Same-camera ordinary windows (Cell 8b, >= 8 s from any event) are labelled
   `Normal` instead of being pushed to equal probabilities. More of them: 6 per video instead of 3.
2. **Hard negatives (Cell 8c, new):** windows from UCF-Crime's own *Normal* videos — traffic, crowds, shops,
   corridors — the footage Tier-1 flags and the deployed model called crimes. Found by folder name, so the cell
   simply adds nothing if the dataset copy has no Normal folders.
3. **Normal is scored in cross-validation** (Cell 12): each fold's held-out Normal windows are validated with
   its events, so the report shows how often normal footage is called normal, next to the crime classes.

Everything else — VideoMAE base, the person crop, the frozen-clip loss, grouped 5-fold CV, final-epoch
reporting, the ONNX export and the backend bundle — is v4-merged's. The backend reads `classes` from
`tier2_config.json` and maps `Normal` to "no crime" (logged, never an alert).

## Runtime and use
About 3-4 h on a Kaggle T4/P100 (more windows than v4). Inputs and internet as for v4. Outputs go to
`tier2_cv_v5_normal` / `tier2_videomae_final_v5_normal`; Cell 20's bundle replaces `models/tier2/` (keep the old
folder until the new one has been compared on the same clips).

---
""",
)

rep(
    3,
    "LABEL2ID = {c: i for i, c in enumerate(CLASSES)}",
    "# v5: normal footage is a class of its own, last in the output order.\n"
    'NORMAL_CLASS = "Normal"\n'
    "CLASSES = CLASSES + [NORMAL_CLASS]\n"
    "LABEL2ID = {c: i for i, c in enumerate(CLASSES)}",
)
rep(
    3,
    "NORMAL_PER_VIDEO   = 3      # ordinary-footage windows taken from each annotated video",
    "NORMAL_PER_VIDEO   = 6      # v5: same-camera Normal windows per annotated video (v4: 3)",
)
rep(
    3,
    """NORMAL_LOSS_WEIGHT = 0.5    # weight of the "ordinary footage -> equal probabilities" loss""",
    """NORMAL_LOSS_WEIGHT = 0.5    # v4's "equal probabilities" loss; unused in v5 (Normal is a class)

# --- v5: hard negatives from UCF-Crime's own Normal videos (Cell 8c) ------------------------
EXTRA_NORMAL_VIDEOS     = 200   # Normal videos sampled (0 turns the cell off)
EXTRA_NORMAL_PER_VIDEO  = 2     # 4 s windows taken from each""",
)
for old, new in (
    ('"tier2_cv_v4_merged"', '"tier2_cv_v5_normal"'),
    ('"tier2_videomae_final_v4_merged"', '"tier2_videomae_final_v5_normal"'),
    ('"segment_manifest_v4_merged.csv"', '"segment_manifest_v5_normal.csv"'),
):
    rep(3, old, new)

rep(
    10,
    '"class": "Ordinary", "label": "__ordinary__",',
    '"class": NORMAL_CLASS, "label": NORMAL_CLASS,  # v5',
)

CELL_8C = """# Cell 8c — v5: hard negatives from UCF-Crime's own Normal videos
#
# Traffic, crowds, shops, corridors: the footage the deployed Tier-1 flagged and v4 called crimes. Folders are found
# by name ("normal" anywhere in it), so a dataset copy without them adds nothing. Each video is its own group and
# lands in one fold (stable hash), so no Normal video is both trained on and validated.
import zlib

normal_dirs = sorted({d for d, _, files in os.walk(UCF_ROOT) if "normal" in os.path.basename(d).lower()
                      and any(f.lower().endswith(".mp4") for f in files)})
normal_videos = sorted(p for d in normal_dirs for p in glob.glob(os.path.join(d, "*.mp4")))
print(f"Normal-video folders: {normal_dirs}")
print(f"{len(normal_videos)} Normal videos found")
random.Random(SEED).shuffle(normal_videos)

extra_rows, t0 = [], time.time()
for video_path in normal_videos[:EXTRA_NORMAL_VIDEOS]:
    vid = os.path.splitext(os.path.basename(video_path))[0]
    dur = video_duration(video_path)
    if dur < WINDOW_SEC + 2:
        continue
    starts = np.linspace(1.0, dur - WINDOW_SEC - 1.0, EXTRA_NORMAL_PER_VIDEO)
    group = f"UCFN_{vid}"
    fold = zlib.crc32(group.encode()) % N_FOLDS
    for k, s in enumerate(starts):
        out_dir = os.path.join(FRAMES_DIR, "_normal_videos", f"{vid}_n{k}")
        paths = extract_fixed_fps(video_path, float(s), float(s) + WINDOW_SEC + 0.25, out_dir)
        if len(paths) < WINDOW_FRAMES:
            continue
        cache = os.path.join(out_dir, "_boxes.json")
        if os.path.exists(cache):
            with open(cache) as f:
                b = json.load(f)
        else:
            b = detect_people(paths)
            with open(cache, "w") as f:
                json.dump(b, f)
        extra_rows.append({"clip_id": f"UCF_NormalVideo_{vid}_n{k}", "class": NORMAL_CLASS, "label": NORMAL_CLASS,
                           "video_id": vid, "segment": k, "start_sec": float(s), "end_sec": float(s + WINDOW_SEC),
                           "group": group, "frame_paths": paths, "n_frames": len(paths), "boxes": b,
                           "fold": int(fold), "own_class": None})

if extra_rows:
    normals = pd.concat([normals, pd.DataFrame(extra_rows, columns=normals.columns)], ignore_index=True)
print(f"Hard-negative windows: {len(extra_rows)} ({time.time() - t0:.0f}s); Normal windows in all: {len(normals)}")
print("Normal per fold:", normals["fold"].value_counts().sort_index().to_dict())
"""
v5["cells"].insert(
    11,
    {
        "cell_type": "code",
        "metadata": {},
        "execution_count": None,
        "outputs": [],
        "source": CELL_8C.splitlines(keepends=True),
    },
)

# Cell 12 (index 15 after the insert): Normal windows validated with the fold's events.
rep(
    15,
    "        va = segs[segs.fold == k].reset_index(drop=True)",
    "        # v5: the fold's Normal windows are validated as a class, next to its events\n"
    "        va = pd.concat([segs[segs.fold == k], normals[normals.fold == k]], ignore_index=True)",
)

# Cell 19 (index 25): the "uncertain" floor from real events only — v5 validates Normal windows too.
rep(
    25,
    """        ev_conf += np.array(r["epoch_probs"][-1]).max(1).tolist()""",
    """        _p, _lab = np.array(r["epoch_probs"][-1]), np.array(r["labels"])
        ev_conf += _p[_lab != LABEL2ID[NORMAL_CLASS]].max(1).tolist()  # v5: real events only""",
)

json.dump(v5, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for c in v5["cells"]:
    if c["cell_type"] == "code" and "pip install" not in "".join(c["source"]):
        text = c["source"] if isinstance(c["source"], str) else "".join(c["source"])
        lines = text.splitlines()
        ast.parse(chr(10).join(line for line in lines if not line.lstrip().startswith(("!", "%"))))
print("written", out, "-", len(v5["cells"]), "cells; every code cell parses")
