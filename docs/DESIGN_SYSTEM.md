# Nigraan Design System

> **Version:** 1.1 (F0, task 6.0a)
> **Date:** 2026-10-16
> **Status:** awaiting sign-off on the specimen. Colour, sound and voice are
> settled; the typeface is under review (§6).
> **Values live in:** `nigraan-frontend/src/design-system/tokens.css`. This
> document records *why* they are what they are.

The design language for every Nigraan screen: the operator console, the admin
panel, analytics, the guard app and the project page. It was decided before any
product screen was rebuilt, so the screens inherit one set of decisions instead
of making their own.

**To see it:** run `pnpm dev` in `nigraan-frontend` and open
<http://localhost:5173/design>. The route exists in development builds only;
the production bundle contains neither the page nor its fonts. To capture it
without a browser, start the dev server on port 5199 and run
`node scripts/shoot-specimen.mjs [outDir]` (both themes, every section, the
CRITICAL dialog, and the 1280×720 minimum).

A dark-mode browser extension such as Dark Reader repaints every background
black and every text white, which hides the whole palette. Turn it off for
`localhost` before reviewing. F1 adds `<meta name="darkreader-lock">` so the
console opts out on its own (§13).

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
  the only blocking dialog and the only sound that runs until acknowledged. LOW
  is drawn in neutral grey because it has not earned attention.
- **Never by one channel alone** (NFR-USA-6). Every state is a shape, a word and
  a weight as well as a colour.
- **Dense but legible.** Tabular figures wherever numbers are compared;
  monospace only for machine data such as IDs and coordinates.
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
| `canvas` | `#0E0F0E` | n/a | page background |
| `panel` | `#151715` | n/a | panels |
| `raised` | `#1C1F1C` | n/a | raised surfaces, hover |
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

- **Warm graphite instead of navy.** A blue-black base is the default look of
  dark dashboards. A warm neutral looks different and leaves blue free, so the
  steel-cyan focus colour is the only cool hue on the screen.
- **Bone text instead of white.** About 15:1 rather than 21:1. Pure white on
  near-black glares over a long shift; 15:1 is still three times the AA bar.
- **The focus colour is low-chroma steel-cyan**, outside every state hue, so a
  selected row never reads as an alert.
- **CRITICAL was lightened.** The plan's `#E5484D` measured 4.25:1 on `raised`,
  under the 4.5 bar. `#E7555A` measures 4.63 there and stays clearly red.
- **Dark text on the CRITICAL fill.** White on `#E7555A` measures 3.6:1, which
  fails, so the filled badge uses canvas-dark text at 5.35:1.
- **`line` is decorative and exempt** from WCAG 1.4.11; it separates panels.
  Anything a user must find to operate, such as a button edge or an input
  border, uses `line-strong`, which clears 3:1 on every surface.

### 3.2 Light (office and print)

| Token | Value | Contrast | Note |
|---|---|---|---|
| `canvas` | `#F4F2EC` | n/a | paper, slightly warm |
| `panel` | `#ECE9E1` | n/a | |
| `raised` | `#FFFFFF` | n/a | |
| `line` | `#D6D2C8` | n/a | decorative |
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
  weight (CRITICAL is a solid fill, HIGH a tinted outline), from the octagon and
  triangle shapes, and from the printed word.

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
| CRITICAL | octagon | **filled** red, semibold | blocking dialog and a siren until acknowledged (FR-M07-03) |
| HIGH | triangle | 10% tint, 40% ring | banner and chime (FR-M07-03) |
| MEDIUM | circle | 10% tint, 40% ring | no, queue only |
| LOW | info mark | neutral outline | no, queue only |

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

**Tiles:** 16:9, with a solid caption bar, because a gradient scrim lowers
contrast exactly where the camera name sits. An open CRITICAL or HIGH outlines
the tile at 2px with no glow. The queue and the dialog raise the alarm; the
tile shows *which camera*.

---

## 6. Typography

> **Under review (2026-10-16).** The faces below are what the specimen ships.
> A side-by-side comparison in the real queue layout found Archivo reads as a
> generic grotesque at interface sizes, and IBM Plex Mono is the stock
> "technical" pairing. **Atkinson Hyperlegible Next with Atkinson Hyperlegible
> Mono** is proposed instead and awaits sign-off. The Urdu faces stay.

All faces are OFL-licensed and self-hosted through `@fontsource`, which ships
per-script subsets, so a page fetches only the ranges it uses.

| Face | Role | Why |
|---|---|---|
| **Archivo** (variable: weight and width) | the interface | signage heritage; the width axis gives a condensed cut for dense tables |
| **IBM Plex Mono** | IDs, timestamps, confidence, coordinates | distinct 0/O and 1/l; tabular by construction |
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

- **Tabular figures** wherever numbers line up in a column: elapsed times,
  confidence, counts.
- **Urdu:** `.urdu-prose` sets Nastaliq at line height 2.2 (it needs roughly
  twice Latin's, or the stacked letters collide), right to left. `.urdu-ui`
  sets Noto Sans Arabic at 1.6 for labels. The specimen renders the
  Urdu-specific letters ٹ ڈ ڑ ں ے to prove the fonts carry them.

## 7. Shape, space and icons

- **Radii:** `rounded-tight` 2px for badges, chips and key caps;
  `rounded-soft` 4px for buttons, panels and tiles. Nothing is pill-shaped.
- **Separation by 1px lines.** No drop-shadow cards.
- **A 4px spacing grid** (Tailwind's default scale).
- **One icon set:** `lucide-react`, stroke 2 at 12 to 16px. An icon that
  carries meaning on its own, such as an incident flag, has a name: a hover
  title and an `aria-label`. The flag table lives in `incident-format.ts`, and
  both the queue row and the specimen's legend render from it.

## 8. Motion

- **Only for a change of state:** hover and selection colour (150ms ease-out),
  the CRITICAL dialog's fade (150ms). Nothing animates for decoration.
- The only continuous motion is the verifying spinner (1.6s per turn), because
  "still working" is the state.
- **`prefers-reduced-motion`** collapses every animation and transition, on
  every element. The spinner then stands still; its label still says
  "Verifying".

## 9. Sound

The SRS uses two words for alert sound, and they mean different things. A
**siren** means *act now*: FR-M06-04 sounds it when an alert is left
unattended, and NFR-PART-4 makes it the redundant channel for HIGH-priority
alerts. A **chime** means *look*: FR-M07-03 gives a HIGH banner a chime. The
cues keep the two families apart, so the kind of sound says what is expected
before the operator looks.

| Cue | When | Sound | Plays |
|---|---|---|---|
| `critical` | a CRITICAL arrives | **wailing siren**: one slow rise and fall, 620 to 1240 Hz, every 1.8 s | until Acknowledge or Recall |
| `high` | a HIGH arrives | **two-tone chime**: high then low (880, 660 Hz), twice, bell-like | once, with the banner |
| `escalation` | an alert has waited 60 s (FR-M06-04) | **yelping siren**: the same voice, four sweeps a second | once per escalation; F2 sets the repeat |

Why this shape:

- **Urgency follows tempo, pitch sweep and repetition**, the properties
  research on alarm design finds people hear as urgent. The chime has none of
  them. The wail has a wide sweep and repeats. The yelp has all three, because
  an escalation means the first alert has already been missed once, and the
  next sound must be harder to miss, never softer.
- **CRITICAL sounds until someone acknowledges it.** That is standard
  control-room alarm practice: an alarm keeps sounding until a person owns it.
  The blocking dialog and the siren end together.
- **The chime is struck, not beeped.** A sine with a quieter inharmonic partial
  and an exponential decay, so it reads as a bell and is never mistaken for
  the siren family.
- **Both sirens sit 5 dB above the chime.** Rendered offline and measured: the
  sirens at −20 dB RMS (peak 0.21), the chime at −25 dB (peak 0.26), with no
  clipping.

Synthesised with Web Audio rather than shipped as files: nothing to fetch, so
the cues work with the internet down, and tuning one is a reviewed code change.
`scheduleCue` renders any cue on an `OfflineAudioContext`, which is how the
levels above were measured. The specimen has a button for each.

**Open, for F2:**

- **Arming after a reload.** Browsers keep audio suspended until the page gets
  a user gesture. A sign-in click satisfies that, but reloading a console that
  is already signed in does not, and the first CRITICAL afterwards would be
  silent. F2 must show when sound is not armed and arm it on the operator's
  first interaction.
- **A conflict in the SRS.** FR-M07-03 gives HIGH a chime; NFR-PART-4 says a
  siren fires "for HIGH alerts". The cues above read NFR-PART-4 as covering
  every HIGH that goes unanswered: the chime plays on arrival, and if the alert
  is still pending after 60 s, the escalation siren fires. This reading needs
  confirming before F2 wires it (`FRONTEND_PLAN.md` §10).

## 10. Voice

Plain operational English, sentence case, 24-hour Pakistan time. Say what
happened and what the system has already done.

- **No em or en dashes** in anything a user reads. Use a full stop, a comma, a
  colon or "at". The dash is the most recognisable mark of generated copy.
- **No slogans and no "X, not Y" constructions.** State the fact.
- No exclamation marks, no "Oops", no filler.

| Write | Not |
|---|---|
| Shooting at Main gate entry | Shooting — Main gate — entry |
| Camera offline | CAMERA_OFFLINE |
| Unclassified | UNCLASSIFIED |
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
| `SeverityBadge` | shape, word and weight per priority; two sizes |
| `CameraHealthBadge` | the four health states; never red |
| `IncidentRow` | the queue entry: fixed badge column so classes align, tabular elapsed time, named flags, the source printed instead of a false 0% |
| `CameraTile` | 16:9 dark well, solid caption, 2px alert outline drawn above the caption, in-frame degraded detail |
| `CriticalAlertDialog` | the one blocking surface: Radix `AlertDialog`, focus trapped, Escape and outside clicks ignored, Acknowledge focused (key A), Recall (key R) |
| `Banner` | partition (announced politely); unassignable, notification failed and HIGH (announced at once); a 3px leading bar in the state colour |
| `Button` | three weights, no colour; Verify and Dismiss share a weight (FR-M07-05) |
| `Kbd` | shortcut hints on the buttons that have them |
| `StateBlock` | empty, loading, error, stale, offline, built once |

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
- **`copy.test.ts`** parses every source file in the design system and fails on
  an em or en dash in any string, template or JSX text. A dash planted in the
  specimen's heading turned it red, naming the file and line. F1 widens it to
  all of `src`.
- **`primitives.test.tsx`** (14 tests): every badge has a label and an icon, the
  icons differ per priority, only CRITICAL is filled; the row prints the source
  instead of 0% and names its flags; the CRITICAL dialog is an `alertdialog`
  with a name and description, Acknowledge has focus, and Escape never closes it.
- **Coming in F1** (`FRONTEND_PLAN.md` §4): Tailwind's default palette removed
  and a lint rule rejecting raw hex in components.

## 13. Carried forward

- **F1: configure `tailwind-merge`.** Out of the box,
  `twMerge("text-label text-ink-muted")` returns `"text-ink-muted"`: it treats
  the custom type roles as colours and drops them. The design system uses plain
  `clsx` (`cx.ts`) until F1 registers the roles with `extendTailwindMerge`.
- **F1: fonts.** Move the font import (`design-system/fonts.ts`) from the
  specimen to the app entry; remove Inter, JetBrains Mono and the legacy tokens
  marked "removed in F1" in `tailwind.config.js`; and remove the Google Fonts
  link (Fraunces, Inter) from `index.html`, which breaks NFR-PART-1 by loading
  from a CDN.
- **F1: `index.html` metadata.** Add `<meta name="darkreader-lock">`, so
  recolouring extensions leave the console alone (a black CRITICAL badge is a
  safety problem, not a style preference), and `<meta name="color-scheme"
  content="dark light">`, so the page is dark before the CSS loads.
- **F1: theme on `<html>`.** Dark needs no attribute. Light sets
  `data-theme="light"` on `<html>`, so Radix portals under `<body>` inherit it;
  the specimen passes a portal `container` only because its theme sits on a div.
- **F2: sound.** Arm audio after a reload, set the escalation repeat, and wire
  the NFR-PART-4 reading once confirmed (§9).
- **F2: new-alert arrival motion**, within the 150ms rule.
- **F2: live video** fills the dark well with `object-contain`, so a letterbox
  stays dark.
- **F7: outdoor contrast** (NFR-USA-4) is measured on a phone in sunlight
  before the guard app's values are fixed.
- **B11: seed names.** The backend seed names cameras and zones with em dashes
  ("Main gate — entry"); the specimen already uses the plain form ("Main gate
  entry").

## 14. Changes from the approved plan (`FRONTEND_PLAN.md` §3)

| Change | Reason |
|---|---|
| `sev-critical` `#E5484D` to `#E7555A` | 4.25 to 4.63 on `raised` (the open fix) |
| `on-critical` added | white on the red fails at 3.6 |
| `line-strong` added | `line` (1.2 to 1.4:1) cannot be a control border |
| Light HIGH `#914C0B`, MEDIUM `#6F5D1C` | text on its own tint measured 4.11 / 4.15 |
| `cam-degraded` = `sev-medium` | a concern, not an alarm; one amber, not two |
| Camera well dark in both themes | night footage in a pale frame flares |
| Reduced motion applies to every element | first written scoped to `[data-theme]`, which would have skipped the app |
| Sounds remapped (1.1) | CRITICAL had a beep pattern while the unattended alert had the most siren-like sound; now the siren family means act now and the chime means look |
| No dashes in interface text (1.1) | the user's review: dashes read as generated copy; enforced by `copy.test.ts` |
