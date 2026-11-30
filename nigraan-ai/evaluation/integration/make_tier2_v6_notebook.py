"""Build the Tier-2 v6 training notebook (held-out split and the review's fixes) from v5.

    python evaluation/integration/make_tier2_v6_notebook.py      # from nigraan-ai/

Cells are found by their heading rather than by position, and every replacement must find
its text exactly once, so a change in v5 fails here instead of producing a notebook that
silently trains something else. v5 itself is not modified.
"""

from __future__ import annotations

import ast
import copy
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "notebooks" / "nigraan-tier2-training-v5-normal.ipynb"
OUTPUT = ROOT / "notebooks" / "nigraan-tier2-training-v6.ipynb"

HEADER = """# Nigraan Tier-2 — VideoMAE training v6: a clean test set, and fewer crimes called Normal

| Change from v5 | Review item |
|---|---|
| **UCF-eval (about 30 % of the annotated videos) is never trained on**, in CV or the final model (Cell 7c). Same split as Tier-1 v4 | 2.1 |
| **The test is reported as deployed: 1 window**, beside 5, and for the INT8 export (Cells 14c, 19b) | 2.4 |
| Training windows favour the **start of each event** | 4.3 |
| An extra penalty for calling a **crime Normal** | 4.3 |
| **Hard negatives just before events** (8 to 30 s), from the same cameras | 4.4 |
| Training augmentation for **compression, low resolution, blur, low light and dropped frames** | 4.5 |

**Run Tier-1 v4 first** and attach its `ucf_split.csv` (or let this notebook draw the same one and
check that the printed fingerprint matches). Same inputs as v5, GPU on, internet on, **Save & Run All**.
Outputs go to new folders (`tier2_cv_v6`, `tier2_videomae_final_v6`); download
`tier2_backend_full.zip` (Cell 20) and **keep the current `models/tier2/`** until the two are compared.

**Reading the result.** v6 trains on about 70 % of the events v5 had, and is tested on videos v5
trained on, so v5 cannot be scored fairly on them. The v6 number is lower in evidence than it looks:
UCF-eval is small (about 16 shooting events), so report the counts beside every percentage.

---
"""

SETTINGS = """TRAIN_FINAL = True     # after CV, train one model on ALL UCF-train events for deployment/export

# --- v6: the review's fixes (set a value to 0 to switch that one off, for an ablation) ----------
START_BIAS               = 0.35   # this share of event windows starts within START_BIAS_FRAMES of the onset
START_BIAS_FRAMES        = 8      # 1 s at 8 fps
CRIME_TO_NORMAL_PENALTY  = 0.3    # extra loss on the probability of "Normal" for a crime window
PRE_EVENT_NORMALS        = 2      # same-camera Normal windows per video taken shortly before an event
PRE_EVENT_MAX_SEC        = 30     # ... ending no further than this before it (NORMAL_GAP_SEC is the nearest)
AUG_JPEG, AUG_LOW_RES, AUG_BLUR, AUG_LOW_LIGHT, AUG_DROP = 0.40, 0.30, 0.15, 0.15, 0.20"""

SPLIT_CELL = """# Cell 7c — v6: the held-out split (EVAL_PLAN 2.1). UCF-eval events leave training and CV here.
_frozen = glob.glob(os.path.join(INPUT_ROOT, "**", "ucf_split.csv"), recursive=True)
SPLIT = load_or_make_split(ANNOTATION_CSV, _frozen[0] if _frozen else None,
                           os.path.join(WORK_DIR, "ucf_split.csv"))
SPLIT_FINGERPRINT = fingerprint({v: s for v, s in SPLIT.items() if s == "eval"})
# Safe to run twice: this cell takes the eval events out of `segs`, so put them back first.
if "segs_eval" in globals():
    segs = pd.concat([segs, segs_eval]).drop_duplicates("clip_id").reset_index(drop=True)
_side = segs["video_id"].map(lambda v: SPLIT[video_key(v)])
assert (_side == "eval").any() and (_side == "train").any(), (
    f"`segs` holds only one side of the split ({_side.value_counts().to_dict()}). "
    "Re-run Cells 7 and 7b to rebuild it (cached, quick), then run this cell.")
segs_eval = segs[_side == "eval"].reset_index(drop=True)
segs = segs[_side == "train"].reset_index(drop=True)
assert not set(segs.video_id) & set(segs_eval.video_id), "a video is on both sides"
print(f"\\nUCF-train (trains and is cross-validated): {len(segs)} events from {segs.video_id.nunique()} videos")
print(f"UCF-eval  (never trained on)             : {len(segs_eval)} events from {segs_eval.video_id.nunique()} videos")
print(pd.crosstab(pd.concat([segs, segs_eval])["label"],
                  ["train"] * len(segs) + ["eval"] * len(segs_eval)))"""

DEGRADE = '''def degrade_clip(arr01):
    """v6: make a training clip look like a poor camera. Each effect is applied to the whole clip.

    arr01 is (T, H, W, 3) float in [0, 1]; the same comes back."""
    clip = (arr01 * 255).round().astype(np.uint8)
    T, H, W = clip.shape[:3]
    if random.random() < AUG_LOW_RES:
        s = random.uniform(0.35, 0.7)
        small = (max(32, int(W * s)), max(32, int(H * s)))
        clip = np.stack([cv2.resize(cv2.resize(f, small, interpolation=cv2.INTER_AREA), (W, H),
                                    interpolation=cv2.INTER_LINEAR) for f in clip])
    if random.random() < AUG_LOW_LIGHT:
        gamma, noise = random.uniform(1.5, 2.5), random.uniform(2.0, 8.0)
        dark = 255.0 * (clip / 255.0) ** gamma
        clip = np.clip(dark + np.random.randn(*dark.shape) * noise, 0, 255).astype(np.uint8)
    if random.random() < AUG_BLUR:
        k = random.choice([3, 5, 7])
        kernel = np.zeros((k, k), np.float32)
        kernel[k // 2, :] = 1.0 / k
        if random.random() < 0.5:
            kernel = kernel.T
        clip = np.stack([cv2.filter2D(f, -1, kernel) for f in clip])
    if random.random() < AUG_JPEG:
        q = random.randint(20, 60)
        clip = np.stack([cv2.imdecode(cv2.imencode(".jpg", f, [cv2.IMWRITE_JPEG_QUALITY, q])[1],
                                      cv2.IMREAD_COLOR) for f in clip])
    if random.random() < AUG_DROP:                      # a dropped frame shows as a repeat of the last one
        for j in sorted(random.sample(range(1, T), random.randint(1, max(1, T // 4)))):
            clip[j] = clip[j - 1]
    return clip.astype(np.float32) / 255.0


def make_clip(imgs, box, train):'''

TEST_CELL = """# Cell 14c — v6: THE TEST. The final model on UCF-eval, events nothing was trained or tuned on.
#
# 1 window is what the backend does (here the window at the event's start, close to when Tier-1
# escalates); 5 windows is how v5 was cross-validated. Report both, with the counts.
def eval_report(probs, labels, title):
    y = np.array([LABEL2ID[l] for l in labels])
    pred, conf = probs.argmax(1), probs.max(1)
    nid = LABEL2ID[NORMAL_CLASS]
    crime_ids = [LABEL2ID[c] for c in CLASSES if c != NORMAL_CLASS]
    forced = np.array(crime_ids)[probs[:, crime_ids].argmax(1)]
    out = {"events": int(len(y)),
           "accuracy": float((pred == y).mean()),
           "crime_only_accuracy": float((forced == y).mean()),
           "crime_only_f1_macro": float(f1_score(y, forced, average="macro", labels=crime_ids, zero_division=0)),
           "lost_to_normal": float((pred == nid).mean()),
           "right_and_alert": float(((pred == y) & (conf >= ALERT_CONF)).mean()),
           "per_class": {}}
    print(f"\\n=== {title}: {len(y)} events ===")
    print(f"   right class {out['accuracy']:.1%} | called Normal {out['lost_to_normal']:.1%} | "
          f"right and >= {ALERT_CONF:.2f}: {out['right_and_alert']:.1%}")
    print(f"   crimes only (a crime forced): accuracy {out['crime_only_accuracy']:.3f}, "
          f"macro-F1 {out['crime_only_f1_macro']:.3f}")
    for c in crime_ids:
        m = y == c
        if m.any():
            row = {"events": int(m.sum()), "right": int((pred[m] == c).sum()), "called_normal": int((pred[m] == nid).sum())}
            out["per_class"][CLASSES[c]] = row
            print(f"   {CLASSES[c]:14s} right {row['right']:3d} of {row['events']:3d}, called Normal {row['called_normal']}")
    return out

if os.path.exists(os.path.join(FINAL_DIR, "config.json")):
    assert not set(segs_eval.video_id) & (set(segs.video_id) | set(normals.video_id))
    _model = VideoMAEForVideoClassification.from_pretrained(FINAL_DIR).float().to(device).eval()
    T1 = {"split_fingerprint": SPLIT_FINGERPRINT}
    for _n in (1, 5):
        T1[f"windows_{_n}"] = eval_report(predict_segments(_model, segs_eval, eval_windows=_n), segs_eval["label"],
                                          f"UCF-eval, {_n} window(s) per event")
    del _model
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    with open(os.path.join(FINAL_DIR, "t1_eval.json"), "w") as f:
        json.dump(T1, f, indent=2)
else:
    print("No final model yet - run Cell 14 first.")"""

INT8_CELL = """# Cell 19b — v6: the exported FP32 and INT8 models on UCF-eval, 1 window: what the edge box would answer
_ds = WindowDataset(segs_eval, train=False, eval_windows=1)
X_eval = torch.stack([_ds[k]["pixel_values"] for k in range(len(_ds))])
_labels = [segs_eval["label"].iloc[i] for i, _ in _ds.items]
_t1_path = os.path.join(FINAL_DIR, "t1_eval.json")
T1 = json.load(open(_t1_path)) if os.path.exists(_t1_path) else {"split_fingerprint": SPLIT_FINGERPRINT}
for _name, _path in (("onnx_fp32", FP32_ONNX), ("onnx_int8", INT8_ONNX)):
    _p, _ = ort_probs(_path, X_eval)
    T1[_name + "_1_window"] = eval_report(_p, _labels, f"UCF-eval, {_name}, 1 window")
with open(_t1_path, "w") as f:
    json.dump(T1, f, indent=2)"""


def text_of(cell: dict) -> str:
    source = cell["source"]
    return source if isinstance(source, str) else "".join(source)


def code_cell(source: str) -> dict:
    return {
        "cell_type": "code",
        "metadata": {},
        "source": source,
        "outputs": [],
        "execution_count": None,
    }


def module_source(path: str) -> str:
    text = (ROOT / path).read_text(encoding="utf-8")
    lines = [line for line in text.splitlines() if not line.startswith("from __future__")]
    return f"# {path} (shared with Tier-1 v4 and the tests)\n" + "\n".join(lines).strip()


def build() -> dict:
    notebook = copy.deepcopy(json.loads(SOURCE.read_text(encoding="utf-8")))
    cells = notebook["cells"]
    for cell in cells:
        if cell["cell_type"] == "code":
            cell["outputs"], cell["execution_count"] = [], None

    def find(heading: str) -> int:
        hits = [i for i, c in enumerate(cells) if text_of(c).lstrip().startswith(heading)]
        if len(hits) != 1:
            raise ValueError(f"{heading!r} matches cells {hits}, expected exactly one")
        return hits[0]

    def rep(heading: str, old: str, new: str) -> None:
        i = find(heading)
        source = text_of(cells[i])
        if source.count(old) != 1:
            raise ValueError(
                f"{heading!r}: expected {old!r} exactly once, found {source.count(old)}"
            )
        cells[i]["source"] = source.replace(old, new)

    cells[find("# Nigraan Tier-2")]["source"] = HEADER

    config = "# Cell 3 — config"
    rep(
        config,
        "TRAIN_FINAL = True     # after CV, train one model on ALL events for deployment/export",
        SETTINGS,
    )
    rep(config, '"tier2_cv_v5_normal"', '"tier2_cv_v6"')
    rep(config, '"tier2_videomae_final_v5_normal"', '"tier2_videomae_final_v6"')
    rep(config, '"segment_manifest_v5_normal.csv"', '"segment_manifest_v6.csv"')

    ordinary = "# Cell 8b"
    rep(
        ordinary,
        "    picks = [cands[i] for i in sorted(set(np.linspace(0, len(cands) - 1, NORMAL_PER_VIDEO)"
        ".round().astype(int)))]",
        "    picks = [cands[i] for i in sorted(set(np.linspace(0, len(cands) - 1, NORMAL_PER_VIDEO)"
        ".round().astype(int)))]\n"
        "    # v6: the quiet seconds just before an event are the hardest Normal footage there is\n"
        "    before = [(min(a - (s + WINDOW_SEC) for a, _ in spans if a >= s + WINDOW_SEC), s) for s in cands\n"
        "              if any(NORMAL_GAP_SEC <= a - (s + WINDOW_SEC) <= PRE_EVENT_MAX_SEC for a, _ in spans)]\n"
        "    picks += [s for _, s in sorted(before) if s not in picks][:PRE_EVENT_NORMALS]",
    )
    rep(ordinary, '"_ordinary_v5"', '"_ordinary_v6"')

    dataset = "# Cell 9 — PyTorch Dataset"
    rep(dataset, "def make_clip(imgs, box, train):", DEGRADE)
    rep(
        dataset,
        "    arr = np.stack(out)\n    if train:\n",
        "    arr = np.stack(out)\n    if train:\n        arr = degrade_clip(arr)\n",
    )
    rep(
        dataset,
        "def __init__(self, seg_df, train, frozen=False):",
        "def __init__(self, seg_df, train, frozen=False, eval_windows=None):",
    )
    rep(
        dataset,
        "else EVAL_WINDOWS_PER_SEGMENT)]",
        "else (eval_windows or EVAL_WINDOWS_PER_SEGMENT))]",
    )
    rep(
        dataset,
        "        if start is None:\n"
        "            start = random.randint(0, max(0, n - WINDOW_FRAMES))\n",
        "        if start is None:\n"
        "            latest = max(0, n - WINDOW_FRAMES)\n"
        "            if self.labels[i] != LABEL2ID[NORMAL_CLASS] and random.random() < START_BIAS:\n"
        "                start = random.randint(0, min(latest, START_BIAS_FRAMES))   # the onset\n"
        "            else:\n"
        "                start = random.randint(0, latest)\n",
    )

    train = "# Cell 11 — training"
    rep(
        train,
        "def predict_segments(model, seg_df, batch_size=8, frozen=False):",
        "def predict_segments(model, seg_df, batch_size=8, frozen=False, eval_windows=None):",
    )
    rep(
        train,
        "ds = WindowDataset(seg_df, train=False, frozen=frozen)",
        "ds = WindowDataset(seg_df, train=False, frozen=frozen, eval_windows=eval_windows)",
    )
    rep(
        train,
        "                loss = loss + criterion(logits[~is_ord].float(), y[~is_ord]) * (~is_ord).float().mean()\n",
        "                loss = loss + criterion(logits[~is_ord].float(), y[~is_ord]) * (~is_ord).float().mean()\n"
        "            # v6: a missed crime is worse than the wrong crime name\n"
        "            crime = (y >= 0) & (y != LABEL2ID[NORMAL_CLASS])\n"
        "            if CRIME_TO_NORMAL_PENALTY > 0 and crime.any():\n"
        "                p_normal = torch.softmax(logits[crime].float(), -1)[:, LABEL2ID[NORMAL_CLASS]]\n"
        "                missed = -torch.log1p(-p_normal.clamp(max=1 - 1e-4))\n"
        "                loss = loss + CRIME_TO_NORMAL_PENALTY * missed.mean() * crime.float().mean()\n",
    )

    rep(
        "# Cell 13",
        "(v4-merged, same events: 0.694 and 0.668)",
        "(v5 on all 288: 0.698 and 0.680; UCF-train only here, so not comparable)",
    )
    rep(
        "# Cell 14 — train",
        "Training the final model on all events...",
        "Training the final model on all UCF-train events...",
    )

    export = "# Cell 20 — BACKEND BUNDLE"
    rep(
        export,
        '"model": "Nigraan Tier-2 VideoMAE v5-normal (',
        '"model": "Nigraan Tier-2 VideoMAE v6 (',
    )
    rep(
        export,
        'if os.path.exists(os.path.join(FINAL_DIR, "heldout_normal.json")):\n'
        '    shutil.copy(os.path.join(FINAL_DIR, "heldout_normal.json"), BUNDLE)\n',
        'for _f in (os.path.join(FINAL_DIR, "heldout_normal.json"), os.path.join(FINAL_DIR, "t1_eval.json"),\n'
        '           os.path.join(WORK_DIR, "ucf_split.csv")):\n'
        "    if os.path.exists(_f):\n"
        "        shutil.copy(_f, BUNDLE)\n",
    )

    # Insertions, from the bottom up so the earlier positions stay valid.
    for heading, new in (
        ("# Cell 19 — EXPORT", [code_cell(INT8_CELL)]),
        ("# Cell 14b", [code_cell(TEST_CELL)]),
        ("# Cell 7b", [code_cell(module_source("training/ucf_split.py")), code_cell(SPLIT_CELL)]),
    ):
        at = find(heading) + 1
        cells[at:at] = new

    for n, cell in enumerate(cells):
        cell["id"] = f"cell-{n:02d}"
        if cell["cell_type"] == "code":
            python = "\n".join(
                line for line in text_of(cell).splitlines() if not line.lstrip().startswith("!")
            )
            ast.parse(python)
    notebook["nbformat"], notebook["nbformat_minor"] = 4, 5
    return notebook


def main() -> None:
    notebook = build()
    OUTPUT.write_text(json.dumps(notebook, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUTPUT.relative_to(ROOT)}: {len(notebook['cells'])} cells")


if __name__ == "__main__":
    main()
