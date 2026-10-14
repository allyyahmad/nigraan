# Nigraan — Data Plan

**Status:** CURRENT — written 2026-09-14, before any dataset was downloaded or any model trained.
**Owner:** H · **Blocks:** tasks 5.1, 5.2, 5.3.
**Companion:** `EVAL_PLAN.md` defines how the resulting models are measured. This document defines what they are
trained on, under what licence, and how the data is divided.

---

## 0. What this document is for

Three jobs, and the third is the one that is usually skipped:

1. **Roles** — which dataset is used for what, and why its label structure supports that use.
2. **Licences and access** — recorded and *verified before use*, not assumed from a paper's reputation.
3. **Splits** — committed as manifests **before training**, so a disappointing result cannot be followed by a
   re-split.

§13 of `IDEA.md` settles the roles and the reasoning; this document is the operational register behind it.

> **Nothing here is verified yet.** Every row in §2 carries status `UNVERIFIED`. Task 5.1 is the legwork that
> fills them in, and **a dataset may not be downloaded, cut or trained on until its row says `VERIFIED` with a
> date and a person's initials.** A licence discovered to be non-commercial or redistribution-restricted after
> training is a result that has to be thrown away.

---

## 1. The label-structure problem

The single most consequential decision in this project's data strategy, restated because everything below
depends on it (`IDEA.md` §13.1, risk **R1**):

| Label kind | Datasets | What it can train |
|---|---|---|
| **Video-level** — one label for an entire untrimmed video | UCF-Crime, XD-Violence | Clip-level temporal models, on *trimmed segments* only |
| **Frame-level** — every frame annotated normal/anomalous | UBI-Fights, ShanghaiTech, NWPU Campus, CUHK Avenue | Frame-level screeners, and **the only valid evaluation sources** for frame-level claims |

**v1.0 of this project assigned UCF-Crime frame extracts to Tier-1 training. That was wrong** and `IDEA.md` v1.1
corrected it: a video-level label applied to every frame teaches the model that *this room* is violent, not that
*this motion* is. Risk R1 names it label noise; the scene-bias ablation (SC-10, `EVAL_PLAN.md` §5) is the
measurement that proves whether the correction worked.

**Binding rule: Tier-1 trains only on frame-level-annotated sources.** No exceptions, including "just to
bulk out the negatives".

---

## 2. Dataset register

Roles are from `IDEA.md` §13.2. **Licence and access columns are unverified and must be completed by task 5.1.**

### 2.1 Tier-1 — binary screener (frame-level sources only)

| Dataset | Role | Licence | Access | Status |
|---|---|---|---|---|
| **UBI-Fights** (~80 h, frame-level) | **Primary.** Clean positives *and* negatives from the same video and camera, so background cannot separate the classes | *(to verify)* | *(to verify)* | `UNVERIFIED` |
| **RWF-2000** | Balanced trimmed positives (1000/1000), real CCTV | *(to verify)* | *(to verify)* | `UNVERIFIED` |
| **RLVS** (Real Life Violence Situations, 1000/1000) | Source diversity; guards against single-corpus overfitting | *(to verify)* | *(to verify)* | `UNVERIFIED` |
| **ShanghaiTech Campus** — normal split | Labelled-normal fixed-camera campus negatives | *(to verify)* | *(to verify)* | `UNVERIFIED` |
| **NWPU Campus** — normal split | As above; closest free match to our deployment domain | *(to verify)* | *(to verify)* | `UNVERIFIED` |

### 2.2 Tier-2 — temporal classifier

| Dataset | Role | Licence | Access | Status |
|---|---|---|---|---|
| **UCF-Crime** — the 290 annotated videos, via Sultani et al. temporal annotations | Trimmed, correctly-labelled temporal examples. **See §4 — these videos are partitioned; Tier-2 trains on part of them only** | *(to verify)* | *(to verify)* | `UNVERIFIED` |
| **XD-Violence** — surveillance-like subset, **≤ 20 % of mix** | Context diversity. Capped because much of the corpus is movie footage, whose cinematic framing our CCTV will never exhibit | *(to verify)* | *(to verify)* | `UNVERIFIED` |

### 2.3 Evaluation sets

| Dataset | Role | Licence | Access | Status |
|---|---|---|---|---|
| **UCF-eval** (held-out partition, §4) | Test set **T1** | as UCF-Crime | as UCF-Crime | `UNVERIFIED` |
| **NWPU Campus / ShanghaiTech** held-out | Test set **T2** — deployment proxy, and the number FR-M03-14 names | *(to verify)* | *(to verify)* | `UNVERIFIED` |
| **Own staged set** | Test set **T3** — see §5 | Ours | n/a | Not yet recorded |
| **CRxK (2025)** | *Bonus only.* Multi-view re-enacted CCTV crimes | *(to verify)* | **Access unconfirmed** | `UNVERIFIED` |

> **CRxK is never a dependency (risk R10).** It is used if it arrives and ignored if it does not. No milestone,
> exit criterion or claim may rest on it.

### 2.4 Supporting models

| Dataset | Role | Licence | Access | Status |
|---|---|---|---|---|
| **DarkFace** (6,000 real low-light images, person/face boxes) | YOLO low-light fine-tune. Replaces ExDark, which is still images of cats, cars and bicycles and cannot support a person detector | *(to verify)* | *(to verify)* | `UNVERIFIED` |
| **Roboflow weapon-detection-cctv v3** | Weapon sub-detector (FR-M03-09/10) | *(to verify)* | *(to verify)* | `UNVERIFIED` |
| **ACF** | Weapon sub-detector | *(to verify)* | *(to verify)* | `UNVERIFIED` |
| **Sohas** | Weapon sub-detector — adds CCTV-context imagery to two datasets that skew close-range and high-resolution | *(to verify)* | *(to verify)* | `UNVERIFIED` |
| **MSMT17** | Re-ID benchmark. 15 cameras, multi-time including night, indoor and outdoor | *(to verify)* | *(to verify)* | `UNVERIFIED` |
| **Own recorded pairs** (~50 cross-camera) | Re-ID benchmark in our own conditions | Ours | n/a | Not yet recorded |

**Market-1501 is deliberately not used** for Re-ID: it is daytime and high-resolution and tells us nothing about
our conditions.

### 2.5 Excluded

| Dataset | Reason |
|---|---|
| **DukeMTMC-reID** | **Excluded on ethical grounds** — withdrawn by its authors over consent concerns. Recorded explicitly because it is consistent with the project's no-biometrics position (`IDEA.md` §122, `SCOPE_v2.md` §496). |
| **ExDark** | Unfit for purpose: still images of cats, cars and bicycles; cannot train a person detector. |
| **UCF-Crime / XD-Violence frame extracts for Tier-1** | Video-level labels. See §1. |

---

## 3. Licence verification procedure (task 5.1)

For each row above, before any download:

1. **Locate the licence**, from the dataset's own page or its paper — not from a mirror, a Kaggle re-upload or a
   blog. Re-uploads routinely drop or alter terms.
2. **Record**: licence name, URL, retrieval date, and whether it permits (a) research use, (b) modification and
   derivative works, (c) redistribution. A dataset that forbids derivatives may still permit training; one that
   forbids research use is unusable.
3. **Record access**: direct download, form/email request, or institutional agreement — and the **date requested**
   for anything gated. Gated sets take weeks; that is why 5.1 starts before compute is booked.
4. **Note any attribution obligation**, and carry it into the report and the viva slides.
5. Set the row to `VERIFIED — <date> — <initials>`.

**If a licence cannot be established, the dataset is not used.** "It is widely used in the literature" is not a
licence, and a final-year project that redistributes restricted data has a problem no accuracy number fixes.

---

## 4. Splits, committed before training

Splitting discipline is scene-aware (`IDEA.md` §13.3, `EVAL_PLAN.md` §3): frames or clips from the same source
video — and, where identifiable, the same physical scene — never appear on both sides.

Operationally: **split at video id, never at frame or clip level**; where a corpus has multiple videos from one
fixed camera or location, group by camera/scene and split whole groups; where scene identity is unknown, treat
the source video as the scene and record that the grouping is conservative-by-assumption.

### 4.1 The UCF-Crime partition — the one that needs care

`IDEA.md` §13.2 assigns Tier-2's training clips to "UCF-Crime **test-split** segments", because the 290 test
videos are the only ones carrying the frame-level temporal annotations that trimming requires. SC-1 then reports
test set **T1** on "the UCF-Crime test split". **Those are the same 290 videos**, and training and evaluating on
them as written would inflate T1 by an unknown margin and break comparability with published baselines.

No caveat about this exists in `IDEA.md`, `SCOPE_v2.md` or `SRS_v2.md`. It is resolved here and in
`EVAL_PLAN.md` §2.1:

- The 290 annotated videos are partitioned **once**, scene-aware, into **UCF-train (≈70 %)** and **UCF-eval
  (≈30 %)**, stratified by class so every class appears in both.
- **Tier-2 trains on UCF-train only. Nothing is ever trained on UCF-eval.**
- Reports say **"UCF-Crime held-out (UCF-eval)"**, never "UCF-Crime test split", so no reader mistakes it for the
  full published benchmark.

### 4.2 Manifests

Each split is committed as a plain-text manifest of source video ids under `docs/splits/`, **before** the first
training run:

| Manifest | Contents |
|---|---|
| `ucf-train.txt` / `ucf-eval.txt` | The §4.1 partition |
| `tier1-train.txt` / `tier1-val.txt` | UBI-Fights, RWF-2000, RLVS, campus negatives |
| `proxy-eval.txt` | NWPU / ShanghaiTech held-out (test set T2) |
| `staged.txt` | Own staged set (T3), with per-clip ground truth |

Each manifest carries a header: the date, the tool and seed that produced it, and the grouping rule applied.

> **Re-splitting after seeing results is an amendment**, recorded in `EVAL_PLAN.md` §8 with whether results had
> already been seen. The manifests exist precisely so that this is visible rather than deniable.

---

## 5. Self-collection protocol (the staged set)

~30–40 staged incidents, ~2 h of normal footage, ~50 cross-camera person pairs. Roughly one afternoon with three
team members and a campus.

### 5.1 What makes it an evaluation set rather than a demo reel

- **Ground truth annotated before any model sees the footage** — start/end timestamp and class — by someone who
  is not tuning the model that day.
- **Vary actors and camera positions across takes.** Four fights in one corridor measure a corridor.
- **Record normal footage in the same sessions, same cameras, same lighting.** Otherwise the model separates
  positive from negative on capture conditions and scores beautifully for the wrong reason — the same failure
  mode the scene-bias ablation exists to catch.
- **Vary time of day**, including at least one genuinely dark session: SC-4 claims a low-light improvement on
  *real* dark footage, not synthetically darkened frames.

### 5.2 Consent and who appears

- **Only team members and explicitly consenting volunteers appear.** No bystanders, no passers-by, no footage
  recorded where uninvolved people are in frame.
- **Written consent before recording**, covering: use in an academic project, retention period, that clips may be
  shown in a university presentation, and the right to withdraw and have footage deleted.
- **Withdrawal is honoured by deleting the source footage and every derived clip, and by re-cutting the
  manifest.** A consent that cannot be withdrawn in practice is not consent.
- Society cameras are used only under the signed NOC (`SCOPE_v2.md` §842, `SRS_v2.md` §1476). The template lives
  in `PILOT_PLAN.md` (task 7.5).

### 5.3 Handling

- Stored **on the premises**, alongside the rest of the estate's data. No upload to cloud training services,
  which is the project's standing position and not a data-plan-specific rule.
- Staged footage is **training and evaluation data, not evidence**, and is kept outside the evidence buckets so
  the retention sweep (FR-M05-04b) neither manages nor deletes it.
- Faces in staged footage are **not** blurred for training use: the action classifier does not learn from faces,
  but blurring the training set and not the deployment stream would introduce a train/serve mismatch. Any staged
  footage that appears in a **report or presentation** is blurred using the deployed blurrer (M05), which is
  already proven to remove faces end to end.

---

## 6. Active-learning data (task 5.11)

The export (FR-M10-09) packages three label sources: operator dismissals with reasons (negatives), operator-
reported missed detections (positives), and guard outcomes (ground truth from the field).

Two constraints are data-plan constraints and are repeated here because they are easy to violate later:

- **The export uses the blurred public copies, never the retained unblurred originals** (FR-M10-09a). A nightly
  job reading originals would accumulate an unblurred archive outliving the 30-day policy on originals, with
  nothing scheduled to delete it and no audit trail over it.
- **Bounded retention, default 180 days, with automatic cleanup**, and its total size reported on the M13 status
  page (FR-M10-09b).

Retraining on exported data is subject to the same splitting discipline as everything else: field data from a
camera that appears in an evaluation set does not enter training for a model evaluated on that set.

---

## 7. Definition of done (task 5.1)

- [ ] Every row in §2 reads `VERIFIED — <date> — <initials>`, or the dataset is struck from the plan.
- [ ] Every gated dataset has a request date recorded, and a chase date if unanswered.
- [ ] Attribution obligations collected into one list for the report and slides.
- [ ] The §4.1 UCF partition exists as `ucf-train.txt` / `ucf-eval.txt`.
- [ ] All manifests in §4.2 committed, each with its header.
- [ ] Consent forms signed for everyone appearing in the staged set.
- [ ] Storage footprint measured and recorded — the register is also a capacity plan.

---

## 8. Amendments

| # | Date | Change |
|---|---|---|
| 1 | 2026-09-14 | Initial version, written before any download or training. |
| 2 | 2026-09-14 | **§4.1 added** — UCF-Crime train/eval partition, resolving the overlap between `IDEA.md` §13.2's Tier-2 training source and SC-1's T1 test set. Deviation from `IDEA.md` §13.2 as written. |

---

## 9. Sources

- `IDEA.md` §13 (label-structure problem, dataset stack, splitting discipline, validating experiments), §14 (SC-4)
- `SCOPE_v2.md` §24 row 9 (this document's mandate), §496 (ethical exclusion), risk R1, R10
- `SRS_v2.md` FR-M03-09/10, FR-M10-09/09a/09b, Ch. 9
- `EVAL_PLAN.md` §2.1 (the same partition, from the evaluation side), §3, §5
