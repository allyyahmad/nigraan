# Nigraan Design System

> **Version:** 1.6 (F0, task 6.0a; updated through F1, and the December redesign, §15)
> **Date:** 2026-12-10
> **Status:** **signed off 2026-10-16.** F0 is done; F1 onwards builds on this.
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
`localhost` before reviewing. Since F1, `<meta name="darkreader-lock">` makes
the console opt out on its own (§13).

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

- **Colour is information.** The chrome is neutral cool graphite. Hue appears
  only for severity, camera health and the next step, so a hue on screen always
  means something. Steel blue is the next step: the main button, what is chosen,
  the active screen. Red belongs to CRITICAL alone.
- **Salience is proportional to severity.** CRITICAL is the only filled badge,
  the only blocking dialog and the only sound that runs until acknowledged. LOW
  is drawn in neutral grey because it has not earned attention.
- **Never by one channel alone** (NFR-USA-6). Every state is a shape, a word and
  a weight as well as a colour.
- **Dense but legible.** Tabular figures wherever numbers are compared;
  monospace only for machine data: IDs, coordinates and the video timestamp.
- **Works with the internet link down** (NFR-PART-1). Fonts, icons and sounds
  ship with the app; nothing loads from a CDN.

---

## 3. Colour

Tokens are CSS variables holding RGB triplets (`--n-ink: 226 229 231`), exposed
to Tailwind as `rgb(var(--n-ink) / <alpha-value>)` so opacity modifiers work.
Dark is set on `:root`; light on `[data-theme="light"]`. The guard app holds the
same values as hex in `nigraan-mobile/lib/theme.ts`, so a CRITICAL is the same
red on the phone as on the console.

**Palette B since 2026-12-08** (§15): the October palette's warm graphite read
as dull on the redesigned screens, and the console had no colour for "do this".

### 3.1 Dark (primary)

Contrast on canvas / panel / raised. WCAG AA: 4.5 for text, 3.0 for control
borders and focus indicators.

| Token | Value | Contrast | Use |
|---|---|---|---|
| `canvas` | `#15181A` | n/a | page background |
| `panel` | `#1B1F22` | n/a | panels |
| `raised` | `#23282C` | n/a | raised surfaces, hover |
| `line` | `#30373C` | 1.48 / 1.37 / 1.23 | decorative dividers only |
| `line-strong` | `#6C757C` | 3.80 / 3.53 / 3.17 | control borders |
| `ink` | `#E2E5E7` | 14.09 / 13.11 / 11.76 | body text |
| `ink-muted` | `#A1A9AF` | 7.48 / 6.96 / 6.24 | secondary text |
| `action` | `#7FB0DA` | 7.75 / 7.21 / 6.47 | the next step: main buttons, what is chosen, the active screen |
| `on-action` | `#0F1214` | 8.17 on the blue | text on the action fill |
| `focus` | = `action` | 7.75 / 7.21 / 6.47 | the focus ring |
| `sev-critical` | `#F06A6E` | 5.94 / 5.52 / 4.95 | CRITICAL only |
| `on-critical` | `#0F1214` | 6.26 on the red | text on the CRITICAL fill |
| `sev-high` | `#EF8A2B` | 7.08 / 6.59 / 5.91 | HIGH |
| `sev-medium` | `#CFAE3E` | 8.30 / 7.72 / 6.93 | MEDIUM |
| `sev-low` | = `ink-muted` | 7.48 / 6.96 / 6.24 | LOW |
| `cam-healthy` | `#55AA7E` | 6.32 / 5.88 / 5.27 | camera health only |
| `cam-degraded` | = `sev-medium` | 8.30 / 7.72 / 6.93 | degraded camera |
| `cam-offline` | = `ink-muted` | 7.48 / 6.96 / 6.24 | offline camera |

Why these values:

- **Cool graphite, with steel blue as the one action colour.** The October
  palette was warm graphite with a low-chroma steel-cyan used only for focus,
  chosen so no hue meant "act". On the redesigned screens it read as dull, and
  the main button was inverted ink, a slab of near-white that shouted louder
  than the alerts. A cool base lets a desaturated steel blue sit in it quietly;
  steel blue is far from every state hue, so a chosen row never reads as an
  alert, and the focus ring is the same colour.
- **Soft white text instead of pure white.** About 14:1 rather than 21:1. Pure
  white on near-black glares over a long shift; 14:1 is still three times the AA
  bar.
- **CRITICAL lightened again on the cooler base**, to `#F06A6E`: 4.95:1 on
  `raised`, still unmistakably red. Its fill carries dark text (6.26:1); white on
  it fails.
- **`line` is decorative and exempt** from WCAG 1.4.11; it separates panels.
  Anything a user must find to operate, such as a button edge or an input
  border, uses `line-strong`, which clears 3:1 on every surface.

### 3.2 Light (office and print)

| Token | Value | Contrast | Note |
|---|---|---|---|
| `canvas` | `#EDF0F3` | n/a | cool off-white |
| `panel` | `#F6F8F9` | n/a | |
| `raised` | `#FFFFFF` | n/a | |
| `line` | `#D8DEE3` | n/a | decorative |
| `line-strong` | `#78818A` | 3.46 / 3.72 / 3.96 | |
| `ink` | `#1C2226` | 14.06 / 15.09 / 16.08 | |
| `ink-muted` | `#545D65` | 5.86 / 6.30 / 6.71 | |
| `action` | `#2D6BA3` | 4.90 / 5.27 / 5.61 | white text on the fill: 5.61 |
| `focus` | = `action` | 4.90 / 5.27 / 5.61 | |
| `sev-critical` | `#CB1D22` | 4.91 / 5.27 / 5.62 | white text on the fill: 5.62 |
| `sev-high` | `#914C0B` | 5.66 / 6.08 / 6.48 | darkened twice, see below |
| `sev-medium` | `#6F5D1C` | 5.63 / 6.05 / 6.44 | darkened twice |
| `cam-healthy` | `#367353` | 4.92 / 5.28 / 5.62 | |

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

### 3.5 Footage tokens (F1)

| Token | Value | Contrast | Use |
|---|---|---|---|
| `video` | `#0A0B0A` | n/a | the well behind footage |
| `on-video` | `#E6E3DA` | 15.36 on `video`; 4.05 on a 60% `video` scrim over white | text and chips laid over footage |

The same values in both themes, for the reason in §3.4: night footage is black
whatever the page around it is. They replaced the legacy screens' `bg-black`
and `text-white` when Tailwind's default palette was removed.

### 3.6 Legacy colour names

The screens built before F0 say `bg-background`, `text-muted-foreground`,
`bg-primary`. Since F1 each is an alias of a semantic token in
`tailwind.config.js` (`background` is `canvas`, `primary` is `action` since
palette B,
`destructive` is `sev-critical`, and so on), so every old screen draws from the
measured palette in both themes without being rewritten first. A rebuilt screen
uses the token names; the aliases go with the last screen that needs them.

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

All faces are OFL-licensed and self-hosted through `@fontsource` (5.3.0),
which ships per-script subsets, so a page fetches only the ranges it uses.

| Face | Role | Why |
|---|---|---|
| **Atkinson Hyperlegible Next** (variable, 200 to 800) | the interface | drawn by the Braille Institute so characters cannot be confused |
| **Atkinson Hyperlegible Mono** | IDs, coordinates, the video timestamp | the same design in fixed width, for machine data only |
| **Noto Nastaliq Urdu** | Urdu prose: briefings, narration, the guard app | Nastaliq is the script Urdu readers expect; Naskh reads as Arabic |
| **Noto Sans Arabic** | short Urdu labels and buttons | Nastaliq's height breaks dense layouts |

**Why Atkinson Hyperlegible.** An operator twelve hours into a night shift
reads with tired eyes, and a camera ID read wrong sends a guard to the wrong
gate. Atkinson was designed for readers with low vision: I, l and 1 are
distinct, and zero is slashed, so `cam-01` and `cam-0l` cannot be confused. It
keeps the queue as compact as a condensed face would, without squeezing the
letters, and its mono companion means one family carries both text and data.
Tabular figures were checked in the browser before choosing it.

**What it replaced, and what else was tried.** The four candidates were
rendered side by side in the real queue layout, with the same rows, IDs and
lookalike characters:

| Candidate | Verdict |
|---|---|
| Archivo + IBM Plex Mono (first choice) | reads as a generic grotesque at 13 to 14px; Plex Mono is the stock "technical" pairing of generated designs; the condensed cut looked squeezed |
| B612 + B612 Mono (Airbus cockpit displays) | the best story, but only two weights, a wide set that costs density, and odd spacing around punctuation in the mono ("03: 14: 29") |
| Overpass + Overpass Mono (road-sign heritage) | I, l and 1 nearly identical; fails the test that matters most |
| **Atkinson Hyperlegible Next + Mono** | **chosen** |

**Monospace is for machine data only.** IDs, coordinates and the timestamp
burned over video. Elapsed times, confidence, counts and ratios use the
interface face with tabular figures. Monospace everywhere is the look of a
developer tool, and an operator console is not one.

**The slashed zero appears everywhere,** including in times such as 03:02.
That is deliberate: in a console where times, IDs and camera numbers carry the
meaning, a zero that cannot be read as O is worth the unfamiliar look.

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
- **Requirement IDs never break** across lines at their hyphens (`FR-M07-05`
  stays whole).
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
| `critical` | a CRITICAL arrives | **wailing siren**: one slow rise and fall over 1.7 s, then a 1.5 s rest | until Acknowledge or Recall, growing if ignored |
| `high` | a HIGH arrives | **two-tone chime**: high then low (660, 495 Hz), twice, bell-like | once, with the banner |
| `escalation` | an alert has waited 60 s (FR-M06-04) | **yelping siren**: the same voice, six sweeps in 1.6 s | once per escalation; F4 sets the repeat |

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
- **Urgent without being grating.** The first version was judged right in
  pattern and too loud to live with over a shift. Most of what makes an alarm
  unpleasant is energy at 2 to 4 kHz, where hearing is most sensitive, so the
  siren voice is a triangle wave low-passed at 1.8 kHz rather than a sawtooth,
  sweeping between 560 and 1000 Hz rather than 620 and 1240.
- **A CRITICAL starts soft and grows only if ignored.** The first wail plays
  6 dB down, and each repeat rises about 2 dB, reaching full on the fourth
  (about ten seconds). An operator who acknowledges at once hears one soft
  wail; one who does not hears it grow. The rest between wails keeps it from
  becoming a drone.

Measured by rendering each cue offline (RMS over the sound; "harshness" is the
energy above 2 kHz):

| Cue | Loudness, first version → now | Harshness, first version → now |
|---|---|---|
| CRITICAL, first wail | −20.2 → **−28.4 dB** | −26.8 → **−38.8 dB** |
| CRITICAL, after ~10 s ignored | −20.2 → −22.4 dB | −26.8 → −38.8 dB |
| HIGH chime | −25.5 → **−30.3 dB** | −39.9 → **−50.4 dB** |
| Unattended alert | −20.2 → −22.5 dB | −26.1 → **−39.2 dB** |

No cue peaks above 0.14, so nothing clips.

Synthesised with Web Audio rather than shipped as files: nothing to fetch, so
the cues work with the internet down, and tuning one is a reviewed code change.
`scheduleCue` renders any cue on an `OfflineAudioContext`, which is how the
levels above were measured. The specimen has a button for each.

**Open, for F3 and F4** (`FRONTEND_PLAN.md` §6 since 2.0: F3 answers an alert, F4 escalates one):

- **Arming after a reload.** Browsers keep audio suspended until the page gets
  a user gesture. A sign-in click satisfies that, but reloading a console that
  is already signed in does not, and the first CRITICAL afterwards would be
  silent. F3 must show when sound is not armed and arm it on the operator's
  first interaction.
- **A volume setting with a floor.** FR-M07-15 allows an operator setting for
  alert sound. The chime can be turned off; CRITICAL and the escalation siren
  can be turned down but never off, because NFR-PART-4 makes the siren the
  redundant channel.
- **The SRS conflict on HIGH's sound, decided 2026-10-16.** FR-M07-03 gives
  HIGH a chime; NFR-PART-4 says a siren fires "for HIGH alerts". NFR-PART-4 is
  read as covering every HIGH that goes unanswered: the chime plays on arrival,
  and if the alert is still pending after 60 s, the escalation siren fires.
  F3 wires the chime and F4 the escalation siren.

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
| `Button` | three weights; primary is steel blue (`action`), the one coloured button, the others carry no colour; Verify and Dismiss each take two steps (FR-M07-05) |
| `Kbd` | shortcut hints on the buttons that have them, as 18px key caps; Windows key names (Ctrl), since guard-room PCs run Windows |
| `StateBlock` | empty, loading, error, stale, offline, built once |
| `Field`, `FIELD` | a label above its control, a hint or an announced error below; the one control look for every form (F2) |
| `Select` | a native select in the field's look, its arrow drawn inside the padding (the browser's own sits against the border and differs by browser); the list stays native (F2) |
| `Dialog` | a form in a dialog, on Radix: focus trapped and returned, Escape closes (F2) |
| `ConfirmDialog` | the question before a change that is hard to take back; Cancel has focus, and it stays open until the change is made so a refusal can be read (F2) |

The specimen's data is the real `IncidentOut` shape with the seeded estate's
camera and zone names, at 03:14 on a weeknight. Each fixture exercises a case:
an auto-dispatched CRITICAL with a weapon flag, a panic press, a zone rule
corroborated by the model, an unassignable incident whose notifications failed,
a camera going offline, a stale unclassified event, and a LOW.

**Built on these in F1** (`src/app/shell/`, `src/app/states/`):

| Piece | What it settles |
|---|---|
| `StatusBar` | the one status header: the screen's name, the connection read from the socket itself (Connecting before it ever has, Live, then Reconnecting after a drop), the pending count asked of the server, a 24-hour clock in Pakistan time |
| `Sidebar` | since the redesign (§15): the screens the role may open, with icons and the active one marked in steel blue; who is signed in, the theme and sign-out at its foot; folds to icons |
| `SystemBanners` | three `Banner`s with no dismiss control, shown while their condition holds: internet link down, notifications failed, no guard to dispatch. Each names up to three incidents by class, camera and time |
| `ErrorBoundary` | a screen that throws shows `StateBlock`'s error with a reload, and recovers on navigation; the header and banners stay up |
| `QueryState` | every query's loading, empty, error (with a retry) and offline states through `StateBlock`, plus a stale notice while the socket is down; the partitioned state is the banner, so it is not repeated per screen |

**The sign-in (F2, scene 1).** F1's bare form read as too plain on review, and
the page before it as the opposite: glowing gradients, a radar sweep and
floating cards of alerts that never happened. The sign-in gets its presence
from what is true. Beside the form sits a panel in the camera frame's own dark
material (`bg-video`, scoped `data-theme="dark"` so its measured colours hold in
the light theme too): the name in Nastaliq at about twice a Latin line height,
what the system is, and a plate of live facts, the site's name and whether the
server answers (from the public discovery document) and the time in Pakistan.
Someone at a guard-room PC learns before typing anything whether signing in
can work. Chosen on review over a quieter one-column layout, with the name and
its meaning centred in the panel and the form centred in the page.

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
- **`src/guardrails/`** checks the whole app, not only the design system:
  - `copy.test.ts`: no em or en dash in any string, template or JSX text, or
    in the page title and description;
  - `offline.test.ts`: nothing loaded from another origin (NFR-PART-1);
  - `palette.test.ts`: no Tailwind default-palette colours;
  - `hex.test.ts`, with the ESLint rule in `eslint.config.js`: no raw hex.

  Files that predate a rule are listed with the phase that removes them, and
  each list may only shrink: a test fails when a listed file no longer needs
  its entry. Every guard was shown to fail on a planted violation.
- **`sound.test.ts`** (3 tests): a looping CRITICAL starts at half amplitude,
  rises to full on the fourth wail, and never exceeds full however long it is
  ignored.
- **`primitives.test.tsx`** (14 tests): every badge has a label and an icon, the
  icons differ per priority, only CRITICAL is filled; the row prints the source
  instead of 0% and names its flags; the CRITICAL dialog is an `alertdialog`
  with a name and description, Acknowledge has focus, and Escape never closes it.
- **`cx.test.ts`**: the class joiner keeps a type role beside a colour, lets a
  later class of the same kind win, and knows every type role and radius in
  `tailwind.config.js`.
- **axe-core in Playwright** (`e2e/`, `pnpm e2e`, a CI step): WCAG 2.2 AA at
  1280×720 with reduced motion. The specimen is also held to axe's
  best-practice rules, in both themes and with the CRITICAL dialog open. The
  shell's header and banners are audited on their own against the stack.
- **Tailwind's default palette is removed from the config** (F1 part 3a):
  `bg-blue-500` and `bg-black` generate nothing, and `palette.test.ts` still
  rejects them in source, with an empty legacy list.

## 13. Carried forward

- ~~**F1: configure `tailwind-merge`**~~ done in F1 part 1: `cx` registers the
  type roles and radii, and the app's `cn` is the same function.
- ~~**F1: fonts**~~ done in F1 part 1: the fonts load from the app entry, the
  Google Fonts link is gone, and Inter and JetBrains Mono are removed. The
  legacy tokens marked "removed in F1" go in part 3, with the palette.
- ~~**F1: `index.html` metadata**~~ done in F1 part 1: `darkreader-lock` and
  `color-scheme`.
- ~~**F1: theme on `<html>`**~~ done in F1 part 3a: `data-theme="light"` on
  `<html>`, or no attribute for dark (`src/app/theme/theme.ts`), so portals
  inherit it. The legacy `.light` class and its HSL variables are gone.
- ~~**F3: one header.**~~ done: the status header is the only one, and since
  the redesign the account, theme and sign-out live in the sidebar (§15).
- **F3: sound.** Arm audio after a reload, and the volume setting with its
  floor. **F4:** the escalation repeat and the NFR-PART-4 reading decided in §9.
- **F3: new-alert arrival motion**, within the 150ms rule.
- **F3: live video** fills the dark well with `object-contain`, so a letterbox
  stays dark.
- **F3: outdoor contrast** (NFR-USA-4) is measured on a phone in sunlight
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
| `video` and `on-video` tokens (F1) | footage needed a meaning, not `bg-black` |
| Legacy colour names aliased to tokens (F1) | the old screens adopt the measured palette before they are rebuilt |
| No dashes in interface text (1.1) | the user's review: dashes read as generated copy; enforced by `copy.test.ts` |
| Atkinson Hyperlegible replaces Archivo and IBM Plex Mono (1.2) | the user's review: the first pair read as generic; Atkinson won a side-by-side test on lookalike characters (§6) |
| Sounds softened (1.2) | the user's review: right pattern, too loud; harshness down 10 to 13 dB, CRITICAL starts 6 dB down (§9) |
| Palette B: cool graphite, steel-blue `action` and `on-action` (1.6) | the user's choice on 2026-12-08 from the palette proposal: the warm palette read as dull, and there was no colour for the next step (§3, §15) |
| Dark `sev-low` and `cam-offline` follow `ink-muted` again (1.6) | they kept the October grey when `ink-muted` moved to palette B |

## 15. The December redesign (2026-12-08 to 12-10)

The screens were rebuilt on palette B ahead of the final demo, judged on the
real console rather than on mockups, then swept at 1280, 1366, 1600 and 1920
wide (phone: 360, 390, 430) in both themes, with axe, overflow and console-error
checks on every screen.

- **Shell.** A sidebar for the screens and the account; the header keeps status
  only. Nothing scrolls the page itself: a screen scrolls inside `main`, which
  is positioned so screen-reader-only labels cannot stretch the document.
- **Console.** The camera wall fits its tiles to the space (the most columns
  within 12 % of the largest tile); a tile's label chip follows its own words,
  so an outline for an older HIGH never colours a "Normal". The decision's
  actions are pinned under the evidence. The HIGH card sits at the camera
  area's bottom right, clear of the queue and the banners' buttons.
- **Records and review.** The incident record leads with a progress summary
  and response times; analytics with headline figures against the window
  before; the audit log in words ("Signed in", not `LOGIN`). A guard's panic is
  named "Panic button" everywhere (`incidentName`), not "Unclassified anomaly".
- **Admin.** Steel-blue selections throughout; zones drawn solid in steel blue
  over footage.
- **Guard app.** The same tokens (`lib/theme.ts`); tabs with an assignment
  opening as its own page; a progress line, directions, and the decline and
  resolve choices on a sheet from the bottom; text aligned with the screen's
  direction, so English names sit with their Urdu labels.

