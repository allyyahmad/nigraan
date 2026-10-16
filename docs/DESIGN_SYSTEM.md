# Nigraan — Design System

> **Version:** 1.0 (F0, task 6.0a)
> **Date:** 2026-10-15
> **Status:** awaiting sign-off on the specimen
> **Values live in:** `nigraan-frontend/src/design-system/tokens.css`. This
> document records *why* they are what they are.

The design language for every Nigraan screen: the operator console, the admin
panel, analytics, the guard app and the project page. It was decided before any
product screen was rebuilt, so the screens inherit one set of decisions instead
of making their own.

**To see it:** `pnpm dev` in `nigraan-frontend`, then open
<http://localhost:5173/design>. The route exists in development builds only;
the production bundle contains neither the page nor its fonts. To capture it
without a browser, start the dev server on port 5199 and run
`node scripts/shoot-specimen.mjs [outDir]` (both themes, every section, the
CRITICAL dialog, and the 1280×720 minimum).

---

## 1. Who it is designed for

Three people, in this order:

1. **An operator at 03:00**, twelve hours into a night shift, watching sixteen
   cameras in a dark guard room. Most nights nothing happens. The screen has to
   stay quiet when nothing is wrong, and make the one thing that is wrong
   impossible to miss.
2. **A guard outdoors**, reading a phone in sunlight, often in Urdu.
3. **The society manager**, in an office, reading reports and printing them.

The operator decides the defaults. Dark is the primary theme (SRS §4.1); light
exists for the manager's office and for print (FR-M08-06, FR-M09-04).

## 2. Principles

- **Colour is information.** The chrome is neutral graphite. Hue appears only
  for severity, camera health and selection, so a hue on screen always means
  something. Red belongs to CRITICAL alone.
- **Salience is proportional to severity.** CRITICAL is the only filled badge,
  the only blocking dialog and the only repeating sound. LOW is drawn in
  neutral grey because it has not earned attention.
- **Never by one channel alone** (NFR-USA-6). Every state is a shape, a word and
  a weight as well as a colour.
- **Dense but legible.** Tabular numerals wherever numbers are compared, a
  condensed width in the queue, monospace for IDs and times.
- **Works with the internet link down** (NFR-PART-1). Fonts, icons and sounds
  ship with the app; nothing loads from a CDN.

---

## 3. Colour

Tokens are CSS variables holding RGB triplets (`--n-ink: 230 227 218`), exposed
to Tailwind as `rgb(var(--n-ink) / <alpha-value>)` so opacity modifiers work.
Dark is set on `:root`; light on `[data-theme="light"]`.

### 3.1 Dark (primary)

Contrast on canvas / panel / raised. WCAG AA: 4.5 for text, 3.0 for control
borders and focus indicators.

| Token | Value | Contrast | Use |
|---|---|---|---|
| `canvas` | `#0E0F0E` | — | page background |
| `panel` | `#151715` | — | panels |
| `raised` | `#1C1F1C` | — | raised surfaces, hover |
| `line` | `#2A2E2A` | 1.4 / 1.3 / 1.2 | decorative dividers only |
| `line-strong` | `#676C67` | 3.58 / 3.36 / 3.10 | control borders |
| `ink` | `#E6E3DA` | 14.97 / 14.04 / 12.97 | body text |
| `ink-muted` | `#8A8F88` | 5.82 / 5.46 / 5.04 | secondary text |
| `focus` | `#8DB8C8` | 8.98 / 8.43 / 7.78 | selection and focus only |
| `sev-critical` | `#E7555A` | 5.35 / 5.02 / 4.63 | CRITICAL only |
| `on-critical` | `#0E0F0E` | 5.35 on the red | text on the CRITICAL fill |
| `sev-high` | `#EF8A2B` | 7.63 / 7.16 / 6.61 | HIGH |
| `sev-medium` | `#CFAE3E` | 8.94 / 8.39 / 7.75 | MEDIUM |
| `sev-low` | = `ink-muted` | 5.82 / 5.46 / 5.04 | LOW |
| `cam-healthy` | `#4A9E73` | 5.88 / 5.52 / 5.09 | camera health only |
| `cam-degraded` | = `sev-medium` | 8.94 / 8.39 / 7.75 | degraded camera |
| `cam-offline` | = `ink-muted` | 5.82 / 5.46 / 5.04 | offline camera |

Why these values:

- **Warm graphite, not navy.** A blue-black base is the default look of
  dark dashboards. A warm neutral looks different and leaves blue free, so the
  steel-cyan focus colour is the only cool hue on the screen.
- **Bone text, not white.** About 15:1 rather than 21:1. Pure white on
  near-black glares over a long shift; 15:1 is still three times the AA bar.
- **The focus colour is low-chroma steel-cyan**, outside every state hue, so a
  selected row never reads as an alert.
- **CRITICAL was lightened.** The plan's `#E5484D` measured 4.25:1 on `raised`,
  under the 4.5 bar. `#E7555A` measures 4.63 there and stays clearly red.
- **Dark text on the CRITICAL fill.** White on `#E7555A` measures 3.6:1, which
  fails, so the filled badge uses canvas-dark text at 5.35:1.
- **`line` is decorative and exempt** from WCAG 1.4.11; it separates panels.
  Anything a user must find to operate — a button edge, an input border — uses
  `line-strong`, which clears 3:1 on every surface.

### 3.2 Light (office and print)

| Token | Value | Contrast | Note |
|---|---|---|---|
| `canvas` | `#F4F2EC` | — | paper, not white |
| `panel` | `#ECE9E1` | — | |
| `raised` | `#FFFFFF` | — | |
| `line` | `#D6D2C8` | — | decorative |
| `line-strong` | `#7F847F` | 3.40 / 3.14 / 3.81 | |
| `ink` | `#141513` | 16.36 / 15.10 / 18.32 | |
| `ink-muted` | `#646862` | 5.07 / 4.68 / 5.68 | |
| `focus` | `#3E6E81` | 5.00 / 4.61 / 5.60 | |
| `sev-critical` | `#CB1D22` | 5.02 / 4.63 / 5.62 | white text on the fill: 5.62 |
| `sev-high` | `#914C0B` | 5.79 / 5.34 / 6.48 | darkened twice, see below |
| `sev-medium` | `#6F5D1C` | 5.76 / 5.31 / 6.44 | darkened twice |
| `cam-healthy` | `#367353` | 5.02 / 4.64 / 5.62 | |

`sev-low`, `cam-degraded` and `cam-offline` alias the same tokens as in dark.

**HIGH and MEDIUM were darkened past what plain contrast needed.** Their badges
put the text on a 10% tint of its own colour. On light paper that tint darkens
the background, and the first values (`#9E530C`, `#79651E`) measured 4.11 and
4.15 against it. The contrast test caught it. The final values measure 4.65 and
4.66 on the tint over `panel`.

### 3.3 Colour-blind safety

Red-green colour-blind operators see CRITICAL red and HIGH orange as similar
hues.

- **In dark**, the two also differ strongly in luminance (5.35 vs 7.63 on
  canvas), so they separate even in greyscale.
- **In light**, they do not (5.02 vs 5.79). There the separation comes from
  weight — CRITICAL is a solid fill, HIGH is a tinted outline — and from the
  octagon and triangle shapes and the printed word.

This is why severity is never carried by colour alone (§4): any one of the
three channels can fail in some theme or for some eye, and the other two still
carry it.

### 3.4 The camera frame is dark in both themes

The video well of a camera tile re-scopes the tokens with `data-theme="dark"`;
its caption bar follows the page. Night footage is mostly black, and a light
letterbox around it would flare. The timestamp chip, the degraded detail and
the "No signal" text inside the well therefore use dark values, which are
contrast-checked like the rest.

---

## 4. Severity

| Priority | Shape | Weight | Interrupts? |
|---|---|---|---|
| CRITICAL | octagon | **filled** red, semibold | blocking dialog and siren (FR-M07-03) |
| HIGH | triangle | 10% tint, 40% ring | banner and chime (FR-M07-03) |
| MEDIUM | circle | 10% tint, 40% ring | no — queue only |
| LOW | info mark | neutral outline | no — queue only |

The word is always printed. The queue sorts by priority, then newest first.

## 5. Camera health

| State | Icon | Colour |
|---|---|---|
| Healthy | camera | `cam-healthy` |
| Degraded | activity trace, plus "6.1 fps of 10 · since 03:02" | `cam-degraded` |
| Offline | struck-through camera, "No signal since …" | `cam-offline` |
| Verifying (tier-2 classifying, FR-M07-12) | spinner | `ink` |

**Never red.** A camera going dark is raised as a `CAMERA_OFFLINE` incident
(FR-M02-04a), and the incident carries the severity. A red tile as well would
count the same event twice and spend red on something that is not CRITICAL.

**Tiles:** 16:9, a solid caption bar rather than a gradient scrim (a scrim
lowers contrast exactly where the camera name sits). An open CRITICAL or HIGH
outlines the tile at 2px with no glow. The queue and the dialog raise the
alarm; the tile only shows *which camera*.

---

## 6. Typography

All four faces are OFL-licensed and self-hosted through `@fontsource`, which
ships per-script subsets, so a page fetches only the ranges it uses.

| Face | Role | Why |
|---|---|---|
| **Archivo** (variable: weight and width) | the interface | Industrial, signage heritage; the width axis gives a true condensed cut for dense tables without a second family |
| **IBM Plex Mono** | IDs, timestamps, confidence, coordinates | Distinct 0/O and 1/l; tabular by construction |
| **Noto Nastaliq Urdu** | Urdu prose: briefings, narration, the guard app | Nastaliq is the script Urdu readers expect; Naskh reads as Arabic |
| **Noto Sans Arabic** | short Urdu labels and buttons | Nastaliq's height breaks dense layouts |

**Type roles** (Tailwind `text-*`):

| Role | Size / line | Weight |
|---|---|---|
| `caption` | 12 / 16 | 400 |
| `label` | 13 / 18 | 400 |
| `body` | 14 / 20 | 400 |
| `body-lg` | 16 / 24 | 400 |
| `title` | 20 / 28 | 600 |
| `headline` | 24 / 32 | 600 |
| `display` | 32 / 40 | 600 |

- **Condensed** (`.stretch-condensed`, 82% width) in the queue, camera names
  and dense tables; normal width elsewhere.
- **Tabular numerals** wherever numbers line up in a column: elapsed times,
  confidence, counts.
- **Urdu:** `.urdu-prose` sets Nastaliq at line-height 2.2 (it needs roughly
  twice Latin's, or the stacked letters collide), right-to-left.
  `.urdu-ui` sets Noto Sans Arabic at 1.6 for labels. The specimen renders the
  Urdu-specific letters ٹ ڈ ڑ ں ے to prove the fonts carry them.

## 7. Shape, space and icons

- **Radii:** `rounded-tight` 2px for badges, chips and key caps;
  `rounded-soft` 4px for buttons, panels and tiles. Nothing is pill-shaped.
- **Separation by 1px lines, not shadows.** No drop-shadow cards.
- **A 4px spacing grid** (Tailwind's default scale).
- **One icon set:** `lucide-react`, stroke 2 at 12–16px. An icon that carries
  meaning on its own — an incident flag — has a name: a hover title and an
  `aria-label`. The flag table lives in `incident-format.ts`, and both the
  queue row and the specimen's legend render from it.

## 8. Motion

- **Only for a change of state:** hover and selection colour (150ms ease-out),
  the CRITICAL dialog's fade (150ms). Nothing animates for decoration.
- The only continuous motion is the verifying spinner (1.6s per turn), because
  "still working" is the state.
- **`prefers-reduced-motion`** collapses every animation and transition, on
  every element. The spinner then stands still; its label still says
  "Verifying".

## 9. Sound

Sound is a designed part of the system, not a stock beep. Three cues, each with
a **different shape**, so an operator facing another screen knows which one it
was without turning round.

| Cue | Requirement | Shape |
|---|---|---|
| `critical` | NFR-PART-4 siren, FR-M07-03 | alternating 880 / 659 Hz pair, three times — the only cue that repeats |
| `high` | FR-M07-03 chime | one rising two-note chime, 659 → 988 Hz |
| `escalation` | FR-M06-04 unattended alert | a rising 440 → 880 Hz sweep, twice |

Synthesised with Web Audio rather than shipped as files: nothing to fetch, so
the cues work with the internet down, and tuning one is a reviewed code change.
The specimen has a button for each.

**Known gap, owned by F2:** browsers keep audio suspended until the page gets a
user gesture. A sign-in click satisfies that, but reloading a console that is
already signed in does not, and the first CRITICAL afterwards would be silent.
F2 must show when sound is not armed and arm it on the operator's first
interaction.

## 10. Voice

Plain operational English, sentence case, 24-hour Pakistan time. No
exclamation marks, no "Oops", no filler. Say what happened and what the system
has already done.

| Write | Not |
|---|---|
| Camera offline | CAMERA_OFFLINE |
| Panic button | 0% (no model ran, so there is no confidence to print) |
| Zone rule | 0% |
| Auto-dispatched | DISPATCHED (auto_verified) |
| No on-duty guard to dispatch | Unassignable |
| Could not load incidents. The server did not answer. Retrying in 10 s. | Oops! Something went wrong. |
| No pending alerts. The queue is clear. | No data |
| 4m 12s, with 16/10/2026, 03:14:30 on hover | 4 minutes ago |
| 03:14 | 3:14 AM |

The empty state must never look like the error state. A quiet night and a
broken console are the two things an operator most needs to tell apart.

Urdu labels use the direct imperative: تصدیق کریں (verify), مسترد کریں
(dismiss).

---

## 11. Components in the specimen

All in `nigraan-frontend/src/design-system/components/`. F1 onwards builds with
these rather than restyling the old primitives.

| Component | What it settles |
|---|---|
| `SeverityBadge` | shape + word + weight per priority; two sizes |
| `CameraHealthBadge` | the four health states; never red |
| `IncidentRow` | the queue entry: fixed badge column so classes align, condensed class and camera, tabular elapsed time, named flags, source instead of a false 0% |
| `CameraTile` | 16:9 dark well, solid caption, 2px alert outline drawn above the caption, in-frame degraded detail |
| `CriticalAlertDialog` | the one blocking surface: Radix `AlertDialog`, focus trapped, Escape and outside clicks ignored, Acknowledge focused (key A), Recall (key R) |
| `Banner` | partition (announced politely); unassignable, notification failed and HIGH (announced at once); a 3px leading bar in the state colour |
| `Button` | three weights, no colour; Verify and Dismiss share a weight (FR-M07-05) |
| `Kbd` | shortcut hints on the buttons that have them |
| `StateBlock` | empty, loading, error, stale, offline — built once |

The specimen's data is the real `IncidentOut` shape with the seeded estate's
camera and zone names, at 03:14 on a weeknight. Each fixture exercises a case:
an auto-dispatched CRITICAL with a weapon flag, a panic press, a zone rule
corroborated by the model, an unassignable incident whose notifications failed,
a camera going offline, a stale unclassified event, and a LOW.

## 12. What the build enforces

- **`tokens.contrast.test.ts`** re-measures `tokens.css` on every run:
  - both themes define the same tokens;
  - every token `tailwind.config.js` references is defined;
  - text tokens clear 4.5 on canvas, panel and raised;
  - `line-strong` and `focus` clear 3.0;
  - text on the CRITICAL fill clears 4.5;
  - HIGH and MEDIUM clear 4.5 on their own 10% tint;
  - **only `sev-critical` is red** (hue under 20° or over 340°, saturation over
    0.35).

  Three deliberate breakages each turned the test red: unreadable muted text,
  HIGH drifting into red, and a token missing from light.
- **`primitives.test.tsx`** (15 tests): every badge has a label and an icon, the
  icons differ per priority, only CRITICAL is filled; the row prints the source
  instead of 0% and names its flags; the CRITICAL dialog is an `alertdialog`
  with a name and description, Acknowledge has focus, and Escape never closes it.
- **Coming in F1** (`FRONTEND_PLAN.md` §4): Tailwind's default palette removed
  and a lint rule rejecting raw hex in components.

## 13. Carried forward

- **F1 — configure `tailwind-merge`.** Out of the box,
  `twMerge("text-label text-ink-muted")` returns `"text-ink-muted"`: it treats
  the custom type roles as colours and drops them. The design system uses plain
  `clsx` (`cx.ts`) until F1 registers the roles with `extendTailwindMerge`.
- **F1 — move the font import** (`design-system/fonts.ts`) from the specimen to
  the app entry, and remove Inter, JetBrains Mono and the legacy tokens marked
  "removed in F1" in `tailwind.config.js`.
- **F1 — theme on `<html>`.** Dark needs no attribute. Light sets
  `data-theme="light"` on `<html>`, so Radix portals under `<body>` inherit it;
  the specimen passes a portal `container` only because its theme sits on a div.
- **F2 — arm sound** after a reload (§9).
- **F2 — new-alert arrival motion**, within the 150ms rule.
- **F2 — live video** fills the dark well with `object-contain`, so a
  letterbox stays dark.
- **F7 — outdoor contrast** (NFR-USA-4) is measured on a phone in sunlight
  before the guard app's values are fixed.

## 14. Changes from the approved plan (`FRONTEND_PLAN.md` §3.2)

| Change | Reason |
|---|---|
| `sev-critical` `#E5484D` → `#E7555A` | 4.25 → 4.63 on `raised` (the open fix) |
| `on-critical` added | white on the red fails at 3.6 |
| `line-strong` added | `line` (1.2–1.4:1) cannot be a control border |
| Light HIGH `#914C0B`, MEDIUM `#6F5D1C` | text on its own tint measured 4.11 / 4.15 |
| `cam-degraded` = `sev-medium` | a concern, not an alarm; one amber, not two |
| Camera well dark in both themes | night footage in a pale frame flares |
| Reduced motion applies to every element | first written scoped to `[data-theme]`, which would have skipped the app |
