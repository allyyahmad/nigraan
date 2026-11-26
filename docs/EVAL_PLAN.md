# Nigraan — Evaluation Plan

**Status:** CURRENT — written 2026-09-14, **before any model was trained**.
**Owner:** H · **Blocks:** tasks 5.6, 5.7, 5.8, 5.12 and SC-1, SC-4.
**Source of authority:** SRS_v2 Chapter 9 defines the matching rule and the success criteria. This document
makes them *operational* — it resolves what the one-sentence rule leaves open, and specifies the procedures
SC-1, SC-9 and SC-10 are measured by.

---

## 0. Why this exists, and why it is dated

An evaluation protocol chosen after the numbers are visible is not a protocol. Every decision below — the
matching tolerance, what counts as an alert, which videos are held out, how a tie is broken — changes the
headline figure, and each one has a defensible choice and a flattering one. Fixing them in advance is the only
thing that makes SC-1 falsifiable rather than decorative.

This file is therefore **pre-registered**: it is written and committed before task 5.2 trains anything.

> **Amendment rule.** Any change to this document after the first training run **SHALL** be recorded in §8 with
> its date, the reason, and whether results had already been seen. A protocol amended in the light of results is
> not disqualifying — hiding that it was amended is. This applies even to changes that look purely clarifying.

---

## 1. The event-level matching rule, operationalised

SRS §9.1 states the rule:

> A predicted event is a **true positive** if its time interval overlaps a ground-truth event of the same class
> within a **±5-second tolerance**, matched **one-to-one**, greedily by start time.

That sentence is correct and incomplete. The following resolve it.

### 1.1 What a predicted event is

**Not a frame, and not an incident row.** The unit is the **aggregated run** that FR-M03-05's sliding-window
K-of-N aggregator emits: the interval from the first frame in the satisfying window to the last frame before the
run decays. One run is one predicted event, carrying one class and one confidence.

This matters because the same underlying occurrence produces hundreds of Tier-2 frame hits. Counting frames
would report a number that has no operational meaning — an operator sees one alert, not three hundred.

For evaluation the aggregator is run over recorded footage in the same configuration as deployment. **The K, N
and decay values used SHALL be recorded alongside every result**; changing them changes the event count and
therefore every metric here.

### 1.2 Interval overlap, precisely

Let a prediction be `[p₀, p₁]` and a ground-truth event `[g₀, g₁]`, in seconds on the source video's timeline.

They **match** when, with tolerance `τ = 5 s`:

```
p₀ ≤ g₁ + τ   and   g₀ ≤ p₁ + τ
```

That is: the intervals overlap after each is dilated by `τ` at both ends. A prediction entirely inside a
ground-truth interval matches. A prediction that ends 4 s before the event starts matches. One that ends 6 s
before does not.

**Zero-length predictions are legal** (`p₀ = p₁`) and match by the same rule — a single-window run is still an
event the operator would have seen.

### 1.3 Class agreement, and the UNCLASSIFIED case

A match requires the **same class**. Only the four learned classes participate in SC-1: **Fighting, Assault,
Robbery, Shooting** (BDR-002/003).

Three classes are **excluded from every accuracy metric in this document**, and the exclusion is not a
convenience:

| Excluded | Why |
|---|---|
| `Intrusion` | Raised by the deterministic zone rule, not a model. Scoring a rule's output as model accuracy would inflate SC-1 with a number no classifier earned. |
| `CAMERA_OFFLINE` | A system health event. There is no ground truth for it in any dataset. |
| `UNCLASSIFIED` | Tier-2 declining to name a class (FR-M03-17). See below. |

**`UNCLASSIFIED` predictions are counted as false positives and do not match anything** — but they **SHALL** also
be reported separately as a *detected-but-unnamed* count per test set. The reasoning: the operator did get an
alert at the right moment, so suppressing that fact would understate the system; but the classifier did not do
the job SC-1 measures, so counting it as a true positive would overstate it. Reporting both numbers lets a reader
compute either interpretation. The headline F1 uses the strict one.

### 1.4 The greedy assignment

1. Collect all predictions across the test set. Sort ascending by `p₀`; break ties by descending confidence, then
   by source video id, so the ordering is **total and reproducible** — an unstable sort here silently changes
   results between runs.
2. For each prediction in order, consider unmatched ground-truth events of the same class that satisfy §1.2.
   Take the one with the smallest `g₀`; break ties by smallest `g₁`.
3. Match them. Both are now consumed and unavailable to any later pairing.
4. After the sweep: unmatched predictions are **false positives**; unmatched ground-truth events are **false
   negatives**.

Greedy-by-start is not optimal — a maximum-bipartite matching would score slightly higher. It is chosen because
it is deterministic, trivially auditable, and the one the SRS already committed to. **We do not switch to
optimal matching to improve a number.**

### 1.5 What is computed

Per class `c`: precision `TPc / (TPc + FPc)`, recall `TPc / (TPc + FNc)`, `F1c` their harmonic mean.

The headline is the **weighted average F1**, weighted by **ground-truth event count** per class — not by
prediction count, which a model could inflate by predicting more.

Classes with **zero ground-truth events** in a given test set are **omitted from that set's weighted average** and
reported as `n/a`, never as `F1 = 0`. A class that cannot appear cannot be failed.

Frame-level accuracy MAY be reported as supplementary. It **SHALL NOT** be the headline (FR-M10-05), and any
figure quoted outside this protocol must say which rule produced it.

---

## 2. The three test sets

SC-1 requires the per-class breakdown on three held-out sets (FR-M10-04). They answer different questions and a
single averaged number across them would hide exactly what they exist to expose.

| # | Set | Question it answers |
|---|---|---|
| **T1** | UCF-Crime held-out portion (see §2.1) | Does it work on the corpus the field benchmarks on? Comparable to published baselines (0.55–0.80 weighted F1; Sultani 2018, Karim WACV 2024). |
| **T2** | Campus deployment proxy — NWPU Campus / ShanghaiTech held-out | Does it work on *fixed-camera campus surveillance*, which is our actual domain? **This is the number that predicts deployment**, and FR-M03-14 names it specifically. |
| **T3** | Own staged set | Does it work on our cameras, our mounting heights, our lighting, our people? The only set drawn from the deployment environment. |

**A gap between T1 and T2 is a finding, not a failure**, and is expected: T1 is heterogeneous web-sourced video,
T2 is fixed-camera. It is reported and discussed rather than averaged away.

### 2.1 A leakage hazard that must be resolved before 5.3

**`IDEA.md` §13.2 assigns Tier-2's training data as "UCF-Crime test-split segments cut using the Sultani et al.
temporal annotations", and SC-1 reports T1 on "the UCF-Crime test split". Those are the same 290 videos.**
Training and evaluating on them as written would inflate T1 by an unknown margin and invalidate the comparison to
published baselines.

The cause is benign: the 290 *test* videos are the only ones carrying frame-level temporal annotations, so they
are the only UCF-Crime source from which trimmed clips can be cut. The fix is to stop treating "the test split"
as one pool.

**Resolution, binding on task 5.3:**

- The 290 annotated videos are partitioned **once**, scene-aware per §3, into **UCF-train (≈70 %)** and
  **UCF-eval (≈30 %)**, stratified by class so every class appears in both.
- Tier-2 trains on clips cut from **UCF-train only**.
- **T1 is UCF-eval, and nothing is ever trained on it.**
- The partition is committed as a manifest of video ids in `DATA_PLAN.md` **before** training, so it cannot be
  redrawn after a disappointing result.
- Reports naming T1 **SHALL** say "UCF-Crime held-out (UCF-eval)", never "UCF-Crime test split", so no reader
  mistakes it for the full published benchmark split.

This is a deviation from `IDEA.md` §13.2 as written and is recorded as such in §8.

### 2.2 The staged set (T3)

~30–40 staged incidents plus ~2 h of normal footage, recorded by the team. Requirements that make it an
evaluation set rather than a demo reel:

- **Ground truth is annotated before any model sees the footage**, by start/end timestamp and class, by a person
  who is not tuning the model that day.
- **Both actors and camera positions are varied** across takes. Four fights in one corridor measure a corridor.
- **Normal footage is recorded in the same sessions, same cameras, same lighting** — otherwise the model can
  separate positive from negative on capture conditions alone.
- Consent and the recording protocol are governed by `DATA_PLAN.md`. Nobody outside the team appears in it.

T3 is small, so its confidence intervals are wide. **It is reported with its event counts beside every figure**,
so a reader can see that a per-class F1 rests on eight events and weigh it accordingly.

---

## 3. Splitting discipline

**All splits are scene-aware** (IDEA §13.3): frames or clips from the same source video — and, where
identifiable, the same physical scene — never appear on both sides of a split.

Operationally:

- Split at **video id**, never at frame or clip level. A random frame split puts near-identical adjacent frames
  in train and test and inflates everything.
- Where a corpus has multiple videos from one fixed camera or location (ShanghaiTech, NWPU), **group by
  camera/scene** and split whole groups.
- Where scene identity is unknown, treat the **source video as the scene** and record that the grouping is
  conservative-by-assumption.
- The concrete split — every video id on each side — is recorded in `DATA_PLAN.md` and committed **before**
  training. Re-splitting after seeing results is an amendment under §0.

---

## 4. False-alarm methodology (SC-9, FR-M10-06)

> **SC-9:** ≤ 2 unverified alerts per camera per 8-hour shift on normal footage.

### 4.1 What counts as an alert

**One aggregated run that would have created an incident** — the same unit as §1.1, at the same point in the
pipeline. Explicitly **not**: frames passing the gatekeeper, Tier-2 invocations, or zone-rule events.

Zone-rule `Intrusion` and `CAMERA_OFFLINE` are **excluded**: SC-9 measures the learned detector's noise, and a
correct intrusion alert on an armed zone is not a false alarm. They are reported as a separate line so the
operator-facing total is still visible.

### 4.2 "Unverified"

In shadow mode no incident is created and no operator is asked, so *every* shadow alert is unverified by
construction. For SC-9 the term therefore means: **an alert raised on footage whose ground truth is normal**.
On a labelled-normal corpus every alert is one of these.

### 4.3 Normalisation

Rate `= alerts ÷ camera-hours-observed × 8`.

**Camera-hours are measured, not assumed.** A camera that was offline for three hours contributes five, not
eight. The pipeline already records per-camera uptime and coverage gaps; the shadow report reads those rather
than wall-clock, or an outage would read as a quiet shift and flatter the number.

Reported **per camera** as well as estate-wide. A single noisy camera averaged across eight is invisible, and it
is precisely the thing an operator would complain about.

### 4.4 Two measurements, not one

| Measurement | Corpus | Purpose |
|---|---|---|
| **Pre-pilot proxy** | Public labelled-normal campus split (ShanghaiTech / NWPU normal), replayed through the real pipeline | Available before any pilot; gives an early number and a regression check |
| **Pilot dry-run** | One week of shadow mode on the live estate (SCOPE §deployment) | The number SC-9 is actually claimed on |

Both are reported. Where they disagree, the pilot figure governs and the gap is discussed — a model quieter on
public footage than on the real site has learned something about the public footage.

### 4.5 Shadow mode (FR-M10-07)

The pipeline runs fully and logs every candidate alert to `gatekeeper_metrics` (which already carries a
`shadow_mode` flag) and a shadow-alert table, **creating no incidents and notifying nobody**.

**The flag must be visible wherever the data is.** A shadow row that can be mistaken for a live one corrupts
every metric downstream, so `shadow_mode` is non-nullable, defaults false, and is carried on every row the
evaluation reads.

---

## 5. Scene-bias ablation (SC-10, FR-M10-08)

> Train the identical Tier-1 twice — once normally, once on frames with person regions masked out. If the
> background-only control still scores well, the model never needed the people.

### 5.1 Design

- **Identical** architecture, hyper-parameters, seed, schedule and data split. The *only* difference is the
  masking. Any other difference makes the comparison meaningless.
- **Masking** uses the person boxes from the YOLOv8n detector already in the cascade (Bouncer 2), dilated 10 %,
  filled with flat grey. Using the deployed detector keeps the control honest: the regions removed are exactly
  the regions the system considers people.
- **Masking is applied to train *and* test** for the control. Masking only at test time measures robustness to
  occlusion, which is a different question.
- Frames where the detector finds no person are **kept unmasked in both arms** and their count is reported — if
  a large fraction of positives contain no detected person, that is itself a finding about the detector.

### 5.2 Reporting, including the bad outcome

Both models' per-class and weighted F1 are published side by side on all three test sets, with the **gap** as the
headline figure.

- A **large gap** (control much worse) is the result we want: the model needed the people.
- A **small gap** means the model is substantially reading the room, and **SHALL be reported as such** —
  in the dashboard, the report and the viva. SCOPE §24 anticipates this: *"a negative result honestly reported
  is a stronger defence than a suppressed one."*

FR-M10-08 requires the ablation for **both the original single-frame Tier-1 design and the corrected
motion-stacked one**. The comparison between those two ablations is the evidence that the correction worked, and
is the more interesting number of the two.

### 5.3 Cross-dataset transfer (IDEA §13.4)

Reported alongside: train on video-level-labelled frames and test on a frame-level-labelled campus set; then
train on frame-level sources and test identically. The gap is the measured justification for the §10.1 decision
to exclude video-level labels from Tier-1 training. Same protocol, same matching rule.

---

## 6. What gets reported, and where

Every figure in this project traces to this protocol. The M10 dashboard (FR-M10-01…06) renders:

| Surface | Contents |
|---|---|
| Per-class table | Precision / recall / F1 per class, per test set, with **ground-truth event counts** beside each |
| Confusion matrix | 4 learned classes + Normal (FR-M10-02) |
| Funnel | Gatekeeper stage pass rates, live (FR-M10-03, SC-3) |
| Three-set comparison | T1 / T2 / T3 side by side per class (FR-M10-04) |
| False-alarm | Alerts per camera per 8 h, per camera and estate-wide (FR-M10-06) |
| Ablation | Full vs background-only, both Tier-1 designs (FR-M10-08) |
| The rule itself | §1 stated on the dashboard, so a reader knows what the number means (FR-M10-05) |

**Every published number carries:** which test set, how many ground-truth events, the model version, and the
aggregator's K/N/decay. A metric without those is not reproducible and does not go on a slide.

`model_evaluations` (absent today — drift item **D24**) is the table these are written to; creating it is part of
task 5.7, not a separate decision.

---

## 6a. Low-light lift (SC-4, NFR-ACC-4, BO-3) — added 2026-10-29

> **SC-4** — Low-light enhancement lifts F1 by ≥ 40 % relative to the unenhanced baseline, measured on **genuinely
> dark real footage**, not only synthetically darkened frames.

**Pre-registered before any low-light result exists** (amendment 3). The enhancer (FR-M03-01, task 5.12) was built
the same day; nothing has been measured with it.

### 6a.1 The test set

- **Genuinely dark**: footage recorded at night or in unlit spaces. **Synthetically darkened daytime footage SHALL
  NOT count** toward SC-4 — darkening by a gamma curve is invertible, so an enhancer can undo it perfectly in a way
  it never can for sensor-limited night footage, and a lift measured that way flatters the method. It MAY be
  reported as a separate, labelled diagnostic.
- **Source**: the staged set's dark session (`DATA_PLAN.md` §self-collection, "at least one genuinely dark
  session"), plus any night footage in T1/T2 identified by mean luminance below the enhancer's threshold
  (`LOW_LIGHT_LUMA_THRESHOLD`, 60) on at least 80 % of frames. The selection rule is luminance, computed once and
  recorded per video before either run — not chosen by looking at results.
- **Minimum**: 20 ground-truth events across at least two learned classes. Below that, SC-4 is reported as
  *not measured* with the count, never as a pass or a miss.
- Ground truth in the same JSONL form as the predictions: `{"video", "label", "start", "end"}`.

### 6a.2 The procedure

1. Run the deployed cascade over every video twice with `python -m app.pipeline.replay`, once with
   `--low-light off` and once with `--low-light on`. **Everything else is identical**: the same models, thresholds,
   K/N and frame skip, a fresh aggregation window per run.
2. Score both with `python -m evaluation.lowlight` — §1's matcher per video, counts summed, §1.5's weighted F1.
3. SC-4's figure is the **relative lift** `(F1_on − F1_off) / F1_off`, target ≥ 0.40.

### 6a.3 Reporting, including the awkward outcomes

- Both F1 values, the lift, the event count, the model versions, and the detected-but-unnamed count for each run.
- **A zero baseline has no relative lift.** If the cascade finds nothing in the dark without enhancement, SC-4's
  ratio is undefined and is reported as such — alongside the absolute F1 with enhancement, which is then the
  meaningful number.
- **The Fighting/Assault merge (D61) is reported, not hidden.** With Tier-2 v4, `Assault` ground truth cannot be
  matched by any prediction, so the headline uses the strict label set and a second figure is given with
  `--merge-fight-assault`, labelled as such.
- **The enhancer reaches the Bouncers only** (MODULES §M03 7a): Tier-1 and Tier-2 see the original frame. A lift
  therefore measures how much more of the dark scene *reaches* the models — chiefly Bouncer 2 finding people — and
  says nothing about the models' own low-light accuracy, which the DarkFace fine-tune (task 5.12b) addresses.

## 6b. The weapon signal (FR-M03-09/10/11) — added 2026-10-29

The weapon branch **raises no alert of its own** (BDR-007), so it has no SC of its own and no F1 in SC-1. What is
measured is whether it does its job without harm:

- **Priority accuracy**: on events with a visible weapon, the fraction whose incident was raised one level; on
  events without, the fraction raised anyway (a false weapon signal). Reported per detector — `coco-knife` (the
  pretrained fallback, which **cannot see firearms**) and the task 5.9b fine-tune separately.
- **Suppression**: on staged guard-zone footage, the fraction of on-shift guard carrying that produced no signal,
  and the fraction of off-shift carrying that did.
- Numbers from the `coco-knife` fallback **SHALL NOT** be presented as weapon-detection accuracy: it is a
  knife-only signal by construction.

---

## 7. Definition of done for the evaluation itself

Task 5.7 is complete when:

- [ ] The matcher in §1 exists as code, with unit tests over **synthetic** prediction/ground-truth sequences —
      including the edge cases: zero-length predictions, exact-`τ` boundaries, one prediction spanning two
      ground-truth events, two predictions inside one, and class mismatch.
- [ ] The tests are **mutation-checked**: changing `≤` to `<` at the tolerance boundary, or removing the
      one-to-one constraint, must fail at least one test. A matcher that cannot fail is the same trap this
      project already found in its face-blur check.
- [ ] Splits are committed as manifests in `DATA_PLAN.md` and the UCF partition of §2.1 exists.
- [ ] All three test sets produce a per-class table.
- [ ] Ablation and cross-dataset transfer are reported.
- [ ] Shadow mode has produced both SC-9 measurements.
- [ ] No number appears anywhere without its event count and model version.

---

## 8. Amendments

| # | Date | Change | Results seen first? |
|---|---|---|---|
| 1 | 2026-09-14 | **Initial version**, pre-registered before any training. | No |
| 2 | 2026-09-14 | **T1 redefined** from "UCF-Crime test split" to a held-out partition of it (§2.1), because `IDEA.md` §13.2 assigns the same 290 videos to Tier-2 training. Deviation from IDEA §13.2 and from SC-1's wording in SCOPE/SRS, both of which should be read as "UCF-Crime held-out". | No — found by reading the two documents against each other before training |
| 3 | 2026-10-29 | **§6a (SC-4) and §6b (weapon signal) added.** SC-4 had no protocol here although it is a success criterion, BO-3's measure and NFR-ACC-4; found by the 2026-10-29 audit. | No — the enhancer was built the same day and has not been run on any labelled footage |

---

## 9. Sources

- `SRS_v2.md` Ch. 8.1 (cascade trade-off), Ch. 9 (matching rule, SC-1…SC-10), FR-M03-05/13/14/17, FR-M10-01…09b
- `SCOPE_v2.md` §24 row 10 (this document's mandate), SC-1 / SC-9 / SC-10, R1 (label noise)
- `IDEA.md` §13 (dataset roles, splitting discipline), §13.4 (the two validating experiments), §14 (criteria)
- `IMPLEMENTATION_PLAN.md` Phase 5 tasks 5.6, 5.7, 5.8; the working-sequence table under §5
