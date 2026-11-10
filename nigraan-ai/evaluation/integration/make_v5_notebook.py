"""Build the Tier-2 v5 training notebook (a real "Normal" class) from v4-merged.

    python make_v5_notebook.py notebooks/nigraan-tier2-training-v4-merged.ipynb \
        notebooks/nigraan-tier2-training-v5-normal.ipynb

Cells are found by their heading rather than by position, and every replacement
must find its text, so a change in v4 fails here instead of producing a notebook
that silently trains something else.
"""

import ast
import copy
import json
import sys

src_path, out = sys.argv[1], sys.argv[2]
v5 = copy.deepcopy(json.load(open(src_path, encoding="utf-8")))


def text_of(cell):
    source = cell["source"]
    return source if isinstance(source, str) else "".join(source)


for cell in v5["cells"]:
    if cell["cell_type"] == "code":
        cell["outputs"] = []
        cell["execution_count"] = None


def find(heading):
    hits = [i for i, c in enumerate(v5["cells"]) if text_of(c).lstrip().startswith(heading)]
    if len(hits) != 1:
        raise ValueError(f"{heading!r} matches cells {hits}, expected exactly one")
    return hits[0]


def rep(heading, old, new):
    i = find(heading)
    s = text_of(v5["cells"][i])
    if old not in s:
        raise ValueError(f"{heading!r}: expected text not found: {old[:70]!r}")
    v5["cells"][i]["source"] = s.replace(old, new, 1).splitlines(keepends=True)


def code_cell(source):
    return {
        "cell_type": "code",
        "metadata": {},
        "execution_count": None,
        "outputs": [],
        "source": source.splitlines(keepends=True),
    }


# ── the introduction ─────────────────────────────────────────────────────────

v5["cells"][0][
    "source"
] = """# Nigraan Tier-2 — VideoMAE Temporal Classifier Training (v5: a real "Normal" class)

**v5 is v4-merged with one change of substance: normal footage is a class of its own.** v4 trained ordinary footage
toward "equal probabilities", so a low confidence was the only way the model could say *nothing is happening*.
Deployed, that was not enough: Tier-1 passes most normal footage on (90 % of it at its 0.10 threshold), Tier-2 must
then pick Fight/Assault, Robbery or Shooting, and a busy road came out as "Robbery 0.6". The backend silences answers
below 0.65 (D66), but the model itself could not say "normal".

## Where the Normal footage comes from

| UCF-Crime folder | Used for |
|---|---|
| annotated crime videos, >= 8 s from any event (Cell 8b) | **training and CV**: same camera, no crime, so the action has to decide and not the scene |
| `Training-Normal-Videos-Part-1`, `-Part-2` (Cell 8c) | **training and CV**: hard negatives, 200 videos, the 2 of 3 sampled windows with the most people in them |
| `Testing_Normal_Videos` (Cell 14b) | **never trained on**: the final check on normal footage the model has never seen |
| `Normal_Videos_for_Event_Recognition` | **not used**: UCF's event-recognition split, whose videos can repeat the testing set's |

## What else had to change for a fourth class
- A Normal window is one 4 s clip, so it is sampled **once per epoch** and evaluated with **one** window (an event: 3 and up to 5).
- **Class weights count training windows**, not rows, so Normal carries the same total weight as each crime class.
- **Cell 13 reports what decides adoption**: crime-only accuracy and macro-F1, directly comparable with v4-merged's
  0.694 and 0.668 (Fight/Assault + Robbery + Shooting only); how many crimes are lost to "Normal"; and how many Normal
  windows would still alert under the backend's thresholds (0.65 alert, 0.85 HIGH).
- Cell 19 (export) is a code cell here, and the video demo in Cell 18 is off (`RUN_DEMO`), so **Run All reaches the bundle**.

Everything else — VideoMAE base, the person crop, the frozen-clip loss, grouped 5-fold CV, final-epoch reporting — is
v4-merged's. The backend reads `classes` from `tier2_config.json` and maps `Normal` to "no crime" (logged, never an alert).

## Runtime and use
Estimated 5-6 h on a Kaggle T4/P100 (v4-merged took 2.5-3 h; about 1.35x the training windows, plus extraction and the
export). Same inputs as v4, GPU on, internet on. Outputs go to `tier2_cv_v5_normal` / `tier2_videomae_final_v5_normal`;
download `tier2_backend_full.zip` (Cell 20) and keep the current `models/tier2/` until the two have been compared.

Cell 8's table lists crime events only. Normal windows are added by Cells 8b and 8c, which print their own counts.

---
""".splitlines(keepends=True)

# ── Cell 3: config ───────────────────────────────────────────────────────────

CONFIG = "# Cell 3"
rep(
    CONFIG,
    "LABEL2ID = {c: i for i, c in enumerate(CLASSES)}",
    "# v5: normal footage is a class of its own, last in the output order.\n"
    'NORMAL_CLASS = "Normal"\n'
    "CLASSES = CLASSES + [NORMAL_CLASS]\n"
    "LABEL2ID = {c: i for i, c in enumerate(CLASSES)}",
)
rep(
    CONFIG,
    "NORMAL_PER_VIDEO   = 3      # ordinary-footage windows taken from each annotated video",
    "NORMAL_PER_VIDEO   = 4      # v5: same-camera Normal windows per annotated video (v4: 3)",
)
rep(
    CONFIG,
    """NORMAL_LOSS_WEIGHT = 0.5    # weight of the "ordinary footage -> equal probabilities" loss""",
    """NORMAL_LOSS_WEIGHT = 0.5    # v4's "equal probabilities" loss; unused in v5 (no row has label -1 any more)

# --- v5: UCF-Crime's own Normal videos (Cells 8c and 14b) ------------------------------------
EXTRA_NORMAL_VIDEOS      = 200   # from Training-Normal-Videos-Part-1/2, for training and CV (0 turns it off)
EXTRA_NORMAL_PER_VIDEO   = 2     # windows kept from each: those with the most people, as Tier-2 sees in deployment
EXTRA_NORMAL_CANDIDATES  = 3     # windows looked at per video to choose from
HELDOUT_NORMAL_VIDEOS    = 150   # from Testing_Normal_Videos, NEVER trained on: Cell 14b's final check
ALERT_CONF, HIGH_CONF    = 0.65, 0.85   # the backend's thresholds (D66), for the report""",
)
rep(
    CONFIG,
    """      f"ordinary-footage loss weight: {NORMAL_LOSS_WEIGHT} ({NORMAL_PER_VIDEO} windows/video)")""",
    """      f"Normal windows: {NORMAL_PER_VIDEO}/annotated video + {EXTRA_NORMAL_PER_VIDEO} from each of "
      f"{EXTRA_NORMAL_VIDEOS} Normal videos")""",
)
for old, new in (
    ('"tier2_cv_v4_merged"', '"tier2_cv_v5_normal"'),
    ('"tier2_videomae_final_v4_merged"', '"tier2_videomae_final_v5_normal"'),
    ('"segment_manifest_v4_merged.csv"', '"segment_manifest_v5_normal.csv"'),
):
    rep(CONFIG, old, new)

# ── Cell 8: the table only lists what exists yet ─────────────────────────────

rep(
    "# Cell 8 ",
    """print(pd.crosstab(segs["label"], segs["fold"]).reindex(CLASSES))""",
    """print(pd.crosstab(segs["label"], segs["fold"]).reindex([c for c in CLASSES if c != NORMAL_CLASS]))
print("(crime events only: Normal windows are added by Cells 8b and 8c, which print their own counts)")""",
)

# ── Cell 8b: same-camera ordinary footage is now labelled Normal ─────────────

SAME_CAMERA = "# Cell 8b"
rep(
    SAME_CAMERA,
    '"class": "Ordinary", "label": "__ordinary__",',
    '"class": NORMAL_CLASS, "label": NORMAL_CLASS,  # v5',
)
# A new folder: an earlier run's `_ordinary` windows were picked with another NORMAL_PER_VIDEO.
rep(
    SAME_CAMERA,
    'os.path.join(FRAMES_DIR, "_ordinary", ',
    'os.path.join(FRAMES_DIR, "_ordinary_v5", ',
)

# ── Cell 8c: UCF-Crime's Normal videos, by exact folder ──────────────────────

CELL_8C = """# Cell 8c — v5: hard negatives from UCF-Crime's own Normal videos
#
# Dataset layout (siblings of Anomaly-Videos-Part-1):
#   Training-Normal-Videos-Part-1, -Part-2   -> hard negatives for training and CV (this cell)
#   Testing_Normal_Videos                    -> held out, never trained on (Cell 14b)
#   Normal_Videos_for_Event_Recognition      -> not used: UCF's event-recognition split can repeat testing videos
# Each video is its own group and lands in one fold (stable hash), so none is both trained on and validated.
import zlib


def normal_folders(prefix):
    \"\"\"Top-level dataset folders by name, tolerant of '-' against '_' and of a re-upload's capitals.\"\"\"
    return sorted(os.path.join(UCF_ROOT, d) for d in os.listdir(UCF_ROOT)
                  if os.path.isdir(os.path.join(UCF_ROOT, d)) and d.lower().replace("-", "_").startswith(prefix))


def videos_under(folders):
    \"\"\"Every video below these folders, however deeply a re-upload nests them.\"\"\"
    return sorted(os.path.join(dirpath, f) for folder in folders for dirpath, _, files in os.walk(folder)
                  for f in files if f.lower().endswith((".mp4", ".avi")))


def normal_windows(video_path, subdir, n_keep, n_candidates, fold):
    \"\"\"Up to n_keep Normal rows from one video: of n_candidates evenly spaced windows, those with the most people.

    Tier-2 only ever runs where Bouncer 2 found a person, so an empty road teaches it little.\"\"\"
    vid = os.path.splitext(os.path.basename(video_path))[0]
    dur = video_duration(video_path)
    if dur < WINDOW_SEC + 2:
        return []
    candidates = []
    for k, s in enumerate(np.linspace(1.0, dur - WINDOW_SEC - 1.0, n_candidates)):
        out_dir = os.path.join(FRAMES_DIR, subdir, f"{vid}_n{k}")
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
        people = float(np.mean([len(fb) > 0 for fb in b]))
        candidates.append((people, k, float(s), paths, b))
    candidates.sort(key=lambda c: (-c[0], c[1]))
    return [{"clip_id": f"UCF_NormalVideo_{vid}_n{k}", "class": NORMAL_CLASS, "label": NORMAL_CLASS,
             "video_id": vid, "segment": k, "start_sec": s, "end_sec": s + WINDOW_SEC,
             "group": f"UCFN_{vid}", "frame_paths": paths, "n_frames": len(paths), "boxes": b,
             "fold": fold, "own_class": None}
            for _, k, s, paths, b in candidates[:n_keep]]


train_normal_dirs = normal_folders("training_normal_videos")
test_normal_dirs = normal_folders("testing_normal_videos")
assert train_normal_dirs and test_normal_dirs, (
    f"Expected Training-Normal-Videos-* and Testing_Normal_Videos under {UCF_ROOT}, found: {sorted(os.listdir(UCF_ROOT))}"
)
heldout_normal_videos = videos_under(test_normal_dirs)

# Nothing the test split names may be trained on, whichever folder a copy of it sits in.
reserved = {os.path.basename(p) for p in heldout_normal_videos}
for listing in glob.glob(os.path.join(UCF_ROOT, "**", "Anomaly_Test*.txt"), recursive=True):
    with open(listing) as f:
        reserved |= {os.path.basename(line.strip()) for line in f if line.strip()}
all_train_normal = videos_under(train_normal_dirs)
train_normal_videos = [p for p in all_train_normal if os.path.basename(p) not in reserved]

print("Training folders :", [os.path.basename(d) for d in train_normal_dirs])
print("Held-out folders :", [os.path.basename(d) for d in test_normal_dirs])
print(f"Normal videos    : {len(train_normal_videos)} usable for training "
      f"({len(all_train_normal) - len(train_normal_videos)} dropped: named by the test split), "
      f"{len(heldout_normal_videos)} held out")
assert not {os.path.basename(p) for p in train_normal_videos} & {os.path.basename(p) for p in heldout_normal_videos}

picked = list(train_normal_videos)
random.Random(SEED).shuffle(picked)

extra_rows, t0 = [], time.time()
for n, video_path in enumerate(picked[:EXTRA_NORMAL_VIDEOS]):
    group = "UCFN_" + os.path.splitext(os.path.basename(video_path))[0]
    extra_rows += normal_windows(video_path, "_normal_train", EXTRA_NORMAL_PER_VIDEO, EXTRA_NORMAL_CANDIDATES,
                                 zlib.crc32(group.encode()) % N_FOLDS)
    if (n + 1) % 25 == 0:
        print(f"  {n + 1}/{EXTRA_NORMAL_VIDEOS} videos ({time.time() - t0:.0f}s)", flush=True)

n_same_camera = len(normals)
if extra_rows:
    normals = pd.concat([normals, pd.DataFrame(extra_rows, columns=normals.columns)], ignore_index=True)
_with_people = np.mean([any(len(fb) > 0 for fb in r["boxes"]) for r in extra_rows]) if extra_rows else 0.0
print(f"\\nNormal windows: {n_same_camera} same-camera + {len(extra_rows)} hard negatives = {len(normals)} "
      f"({time.time() - t0:.0f}s); {_with_people:.0%} of the hard negatives have a person in them")
print("Normal per fold:", normals["fold"].value_counts().sort_index().to_dict())
"""
v5["cells"].insert(find(SAME_CAMERA) + 1, code_cell(CELL_8C))

# ── Cell 9: a Normal window is one clip ──────────────────────────────────────

DATASET = "# Cell 9"
rep(
    DATASET,
    """            self.items = [(i, None) for i in range(len(self.paths))
                          for _ in range(TRAIN_WINDOWS_PER_SEGMENT if self.labels[i] >= 0 else 1)]""",
    """            self.items = [(i, None) for i in range(len(self.paths))
                          for _ in range(windows_per_epoch(seg_df["label"].iloc[i]))]""",
)
rep(
    DATASET,
    """            self.items = [(i, s) for i in range(len(self.paths))
                          for s in eval_starts(len(self.paths[i]), EVAL_WINDOWS_PER_SEGMENT)]""",
    """            # v5: a Normal row is one 4 s clip, so one window; averaging near-identical starts costs time for nothing
            self.items = [(i, s) for i in range(len(self.paths))
                          for s in eval_starts(len(self.paths[i]), 1 if seg_df["label"].iloc[i] == NORMAL_CLASS
                                               else EVAL_WINDOWS_PER_SEGMENT)]""",
)
rep(
    DATASET,
    "class WindowDataset(Dataset):",
    '''def windows_per_epoch(label):
    """Events: TRAIN_WINDOWS_PER_SEGMENT random windows. Normal: once, since a row is already just one 4 s clip."""
    return 1 if label == NORMAL_CLASS else TRAIN_WINDOWS_PER_SEGMENT


class WindowDataset(Dataset):''',
)

# ── Cell 11: weights by training windows ─────────────────────────────────────

rep(
    "# Cell 11",
    """    counts = seg_df["label"].value_counts().reindex(CLASSES).fillna(0).values.astype(float)""",
    """    # v5: by training WINDOWS. An event is drawn 3 times per epoch and a Normal row once, so weighting by rows
    # would give Normal a third of each crime class's total weight and teach the model to under-call it.
    counts = seg_df["label"].map(windows_per_epoch).groupby(seg_df["label"]).sum() \\
        .reindex(CLASSES).fillna(0).values.astype(float)""",
)

# ── Cell 12: Normal validated with the events, without a second pass ─────────

CV = "# Cell 12"
rep(
    CV,
    """        va = segs[segs.fold == k].reset_index(drop=True)
        va_norm = normals[normals.fold == k].reset_index(drop=True)
""",
    """        # v5: the fold's Normal windows are validated as a class, next to its events
        va = pd.concat([segs[segs.fold == k], normals[normals.fold == k]], ignore_index=True)
""",
)
rep(
    CV,
    """        fold_model, hist, ep_probs, fz_probs, nm_probs = train_model(tr, va, tag=f"[fold {k}]", val_normals=va_norm)
""",
    """        fold_model, hist, ep_probs, fz_probs, _ = train_model(tr, va, tag=f"[fold {k}]")
        # Same-camera windows, for Cell 13's scene test: already predicted above, as part of `va`.
        same_cam = ((va["label"] == NORMAL_CLASS) & va["own_class"].notna()).values
""",
)
rep(
    CV,
    """                       "normal_probs": nm_probs.tolist() if nm_probs is not None else [],
                       "normal_own_class": va_norm["own_class"].tolist()}, f)""",
    """                       "normal_probs": ep_probs[-1][same_cam].tolist(),
                       "normal_own_class": va.loc[same_cam, "own_class"].tolist()}, f)""",
)

# ── Cell 13: the report that decides adoption ────────────────────────────────

REPORT = "# Cell 13"
rep(
    REPORT,
    """    print(f"Cross-validated result after {E} epochs ({len(fold_res)} folds)")""",
    """    print(f"Cross-validated result after {E} epochs ({len(fold_res)} folds), all {len(CLASSES)} classes including Normal")""",
)
rep(
    REPORT,
    """    if MERGE_FIGHT_ASSAULT:
        print("\\nv4 (4 classes) for comparison: macro-F1 0.471 +/- 0.023; the same v4 predictions merged "
              "afterwards = 0.655 (3 classes). Chance is now 0.33, not 0.25.")
""",
    """    # --- v5: what decides whether this replaces v4-merged ------------------------------------
    NORMAL_ID = LABEL2ID[NORMAL_CLASS]
    CRIME_IDS = [LABEL2ID[c] for c in CLASSES if c != NORMAL_CLASS]
    crime = y != NORMAL_ID
    ids = [c for r in fold_res for c in r["clip_ids"]]
    y3 = y[crime]
    yhat3 = np.array(CRIME_IDS)[P[crime][:, CRIME_IDS].argmax(1)]     # best crime class, Normal not allowed
    acc3 = float(np.mean(y3 == yhat3))
    f13 = float(f1_score(y3, yhat3, average="macro", labels=CRIME_IDS, zero_division=0))
    print(f"\\nCRIMES ONLY, {crime.sum()} events: which crime, if one had to be named")
    print(f"   accuracy {acc3:.3f}  macro-F1 {f13:.3f}   (v4-merged, same events: 0.694 and 0.668)")

    conf = P.max(1)
    named_right = (yhat == y) & crime
    print("\\nCRIMES, as the backend would treat them")
    print(f"   lost to Normal           : {(yhat[crime] == NORMAL_ID).mean():.1%}")
    print(f"   right class, >= {ALERT_CONF:.2f} (alert): {(named_right & (conf >= ALERT_CONF)).sum() / crime.sum():.1%}")
    print(f"   right class, >= {HIGH_CONF:.2f} (HIGH) : {(named_right & (conf >= HIGH_CONF)).sum() / crime.sum():.1%}")

    print("\\nNORMAL FOOTAGE (out of fold), as the backend would treat it")
    summary_normal = {}
    for name, prefix in (("same camera as a crime", "UCF_Ordinary_"), ("UCF Normal videos", "UCF_NormalVideo_")):
        m = np.array([c.startswith(prefix) for c in ids])
        if not m.any():
            continue
        called = yhat[m] == NORMAL_ID
        alert = (yhat[m] != NORMAL_ID) & (conf[m] >= ALERT_CONF)
        high = (yhat[m] != NORMAL_ID) & (conf[m] >= HIGH_CONF)
        print(f"   {name:24s}: {m.sum():4d} windows  called Normal {called.mean():5.1%}   "
              f"would alert {alert.mean():5.1%}   would be HIGH {high.mean():5.1%}")
        summary_normal[name] = {"windows": int(m.sum()), "called_normal": float(called.mean()),
                                "would_alert": float(alert.mean()), "would_be_high": float(high.mean())}
    print("   Window-level: live, an event gets one window too. Cell 14b repeats this on videos no fold trained on.")
    summary_v5 = {"crime_only_accuracy": acc3, "crime_only_f1_macro": f13,
                  "crimes_lost_to_normal": float((yhat[crime] == NORMAL_ID).mean()), "normal_footage": summary_normal}
""",
)
rep(
    REPORT,
    """        f1_real = f1_score(y, yhat, average="macro", zero_division=0)
        f1_frz = f1_score(y, yf, average="macro", zero_division=0)""",
    """        # Crime events only: a frozen Normal window called Normal would flatter the test.
        f1_real = f1_score(y[crime], yhat[crime], average="macro", labels=CRIME_IDS, zero_division=0)
        f1_frz = f1_score(y[crime], yf[crime], average="macro", labels=CRIME_IDS, zero_division=0)""",
)
rep(
    REPORT,
    """        print(f"   real clips   : macro-F1 {f1_real:.3f}   accuracy {np.mean(y == yhat):.3f}")
        print(f"   frozen frame : macro-F1 {f1_frz:.3f}   accuracy {np.mean(y == yf):.3f}   \"""",
    """        print(f"   real clips   : macro-F1 {f1_real:.3f}   accuracy {np.mean(y[crime] == yhat[crime]):.3f}")
        print(f"   frozen frame : macro-F1 {f1_frz:.3f}   accuracy {np.mean(y[crime] == yf[crime]):.3f}   \"""",
)
rep(
    REPORT,
    """        print(f"   frozen-frame confidence: mean max-probability {PF.max(1).mean():.2f} \"""",
    """        print(f"   frozen-frame confidence: mean max-probability {PF[crime].max(1).mean():.2f} \"""",
)
rep(
    REPORT,
    """        per = pd.DataFrame({"true": [CLASSES[i] for i in y], "real_ok": y == yhat, "frozen_ok": y == yf})
        print(per.groupby("true")[["real_ok", "frozen_ok"]].mean().round(2).reindex(CLASSES)""",
    """        per = pd.DataFrame({"true": [CLASSES[i] for i in y[crime]], "real_ok": y[crime] == yhat[crime],
                            "frozen_ok": y[crime] == yf[crime]})
        print(per.groupby("true")[["real_ok", "frozen_ok"]].mean().round(2).reindex([CLASSES[i] for i in CRIME_IDS])""",
)
rep(
    REPORT,
    """        summary_scene = {"frozen_f1_macro": float(f1_frz), "frozen_accuracy": float(np.mean(y == yf))}""",
    """        summary_scene = {"frozen_f1_macro": float(f1_frz), "frozen_accuracy": float(np.mean(y[crime] == yf[crime]))}""",
)
rep(
    REPORT,
    """            ownr = nw.assign(hit=nw.pred == nw.own_class).groupby("own_class")["hit"].mean().reindex(CLASSES)""",
    """            ownr = nw.assign(hit=nw.pred == nw.own_class).groupby("own_class")["hit"].mean() \\
                .reindex([CLASSES[i] for i in CRIME_IDS])""",
)
rep(
    REPORT,
    """            print(pd.DataFrame({"own-class rate": ownr.round(2), "base rate": base.round(2),
                                "lift": (ownr / base.replace(0, np.nan)).round(2)}))""",
    """            base = base.reindex(ownr.index)
            print(pd.DataFrame({"own-class rate": ownr.round(2), "base rate": base.round(2),
                                "lift": (ownr / base.replace(0, np.nan)).round(2)}))""",
)
rep(
    REPORT,
    """            print(f"   confidence: during events {P.max(1).mean():.2f} vs ordinary footage {NP.max(1).mean():.2f}   "
                  f"(v3: 0.60 vs 0.58; goal: a clear gap)")
            summary_scene.update({"ordinary_conf": float(NP.max(1).mean()), "event_conf": float(P.max(1).mean()),""",
    """            _ev, _ord = P[crime][:, CRIME_IDS].max(1).mean(), NP[:, CRIME_IDS].max(1).mean()
            print(f"   highest crime probability: during events {_ev:.2f} vs ordinary footage {_ord:.2f}   "
                  f"(v4-merged confidence: 0.64 vs 0.51; goal: a clear gap)")
            summary_scene.update({"ordinary_conf": float(_ord), "event_conf": float(_ev),""",
)
rep(
    REPORT,
    """               "confusion_matrix": cm.tolist(), "classes": CLASSES, **summary_scene}""",
    """               "confusion_matrix": cm.tolist(), "classes": CLASSES, **summary_v5, **summary_scene}""",
)

# ── Cell 14: the note, and Cell 14b: normal footage nothing has trained on ───

FINAL = "# Cell 14"
rep(
    FINAL,
    """                       "note": "trained with ordinary footage -> equal probabilities, so a low max-probability "
                               "means 'nothing clearly criminal in this window'"}, f, indent=2)""",
    """                       "note": "trained with a Normal class: ordinary footage and UCF Normal videos. A frozen clip "
                               "(no motion) -> equal probabilities, so a low max-probability means 'no opinion'"},
                      f, indent=2)""",
)

CELL_14B = """# Cell 14b — v5: the final model on UCF's Testing_Normal_Videos, which nothing has trained on
#
# The honest false-alarm figure: unseen scenes, no crime in them. Compare with v4-merged, which could not answer
# Normal at all and so named a crime for every one of these windows.
if os.path.exists(os.path.join(FINAL_DIR, "config.json")) and HELDOUT_NORMAL_VIDEOS > 0:
    _rows, t0 = [], time.time()
    _videos = list(heldout_normal_videos)
    random.Random(SEED).shuffle(_videos)
    for video_path in _videos[:HELDOUT_NORMAL_VIDEOS]:
        _rows += normal_windows(video_path, "_normal_heldout", EXTRA_NORMAL_PER_VIDEO, EXTRA_NORMAL_CANDIDATES, -1)
    heldout = pd.DataFrame(_rows)
    _trained = set(segs["video_id"]) | set(normals["video_id"])
    assert not set(heldout["video_id"]) & _trained, "a held-out video was also trained on"

    _model = VideoMAEForVideoClassification.from_pretrained(FINAL_DIR).float().to(device).eval()
    _p = predict_segments(_model, heldout)
    del _model
    if torch.cuda.is_available():
        torch.cuda.empty_cache()

    _pred, _conf = _p.argmax(1), _p.max(1)
    _nid = LABEL2ID[NORMAL_CLASS]
    _alert = (_pred != _nid) & (_conf >= ALERT_CONF)
    _high = (_pred != _nid) & (_conf >= HIGH_CONF)
    print(f"HELD-OUT NORMAL FOOTAGE: {len(heldout)} windows from {heldout.video_id.nunique()} videos "
          f"nothing trained on ({time.time() - t0:.0f}s)")
    print(f"   called Normal  : {(_pred == _nid).mean():.1%}")
    print(f"   would alert    : {_alert.mean():.1%}   (a crime named at >= {ALERT_CONF:.2f})")
    print(f"   would be HIGH  : {_high.mean():.1%}   (a crime named at >= {HIGH_CONF:.2f})")
    print("   per class:", pd.Series([CLASSES[i] for i in _pred]).value_counts(normalize=True).round(3).to_dict())
    with open(os.path.join(FINAL_DIR, "heldout_normal.json"), "w") as f:
        json.dump({"windows": len(heldout), "videos": int(heldout.video_id.nunique()),
                   "called_normal": float((_pred == _nid).mean()), "would_alert": float(_alert.mean()),
                   "would_be_high": float(_high.mean())}, f, indent=2)
else:
    print("No final model yet, or HELDOUT_NORMAL_VIDEOS is 0 - skipping the held-out check.")
"""
v5["cells"].insert(find(FINAL) + 1, code_cell(CELL_14B))

# ── The video demo: described correctly, and not in Run All's way ────────────

rep(
    "## See it working on a real video",
    """- **Tier-2 has no "normal" option**, so before and after an event it still has to pick a class.
  Watch whether its confidence rises during the annotated event, not just which label it shows.""",
    """- **v5 can answer Normal**, so before and after an event that is the answer to expect.""",
)
rep(
    "# Cell 18",
    """events = get_val_events()
print(events[["class", "video_id", "segment", "start_sec", "end_sec", "fold"]].to_string())   # row number = index

# 1) Watch one event (change the number to watch a different one):
result = run_demo(events.iloc[0])
""",
    """# Off by default so Run All reaches the export: set True to watch the model on a video.
RUN_DEMO = False

# 1) Watch one event (change the number to watch a different one):
if RUN_DEMO:
    events = get_val_events()
    print(events[["class", "video_id", "segment", "start_sec", "end_sec", "fold"]].to_string())   # row number = index
    result = run_demo(events.iloc[0])
""",
)

# ── Cell 19 is a code cell, so Run All exports ───────────────────────────────

EXPORT = "# Cell 19"
export_cell = v5["cells"][find(EXPORT)]
export_cell.update({"cell_type": "code", "execution_count": None, "outputs": []})
rep(
    EXPORT,
    '''    """ONNX graph: pixel_values (B, 16, 3, 224, 224) float32 -> logits (B, 3). Softmax is done in the backend."""''',
    '''    """ONNX graph: pixel_values (B, 16, 3, 224, 224) float32 -> logits (B, classes). Softmax is done in the backend."""''',
)

# ── Cell 20: the bundle ──────────────────────────────────────────────────────

BUNDLE = "# Cell 20"
rep(
    BUNDLE,
    """        ev_conf += np.array(r["epoch_probs"][-1]).max(1).tolist()""",
    """        _p, _lab = np.array(r["epoch_probs"][-1]), np.array(r["labels"])
        ev_conf += _p[_lab != LABEL2ID[NORMAL_CLASS]].max(1).tolist()  # v5: real events only""",
)
rep(BUNDLE, "if ev_conf and ord_conf:\n", "if ev_conf:\n")
rep(
    BUNDLE,
    """    print(f"Uncertain threshold {UNCERTAIN_BELOW:.2f}: keeps 90% of real events, marks "
          f"{np.mean(np.array(ord_conf) < UNCERTAIN_BELOW):.0%} of ordinary same-camera footage as uncertain")""",
    """    print(f"Uncertain threshold {UNCERTAIN_BELOW:.2f}: keeps 90% of real events")""",
)
rep(
    BUNDLE,
    """"model": "Nigraan Tier-2 VideoMAE v4-merged (videomae-base-finetuned-kinetics, top 4 blocks fine-tuned)",""",
    """"model": "Nigraan Tier-2 VideoMAE v5-normal (videomae-base-finetuned-kinetics, top 4 blocks fine-tuned)",""",
)
rep(
    BUNDLE,
    """"output": "logits float32 (B, 3) -> softmax"},""",
    """"output": f"logits float32 (B, {len(CLASSES)}) -> softmax"},""",
)
rep(
    BUNDLE,
    """if os.path.exists(cv_summary_path):
    shutil.copy(cv_summary_path, BUNDLE)
""",
    """if os.path.exists(cv_summary_path):
    shutil.copy(cv_summary_path, BUNDLE)
if os.path.exists(os.path.join(FINAL_DIR, "heldout_normal.json")):
    shutil.copy(os.path.join(FINAL_DIR, "heldout_normal.json"), BUNDLE)
""",
)
rep(
    BUNDLE,
    '''"""Nigraan Tier-2 crime-type classifier: CPU inference with onnxruntime (VideoMAE v4-merged).''',
    '''"""Nigraan Tier-2 crime-type classifier: CPU inference with onnxruntime (VideoMAE v5-normal).''',
)
rep(
    BUNDLE,
    """"uncertain" = confidence below the configured value: the model was trained to give equal probabilities
on ordinary footage, so a low confidence means "nothing clearly criminal" -> show "possible incident".""",
    """label "Normal" = nothing criminal is happening. "uncertain" = confidence below the configured value: no class
stands out, so show no crime type.""",
)

# ── write, and check what was written ────────────────────────────────────────

json.dump(v5, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)

n_code = 0
for cell in v5["cells"]:
    if cell["cell_type"] != "code":
        continue
    lines = text_of(cell).splitlines()
    if any("pip install" in line and not line.lstrip().startswith(("!", "%")) for line in lines):
        continue  # the install cell is a shell cell
    ast.parse(chr(10).join(line for line in lines if not line.lstrip().startswith(("!", "%"))))
    n_code += 1
print(f"written {out}: {len(v5['cells'])} cells; {n_code} code cells parse")
