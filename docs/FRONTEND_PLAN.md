# Nigraan — Frontend Plan (task 6.0)

> **Version:** 2.20
> **Date:** 2026-11-27
> **Branch:** `feat/fe-restructure`
> **Status:** **F0 done 2026-10-16; F1 done 2026-10-21**, closed on the user's
> review with the sign-in's redesign moved to F2. **The phases after F1 are
> re-planned by user journey, in the order people meet the system** (§6): F2
> sets up the estate, F3 answers an incident end to end, F4 shows it failing
> safely, F5 investigates, F6 reviews. **F2 to F6, the project page (F8) and
> the hardening (F9) built 2026-10-22 while the user was away, each exit
> journey passing; their review pending (§12).** F7 is retired. What stays
> open is listed under F9.

This is the single record for the frontend restructure. `IMPLEMENTATION_PLAN.md`
tracks 6.0 as ten one-line rows (6.0a–6.0j, one per phase below, 6.0h now
retired); everything
else lives here — the design decisions, the phases, the backend work they need,
and a matrix placing **every requirement in the SRS** and **every API route**.

---

## 1. How nothing gets missed

A plan that relies on care to stay complete stops being complete the first time
someone is busy. So completeness is checked by the build.

- **§8 lists every one of the 247 requirement IDs in `SRS_v2.md`** — all 183
  functional and 64 non-functional — not only the obviously visual ones. Each
  row is placed in a phase with the screen that satisfies it, or marked `n/a`
  with the reason it has no UI surface. There is no judgement about "which
  requirements count as frontend" for a requirement to fall through.
- **§9 lists every route in the live OpenAPI schema** and the screen that uses
  it.
- **`nigraan-backend/tests/test_frontend_plan_coverage.py` fails CI** if:
  - an SRS requirement ID is missing from §8, or §8 lists an ID the SRS no
    longer defines;
  - an API route is missing from §9, or §9 lists a route that no longer exists;
  - a phase or status value is outside the vocabulary below.
- A new requirement or a new endpoint therefore cannot land without being
  placed here, and a status cannot quietly drift into free text.

**Updating a row:** change its status to `done` in the same commit as the code
that satisfies it, once it has been verified against the running stack.

**Status vocabulary:** `todo` · `in progress` · `done` · `needs Bn` (blocked on
backend item *n* in §7) · `n/a` (no UI surface; the reason is in the row) ·
`deferred` (COULD-priority and not planned; the reason is in the row).

**Phase vocabulary:** `F0`–`F9`, or `—` for rows with no UI surface. A row
spanning two phases lists both, comma-separated.

---

## 2. Starting point (measured 2026-10-11)

- **The current theme is the generic AI-dashboard look**: navy `#08111F`,
  electric blue `#5485E5` with a glow token, gradients, Inter + JetBrains Mono.
  The landing page alone carries 29 gradient, blur and glass references.
- **14 of 44** installed UI primitives are imported anywhere.
- The frontend calls **17 of 43** endpoints. About 15 web-facing routes have no
  screen: the whole assistant (O-7), admin AI configuration, backups (O-17),
  exports, coverage gaps, missed detections, the Re-ID trail.
- Only `/operator` and `/command` have real content; `/admin` and `/analytics`
  are placeholders.
- **Kept, because it carries real knowledge:** the symmetric verify/dismiss
  interaction-cost test, the zone polygon validators and their tests, the socket
  handling, and the API slices (regenerated from OpenAPI).
- **Rebuilt:** presentation, structure and styling. Restyling the current
  components in place would keep their generic structure.

---

## 3. Approved design direction

### 3.1 Principles

The SRS sets the brief (§4.1 UI conventions, NFR-USA-1…7): dark-themed; colour
always paired with a non-colour encoding; a persistent system-status header;
keyboard-operable alert actions; web dashboards in English; Urdu right-to-left
on mobile **and in assistant output, including the assistant panel on the web**.

- **Colour means something or it isn't there.** The chrome is neutral; hue is
  reserved for severity, camera health and selection.
  - **Red belongs to CRITICAL alone.** An offline camera tile is grey with a
    struck-through icon, not red — offline cameras already arrive as incidents
    in the queue (FR-M02-04a) with their own severity.
  - **LOW is neutral grey.** It has not earned attention.
- **Low glare for long shifts.** No pure black, no glow, no gradients. Warm
  graphite rather than navy. Main text at roughly 14:1 — past AAA and
  deliberately below the 21:1 of white on black, which glares over a shift.
- **Density with hierarchy.** Up to 16 tiles and a queue on one screen.
  Tabular figures wherever data lives; monospace only for IDs, coordinates
  and the timestamp over video.
- **Works with the internet link down** (NFR-PART-1). Fonts, icons and map
  tiles are served by the edge server; nothing loads from a CDN.

### 3.2 Colour tokens (dark, primary)

Contrast measured against canvas / panel / raised. 4.5 is the WCAG AA bar for
body text, 3.0 for large text and UI shapes, 7.0 for AAA.

| Token | Value | Contrast | Use |
|---|---|---|---|
| `surface-canvas` | `#0E0F0E` | — | page background |
| `surface-panel` | `#151715` | — | panels |
| `surface-raised` | `#1C1F1C` | — | raised, hover |
| `line` | `#2A2E2A` | — | 1px dividers; no shadows |
| `text` | `#E6E3DA` | 15.0 / 14.0 / 13.0 | body text (bone, not white) |
| `text-muted` | `#8A8F88` | 5.8 / 5.5 / 5.0 | secondary text |
| `focus` | `#8DB8C8` | 9.0 / 8.4 / 7.8 | selection and focus **only** |
| `sev-critical` | `#E7555A` | 5.35 / 5.02 / 4.63 | CRITICAL only (was `#E5484D`, 4.3 on raised) |
| `sev-high` | `#EF8A2B` | 7.6 / 7.2 / 6.6 | HIGH |
| `sev-medium` | `#CFAE3E` | 8.9 / 8.4 / 7.7 | MEDIUM |
| `sev-low` | = `text-muted` | 5.8 / 5.5 / 5.0 | LOW, deliberately quiet |
| `cam-healthy` | `#4A9E73` | 5.9 / 5.5 / 5.1 | camera health only |
| `cam-degraded` | amber ring + "Degraded" | — | never colour alone |
| `cam-offline` | `text-muted` + struck icon | — | red is reserved |

- **Resolved in F0:** `sev-critical` measured 4.3:1 on `surface-raised`. Both
  remedies were taken: the red is lightened to `#E7555A` (4.63), and CRITICAL
  is the only filled badge, with dark text on it (5.35; white measured 3.6). F0
  also added `line-strong` for control borders (≥ 3.1:1; `line` is decorative)
  and `on-critical`. Final values for both themes, measured:
  `DESIGN_SYSTEM.md` §3.
- **Colour-blind safety:** CRITICAL and HIGH look alike to red-green
  colour-blind users. In dark they differ strongly in luminance (5.35 vs 7.63);
  in light they do not (5.02 vs 5.79), and there the filled-versus-outlined
  weight, the shape and the label separate them. Every state carries an icon and
  label (NFR-USA-6).
- **Light theme** for the society manager's office and for print (FR-M08-06,
  FR-M09-04): paper `#F4F2EC`, ink `#141513` (16.4:1), with the state colours
  darkened to hold contrast — HIGH and MEDIUM further than plain contrast
  needed, because their badges set text on its own 10% tint.

### 3.3 Typography (all OFL, self-hosted)

- **Atkinson Hyperlegible Next** (variable, weights 200 to 800) for the
  interface. Drawn by the Braille Institute so characters cannot be mistaken
  for one another: I, l and 1 differ, and zero is slashed.
- **Atkinson Hyperlegible Mono**, its companion, for machine data only: IDs,
  coordinates and the timestamp over video.
- **Approved 2026-10-16**, replacing Archivo and IBM Plex Mono after a
  side-by-side review in the real queue layout. Those read as the generic
  pairing of generated designs; B612 and Overpass were also measured and
  rejected (`DESIGN_SYSTEM.md` §6).
- **Noto Nastaliq Urdu** for Urdu prose — briefings, narration, the mobile app
  — because Nastaliq is the script Urdu readers expect.
- **Noto Sans Arabic** for short Urdu labels, where Nastaliq's height breaks
  dense layouts.
- Nastaliq needs roughly twice the line height, so it is designed in from F0,
  not retrofitted. F0's specimen checks the Urdu-specific letters
  ٹ ڈ ڑ ں ے render.
- Scale: 12 / 13 / 14 / 16 / 20 / 24 / 32. Tabular numerals on by default in
  data surfaces.

### 3.4 Shape, motion, sound and voice

- Corner radius 2–4px. Panels separated by 1px lines. A 4px spacing grid. One
  icon set at one stroke weight.
- Motion only for state change — a new alert arriving, the CRITICAL modal — at
  most 150ms, honouring `prefers-reduced-motion`. No decorative animation.
- **Sound is part of the system.** Two families: a siren means act now, a
  chime means look. CRITICAL sounds a wailing siren until acknowledged; HIGH a
  two-tone chime (FR-M07-03); an alert unattended for 60 s a yelping siren
  (FR-M06-04). Designed and measured, not a generic beep, and quiet enough to
  live with over a shift: a soft siren voice, and a CRITICAL that starts 6 dB
  down and grows only if ignored (`DESIGN_SYSTEM.md` §9).
- **Voice:** plain operational English in sentence case. 24-hour Pakistan time.
  Relative times with the absolute time on hover. No exclamation marks, no
  "Oops", no filler. **No em or en dashes and no "X, not Y" slogans in
  interface text**, enforced by `copy.test.ts`.

### 3.5 Platform targets

- **Web:** Chrome, Firefox and Edge at a minimum of **1280×720** (NFR-POR-2),
  designed up to 1920×1080 and 2560-wide control-room monitors.
- **Mobile:** Android 10+ and iOS 14+ (NFR-POR-3); 44px touch targets and
  outdoor contrast (NFR-USA-4).
- **Offline:** every surface keeps working with the internet physically
  disconnected (NFR-PART-1); the partitioned state is always shown
  (NFR-PART-3).

---

## 4. Guardrails against generic design — enforced in code

- **Tailwind's default colour palette is removed.** Classes such as
  `bg-blue-500` do not exist; only semantic tokens do (`sev-critical`,
  `cam-offline`, `surface-raised`).
- **A lint rule rejects raw hex values** in components.
- **Banned:** gradients, glow, glassmorphism, backdrop blur, neon, pill-shaped
  everything, drop-shadow cards, sparkle icons for the assistant, emoji,
  decorative illustration, lorem ipsum.
- **No marketing page inside the console.** The root route goes login → role
  home. A project page, if wanted for the FYP, is F8 and follows this system.
- **Real data only.** Every screen is built against the live API and ships
  designed empty, loading, error, stale and offline states.
- **Design review** against this section is part of every phase's exit.

---

## 5. Quality gates — what "top tier" means here

- **Accessibility:** WCAG 2.2 AA contrast; zero axe-core violations in
  Playwright; the full alert workflow operable by keyboard; focus trapped and
  changes announced in modals (NFR-USA-7).
- **Realtime:** a new alert visible within 1 second of broadcast (FR-M07-02),
  measured in Playwright.
- **Performance:** dashboards load within 2 seconds (NFR-PER-6); the camera
  grid holds 5 FPS per tile at 4×4 without delaying the queue (FR-M07-01);
  off-screen tiles pause; route-level code splitting; a JS budget for the
  operator route.
- **Correctness:** API types generated from the live OpenAPI schema; CI fails
  if the frontend drifts from the API.
- **Interaction cost:** verify and dismiss take the same number of actions
  (FR-M07-05; the existing test is kept).
- **Consistency:** visual-regression snapshots of key screens, both themes.

---

## 6. Phases

F0 and F1 run strictly in order. **From F2 the phases follow the people who
use the system, in the order they meet it** (decided with the user on
2026-10-21, replacing a module-by-module order): an administrator sets the
estate up (F2), an incident is answered end to end (F3), the same loop is shown
failing safely (F4), an incident is investigated (F5), and the results are
reviewed (F6). Each phase is one user journey, built scene by scene, and each
ends in a story that can be watched from start to finish and told in
`DEMO_SCRIPT.md`. The first order (operator console, map, assistant, admin,
analytics, mobile) could not show the product's main story, from a detection to
a guard resolving it, until its mobile phase near the end. The project page
(F8) and hardening (F9) still close the work.

The phase IDs are kept, so the matrices and `IMPLEMENTATION_PLAN.md`'s rows stay
stable: F2 to F6 are the journeys, and F7 is retired, its mobile work split
between F3 and F4.

**Two rules for journeys.** A screen a journey touches for the first time is
rebuilt completely on the design system, with no legacy left in it; later
journeys add to it rather than revisit it. And the guard app is built in
English and Urdu, right to left, from its first screen, because retrofitting
right-to-left layout reworks every screen.

Each phase exits only when its Playwright journey passes against the running
stack, axe is clean, screenshots are reviewed in both themes, the design-review
checklist (§4) passes, its rows in §8 are marked `done`, and its section of
`DEMO_SCRIPT.md` is written from a run of it.

**Requirement rows per phase** (a row spanning two phases counts in both):

- **F0** Design language — 2
- **F1** Foundation — 23
- **F2** Set up and run the estate — 22
- **F3** Respond to an incident — 54
- **F4** When things go wrong — 22
- **F5** Investigate and report — 26
- **F6** Review and improve — 24
- **F7** Retired — 0
- **F8** Project page — 0
- **F9** Hardening — 2
- **—** no UI surface — 91

**Status at creation:** 120 todo · 37 blocked on backend items · 88 n/a · 2 deferred.

### F0 — Design language (no product code) · 6.0a

- Tokens for dark and light, type scale, spacing, icons, motion, sound, voice.
- A specimen route showing real components with real data shapes: severity
  badges, an incident row, a camera tile in each health state, the CRITICAL
  modal, the HIGH banner, an Urdu paragraph in Nastaliq.
- Resolves the `sev-critical` contrast fix (§3.2).
- `docs/DESIGN_SYSTEM.md` records each decision and its reason — it doubles as
  design rationale for the FYP report.
- **Exit:** sign-off on the specimen. Nothing else starts before it.
- **Done 2026-10-16**, signed off on the specimen after two rounds of review
  that changed the typeface (Atkinson Hyperlegible), the sounds (softer, a
  CRITICAL that grows only if ignored) and the copy (no dashes or slogans).
  Delivered in `src/design-system/`: tokens for both themes, Tailwind roles,
  self-hosted fonts, nine primitives, the `/design` route (development builds
  only) and `scripts/shoot-specimen.mjs`. **axe-core: 0 violations** (WCAG 2.2
  AA and best practice) in both themes and with the CRITICAL dialog open. 139
  frontend tests, including guards for contrast, interface copy and sound
  levels. Hand-offs are in `DESIGN_SYSTEM.md` §13, among them **F2 arming alert
  sound after a reload** and **F1 opting the console out of Dark Reader**.

### F1 — Foundation (architecture, no new screens) · 6.0b

- Structure by domain (`incidents`, `cameras`, `zones`, `guards`, `evidence`,
  `assistant`, `admin`, `analytics`, `auth`), a design-system layer and an app
  shell. The 30 unused primitives deleted. A domain's folder appears with its
  first code: `system` joined in part 3b, and `assistant` and `admin` arrive
  with F4 and F5.
- Semantic tokens in Tailwind with the default palette removed; the hex lint
  rule.
- Generated API types everywhere; CI runs the drift check.
- Cookie login with CSRF protection, with a token path kept for the mobile app
  (B1). localStorage tokens removed.
- App shell: persistent status header (connection, partition banner, operator,
  pending count, clock), role-based routing, error boundaries, one realtime
  service, the persistent UNASSIGNABLE and NOTIFICATION_FAILED banners.
- Loading / empty / error / stale / offline / partitioned states built once.
- Self-hosted fonts and icons; no CDN anywhere.
- Playwright harness against the stack.
- **Exit:** login to role home works end to end on cookies.
- **Part 1 of 3 done 2026-10-16: the checks, before any code moves.**
  - **API drift check.** `make openapi` dumps the schema from the running API
    into `src/types/openapi.json` and regenerates `api.ts` from it.
    `test_openapi_snapshot.py` fails when the API changes without the snapshot,
    and `api.drift.test.ts` when the types fall behind it. Neither needs a
    server, so both run in CI. The committed types had drifted to **23 of the
    34 paths**, and the old `types:check` script could never pass: the
    pre-commit hook reformatted the generated file it compared against.
    Generated files are now excluded from Prettier.
  - **Guardrails in `src/guardrails/`**, each with a legacy list that may only
    shrink and names the phase that empties it: no dashes in any interface
    string or the page title (all 37 legacy strings rewritten); nothing loaded
    from the internet (the command map's OpenStreetMap tiles listed for F3); no
    default-palette colours (15 legacy files); no raw hex, as an ESLint rule (4
    legacy files). Each was shown to fail on a planted violation.
  - **`tailwind-merge` knows the type roles and radii**, and `cn` and `cx` are
    one function. Not one class changed across the specimen's 2,640 elements.
  - **No CDN.** The Google Fonts link is gone; the approved fonts load from the
    app entry for every screen, with the legacy font names pointed at them, and
    the unused Inter and JetBrains Mono packages are removed. `index.html` opts
    out of Dark Reader and declares its colour scheme.
  - **Browser tests**: Playwright with axe-core (`pnpm e2e`, and a CI step), at
    1280×720 with reduced motion, so audits read colours at rest rather than
    mid-fade. Four tests: the specimen in both themes, the CRITICAL dialog, and
    sign-in. They found a real contrast failure on the legacy sign-in footer
    (4.16:1), now fixed.
  - **Left for parts 2 and 3:** cookie auth (B1); structure by domain, the app
    shell and shared states; generated types replacing the hand-written ones;
    removing the default palette and legacy tokens; theme on `<html>`.
- **Part 2 of 3 done 2026-10-16: the web session on cookies (B1).**
  - **Server.** `/auth/session` signs in, restores, refreshes and signs out,
    setting `HttpOnly`, `SameSite=Strict` cookies; the body carries the user,
    the CSRF token and the access expiry, never a token. The CSRF check lives
    in `get_current_user`, so every protected state-changing route has it, and
    a refusal is audited. The mobile app keeps `/auth/login` and friends.
  - **Two bugs this fixed.** `/auth/refresh` revoked the old refresh token and
    never issued a new one, so every session ended about thirty minutes in; it
    now rotates, and a replayed token after a 20-second grace revokes every
    session for that user. And signing out only cleared the tab: the refresh
    token stayed live for seven days.
  - **Client.** No tokens in the store or in `localStorage` (and the old key
    is deleted); the page talks to its own origin through the dev proxy; the
    CSRF header is added to every state-changing request; the session is
    restored on load and renewed a minute before expiry; the socket connects on
    the cookie.
  - **Found by the browser tests:** a signed-out page's reload check finished
    after a quick sign-in and signed the new session back out. Fixed with a
    session epoch, and by not asking the server at all when no CSRF cookie
    exists.
  - **Verified:** 23 backend tests against the running stack, the full suite
    green, and 4 browser journeys (sign-in with the tokens out of script's
    reach, reload and expired-cookie restore, socket on the cookie, server-side
    sign-out).
  - **For deployment (F9):** a reverse proxy must serve the app and forward
    `/api` and `/socket.io` on one origin, as the dev server does; and
    `COOKIE_SECURE` stays on, which needs TLS for anything but localhost.
- **Part 3a done 2026-10-16: the clean-up, the palette, sign-in, the structure
  and the realtime service.**
  - **Dead code out.** 31 shadcn primitives nothing imported (the plan said
    "30"), four dead components, nine stock images, an unused Redux slice, and
    25 npm packages that only that code used, found by walking the import
    graph from `main.tsx` rather than by grepping names.
  - **The default palette is gone** from the Tailwind config, not just
    discouraged: `bg-blue-500` and `bg-black` generate nothing. The legacy
    colour names (`bg-background`, `bg-primary`…) are aliases of the semantic
    tokens, so every old screen now draws from the measured palette in both
    themes; `video` and `on-video` carry footage and its overlays. The theme is
    one attribute on `<html>`. The palette guard's legacy list is empty.
  - **Sign-in rebuilt** on the design system, and the landing page removed (no
    marketing page in the console; F8 builds the project page). Sign-in now
    names the lockout time and the rate limit (FR-M01-04, NFR-SEC-6) instead of
    one generic failure, lists the real seeded accounts in development, and
    turns a field guard to the mobile app instead of looping.
  - **Structure by domain.** `src/domains/{auth,incidents,cameras,zones,guards,
    evidence,analytics}` hold each domain's API slice and logic; `src/app/` the
    shell, theme and preferences; `src/realtime/` the socket; and the screens a
    later phase replaces live under `src/legacy/`, so new code and code waiting
    to be replaced cannot be confused. 77 files moved by a script that rewrote
    every import; TypeScript passed on the first run.
  - **One realtime service**, mounted once by the shell: connected while signed
    in, recovered when the server drops the socket (re-authorisation, FR-M01-14;
    revocation, FR-M01-13), and keeping every screen's cache live. A browser
    test shows a guard's panic reaching the operator's console as
    `incident:created` (FR-M06-07). **For F2:** the event arrived 2.7 s after
    the press and the queue refetch took another 1.4 s on a loaded machine;
    FR-M07-02's one second wants the queue to render from the event itself.
- **Part 3b done 2026-10-21: the app shell, the banners, the shared states and
  the load budget. F1 is done:** sign-in lands each role on its home, on
  cookies, in the browser against the stack.
  - **One status header on every screen** (FR-M07-11): the connection, read
    from the socket itself; the pending count, asked of the server; the time
    in Pakistan; who is signed in; the theme; sign-out. Navigation lists only
    the screens the role may open, and every route checks the role again, so a
    command user who types `/admin` lands back on their home (FR-M01-02). Each
    screen has an error boundary that resets on navigation.
  - **Three banners that stay while their condition holds** and have no
    dismiss button: the internet link is down (FR-M07-11, NFR-PART-3),
    notifications failed (FR-M06-11, NFR-REL-4), and no on-duty guard to
    dispatch (FR-M06-04b). Each counts every open incident with the flag and
    names up to three by class, camera and time. The server side is B12 and
    B13 (§7).
  - **Shared states**, built once: loading, empty, error with a retry, offline,
    and a stale notice while the socket is down. The partitioned state is the
    shell's banner.
  - **Load budget.** Each screen loads on demand, so the sign-in page downloads
    178 KB gzip instead of 444 KB. `pnpm budget` fails CI above 200 KB; that is
    F1's share of NFR-PER-6, and F9 audits the two seconds.
  - **Revocation reaches an open console** (FR-M01-13): a stolen refresh token
    replayed after the grace window revokes the user's sessions, and the open
    console signs itself out inside the requirement's five seconds without
    anyone touching it. Re-authorisation (FR-M01-14) is tested with the socket
    faked: a server-side close renews the session and reconnects, or signs out
    when the session is gone.
  - **Found by the browser tests: a sign-in froze the API.** The password
    check (bcrypt at cost 12) ran inline in the async handler, so for its whole
    duration the API answered nothing: no request, no socket handshake, no live
    alert to any console. Measured in the container under the demo pipeline's
    load, `/health` waited 1.1 s behind each sign-in, and two tests signing in
    at once ran out of time waiting for their sockets. The check now runs in a
    worker thread (bcrypt releases the GIL), and a test fails if it moves back
    onto the event loop. The worst wait fell to 0.3 s, against 50 ms with no
    sign-in; what holds the remainder is not yet found.
  - **Dead code found on the way:** the web client's `/auth/me` query, unused
    since the session resource returns the user. The route stays, for F7.
  - **Verified:** 176 frontend unit tests; 13 browser journeys against the
    stack; 17 backend tests for B12 and B13 and 101 for sign-in, sessions,
    sockets, rate limits and revocation, against the stack; axe clean on
    the header, the banners and the landmarks of each role's home; the type,
    lint, format and bundle checks.
  - **Left for F2.** The legacy console still draws its own header under the
    shell's, with a pending count limited to the 100 incidents it loaded (60
    where the shell shows 1,846) and a clock on the machine's time zone; its
    sidebar and queue are two unlabelled `<aside>` landmarks (axe
    `landmark-unique`). F2 replaces all three.
- **Close-out, opened 2026-10-21 after review.** F1 closes only when each item
  below is done. Decided with the user: every defect in F1's own work is fixed
  in F1, and what belongs to a later phase is written into that phase.
  1. **The revocation test can sign other tests out.** It revokes every
     session of the shared operator account, and eight other tests sign in as
     that operator, so with two workers any overlap signs them out. It must
     run with nothing else signed in as its account. **Done:** it revokes the
     society manager, which no other browser test uses, and its first test
     fails if another spec ever signs in as that account.
  2. **The suite signs in too often to survive load.** About ten full bcrypt
     sign-ins a run, measured at up to 11 s each under the demo stack's load
     against a 10 s limit. Tests that are not about sign-in reuse a session
     made once per worker; the ones that are get a wait sized to bcrypt.
     **Done:** `e2e/fixtures.ts` makes one session per account per worker,
     replaced after ten minutes so no page ever rotates a shared refresh
     token; three tests sign in through the form, and the lazy screens are
     warmed before the run. 14 of 14 passed in 1.9 minutes with the host at
     60 to 84% CPU, where the same suite had taken up to 8.4 minutes and
     failed five sign-ins.
  3. **Socket recovery can be skipped.** One limit of once per 30 s covers both
     a refused handshake and a server-side close, so a revocation within 30 s
     of an API restart is never noticed by the open console (FR-M01-13's five
     seconds). A server-side close must always be recovered; only repeated
     refusals are limited. **Done:** refusals keep their once-in-30-seconds
     limit, server-side closes have their own (five a minute, against a server
     that keeps closing a session it accepts), and a close that arrives during
     a renewal gets one more check after it. Three new tests; the first failed
     on the old code.
  4. **The partition banner's live path is tested only in pieces.** Nothing
     shows the probe failing, the state reaching Redis, `system:uplink`
     reaching a socket and the banner appearing and clearing without a
     reload. **Done:** a live backend test runs the Celery task's own round
     with the real probe pointed at a closed port, then at a listening one,
     and a real socket hears `down` then `up` while the status route agrees;
     `SystemBanners.test.tsx` shows the event raising and clearing the banner
     with no reload, and fails if the service stops listening for it; Beat was
     seen updating the state every 15 seconds.
  5. **A sign-in still holds the API for about 0.3 s** after the bcrypt fix,
     cause unknown. Re-measured on a quiet machine first: contention closes
     it, anything else is profiled. **Closed, no change needed:** with the
     pipeline and camera simulator paused (33% CPU) the worst wait during a
     sign-in was 31 to 44 ms against an 11 ms baseline, the thread hand-off
     measured in isolation; at 73% it was 80 to 182 ms. The 0.3 s was
     contention.
  6. **O-29: sign-in timing reveals which emails have accounts.** An unknown
     email is refused without a bcrypt check. **Done:** it is checked against
     a stand-in hash at the configured cost, made once per process; measured
     afterwards at 701 ms for an unknown email against 742 ms for a real
     account, where it had been 171 ms against a full bcrypt check. The
     lockout message still names a locked account, by the SRS's choice
     (FR-M01-04), after several failures the per-IP budget bounds. Two
     rate-limit tests sent their bursts one by one and, with each refusal now
     a bcrypt check, outlasted the one-minute window; they send them at once.
  7. **Tidy-ups.** The jsdom request shim moves into the shared test setup;
     this section's domain list notes that `assistant` and `admin` arrive with
     F4 and F5. **Done.**
  8. **Found by the full backend suite**, run for the first time since part
     3b: B12 added a Beat timer without adding it to the test that asserts
     the whole schedule, a regression part 3b's targeted runs missed; and the
     new live uplink test used `127.0.0.1:8000` as its listening target,
     which listens only inside the API's container, while `make test` runs in
     a one-off container. Both fixed, and the uplink timer moved beside the
     other frequent sweeps. **Done.**
  9. **Then the exit itself:** one clean full browser run, one clean full
     backend run, and the user's review of the shell in both themes against
     §4. **Runs done 2026-10-21:** the browser suite 14 of 14 in 2.3 minutes
     with the whole demo stack running; the backend suite 1,491 passed and 0
     failed in seven batches; 180 frontend unit tests; the plan checks 15 of
     15. Twelve screenshots taken for the review (sign-in, the operator
     console, all three banners, the reconnecting state, command and the
     analytics placeholder, in both themes). **Reviewed by the user
     2026-10-21:** the shell accepted and F1 closed; the sign-in, judged too
     plain, is redesigned as F2's first scene; the legacy console is reviewed
     when F3 rebuilds it. The two open questions from the review went to the
     phases they belong to: grouping repeated banner examples (F4), and a
     manager account for browser tests (F6). **F1 done.**

### F2 — Set up and run the estate (administrator) · 6.0c

The real-life start. Before anything is detected, someone signs in, creates the
accounts, adds the cameras and draws the zones. The demo opens here, on an empty
estate, and every later phase runs on what this one creates. The seed stays for
tests and quick resets.

1. **The first sign-in, redesigned.** F1 rebuilt sign-in as a plain form, and
   on review the user found it too bare. It gains presence from real content
   rather than decoration: the Nastaliq wordmark (نگران, *the one who keeps
   watch*), which system this is (`SITE_NAME`, from the discovery document the
   guard app already reads before signing in), whether the server can be
   reached, and the time in Pakistan. The decorative panel F1 removed (glowing
   gradients, a radar sweep, floating cards of invented alerts) stays gone. Two
   or three directions are shown as screenshots for a choice before one is
   built.
   **Done 2026-10-22, on the user's review.** The split layout was chosen
   over the quieter one-column one, which is removed; on review the name was
   centred in the panel, the form centred in the page, and the development
   accounts under the form removed (the seed prints them, and the demo
   script lists them). The camera frame's dark panel (dark in both themes)
   sits beside the form: the Nastaliq wordmark, the name and its meaning, one line on what the
   system is, and a plate with the site's name and whether the server answers
   (the discovery document, checked every 15 s; anything that is not Nigraan's
   answer reads as unreachable) and the time in Pakistan, with what to do when
   the server does not answer. The dev proxy now forwards `/.well-known`. axe clean in both themes; the sign-in
   journeys test the panel against the server's own discovery document and
   with the server gone. The full browser run found a race in an older
   session test (it cleared the access cookie before the restored page had
   settled, so the page's own refresh was cut off by the next reload), fixed
   by letting the page settle; and behind it a real if rare defect, B17, fixed
   in this scene because it is sign-in's own. The browser suite's default
   wait went from 10 s to 20 s after a session check was measured at 11.5 s
   with the demo stack holding the host near 100% CPU; the journeys prove
   behaviour, and speed has its own measurements.
2. **Accounts.** The administrator creates the operator, command, guard and
   manager accounts and assigns their roles; locks, unlocks and resets a
   password. Every change is audited, and a role change, a lock or a
   deactivation signs that person out everywhere within five seconds (B2,
   FR-M01-13). Every password set here meets the password rules, and a
   refusal says why (B21, FR-M01-18).
   **Done 2026-10-22.** The accounts screen lists every account with its
   role, its state in words (active, locked, paused after wrong passwords, a
   password change pending, deactivated) and its last sign-in, finds by name,
   address or badge, and keeps deactivated accounts out of the way until
   asked. A new account and a new first password both come with a generated
   password that reads unambiguously, shown once after saving to hand over.
   The person is sent to choose their own at their first sign-in, and the
   server refuses everything else until they have, the live socket included
   (FR-M01-19, decided with the user). Accounts are deactivated, never deleted
   (FR-M13-02 as amended, decided with the user). An administrator cannot
   lock, deactivate, demote or reset their own account. Locking, deactivating,
   a role change and a new password each end the person's sessions, and the
   browser journey shows a locked person's open console signing itself out
   inside five seconds. Found on the way: `alembic check` had failed since
   migration 015, whose index the `Incident` model never declared; declared,
   so the check now covers migration 020 too.
   **Revised 2026-10-22, on the user's review** (and again 2026-10-18: the
   home below gave way to counts on the administration tabs and the header's
   *Admin* tab, `/admin` opening *Accounts*; SRS 2.10). The administrator gains a
   home (`/admin`, FR-M13-16): what needs them now, then the estate in the
   order it is set up and run, each part with its live state and its screen;
   steps 4 to 7 link their screens from it as they land, and the accounts
   screen moves to `/admin/accounts` under an administration bar. Badge
   numbers become staff IDs (FR-M13-02a, migration 021): the server gives the
   next `NG-0007` at creation, the form shows it beforehand, and nobody edits
   it. The generated first password grows to four groups of four with a
   digit; composition rules were weighed and declined with the user (FR-M01-18
   as clarified). A console password reset (`make reset-password`,
   FR-M01-05a) closes the one account with no recovery, the only
   administrator's; building it found `make unlock` had never cleared the
   Redis failure count (it passed a client imported before it existed), now
   fixed and tested. On the screen: a design-system `Select` with its arrow
   inside the padding, a status filter with counts in place of the
   deactivated checkbox, states as a dot and a word (locked in red), a row
   menu behind a three-dot button centred in its row, a firmer rule under the
   table header, and on a `page` screen the banners in the page's column.
3. **Signing in safely.** Added 2026-10-22 after a review of sign-in security
   with the user (SRS v2.6). The administrator and security command enrol an
   authenticator app at their first sign-in, receive single-use recovery codes,
   and give its code at every sign-in after; a console command resets a lost
   one (B20, FR-M01-12). Every session ends twelve hours after its sign-in,
   with a warning five minutes before (B18, FR-M01-16). The administrator,
   command and manager are signed out after fifteen idle minutes, warned a
   minute before; the operator console is exempt, because a quiet console must
   keep its alerts (B19, FR-M01-17).
   **Done 2026-10-22, while the user was away (their review pending).**
   After the password, an administrator or security command gives the
   six-digit code their authenticator shows, or a recovery code, on a page of
   its own; an account without one sets it up at that point: a QR code drawn in
   the page, the key to type, the first code to confirm it, and ten recovery
   codes shown once with copy and download. The accounts screen marks those
   still to set up and can reset someone else's for a lost phone; `make
   reset-totp` resets any. Every sign-in starts a session the server holds to
   twelve hours, and to fifteen idle minutes for administrator, command and
   manager: a dialog asks "Still there?" a minute before, a notice warns five
   minutes before the twelve hours, and the sign-in page then says which limit
   ended it. Browser journeys reach both limits by moving a real session's
   record in Redis. **Decided in the user's absence, open to review:** the
   development administrator and command share a published authenticator
   secret (`app/seed.py`); another administrator may reset an authenticator
   (SRS v2.9); a reused code is refused but not counted as a wrong one; a
   password change keeps the session's original start.
4. **Cameras.** The eight cameras are added with Test Connection, a location and
   the sub-stream choice. The RTSP address is never shown again (FR-M02-05), and
   a new camera reaches the running pipeline without a restart (B3).
   **Done 2026-10-22, while the user was away (their review pending).** The
   cameras screen (`/admin/cameras`) shows each camera with what it sees now
   (the pipeline's latest frame), its health, when the pipeline last heard
   from it, the stream watched and its position; adding one tests the address
   first (the frame and its size, or a reason in words), and the pipeline
   starts watching it within seconds, which the browser journey proves by the
   new camera's own frame appearing. Editing never shows the saved address; a
   camera taken out of service is kept and can return. Found on the way: the
   sub-stream preference had no sub-stream address to switch to (now stored,
   FR-M02-03), and "last heard" was days old because the column is written
   only on a health change (now read from the pipeline's live snapshot). The
   seed's names lost their em dashes (B11). **Decided in the user's absence,
   open to review:** position is typed as latitude and longitude, with no map
   picker until the command map's self-hosted tiles exist (F3); Test
   Connection runs in the API, which has OpenCV, rather than in the pipeline.
5. **Zones.** Zones and tripwires are drawn over each camera's still, scheduled,
   given a default priority and the guard-zone flag, and the running pipeline
   picks them up. This is the zone editor's first session in a real browser
   (D38).
   **Done 2026-10-22, while the user was away (their review pending).** The
   zones screen (`/admin/zones`) lists the cameras with their zone counts; a
   camera's current frame carries its zones, and a new or edited zone is drawn
   on it (click, drag, double-click to remove), named, given a priority and
   the guard-zone flag, and armed for hours that say in words when they run
   past midnight. The browser journey draws a zone by four clicks, finds the
   stored polygon within 1% of where it clicked, and reads the pipeline's own
   log saying it reloaded its zones, which closes D38. The legacy editor's
   canvas and validators are carried over; its operator-console home stays
   until F3 rebuilds the console. **Read in the user's absence, open to
   review:** "tripwire" in FR-M07-09 is the zone rule itself (BDR-003 calls
   zones "geofenced virtual tripwires"), so the editor draws polygons and no
   separate line-crossing feature was added.
6. **AI configuration.** Thresholds, K and N and the rest, each showing when it
   has applied; cloud generation off by default, with its plain-language
   disclosure.
   **Done 2026-10-22, while the user was away (their review pending).** The
   AI settings screen (`/admin/ai`) groups the thresholds by what they decide
   (movement, people, escalation, weapons and likeness, night pictures), each
   in plain words with what raising or lowering it does, percentages where the
   value is a fraction, and a tag saying whether it acts now or is stored for
   a component not yet installed (only the gatekeeper's four act today). Saved
   and applied are told apart: the pipeline now records the version it applied
   after each reload, and the page says when the running pipeline applied the
   current settings, or that it is waiting, or that no pipeline is running.
   Cloud generation for the assistant is a switch, off unless turned on, with
   the server's own sentence saying exactly what would be sent.
7. **Running the estate.** The plain-language status page for every role,
   service health, the audit log with CSV, backups (the newest snapshot, and
   whether evidence is mirrored), and restarts with confirmation.
   **Done 2026-10-22, while the user was away (their review pending).** A
   status page for every role with a console (`/status`, in the top bar):
   cameras watched, detection running, the internet link, the disk and the
   training export's size, each a sentence with a dot. The administrator's
   *System* page shows each service's state in words (database, message
   broker, detection pipeline, scheduler, incident triage, evidence storage),
   the queue and the machine, and the backups (the newest snapshot's age,
   whether one is overdue, whether evidence is copied); the *Audit log* pages
   through every entry by dates, action and person, and downloads CSV, the
   download itself recorded. **Decided in the user's absence, open to
   review:** restarting a service from the browser is not offered (B10 and
   FR-M13-14 deferred), because it would give the API the Docker socket, root
   on the host; Docker's restart policies restart a failed service. **Found:**
   FR-M13-07's SMS to administrators when a service is down has no watcher;
   recorded as B22 for F4.

- **Backend it needs:** B2, B3, B4, B5, B10, B18, B19, B20, B21, and B16 for
  the empty start; B11 where the seed is still used.
- **Exit:** from an empty estate, a browser journey signs in as the
  administrator, enrols the authenticator, creates the accounts, adds a camera
  that turns HEALTHY, draws a zone the pipeline loads, and reads the status
  page; separate journeys show a session ending at its limit and a desk role
  signed out when idle; `DEMO_SCRIPT.md` §1.5 is written from a run of it.
  **Met 2026-10-22, the user's review pending.** `e2e/f2-exit.spec.ts` ran
  against an empty estate stood up beside the development stack (its own
  database, Redis index, API, pipeline and dev server, then removed): the
  authenticator set up at the first sign-in, two accounts made, a camera
  watched and healthy within a minute, a zone the pipeline's log shows loaded,
  and the status page reading *1 of 1 cameras are being watched*. The session
  limits have their journeys in `e2e/signing-in-safely.spec.ts`; §1.5 of the
  demo script is written from the run. The whole browser suite (31 journeys)
  then passed, run with one worker on a machine at a load of about 28 on 8
  processors, except the guard-panic journey, which waits on the guard
  account the user locked while testing. Its first two-worker run found three
  faults in the tests themselves (a revocation guard tripped by the word
  "manager", a status line matched twice while the socket connected, the
  navigation's new *Status* link), now fixed; the rest were load.
- **Carried from F1:** B2's role change, lock and deactivation call
  `revoke_sessions`, so FR-M01-13 holds for an administrator's action as it
  already does for a lockout; B5 extends B12's `GET /system/status` rather than
  adding a second status route.

### F3 — Respond to an incident (operator, command, guard) · 6.0d

The product's reason to exist, across three roles at once: a detection becomes
an alert, a decision, a dispatch and a guard on the scene, and everyone sees it
close.

1. **Watching the estate.** The operator console, rebuilt: the camera grid (2×2,
   3×3, 4×4, full screen, off-screen tiles paused) with health and *verifying*
   states and live video (B14); the alert queue in priority order with the
   pending count; operator settings.
2. **An alert arrives.** A CRITICAL dialog or a HIGH banner with its chime, in
   the queue within a second of the broadcast, rendered from the event itself.
3. **The decision.** The evidence panel (the clip, keyframes with their boxes,
   the *being prepared* state, faces blurred), then verify or dismiss at equal
   cost, a dismissal with its bounded reason, and keyboard shortcuts for all of
   it. A CRITICAL arrives already verified and dispatched, and says so.
4. **Dispatch.** From the operator surface, or from the command map:
   self-hosted tiles, cameras, zones, incident pins with a second encoding,
   guard badges every 30 s, and the nearest guard pre-selected.
5. **The guard responds.** The guard app, in English and Urdu from its first
   screen: sign-in with secure-store tokens and biometric re-login, a lock
   after five idle minutes that the phone's biometric opens (FR-M01-11), the duty
   toggle, the assignment by LAN socket and by push with a deep link, accept, on
   scene, and resolve with the outcome; GPS every 30 s; touch targets and
   contrast checked on a phone outdoors.
6. **It closes everywhere.** Each status change reaches the console and the map
   live.

- **Backend it needs:** B14, a safe stream address for live video (D35). The
  rest is built.
- **Exit:** a detection from the RTSP simulator driven to *resolved* on the
  guard app, once by mouse and once keyboard-only on the web, with the alert's
  arrival within one second of the broadcast measured; `DEMO_SCRIPT.md` §6.
- **Carried from F1:**
  - Remove the legacy console's own header (its pending count covers only the
    100 incidents it loaded, 60 where the shell shows 1,846, and its clock is
    the machine's time zone), its dead offline toggle (a local switch with a
    hard-coded queue count), and its two unlabelled `<aside>` landmarks (axe
    `landmark-unique`). The shell's header and banners are the only ones.
  - The legacy camera tiles draw a pale gradient over the video well in the
    light theme, against `DESIGN_SYSTEM.md` §3.4 (the camera frame is dark in
    both themes) and §4's ban on gradients; seen in F1's sign-off screenshots.
  - Render the queue from `incident:created` itself. Each incident event now
    refetches four lists (the legacy queue, the pending count and both
    banners); F1 measured the event 2.7 s after a panic press and the refetch
    1.4 s after that on a loaded machine, against FR-M07-02's one second.
  - At F3's start, re-measure FR-M06-07 (the server emits `incident:created`
    within 500 ms of the incident) on a quiet machine; a miss there is a
    backend defect to record, not a frontend one.
  - Alert sound armed after a reload (`DESIGN_SYSTEM.md` §13).
  - The legacy command map reports "0 live incidents" while the shell counts
    1,892 pending and 383 with no guard to dispatch (F1's sign-off
    screenshots), and its OpenStreetMap tiles drew nothing; the rebuilt map
    counts from the server, on self-hosted tiles (evaluate Protomaps PMTiles
    via `protomaps-leaflet`).

**Built 2026-10-22, while the user was away; their review pending.** The exit
journey (`e2e/f3-exit.spec.ts`) passes: a detection verified and dispatched
by keyboard alone on the operator console, on the guard's phone 0.35 to 0.66 s
after the dispatch, accepted, reached and resolved with its outcome, and the
console's in-progress count matching the server's live.

1. **Watching the estate.** `/operator` is `domains/operator/OperatorConsole`,
   replacing the legacy console, which is deleted with its tests' one live
   use (its zone-canvas test carried to `ZoneCanvas.test.tsx`). The camera
   wall (2×2, 3×3, 4×4, G to switch, F for full size) shows each camera's
   frames over the console's one socket (`live:frame`, M07-R1): a grid of
   HLS streams took the browser's six connections per server and the
   operator's own verify waited behind video, found in the first browser
   run. HLS stays for the full-size view (B14). The queue is two lists in
   priority order over the whole set (`order=priority`, B13's `status`
   repeated), each row built from the `incident:created` event itself.
2. **An alert arrives.** CRITICAL opens the blocking dialog with a looping
   siren until acknowledged; HIGH raises a banner with its chime; sound needs
   one interaction after a reload, and the console says so until it has one.
   A HIGH reached the queue under one second after the socket's broadcast
   (`e2e/console.spec.ts`, measured in the page). The footer's *Sound on* /
   *Sound off* is the operator's setting (FR-M07-15).
3. **The decision.** The panel shows the evidence (the clip or keyframes, the
   *being prepared* state, faces blurred), verify and dismiss each two steps,
   a dismissal's reason by click or by 1 to 5, and recall for an
   auto-dispatched CRITICAL. Keyboard: J and K move, V and D decide, Enter
   confirms, Esc goes back.
4. **Dispatch.** From the operator's panel after verifying, or from
   `/command` (`domains/command/CommandConsole`): the estate's own vector
   tiles (`public/tiles/estate`, 13 tiles, 416 KB, cut from a Protomaps
   planet build by `scripts/fetch-estate-tiles.mjs`, drawn by
   protomaps-leaflet), so the map works with the internet down and no tile
   server learns where the estate is; one pin per camera counting every open
   incident there (B23), its status in glyph as well as colour; guards on
   duty every 30 s, greyed when their position is old; the nearest guard
   pre-selected. The queue and decision panel are the operator's, shared.
5. **The guard responds.** `nigraan-mobile` rebuilt on the design tokens:
   English and Urdu chosen on the sign-in screen, right to left in Urdu;
   tokens in the secure store, renewed one at a time; the fingerprint offered
   after the first sign-in; a lock after five idle minutes, and at every
   launch for a remembered guard, opened by fingerprint or password; the duty
   toggle; the assignment by LAN socket, acknowledged back (B25), with a
   buzz and a sheet over any screen; accept, cannot go with a bounded reason,
   on scene, resolve with what was found; the position every 30 s on duty;
   the push address registered and a tapped notification opening the
   incident. Its journeys run on the browser build at a phone's size
   (`e2e/guard-app.spec.ts`).
6. **It closes everywhere.** Each transition's `incident:status_changed`
   refreshes the console's lists and the map's counts; the guard app's list
   refreshes on the same event and on reconnecting.

**Found and fixed on the way:**

- **A dispatch waited up to 30 s for the notification sweep** (27 s
  measured), against FR-M06-12's ten: the outbox drained on Beat only. A
  fan-out now starts a drain at once (B24); a backend test fails without it.
- **The map's pins came from a page of the queue**: old CRITICALs filled the
  hundred most urgent and a HIGH dispatched a minute ago showed nothing on
  its camera. `GET /incidents/by-camera` counts the whole open set (B23).
- **Leaflet sets a marker's title only when it creates it**, so a camera that
  gained an incident kept "no open incidents" as its accessible name; markers
  are keyed by what they say.
- **The frontend's typecheck command checked nothing**: `tsc -p .` on a
  references-only `tsconfig.json`. `tsc -p tsconfig.app.json` is the check; it
  caught the map crash that had only shown as a blank screen.
- **The guard app's types described the old mock**, its sign-in arrived with
  a guard's email and password typed in, its offline queue had no sender (a
  "saved offline" message for something nothing would send), and an
  assignment named no place a guard could go (B25).

**Decided in the user's absence, open to review:**

- **Zones on the map are their camera's state**, not polygons: a zone is drawn
  in its camera's picture, not on the ground. A camera with an active zone is
  a filled square and its tooltip names the zones; FR-M08-01's polygons wait
  on zones having a ground footprint.
- **The command console announces as the operator's does** (CRITICAL dialog,
  HIGH banner) and decides with the same panel, since security command is in
  the CRITICAL and HIGH rooms and may verify.
- **FR-M07-15's other two settings are not offered**: LOW is routed to nobody
  by FR-M06-02a, so "show LOW" would contradict it; nothing in the console
  expands by itself except the CRITICAL dialog, which must not be optional.
- **The guard app follows the phone's light or dark setting**: light reads in
  sun, dark at night. Both palettes are the web tokens.
- **The lock is a screen over a live session**: assignments still arrive and
  buzz behind it. A remembered guard's app opens on the lock.
- **Signing out takes the guard off duty and forgets the push address**, so
  the map does not keep a guard who went home and the next guard on the same
  phone does not get this one's assignments.
- **F3's screens send a step once and say if it failed**; the offline queue
  that keeps and replays it (FR-M11-08, -09) is F4's, built on the existing
  `client_action_id`.
- **The Urdu strings were drafted for review by a native reader** before field
  use (`nigraan-mobile/lib/i18n.tsx`, one table beside the English).
- **The phone's map uses the platform's tiles** (on Android, a Google Maps key
  in `app.json`), which the internet takes with it; the camera's name and area
  above it carry the meaning.
- **The guard app's browser build is a single page** (`web.output: "single"`),
  for its journeys; the server-rendered build hung on every route.

**Measured, and still to measure:**

- The grid's frames: about 2.3 a second per tile delivered (3.5 published)
  on this machine at a load of about 28 on 8 processors, against FR-M07-01's
  5; re-measure on a quiet machine before calling it met or missed.
- FR-M06-07's 500 ms from incident to `incident:created`: still to
  re-measure on a quiet machine (carried from F1).
- The phone checks a browser cannot make: the fingerprint, push through FCM
  (the server's FCM channel needs a Firebase service account), the GPS of a
  real handset, and touch targets and contrast outdoors (§12).

### F4 — When things go wrong · 6.0e

The same loop, failing safely: the cases the system exists to survive.

1. **A mistake, corrected.** Undo a dismissal within ten seconds, reopen one
   within a day with a reason, recall an auto-dispatched CRITICAL.
2. **Nobody answers.** The unattended-alert siren and its escalation indicator;
   an undispatched incident auto-assigned; no guard on duty, and notifications
   that failed (the banners F1 built).
3. **A guard declines, or needs help.** A decline with its bounded reason and
   the incident returned; the panic button with its confirm-or-cancel window,
   fanned out to other guards over the LAN.
4. **The internet goes down.** The partition banner on the web and on the
   phone; the guard app's offline-first queue, with each action's state; the
   dispatch still arriving over the LAN; the siren as the redundant channel.
5. **A camera drops.** CAMERA_OFFLINE as a system incident within 30 s, the
   coverage-gap view, stale incidents marked as stale, evidence that is
   *keyframes only* under load.
6. **The AI missed something.** The missed-detection report.

- **Backend it needs:** built (the escalation sweeps, B12's partition signal,
  panic, missed detections, coverage gaps).
- **Exit:** the uplink cut while an incident is open, the dispatch still
  reaching the guard over the LAN and the banner showing on both; each scene a
  browser journey; `DEMO_SCRIPT.md` §7.
- **Carried from F1:** the banners name up to three incidents, and on the live
  stack the no-guard banner named "Fighting at Rear service lane" three times;
  whether to group repeats ("Fighting at Rear service lane, 3 since 17:28") is
  decided here.

**Built 2026-10-22, while the user was away; their review pending.** The exit
journey (`e2e/f4-exit.spec.ts`) passes: with the internet link cut while an
incident is open, the console's partition banner and the phone's both show,
a dispatch reaches the guard over the estate's own network in 2.5 s, and the
console's banner clears by itself when the link returns.

1. **A mistake, corrected.** A dismissal is held for ten seconds with *Undo*
   (and U) before it is sent; *Dismissed in the last day*, below the queue,
   opens any of them, and *Reopen* takes a reason (FR-M06-13). Recall of an
   auto-dispatched CRITICAL was built in F3.
2. **Nobody answers.** The server's `incident:escalated` now reaches a screen:
   an alert unattended for a minute sounds the siren once and raises a banner
   with *Open*; one nobody dispatched in 90 seconds says the nearest guard
   was assigned, and that guard is now actually told (B27). The no-guard and
   failed-notification banners (F1) group repeats: "Fighting at Rear service
   lane, 24 since 23:56".
3. **A guard declines, or needs help.** The decline (F3) returns the incident
   to the console as verified. A panic now reaches **every** other guard on
   duty over the LAN (B28): their phones buzz and show *A guard needs help*,
   with who and where, while the nearest is dispatched.
4. **The internet goes down.** The phone's partition banner beside the
   console's; the guard's steps (accept, decline, on scene, resolve, duty,
   panic) are kept on the phone and shown as done at once, each saying
   whether it is waiting, sending, sent or refused, and sent when the
   connection returns: 3.9 to 11.4 s after it across runs, against FR-M11-08's 30,
   through a restart of the app, and applied once.
5. **A camera drops.** CAMERA_OFFLINE raised 42.6 s after a camera's stream
   was cut (30 s to notice, plus the pipeline restarting on the changed
   address); *Coverage* on the status page answers "were we blind?" for any
   window and camera, with what is still dark now. Stale incidents and
   keyframes-only evidence were already marked (F1, F3).
6. **The AI missed something.** *Report a missed event* in both consoles'
   footers: the camera, about when, and a named class; the answer says
   whether a clip is being kept from the camera's buffer.

**Found and fixed on the way:**

- **The first click after a reload could land on the wrong control.** Sound is
  armed by the first interaction, which removes the *sounds are off* strip;
  doing it on `pointerdown` moved everything below up before the button was
  released, so an escalation banner's *Open* did nothing. It arms on the
  click now, after the button's own handler.
- **An auto-assigned guard was never told** (B27): the 90-second sweep moved
  the incident to DISPATCHED and told the control room, and queued no
  notification and sent no status change to the guard's room.
- **A panic reached one colleague, not all** (B28), against FR-M11-07a.
- **Two evidence tests and thirteen runner tests failed in the full suite
  run at F3's exit, none from a defect**: the runner tests' fake camera
  predated F2's sub-stream fields, and the evidence tests assumed every
  blurred record has a clip (keyframes-only is valid under load) and fetched
  a URL signed for the browser's address from inside the network. All
  corrected; 1,549 others passed.
- **A guard busy on one assignment could not set the next aside**: the
  arrival sheet offered only *Open*. It has *Later* now; the assignment stays
  on the home list.

**Decided in the user's absence, open to review:**

- **A dismissal is held, not sent and reversed**: FR-M07-07 exists because a
  dismissal becomes a training label, so an undone one is never written.
  Closing the page inside the window leaves the incident awaiting a decision.
- **Coverage is a section of the status page**, not a screen of its own: its
  readers (operator, command, manager, administrator) are the status page's.
- **Repeats in the banners are grouped** by class and camera, with a count and
  the earliest time (carried from F1).
- **The unattended siren sounds once per escalation**, not until
  acknowledged: the CRITICAL siren is the one that loops.
- **A refused step is not retried**: the server said no (the incident moved
  on, the session ended), and the guard sees why. Sent steps show for a
  minute and are cleared on sign-out with the rest, so the next guard on the
  phone sends nothing of this one's.
- **B22 is deferred**: FR-M13-07's SMS to administrators needs an SMS provider
  this deployment lacks and a notification path outside incidents; the System
  page shows each service's state live.
- **B26 waits for Tier-2**: FR-M07-12's *verifying* tile has nothing to show
  until Tier-2 runs in the pipeline (`build_classifier` has no caller yet;
  Stage 5).
- **The exit's cut is the probe's**: the worker that probes the uplink is run
  pointed at an address that never answers, which is what it sees when the
  line is down; the LAN, the API and the phone carry on as they would.

### F5 — Investigate and report · 6.0f

After the response: what happened, who it was, and the record.

1. **The incident in full.** The detail tabs: evidence, the suspect trail with
   its subject picker and blind spots, and the response log.
2. **Faces, when allowed.** Unmask with a mandatory reason, for command roles,
   audited.
3. **Any incident, found.** Search across every incident rather than the loaded
   page (B7, D58).
4. **A trail, corrected.** Person unlink (B8).
5. **The assistant.** Narration on the incident; questions answered as tables
   with the incidents cited; its partitioned mode stated; the rate limit shown;
   answers in Urdu, right to left (B15).
6. **The record.** The printable A4 incident report; on the phone, the guard's
   incident history and evidence player.

- **Backend it needs:** B7, B8, B15. The trail stays inert until
  re-identification is calibrated (O-25), and O-9 and O-10 decide which engine
  narrates.
- **Exit:** an incident from F3's run investigated end to end (its trail, an
  unmask, a search that finds it beyond the first hundred, the report printed
  on A4); `DEMO_SCRIPT.md` §8 and §10.

**Built 2026-10-22, while the user was away; their review pending.** The exit
journey (`e2e/investigate.spec.ts`) passes on the robbery F3's exit resolved:
its record, an unmask behind a reason found in the audit log, the account in
words, and the report printed to an A4 PDF; and a search that finds an
incident 150 pages down by the first eight characters of its id.

1. **The incident in full.** `/incidents/:id`, opened from the queue's *Full
   record*, from search and from the assistant's citations: the evidence, the
   suspect trail (the people the camera saw, the investigator choosing whom to
   follow, the sightings with their match scores and the blind spots marked
   as "we were not watching"), and the response log with where the minutes
   went and what the guard found.
2. **Faces, when allowed.** For security command and administrators, *See
   faces* takes a reason, which the server writes to the audit log against
   their name before it signs a link that lasts minutes.
3. **Any incident, found.** The command console's search asks the server
   (B7) by id from its start, camera name or area, or class, across every
   incident.
4. **A trail, corrected.** Deferred with B8 (below).
5. **The assistant.** `/assistant` for every role that may ask: questions
   answered as tables with each incident linked to its record, what it can
   answer when it cannot, example questions on first use, the shift
   briefing, how many of the hour's 30 questions are left, and a plain line
   when the internet is down. The incident page writes its account on
   request. A reader whose language is Urdu is answered in Urdu, right to left
   in Nastaliq (B15).
6. **The record.** *Print report* lays the incident out on A4 through the
   browser's print, white paper whatever the console's theme: summary,
   blurred keyframes, the response with its phases and every step, and the
   system's metadata. On the phone, history gains status tabs, a search over
   what and where, and paging.

**Found and fixed on the way:**

- **The narrator named outcomes guards never record**: it was keyed by
  `FALSE_ALARM` and `UNABLE_TO_VERIFY`, so every resolved incident read "The
  guard recorded NOTHING_FOUND." It speaks the recorded outcomes now.
- **FR-M12-05's limitation was not stated in the interface**, as the
  requirement asks; the narration's caption now says what wrote it, where,
  and that it does not hold a conversation.
- **Em dashes and an "X, not Y" line in text the assistant shows** (two query
  descriptions, the briefing, the limitation), against the voice rule;
  rewritten.
- **The legacy command folder** (its map, search and report) was left with
  no users and is removed; its tested phase arithmetic moved to
  `domains/incidents/responseLog.ts`.

**Decided in the user's absence, open to review:**

- **B8 is deferred**: an unlink corrects two people merged into one trail,
  and with no re-identification model nothing is merged (O-25). The trail
  tab is built to the API and says plainly that no one was recorded.
- **FR-M11-12 is deferred**: the evidence player on the phone would show
  footage to guards, whom the evidence API refuses by design ("a guard is
  dispatched to a place, not shown the footage", FR-M05's tests). The SHOULD
  and the design disagree; the design stands until the user decides.
- **An Urdu reader's briefing is rendered for them now**, not the shared
  scheduled one (written in English); it says so.
- **Narration is written on request**, not on opening the tab: it counts
  against the reader's 30 questions an hour.
- **The record is a page reached by links**, not a screen in the navigation;
  the assistant is in the navigation.
- **The report leaves the trail out and says why**, rather than an empty
  heading, and never prints the unblurred original.

### F6 — Review and improve (manager, administrator) · 6.0g

Looking back over weeks, and making the AI better.

1. **Start of shift.** The shift briefing.
2. **The manager's review.** The crime heatmap with its filters, trends with
   their peaks, patrol planning from counts and recency (no risk score), the
   printable summary, and the heatmap on the command map (B6).
3. **How well the AI is doing.** Per-class precision, recall and F1 with pass or
   fail; the confusion matrix; three test sets side by side; the event-level
   rule stated; the false-alarm rate from shadow mode; the scene-bias ablation;
   Re-ID Rank-1; version history; the per-zone alert rate; the dismissal trend;
   the live gatekeeper funnel (B9).
4. **Feeding it back.** The active-learning exports.

- **Backend it needs:** B6 and B9, and, for model performance to mean anything,
  the trained models (`IMPLEMENTATION_PLAN.md` 5.1 to 5.4 and 5.6).
- **Exit:** the manager's review, and the model-performance screen on real
  evaluation data; `DEMO_SCRIPT.md` §5 and §9.
- **Carried from F1:** the revocation journey owns the society manager account,
  and this phase's browser tests need a manager too. Either add a test account
  to the seed for the revocation journey, or give this phase's tests one;
  decided here.

**Built 2026-10-22, while the user was away; their review pending.** The
journeys (`e2e/review.spec.ts`) pass: the manager's review with its printed
summary, the AI's record, and the heatmap over the command map. **The exit's
second half cannot be met yet:** "the model-performance screen on real
evaluation data" needs evaluation runs of trained models
(`IMPLEMENTATION_PLAN.md` 5.1 to 5.4), and none exists; the screen says so.

1. **Start of shift.** The briefing heads the review (FR-M12-04), in the
   reader's language.
2. **The manager's review.** `/analytics` (*Analytics* in the navigation),
   over 7, 30 or 90 days: *Where*, the estate's own tiles with a circle per
   camera sized by verified incidents and a class filter; *When*, by hour,
   weekday and month with the peaks named; *Patrol planning*, the busiest
   three-hour windows and places with counts and how recently, no risk
   score; *Print summary* on A4. The command map has *Heatmap, 30 days*
   (FR-M08-07). All from B6, counting incidents a person verified.
3. **How well the AI is doing.** *The AI*: *Accuracy* says no evaluation run
   is recorded and quotes SRS §9.1's matching rule word for word; then what
   the estate records (B9, in part): the gatekeeper funnel live, false alarms
   per camera per shift from shadow mode against NFR-ACC-5's two (or that
   shadow mode has not run), alerts per zone, dismissals by day with days
   above 30 % marked, and the missed events operators reported.
4. **Feeding it back.** For administrators, the active-learning exports on
   disk.

**Found and fixed on the way:**

- **A summary headed "the last 90 days" printed the 30 days' numbers** when
  printed right after the window changed: the page drew RTK's `data`, which
  keeps the previous answer while the new one loads. The review draws
  `currentData`, and the journey checks the printed total against the
  server's.
- **The placeholder page and the last of the legacy folder** are gone with
  the analytics screen in place.
- **NFR-PART-1's guardrail** still listed the internet map-tile URL as a known
  violation; the URL left with the legacy map, and the list is empty.

**Decided in the user's absence, open to review:**

- **B9 is built for what the estate records** and states the rest. No figure
  for precision, recall, F1, the confusion matrix, the three test sets, the
  scene-bias control, low light or re-identification is shown until an
  evaluation run produces it; those rows stay `needs B9`.
- **The review counts incidents a person verified**, whatever happened after;
  a heatmap of false alarms would send patrols after the camera that sees most
  shadows.
- **Charts are plain bars on the tokens**, no chart library, and the heat is
  neutral ink: on this console hue means priority, health or selection.
- **The society manager may read the funnel** (added to its readers), as part
  of their review.
- **No new seed account** (carried from F1): the review's journeys run as
  security command, which sees the same screens, so the revocation journey
  keeps the manager account.

### F7 — Retired · 6.0h

The mobile phase of the first order. The guard app's response work is in F3 and
its failure work in F4. The ID is kept so the matrices and
`IMPLEMENTATION_PLAN.md` keep their numbering.

### F8 — Project page · 6.0i

- Replaces the current landing page, outside the console's login flow, built
  from the finished design system.

**Built 2026-10-22, while the user was away; their review pending.** The
journey (`e2e/project.spec.ts`) passes: `/project` opens without signing in,
its screenshots load from the console's own files, axe finds nothing, and
it links to sign-in.

- **`/project`** (`domains/project/ProjectPage`), its own chunk: what Nigraan
  is; the loop from a camera to a guard on the scene (watch, decide,
  dispatch, respond, review) with three screenshots of the real screens
  (`public/project/`, captured from the running stack by the opt-in
  `e2e/project-shots.spec.ts`); what happens when the internet goes; where
  it stands; and the programme and supervisor.
- **Every figure on it was measured** by the journeys on 22 October; what is
  not built or not measured yet (Tier-2 in the pipeline, trained models'
  accuracy) is said to be so.
- **Not linked from sign-in, on the user's review (2026-10-22):** the page
  needs rework, so sign-in's *What is Nigraan?* link came out and the page
  waits at `/project` to be linked again once the rest is done. The
  root still goes to the role's home or to sign-in (§4: no marketing page
  inside the console); the old landing page went with `src/legacy`.

**Decided in the user's absence, open to review:**

- **One page, no navigation of its own**, in the console's graphite and type,
  in English only: it is for examiners and a society's committee, read once.
- **Screenshots, not a live demo**: a page open to anyone shows no estate's
  data.

### F9 — Hardening · 6.0j

- Full accessibility audit, performance budgets, visual regression, Chrome /
  Firefox / Edge at 1280×720 and above, print, reduced motion, a final
  consistency pass across every surface.
- **Carried from F1:** NFR-PER-6's two seconds measured against the 200 KB
  first-download budget F1 set; the deployment notes from part 2 (one origin
  behind a reverse proxy forwarding `/api`, `/socket.io` and, since F2's
  sign-in, `/.well-known`; `COOKIE_SECURE` on with TLS). **HTTPS on the estate
  network with an internal CA (NFR-SEC-7, O-20(c)), decided 2026-10-22 to come
  before any pilot**: it changes no screen, and doing it during development
  would put certificate warnings in every cycle.

**Built 2026-10-22, while the user was away; their review pending.** What
each check found, and where it now lives:

1. **Accessibility** (`e2e/accessibility.spec.ts`): every screen each role
   reaches, whole and unscoped, against WCAG 2.2 AA with axe: sign-in, the
   project page, the operator's console and decision in both themes, an
   incident's record on every tab, the assistant, status, the command map,
   the review on both tabs, and all seven administration screens. Clean.
2. **Load** (NFR-PER-6; `e2e/load-time.spec.ts`, opt-in against a production
   build): from a cold cache, sign-in ready in 0.6 to 1.0 s; signed in, the
   operator's console with its queue in 1.3 s on the LAN and 1.9 s on a
   4G-like link, the command map with its queue in 1.2 and 1.8 s. That is
   with the pipeline stopped: in development the browser, the API and the
   pipeline's CPU inference share one machine, and with it running both
   consoles took about 2.05 s, most of it the API answering under load. **To
   take again on the site's mini-PC**, where the console runs on the
   operator's own PC. The initial download is 195.6 KB gzip against F1's 200.
3. **Chrome, Firefox and Edge at 1280×720** (NFR-POR-2; `e2e/browsers.spec.ts`,
   `CROSS_BROWSER=1`): sign-in, the project page, the operator's console, the
   command map drawing the estate's tiles, the review and an incident's
   record, 8 tests in each browser. Firefox's screens checked by eye too.
4. **Visual regression** (`e2e/visual.spec.ts`): the design specimen and the
   project page, both themes, against committed baselines. The live screens
   are not baselined: their data, clocks and video change every second.
5. **Print**: the incident report (F5) and the review's summary (F6) print on
   A4 in the light palette whatever the screen's theme, without the shell;
   their journeys check what is printed.
6. **Reduced motion**: one stylesheet rule stops every transition and
   animation; a browser check holds it.
7. **The consistency pass**: every surface against the plan, the matrices
   against the code.

**Found and fixed on the way:**

- **Under reduced motion, spinners flickered**: the rule cut each loop to
  0.01 ms and left it looping. One pass now leaves it still. **The command
  map still flew** to a searched camera, since Leaflet animates in script,
  out of the stylesheet's reach; it now jumps.
- **The two consoles downloaded their code only after the session check
  answered.** The screen the address names now loads beside it.
- **The header said "Pending 2213"** where the page beneath said "2,213", and
  the command map's counts followed the browser's locale. Every count is
  grouped the same way.
- **The consoles' footer broke its words across two lines** at 1280 px; the
  buttons now move under the keyboard hint, whole.
- **27 requirement rows and 7 route rows were stale**: built and verified in
  F2 and F3 but still `todo`. Set from the code and the journeys; the rows
  that need a phone, FCM or evidence work stay `in progress` (below).

**Decided in the user's absence, open to review:**

- **The extra browsers and the visual baselines run on request, not in CI.**
  CI installs Chromium alone on Linux, and the baselines are Windows
  renderings: Linux draws type differently and would compare against nothing.
  Refresh them with `--update-snapshots` after an intended change.
- **The load check is opt-in**, against `vite preview` of a build; a dev
  server's unbundled modules would measure the wrong thing.

**Still open after F9:**

- **A camera's position set on the estate map** (decided on the user's review,
  2026-10-19, for after the demo): the camera dialog takes latitude and
  longitude as typed numbers, and a mistyped one misplaces the camera's pin
  and the nearest-guard choice that is measured from it. Clicking the
  position on the estate's own tiles inside the dialog, with a pin to check,
  removes the typing. The position stays independent of the stream address:
  one is where the camera stands, the other where its video comes from.

- **On a phone:** the fingerprint, push through FCM (needs a Firebase service
  account), a handset's GPS, touch targets and contrast outdoors, Android 10
  and iOS 14 (FR-M01-11, FR-M11-01 to -04, NFR-PER-7, NFR-USA-3, -4,
  NFR-POR-3).
- **Evidence:** keyframes do not draw their boxes yet (FR-M05-02), and a
  player holding an expired link is not re-signed until the cached answer
  ages out (FR-M05-04, NFR-SEC-2).
- **FR-M02-04's header count** of cameras by health is not on the status bar;
  the tiles and the banners carry it.
- **Unused routes:** `GET /cameras/{camera_id}`, `GET /zones/{zone_id}` and
  `GET /missed-detections/{missed_id}` have no screen that needs them yet;
  the lists carry what the screens show.
- **B26** waits for Tier-2 in the pipeline; **B9's** evaluation figures wait
  for trained models.

**Deployment notes**, for any installation beyond a developer's machine:

- **One origin.** A reverse proxy serves the built console (`pnpm build`,
  `dist/`) and forwards `/api`, `/socket.io` (a WebSocket upgrade) and
  `/.well-known` to the API on port 8000, as the dev server does. The session
  cookies are host-only and the CSRF token is read by script, so the console
  and the API must share the origin. Unknown paths fall back to `index.html`
  (the console routes in the browser). `/assets/` carries hashed names and
  may be cached for a year; `index.html` must not be.
- **The proxy overwrites `X-Forwarded-For`** with the peer's address, and the
  API's port is reachable only through it. The API takes the first address
  in that header as the caller, for the audit log and for FR-M01-04's per-IP
  sign-in limit; a header the client wrote would let it choose a new address
  for every attempt. **Found in F9; the API-side fix (trust the header only
  from the proxy) is for the backend's review.**
- **TLS before any pilot** (NFR-SEC-7, O-20(c)): a certificate from an
  internal CA, the CA installed on the operators' PCs and the guards' phones.
  `COOKIE_SECURE` stays on; over plain HTTP on a LAN address the browser drops
  every cookie and sign-in "succeeds" into a signed-out page.
- **`ALLOWED_ORIGINS`** is the console's one origin (the Socket.IO handshake
  checks it); the development entries (5173, 5198, 8081) come out.
- **`MINIO_PUBLIC_ENDPOINT`** is the address operators' browsers reach MinIO
  on, since evidence links are signed for it; under HTTPS it must be HTTPS
  too, or the browser blocks the clip as mixed content.
- **`LAN_HOST`** (and `MDNS_ENABLED`) for the guard app to find the server on
  the estate's network.

A starting point, with nginx:

```nginx
server {
    listen 443 ssl;
    server_name nigraan.estate.lan;
    ssl_certificate     /etc/nigraan/tls/server.crt;
    ssl_certificate_key /etc/nigraan/tls/server.key;
    root /srv/nigraan/dist;

    location / {
        try_files $uri /index.html;
        add_header Cache-Control "no-cache";
    }
    location /assets/ {
        add_header Cache-Control "public, max-age=31536000, immutable";
    }
    location ~ ^/(api|\.well-known)/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header X-Forwarded-Proto https;
    }
    location /socket.io/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $remote_addr;
    }
}
```

---

## 7. Backend work the frontend needs

Built alongside the frontend phases so none of them waits.

| Item | Scope | Requirements | Needed by | Status |
|---|---|---|---|---|
| **B0** | Lock file for the backend's Python dependencies (O-28), installed by CI and the Dockerfile. **Done 2026-10-14**: 98 pins, each the version the 1,443-test suite ran on; all six images rebuilt from it with zero differences; `test_dependency_lock.py` keeps it in step with `pyproject.toml` | O-28 | everything | done |
| **B1** | HttpOnly `SameSite=Strict` cookies + CSRF double-submit for the web; a bearer-token path kept for the mobile app; socket auth working with both. **Done 2026-10-16**: `/auth/session` for the web (sign in, restore, refresh, sign out), CSRF enforced in the one dependency every protected route runs, rotation that issues a successor with replay detection, the socket accepting the cookie; 23 live tests and 4 browser journeys | FR-M01-01/07/09, NFR-SEC-4, O-19 | F1 | done |
| **B2** | Users: create, update role, lock/unlock, password reset, each audited. **Done 2026-10-22**: `/admin/users` lists, creates and edits; lock, unlock, deactivate, reactivate and a new password are actions of their own; no `DELETE` (FR-M13-02 as amended); a first password must be replaced (FR-M01-19); an administrator cannot act on their own account; migration 020 adds `must_change_password` and an administrator's lock apart from the automatic pause. 8 live tests, one shown to fail with the server-side refusal removed. A role change, a lock or a deactivation also calls `revoke_sessions`, as the failed-login lockout already does, so the change reaches open sessions and sockets within FR-M01-13's five seconds | FR-M13-02, FR-M01-13 | F2 | done |
| **B3** | Cameras: create, update, delete, Test Connection (RTSP + one frame). Each change publishes the `cameras` topic on the config channel, which the pipeline already listens for, so a new camera goes live without a restart. **Done 2026-10-22**: `POST`/`PATCH`/`DELETE /cameras` and Test Connection (`app/cameras/connection.py`: FFmpeg over TCP, one frame, a deadline, the address never echoed); each change publishes `cameras`, and the pipeline starts a new camera, stops a retired one, and restarts one whose stream changed; migration 023 adds the sub-stream address the pipeline ingests when preferred (FR-M02-03 had nothing to switch to); 5 live tests, the hot add proved by the new camera's first snapshot | FR-M13-03, FR-M02-05 | F2 | done |
| **B4** | Audit log query by date, action and actor, with CSV. **Done 2026-10-22**: `app/admin/audit.py`, a page at a time with the actor's name, the action names for the filter, and CSV whose export is itself audited; live test | FR-M13-06 | F2 | done |
| **B5** | Service health snapshot and plain-language status data, including export size. `MODULES_v2.md` names the route `GET /status`; B12's `GET /system/status` already serves the uplink to every role, so B5 extends it rather than adding a second status route. **Done 2026-10-22**: `app/system/health.py`; `/system/status` gains cameras, detection, disk and export size for every role, and `/admin/health` each service's state from the signal it gives off, the queue, load, memory and disk, with no Docker socket; live tests | FR-M13-07/09, FR-M10-09b | F2 | done |
| **B6** | Analytics aggregates: heatmap, trends, patrol planning, on indexed tables. **Done 2026-10-22**: `app/analytics/review.py`, `/analytics/heatmap`, `/trends` and `/patrol` over verified incidents in the estate's time; live tests against the database | FR-M09-01…04, FR-M08-07 | F6 | done |
| **B7** | Server-side incident search by ID, location, class. **Done 2026-10-22**: `q` on `GET /incidents` matches an id from its start, a camera's name or area, or the class, across every incident; live tests compare totals with the database and find an incident 150 pages down | FR-M08-08, D58 | F5 | done |
| **B8** | Person unlink on a trail. **Deferred 2026-10-22, in the user's absence, open to review**: with no re-identification model nothing is linked to unlink (O-25) | FR-M04-10, FR-M07-14 | F5 | deferred |
| **B9** | Model-performance data: evaluation reports, shadow false-alarm rate, per-zone alert rate, dismissal trend, version history, Re-ID Rank-1. **In part, 2026-10-22**: `/analytics/model-review` reports shadow-mode false alarms per camera-hour, alerts per zone and the dismissal rate by day, and states SRS §9.1's rule and that no evaluation run exists; the evaluation figures wait for trained models (5.1 to 5.4) | FR-M10-01/02/04/05/06/08/10/11/12, FR-M04-08, NFR-ACC-1…6 | F6 | in progress |
| **B10** | Restart-service actions with confirmation (SHOULD). **Deferred 2026-10-22, in the user's absence, open to review**: restarting a container from the browser needs the API to hold the Docker socket, which is root on the host; Docker's restart policies already restart a failed service | FR-M13-14 | F2 | deferred |
| **B12** | **Partition signal**, found missing in F1: nothing on the server knows whether the internet link is up, so FR-M07-11's partition banner and NFR-PART-3 have nothing real to show (the legacy console's "offline" banner was a local toggle). An uplink probe on a schedule, its state in Redis, a socket event when it changes, and a status endpoint for a page that has just loaded. **Done 2026-10-21**: a Celery beat task opens a TCP connection to each of `UPLINK_PROBE_TARGETS` every 15 seconds; the link counts as down after two failed rounds and up after one success, so a single lost probe does not flash the banner. The state lives in Redis under `system:uplink`, a change is broadcast as the `system:uplink` socket event, and `GET /system/status` answers any signed-in role. 14 tests, among them the probe against a real listening and a closed port | FR-M07-11, NFR-PART-3 | F1 | done |
| **B13** | **Incident filters for the persistent banners**: `notification_failed` and `unassignable` on `GET /incidents`, so FR-M06-11's banner shows every affected incident, not those that happen to be in the latest page. **Done 2026-10-21**: both flags, and `open` to leave out resolved and dismissed incidents. A live test flags a real incident and compares the API's total with a count in the database | FR-M06-11, NFR-REL-4, FR-M06-04b | F1 | done |
| **B11** | Seed names without em dashes ("Main gate — entry" becomes "Main gate entry"), in `app/seed.py`, the assistant's name matcher and its tests, so the console shows what the specimen shows. **Done 2026-10-22**: the seed's camera, area and zone names, the assistant matcher's note and two tests; the development database renamed in place | voice rule, `DESIGN_SYSTEM.md` §10 | F2 | done |
| **B14** | **Camera stream address (D35)**, found in the re-plan: `CameraOut` gives the browser no way to address a camera's video, and the RTSP URL carries credentials it must never see; `useHls` is wired with no source. A safe stream key or playback URL the HLS gateway understands, for the grid and the focused view. **Done 2026-10-22**: each camera is registered with the gateway as a path named by its id, through MediaMTX's control API, so no address or password reaches a browser; the API relays the HLS playlist and segments at `GET /cameras/{id}/live/{file}` behind its own authorisation; only the full-size view plays HLS, the grid taking frames over the socket (M07-R1); live test. D35 closed | FR-M07-01, M07-R1 | F3 | done |
| **B15** | **The assistant answers in the user's language (O-6)**: all three skills answer in English though `users.language` is stored and seeded; Urdu for templated queries, narration and the briefing. **Done 2026-10-22**: `app/assistant/urdu.py`, the rule narrator's sentences in Urdu for narration and the briefing, and the query explanations, chosen by `users.language`; unit and live tests | FR-M12-09, NFR-USA-5 | F5 | done |
| **B16** | **An empty estate to start from**, for the journey order: the seed has only `--reset`; a mode that creates the administrator alone, so F2 and the demo begin with nothing configured, while the full seed stays for tests and resets. **Done 2026-10-22**: `python -m app.seed --empty` (`make empty-estate`) wipes and leaves the administrator alone, without an authenticator, so the first sign-in sets one up | F2's exit, `DEMO_SCRIPT.md` §1.5 | F2 | done |
| **B17** | **A refresh whose answer is lost signs the user out**, found 2026-10-22 by the browser suite: if a page reloads, or the network drops, while a token refresh is in flight, the server has already rotated the token (`TOKEN_REFRESHED` logged) but the browser never stores the successor, presents the old token, is refused as already used, and signs out. Rare (a window of about 0.1 s in each fourteen minutes of keep-alive), but real. The remedy keeps theft detection: inside the 20-second grace, answer the superseded token with the same successor it was already given, and treat a use after the grace as theft as now. **Done 2026-10-22, pulled forward into F2 with the sign-in:** the superseded record keeps its successor, and a token back inside the grace gets that successor again while it is unspent, with a fresh access token; once it is spent, the old token is only refused, and after the grace a replay still revokes every session. One backend test shows the resend and the refusal (and failed with the resend disabled); a browser journey recreates the lost answer and stays signed in | FR-M01-07, NFR-SEC-4 | F2 | done |
| **B18** | **Sessions end with the shift** (FR-M01-16, SRS v2.6): the time of the password sign-in travels with every rotated refresh token, a refresh past twelve hours is refused, and the session answer carries when it ends so the page can warn five minutes before. **Done 2026-10-22**: `app/auth/sessions.py`; a password sign-in starts a session in Redis that every token carries (`sid`); a request or refresh past twelve hours is refused on the server, and the session answer says when it ends | FR-M01-16 | F2 | done |
| **B19** | **Idle sign-out for desk roles** (FR-M01-17): the page reports interaction, the server keeps the last one per session and refuses a refresh after fifteen idle minutes for `ADMIN`, `SECURITY_COMMAND` and `SOCIETY_MANAGER`; `OPERATOR` exempt. The exact signal is settled in the build. **Done 2026-10-22**: the page reports a key press, click, touch or scroll at most once a minute (`POST /auth/session/activity`); a desk role's request or refresh after fifteen minutes without one is refused; requests the page makes on its own never count | FR-M01-17 | F2 | done |
| **B20** | **A TOTP second factor for `ADMIN` and `SECURITY_COMMAND`** (FR-M01-12): enrolment with a secret shown as a QR code drawn in the page (no outside service), the code checked at every password sign-in, hashed single-use recovery codes, a console reset needing no working sign-in, every step audited, and attempts rate-limited. **Done 2026-10-22**: RFC 6238 in `app/auth/totp.py`, checked against the RFC's vectors; migration 022; enrolment confirmed by a first code, ten hashed recovery codes, a code accepted once, five wrong codes refuse codes for ten minutes, `make reset-totp`, and an administrator's reset from the accounts screen | FR-M01-12 | F2 | done |
| **B21** | **Password rules** (FR-M01-18): at least 12 characters, at most 72 bytes, not on a list of common passwords shipped with the server; one check used wherever a password is set, with the reason for a refusal. **Done 2026-10-22**: `app/auth/password_policy.py`, with a list of about a hundred long common passwords (and the published development password) shipped with the server; 5 unit tests | FR-M01-18 | F2 | done |
| **B22** | **Administrators told when a service is down** (FR-M13-07), found missing in F2: the requirement's SMS to every administrator when a critical service is unhealthy for over 60 seconds has no watcher; the notification channels exist for incidents only. A scheduled check over `app/system/health.py`'s signals, sending through the existing SMS channel with the outbox's retry. **Deferred 2026-10-22, in the user's absence, open to review**: the SMS needs a provider this deployment lacks and a notification path outside incidents; the System page shows each service live | FR-M13-07 | F4 | deferred |
| **B23** | **Open incidents per camera**, found in F3: the command map drew its pins from a page of the queue, where old CRITICALs crowded out a HIGH dispatched a minute ago. **Done 2026-10-22**: `GET /incidents/by-camera` counts every open incident by camera and status; a live test compares its totals with the database | FR-M08-01 | F3 | done |
| **B24** | **A dispatch sent at once**, found in F3: the notification outbox drained on Beat every 30 s, so a dispatch reached the guard 0 to 30 s later (27 s measured) against FR-M06-12's ten. **Done 2026-10-22**: a fan-out starts a drain at once and the sweep stays as FR-M06-10's replay; a live test sends two dispatches inside five seconds each and fails with the change removed | FR-M06-12 | F3 | done |
| **B25** | **The guard's phone as the server sees it**, found in F3: the delivery acknowledgement FR-M06-09b describes had a function (`outbox.acknowledge`) nothing called, the phone's push address had nowhere to go, and an assignment named no place. **Done 2026-10-22**: the socket's `notification:ack`, matched to the socket's own identity; `PUT /guards/me/push-token`, forgotten on sign-out; `GET /guards/me/incidents` carries the camera's name, area and position; 6 live tests | FR-M06-09b, FR-M11-01, FR-M11-04 | F3 | done |
| **B26** | **A camera's Tier-2 verification in progress**, found in F3: FR-M07-12's *verifying* tile has nothing to show, since the server announces an incident only once Tier-2 has decided. A socket event when a camera's clip goes to Tier-2 and when it returns. **Waits for Tier-2 running in the pipeline** (Stage 5): `build_classifier` has no caller, so nothing is being verified to show | FR-M07-12 | F9 | todo |
| **B27** | **An auto-assigned guard told**, found in F4: the 90-second sweep (FR-M06-04a) moved an incident to DISPATCHED and told the control room, but queued no notification and sent no status change to the guard's room. **Done 2026-10-22**: the sweep notifies the assigned guard and emits the status change; a live test | FR-M06-04a, FR-M06-12 | F4 | done |
| **B28** | **A panic to every guard on duty**, found in F4: FR-M11-07a's fan-out reached only the nearest other guard, as a dispatch. **Done 2026-10-22**: a `PANIC` notification to every other guard on duty over the LAN socket (and FCM once configured), naming who pressed it and the camera; every notification now carries the camera's name; a live test with two extra guards, failing with the fan-out removed | FR-M11-07a | F4 | done |
| **B29** | **Reaching the system from outside**, for the final demo: a phone on mobile data and a browser anywhere. **Done 2026-11-27**: a one-origin web server (`deploy/Caddyfile`: the built console, the API and its socket, signed evidence links) behind a Cloudflare Tunnel, a quick tunnel now and a named one once the domain exists (`scripts/public_access.py`, `deploy/README.md`); `PUBLIC_URL` allowed as an origin for REST and the socket alike; evidence links signed for an `https://` address, which the MinIO client used to refuse; the caller's address from `CF-Connecting-IP` only when `CLIENT_IP_HEADER` says so, so the sign-in limit cannot be dodged with a forged header; 36 tests, checked end to end through a real tunnel | NFR-SEC-7, FR-M01-04 | F2, F3 | done |
| **B30** | **Email**: a forgotten password, invitations, alert emails and the morning briefing. **Done 2026-11-27**: SMTP to any provider (Mailpit while developing, Brevo for the demo; `app/mail/`); `POST /auth/forgot-password` answers alike for every address, at most 3 emails an hour per account, a link that works once for 30 minutes (only its SHA-256 stored, migration 028) and ends every session; the new-account dialog sends an invitation (3 days) instead of a temporary password, resent from the account's menu until the person signs in; a verified CRITICAL incident and the 06:00 briefing emailed to security command and the society manager; *System, Email* shows the setup and sends a test; 15 live tests and 3 browser journeys read the mail from Mailpit | FR-M06-09, FR-M12-04, FR-M13-02, FR-M01-18 | F2 | done |
| **B31** | **Push to the guard app** with the app closed or off the estate's Wi-Fi. **Done 2026-11-27**: through Expo's push service, which hands Android messages to FCM with credentials uploaded to the Expo project, so the server holds no Firebase key (`notifications/push.py`); an assignment and a panic, in the guard's language; a phone Expo reports gone is forgotten; one phone pushes to one guard; a CRITICAL the triage consumer dispatched by itself now notifies its guard at all (until now it queued nothing, so no push and no delivery record); the app registers its Expo address and *Settings, Notifications* says whether push is on and why not; 12 tests and a real round trip to Expo. A phone test waits on the team's Expo project (`eas init`) | FR-M06-09, FR-M11-01 | F3 | done |

---

## 8. Requirement coverage matrix

Every requirement ID in `SRS_v2.md`. Generated from the SRS on 2026-10-14 and
maintained by hand since; the CI check keeps it complete.

| ID | Priority | Requirement (abridged) | Phase | Surface | Status |
|---|---|---|---|---|---|
| FR-M01-01 | MUST | Authenticate users with email + password and return a signed JWT access token (15-min TTL)… | F1 | Login; session on HttpOnly cookies | done |
| FR-M01-02 | MUST | Enforce 5 roles via JWT role claim and Postgres RLS: OPERATOR, SECURITY_COMMAND… | F1 | Role-based routing and navigation; RLS enforced server-side | done |
| FR-M01-03 | MUST | Write an immutable audit-log entry for every login, logout, refresh, and permission denial… | — | no UI surface — backend, done | n/a |
| FR-M01-04 | MUST | Apply per-IP rate limiting on all /auth/* endpoints before any per-account lockout is… | F1 | Login shows progressive delay and lockout plainly | done |
| FR-M01-05 | MUST | Provide an administrator unlock path that does not itself require a working login (local… | — | console command `make unlock`, done | n/a |
| FR-M01-05a | MUST | Console password reset: a temporary password without a working login, replaced at the next… | — | console command `make reset-password`, done | n/a |
| FR-M01-06 | MUST | Passwords SHALL be stored as bcrypt hashes with cost factor ≥ 12. Plaintext storage… | — | no UI surface — backend, done | n/a |
| FR-M01-07 | MUST | Rotate the refresh token on every refresh; add the superseded token to a Redis blacklist. | F1 | Auth client survives refresh-token rotation | done |
| FR-M01-08 | MUST | Authenticate the Socket.IO handshake by validating a JWT presented at connect time, and… | F1 | Realtime service authenticates the socket handshake | done |
| FR-M01-09 | MUST | Protect all state-changing HTTP routes against CSRF via SameSite=Strict cookies plus a… | F1 | Auth client sends the CSRF double-submit token | done |
| FR-M01-10 | MUST | Apply the role guard as a FastAPI dependency at router level for the /admin/*, /operator/*… | — | no UI surface — backend, done | n/a |
| FR-M01-13 | MUST | Immediate revocation. When an account is deactivated, locked, deleted, or has its role… | F1 | Forced sign-out on revocation: 401 to login, socket closed | done |
| FR-M01-14 | MUST | Re-authorise long-lived connections. Socket.IO sessions SHALL revalidate the bearer token… | F1 | Realtime service handles re-authorisation drops | done |
| FR-M01-15 | MUST | Every revocation event SHALL be written to audit_logs as SESSION_REVOKED with… | — | no UI surface — backend, done | n/a |
| FR-M01-11 | MUST | Biometric re-login and an app lock on mobile: the phone's own biometric after the password sign-in; locks after 5 idle minutes… | F3 | Guard app: biometric re-login; locks after five idle minutes | in progress |
| FR-M01-12 | MUST | A TOTP second factor for ADMIN and SECURITY_COMMAND at every password sign-in, with recovery codes and a console reset… | F2 | Authenticator enrolment and the code step at sign-in for admin and command; recovery codes | done |
| FR-M01-16 | MUST | Sessions end with the shift: no later than 12 hours after the password sign-in, however active… | F2 | A warning five minutes before the session ends; signed out at twelve hours | done |
| FR-M01-17 | MUST | Idle sign-out after 15 minutes for ADMIN, SECURITY_COMMAND and SOCIETY_MANAGER; OPERATOR consoles exempt… | F2 | An idle warning a minute before, then sign-out, for admin, command and manager | done |
| FR-M01-18 | MUST | Password rules: at least 12 characters, at most 72 bytes, not a commonly used password… | F2 | The password rules shown, and a refusal's reason, wherever a password is set | done |
| FR-M01-19 | MUST | A password an administrator set is replaced at the next sign-in; until then the server refuses everything else… | F2 | Choose-your-password screen after a first sign-in; nothing else opens | done |
| FR-M02-01 | MUST | Maintain a persistent RTSP connection to each registered camera, automatically reconnecting… | — | no UI surface — backend | n/a |
| FR-M02-02 | MUST | Maintain a rolling pre-incident buffer per camera with an explicit memory budget of ≤ 150… | — | no UI surface — backend | n/a |
| FR-M02-02a | MUST | Guaranteed pre-roll. Within that budget the buffer SHALL retain at least 30 seconds of… | — | no UI surface — backend | n/a |
| FR-M02-03 | MUST | Prefer each camera's low-resolution sub-stream profile where available; where unavailable… | — | no UI surface — backend; its toggle lives in camera admin (FR-M13-03) | n/a |
| FR-M02-04 | MUST | Classify each stream as HEALTHY / DEGRADED (frame rate < 80 % of nominal) / OFFLINE and… | F3 | Camera tile health state; status-header count | in progress |
| FR-M02-04a | MUST | Camera loss is a security event, not only a UI state. When a camera enters OFFLINE, the… | F4 | CAMERA_OFFLINE arrives in the queue as a system incident | done |
| FR-M02-04b | MUST | Coverage gaps SHALL be queryable and visible. The operator and command dashboards SHALL be… | F4 | Coverage-gap view for any time range, operator and command | done |
| FR-M02-05 | MUST | Store RTSP URLs AES-256 encrypted at rest; plaintext URLs SHALL NOT appear in logs, API… | F2 | Camera admin never displays the RTSP URL | done |
| FR-M02-06 | MUST | Operate fully without internet — RTSP is local LAN; reconnect logic SHALL NOT depend on any… | — | no UI surface — backend | n/a |
| FR-M02-07 | SHOULD | Sustain simultaneous ingestion of at least 12 RTSP sub-streams on a 4-vCPU server without… | — | no UI surface — backend | n/a |
| FR-M02-08 | SHOULD | On stream disconnection, flush the rolling buffer to temporary disk to preserve evidence. | — | no UI surface — backend | n/a |
| FR-M02-09 | MUST | Provide a thread-safe per-camera buffer accessor consumable by M03 and M05. | — | no UI surface — backend | n/a |
| FR-M02-10 | COULD | Expose an ONVIF PTZ transport function send_ptz(...) as an interface for future use. No v1… | — | no UI surface — backend | n/a |
| FR-M03-01 | MUST | Apply CLAHE (clipLimit 2.0, tileGridSize 8×8) + gamma correction (1.5–2.0) to frames whose… | — | no UI surface — backend | n/a |
| FR-M03-02 | MUST | Implement the three-stage gatekeeper: MOG2 (motion ratio 2 %–60 %) → YOLOv8n (person… | — | no UI surface — backend | n/a |
| FR-M03-03 | MUST | Construct a motion-stacked input for Tier-1: a three-channel composite of the current frame… | — | no UI surface — backend | n/a |
| FR-M03-04 | MUST | Run the Tier-1 binary screener (EfficientNet-B0, ONNX) on every gatekeeper-passing motion… | — | no UI surface — backend | n/a |
| FR-M03-05 | MUST | Maintain a 15-second sliding window per camera in Redis of recent Tier-1 scores; escalate… | — | no UI surface — backend; K and N set in AI configuration (FR-M13-05) | n/a |
| FR-M03-05a | MUST | On escalation, the aggregator SHALL record event_onset_time — the timestamp of the first… | — | no UI surface — backend | n/a |
| FR-M03-06 | MUST | Run the Tier-2 temporal classifier (VideoMAE, fine-tuned) on the 16-frame buffer… | — | no UI surface — backend | n/a |
| FR-M03-07 | MUST | Publish a DetectionEvent containing (camera_id, timestamp, crime_class, confidence, bbox… | — | no UI surface — backend | n/a |
| FR-M03-08 | MUST | Evaluate zone-and-schedule rules on every Bouncer-2 person detection: if the detection's… | — | no UI surface — backend; zones authored in the zone editor (FR-M07-09) | n/a |
| FR-M03-09 | MUST | Run a parallel weapon sub-detector (YOLO-based) on Bouncer-2-passing frames at a… | — | no UI surface — backend | n/a |
| FR-M03-10 | MUST | Suppress weapon signals when the carrier is inside a registered guard zone during a… | — | no UI surface — backend; guard-zone flag set in the zone editor | n/a |
| FR-M03-11 | MUST | A non-suppressed weapon signal SHALL elevate the priority of an existing action or zone… | F3 | Weapon flag on the incident and its evidence | done |
| FR-M03-12 | MUST | Every dropped frame SHALL be logged with the dropping stage and reason; counts SHALL be… | — | no UI surface — backend; shown through the funnel chart (FR-M10-03) | n/a |
| FR-M03-13 | MUST | Every gate threshold SHALL be tuned for high recall (target recall ≥ 0.95 per stage)… | — | no UI surface — backend | n/a |
| FR-M03-14 | SHOULD | Achieve event-level weighted-average F1 ≥ 0.70 across the 4 learned classes on the campus… | — | no UI surface — backend | n/a |
| FR-M03-15 | SHOULD | The gatekeeper SHALL filter ≥ 90 % of frames before Tier-1 and ≥ 99 % before Tier-2. | — | no UI surface — backend; shown through the funnel chart (FR-M10-03) | n/a |
| FR-M03-16 | MUST | Consume hot-configuration updates from M13 (gatekeeper thresholds, K/N, confidence cutoffs… | F2 | AI configuration shows when a change has applied | done |
| FR-M03-17 | MUST | Tier-2 unavailable or timed out. If Tier-2 exceeds its budget (default 1.5 s), errors, or… | F3 | UNCLASSIFIED incidents shown distinctly in the queue | done |
| FR-M03-18 | MUST | Cross-source duplicate suppression. Before publishing, M03 SHALL suppress an event that… | F3 | Corroborated incidents show both contributing sources | done |
| FR-M04-01 | MUST | Extract a 128-dimensional appearance embedding (OSNet) from person crops produced by M03… | — | no UI surface — backend | n/a |
| FR-M04-02 | MUST | Bound embedding extraction cost: maintain a lightweight IoU tracker per camera and extract… | — | no UI surface — backend | n/a |
| FR-M04-03 | MUST | Store embeddings in a Redis-backed index keyed by {camera_id, timestamp, person_uuid} with… | — | no UI surface — backend | n/a |
| FR-M04-04 | MUST | On CRITICAL or HIGH alert, query the index for the last 30 minutes across all cameras with… | F5 | Suspect Trail tab; inert until O-25's threshold is calibrated | in progress |
| FR-M04-04a | MUST | The subject of a trail SHALL be chosen explicitly. A detection frame typically contains… | F5 | Trail tab: choose the subject from the candidates | in progress |
| FR-M04-05 | MUST | Persist a person_sightings row for every matched or new person, including bbox… | — | no UI surface — backend | n/a |
| FR-M04-06 | MUST | Annotate trails with blind-spot markers where the gap between consecutive sightings exceeds… | F5 | Trail timeline marks blind spots | in progress |
| FR-M04-07 | MUST | Re-ID SHALL NOT use any facial features. Embeddings encode clothing, body shape and gait… | — | no UI surface — backend | n/a |
| FR-M04-08 | SHOULD | Report Rank-1 accuracy on MSMT17 (multi-camera, multi-time including night) and on a set of… | F6 | Re-ID Rank-1 on the model-performance screen | needs B9 |
| FR-M04-09 | SHOULD | Purge embeddings older than 90 days unless linked to an unresolved incident. persons rows… | — | no UI surface — backend | n/a |
| FR-M04-10 | SHOULD | Provide a manual unlink action (from M07) when two people are incorrectly merged into one… | — | Unlink action on the trail (same as FR-M07-14) | deferred |
| FR-M05-01 | MUST | On HIGH, MEDIUM or CRITICAL incident creation, asynchronously extract a clip from M02's… | — | no UI surface — backend | n/a |
| FR-M05-01a | MUST | Anchor the evidence window to event onset, not to incident creation. The DetectionEvent… | — | no UI surface — backend | n/a |
| FR-M05-01b | MUST | Extraction SHALL be deferred by a post-roll delay (default 20 s) after incident creation so… | F3 | Evidence panel shows 'being prepared' during the post-roll | done |
| FR-M05-02 | MUST | Extract 3 keyframe JPEG snapshots at onset − 10 s, onset and onset + 10 s with bounding-box… | F3 | Keyframes with bounding boxes in the evidence panel | in progress |
| FR-M05-03 | MUST | Auto-blur all detected bystander faces (Gaussian blur σ ≥ 30) on both the clip and the… | — | no UI surface — backend | n/a |
| FR-M05-04 | MUST | Upload blurred evidence to MinIO; expose only via pre-signed URL with 1-hour expiry. | F3 | Evidence player re-fetches expired pre-signed URLs | in progress |
| FR-M05-04a | MUST | Retain the unblurred original. The pre-blur clip and keyframes SHALL be written to a… | — | no UI surface — backend | n/a |
| FR-M05-04b | MUST | Originals SHALL follow a shorter retention than blurred evidence (default 30 days versus… | — | no UI surface — backend | n/a |
| FR-M05-05 | MUST | Provide an unmask endpoint returning the unblurred original from FR-M05-04a. It SHALL… | F5 | Unmask dialog with mandatory reason, command roles | done |
| FR-M05-06 | MUST | Complete evidence extraction, blurring and upload within 10 seconds of the post-roll delay… | — | no UI surface — backend | n/a |
| FR-M05-07 | MUST | Degrade gracefully under burst load: if clip extraction exceeds its time budget, produce… | F4 | Evidence panel shows 'keyframes only — partial' | done |
| FR-M05-08 | SHOULD | Retain evidence for 90 days via a bucket lifecycle policy. PostgreSQL incident metadata is… | — | no UI surface — backend | n/a |
| FR-M06-01 | MUST | The Triage Agent SHALL run as a dedicated consumer process reading the detection Redis… | — | no UI surface — backend | n/a |
| FR-M06-02 | MUST | Create an Incident record within 1 second of consuming a DetectionEvent or ZoneEvent… | — | no UI surface — backend | n/a |
| FR-M06-02a | MUST | Priority-tiered routing (BDR-008). Priority SHALL determine the routing path, not merely… | F3 | CRITICAL arrives already verified and dispatched, labelled so | done |
| FR-M06-02b | MUST | Recall of an auto-verified incident. Any OPERATOR or SECURITY_COMMAND user SHALL be able to… | F4 | Recall action on an auto-dispatched CRITICAL | done |
| FR-M06-03 | MUST | Enforce a strict state machine: DETECTED → PENDING_VERIFICATION → VERIFIED → DISPATCHED →… | F3 | Only valid next actions offered for each state | done |
| FR-M06-03a | MUST | Dispatch authority. VERIFIED → DISPATCHED SHALL be permitted to both OPERATOR and… | F3 | Dispatch available to operator and command | done |
| FR-M06-04 | MUST | Escalate unattended alerts. If an incident remains in PENDING_VERIFICATION beyond a… | F4 | Unattended-alert siren and escalation indicator | done |
| FR-M06-04a | MUST | Escalate undispatched incidents. If an incident remains in VERIFIED beyond a configurable… | F4 | Auto-assigned guard shown after undispatched escalation | done |
| FR-M06-04b | MUST | No on-duty guard available. If auto-assignment finds no on-duty guard, the incident SHALL… | F1 | Persistent UNASSIGNABLE banner, operator and command | done |
| FR-M06-05 | MUST | Expose transitions through a single endpoint POST /api/v1/incidents/{id}/transitions with… | F3 | Every incident action uses the transitions endpoint | done |
| FR-M06-06 | MUST | Idempotent transitions. When client_action_id is supplied, a repeated request with the same… | F3 | Client sends client_action_id with every action | done |
| FR-M06-07 | MUST | Emit Socket.IO event incident:created to authorised subscribers within 500 ms of incident… | F1 | Realtime service delivers incident:created | done |
| FR-M06-08 | MUST | Record every state transition in incident_events with actor_id, actor_role, prev_status… | F5 | Response Log tab from incident_events | done |
| FR-M06-09 | MUST | On VERIFIED, fan out notifications in parallel via Celery. FCM Push and SMS ship as live… | — | no UI surface — backend | n/a |
| FR-M06-09a | MUST | LAN-primary guard dispatch (BDR-009). Dispatch to a guard SHALL be delivered over the… | F3 | Mobile receives dispatch over LAN Socket.IO | done |
| FR-M06-09b | MUST | Dispatch delivery acknowledgement. The mobile app SHALL acknowledge receipt of a dispatch… | F3 | Mobile acknowledges dispatch delivery | done |
| FR-M06-10 | MUST | When the link is unavailable, ALL outbound notifications SHALL persist to a durable Redis… | — | no UI surface — backend | n/a |
| FR-M06-11 | MUST | If all channels fail after retries, flag the incident NOTIFICATION_FAILED and emit a… | F1 | Persistent NOTIFICATION_FAILED banner, operator and command | done |
| FR-M06-12 | MUST | On DISPATCHED, delivery to the assigned guard SHALL arrive within 10 seconds — over LAN… | F3 | Dispatch reaches the guard's device within 10 s | done |
| FR-M06-13 | MUST | Reopening a dismissal. A DISMISSED incident SHALL be reopenable to PENDING_VERIFICATION by… | F4 | Reopen a dismissal within 24 h, with reason | done |
| FR-M06-14 | MUST | Stale-event handling. If the Triage Consumer processes an event whose detection timestamp… | F4 | Stale incidents marked as stale in the queue | done |
| FR-M06-16 | MUST | Accept a guard outcome on the RESOLVED transition — one of REAL_INCIDENT, NOTHING_FOUND… | F3, F5 | Outcome prompt on resolve (mobile); shown in Response Log | done |
| FR-M06-17 | MUST | Support assignment rejection: an assigned guard may decline with a bounded reason… | F4 | Decline with bounded reason (mobile); returned state shown | done |
| FR-M06-15 | COULD | When enabled by feature flag and the link is available, push incident metadata only to a… | — | Cloud metadata push is COULD; not planned | deferred |
| FR-M07-01 | MUST | Display a live camera grid at minimum 5 FPS per tile, with switchable layouts (2×2, 3×3… | F3 | Camera grid: 2×2, 3×3, 4×4, full size; only shown tiles stream; 5 fps to re-measure on a quiet machine | in progress |
| FR-M07-02 | MUST | Show new alerts in the queue panel within 1 second of broadcast, with priority badge, crime… | F3 | Alert queue: badge, class, confidence, camera, elapsed | done |
| FR-M07-03 | MUST | Reserve the blocking modal for CRITICAL alerts only. HIGH alerts SHALL present a prominent… | F3 | CRITICAL blocking modal; HIGH banner with chime | done |
| FR-M07-04 | MUST | Define behaviour for concurrent alerts: simultaneous alerts queue in priority order with a… | F3 | Concurrent alerts in priority order with a pending count | done |
| FR-M07-05 | MUST | Verify and Dismiss SHALL each be reachable in ≤ 2 clicks from the main view and SHALL cost… | F3 | Verify and dismiss at equal cost, at most 2 clicks | done |
| FR-M07-06 | MUST | Operator dismissal SHALL capture a bounded reason from a fixed set (Friends/playful, Camera… | F3 | Bounded dismissal reasons | done |
| FR-M07-07 | MUST | Provide a 10-second undo window on dismissal. Because dismissals feed the retraining… | F4 | 10-second undo on dismissal | done |
| FR-M07-08 | MUST | Provide missed-detection reporting: an action allowing the operator to record that a real… | F4 | Missed-detection reporting | done |
| FR-M07-09 | MUST | Provide a zone / tripwire editor: draw, edit and delete polygons over a still frame from… | F2 | Zone editor over a camera still (D38) | done |
| FR-M07-10 | MUST | The evidence panel SHALL play the pre-incident clip with controls… | F3, F5 | Evidence player, keyframes, trail timeline | done |
| FR-M07-11 | MUST | Display a system-status header: connection state, partition banner when the link is down… | F1 | System-status header in the app shell | done |
| FR-M07-12 | SHOULD | Indicate a verification-in-progress state on the relevant camera tile while Tier-2 is… | F3 | 'Verifying' state on the camera tile | needs B26 |
| FR-M07-13 | SHOULD | Provide keyboard shortcuts for the alert workflow (verify, dismiss, next/previous alert).… | F3 | Keyboard shortcuts for the alert workflow | done |
| FR-M07-14 | SHOULD | Provide a manual person-unlink action on the suspect trail for incorrectly merged… | — | Person unlink on the suspect trail | deferred |
| FR-M07-15 | COULD | Operator settings: alert sound on/off, auto-expand behaviour, show LOW alerts. | F3 | Operator settings: sound, auto-expand, LOW alerts | done |
| FR-M07-16 | MUST | Dispatch from the operator surface (BDR-008). After verifying, the operator SHALL be able… | F3 | Dispatch from the operator surface | done |
| FR-M07-17 | MUST | Recall an auto-dispatched CRITICAL in one action (FR-M06-02b), and reopen a dismissal… | F4 | Recall and reopen from the operator surface | done |
| FR-M08-01 | MUST | Display an interactive Leaflet map with OSM tiles, camera icons, zone polygons, and… | F3 | Command map: cameras, zones, status pins with a second encoding | done |
| FR-M08-02 | MUST | Show on-duty guard location badges updated every 30 seconds from M11 GPS pings. | F3 | On-duty guard badges, refreshed every 30 s | done |
| FR-M08-03 | MUST | Allow assignment of a guard to a verified incident; the transition triggers DISPATCHED in… | F3 | Assign a guard to a verified incident | done |
| FR-M08-04 | MUST | Pre-select the nearest on-duty guard as the default assignment, computed from the most… | F3 | Nearest on-duty guard pre-selected | done |
| FR-M08-05 | MUST | Display per-incident detail tabs: Evidence (clip + keyframes), Suspect Trail (timeline +… | F5 | Detail tabs: Evidence, Suspect Trail, Response Log | done |
| FR-M08-06 | MUST | Produce a downloadable incident report containing summary, keyframes, suspect trail… | F5 | Printable incident report | done |
| FR-M08-07 | SHOULD | Heatmap toggle overlaying historical incident density. | F6 | Heatmap toggle on the command map | done |
| FR-M08-08 | SHOULD | Map search by incident ID, location, or crime type. | F5 | Map search across all incidents (D58) | done |
| FR-M09-01 | MUST | Render a crime heatmap from verified incident locations, filterable by date range (7/30/90… | F6 | Crime heatmap with date and class filters | done |
| FR-M09-02 | MUST | Display temporal trend charts (hour-of-day, day-of-week, month) with peak-time annotation. | F6 | Trend charts with peak annotation | done |
| FR-M09-03 | MUST | Provide a patrol-planning view presenting busiest hours and busiest zones derived directly… | F6 | Patrol-planning view from counts and recency | done |
| FR-M09-04 | SHOULD | Provide a downloadable analytics summary for a selected period, via the same… | F6 | Printable analytics summary | done |
| FR-M09-06 | COULD | Feed the weekly figures used by M12's shift briefing. | — | no UI surface — backend; feeds M12's briefing | n/a |
| FR-M09-05 | SHOULD | Analytics queries SHALL execute against indexed tables (§7.4). Materialised views are not… | — | no UI surface — backend; constrains B6's queries | n/a |
| FR-M10-01 | MUST | Display per-class Precision / Recall / F1 for the active model with Pass/Fail badges (Pass… | F6 | Per-class P/R/F1 with pass/fail badges | needs B9 |
| FR-M10-02 | MUST | Render a confusion matrix heatmap over the 4 learned classes plus Normal. | F6 | Confusion-matrix heatmap | needs B9 |
| FR-M10-03 | MUST | Display the gatekeeper funnel chart: percentage of frames passing each stage, with live… | F6 | Live gatekeeper funnel chart | done |
| FR-M10-04 | MUST | Report three-test-set evaluation side by side per class: UCF-Crime test split, campus… | F6 | Three test sets side by side, per class | needs B9 |
| FR-M10-05 | MUST | Compute every accuracy metric against the event-level matching rule defined in Chapter 9 … | F6 | Event-level matching rule stated on the screen | done |
| FR-M10-06 | MUST | Report the false-alarm rate in alerts per camera per hour on normal footage, measured in… | F6 | False-alarm rate per camera-hour from shadow mode | done |
| FR-M10-07 | MUST | Support a shadow mode in which the pipeline runs and logs every candidate alert to… | — | no UI surface — backend, done | n/a |
| FR-M10-08 | MUST | Report the scene-bias ablation: accuracy of a control model trained on frames with person… | F6 | Scene-bias ablation beside the full model | needs B9 |
| FR-M10-09 | MUST | Active-learning export SHALL package three label sources into a retraining-ready structure… | F6 | Active-learning exports list | done |
| FR-M10-09a | MUST | The export SHALL use the blurred public copies, never the retained unblurred originals… | — | no UI surface — backend, done | n/a |
| FR-M10-09b | MUST | The export directory SHALL have a bounded retention (default 180 days) with automatic… | F2 | Export size on the status page | done |
| FR-M10-10 | SHOULD | Track model version history and allow comparison of two evaluation runs. | F6 | Model version history and run comparison | needs B9 |
| FR-M10-12 | SHOULD | Display the per-zone alert rate, so a misconfigured zone flooding intrusion alerts is… | F6 | Per-zone alert rate | done |
| FR-M10-11 | SHOULD | Display the operator dismissal-rate trend as a false-positive proxy, annotating when the… | F6 | Dismissal-rate trend, flagged above 30 % | done |
| FR-M11-01 | MUST | Receive push notifications via FCM within 10 seconds of the DISPATCHED transition, with a… | F3 | Push with a deep link to the incident | in progress |
| FR-M11-02 | MUST | Login screen supports email + password, and biometric login on subsequent sessions. Tokens… | F3 | Login, biometric re-login, tokens in secure-store | in progress |
| FR-M11-03 | MUST | Home screen displays: duty toggle (On Duty / Off Duty / On Scene), active-assignment card… | F3 | Home: duty toggle, active assignment, recent, notifications | done |
| FR-M11-04 | MUST | Incident detail screen displays: crime type header, embedded map, suspect description, and… | F3 | Incident detail: class, map, suspect, status actions | in progress |
| FR-M11-05 | MUST | Allow the guard to accept or reject an assignment. Rejection captures a bounded reason and… | F3, F4 | Accept or decline an assignment | done |
| FR-M11-06 | MUST | On RESOLVED, prompt for the on-scene outcome (Real incident / Nothing found / Already… | F3 | Outcome prompt on resolve | done |
| FR-M11-07 | MUST | Panic Button: full-screen action which, after a short confirm-or-cancel window, writes a… | F4 | Panic button with a confirm-or-cancel window | done |
| FR-M11-07a | MUST | Panic fan-out to other guards SHALL use the LAN Socket.IO channel as primary, exactly as… | F4 | Panic fan-out received over LAN Socket.IO | done |
| FR-M11-08 | MUST | Offline-first operation. All status transitions SHALL be written to a local queue with a… | F4 | Offline-first action queue with client_action_id | done |
| FR-M11-09 | MUST | Display queue state per action — pending, syncing, confirmed, failed — so the guard can see… | F4 | Per-action queue state shown | done |
| FR-M11-10 | MUST | Provide the full interface in English and Urdu, including right-to-left layout when Urdu is… | F3 | Full English and Urdu, right-to-left | done |
| FR-M11-11 | MUST | Transmit GPS coordinates at a maximum 30-second interval while the app is in the foreground… | F3 | GPS every 30 s in the foreground | done |
| FR-M11-12 | SHOULD | Video evidence player with a bounded local cache (oldest-first eviction). | — | Evidence player with a bounded cache | deferred |
| FR-M11-13 | SHOULD | Incident history with status filter tabs, search, pull-to-refresh and pagination. | F5 | Incident history: filters, search, refresh, paging | done |
| FR-M12-01 | MUST | Route each request to one of three skills via intent classification: templated analytics… | F5 | Capability list shown for unrecognised requests | done |
| FR-M12-02 | MUST | Templated query skill. The model SHALL select one of a fixed set of pre-written… | F5 | Templated-query results rendered as tables | done |
| FR-M12-03 | MUST | Narration skill. Generate plain-English incident narrative from a bounded structured… | F5 | Narration on incident detail | done |
| FR-M12-04 | MUST | Shift briefing skill. Generate a scheduled daily briefing summarising overnight incidents… | F6 | Shift-briefing view | done |
| FR-M12-05 | MUST | Partition behaviour. When the link is unavailable: templated queries SHALL execute and… | F5 | Partitioned mode and expected-duration indicator | done |
| FR-M12-06 | MUST | Execute all queries through a PostgreSQL role holding GRANT SELECT only, as defence in… | — | no UI surface — backend, done | n/a |
| FR-M12-07 | MUST | Log every request, resolved intent, template identifier, bound parameters, row count and… | — | no UI surface — backend, done | n/a |
| FR-M12-08 | MUST | Enforce a rate limit of 30 requests per hour per user. | F5 | Rate-limit state shown, 30 per hour | done |
| FR-M12-09 | MUST | Answer in the user's selected language, including Urdu, for all three skills. | F5 | Urdu answers rendered right-to-left in Nastaliq | done |
| FR-M12-10 | SHOULD | Cite source incident IDs in narration and query responses. | F5 | Cited incident IDs link to the incident | done |
| FR-M12-11 | SHOULD | Display example query chips on first use. | F5 | Example query chips on first use | done |
| FR-M12-12 | MUST | Incident specifics SHALL NOT leave the premises by default. Result phrasing, narration and… | F5 | Engine that answered (local or cloud) disclosed | done |
| FR-M12-13 | MUST | Cloud generation MAY be enabled as an explicit, admin-controlled, off-by-default setting.… | F2 | Cloud-generation setting with plain-language disclosure | done |
| FR-M12-14 | MUST | Every assistant request SHALL record which engine served it (LOCAL / CLOUD / NONE) in… | — | no UI surface — backend, done | n/a |
| FR-M13-01 | MUST | All /admin/* endpoints SHALL require ADMIN role; non-admin requests receive HTTP 403. | F1 | Admin routes gated in the client; the server enforces | done |
| FR-M13-02 | MUST | Users: create, read and update, role, lock and unlock, deactivate and reactivate, a new password; never deleted… | F2 | The accounts screen | done |
| FR-M13-02a | MUST | Badge numbers are staff IDs: assigned by the server in order, role-neutral, never reused or… | F2 | The next number on the new-account form; the number on every account | done |
| FR-M13-03 | MUST | Provide CRUD for cameras (RTSP URL encrypted at rest, GPS, sub-stream preference… | F2 | Cameras with Test Connection | done |
| FR-M13-04 | MUST | Provide CRUD for zones — polygon, active schedule, default priority, guard-zone flag — with… | F2 | Zones list and editor | done |
| FR-M13-05 | MUST | Provide AI pipeline configuration: gatekeeper thresholds, Tier-1 confidence, aggregator K… | F2 | AI pipeline configuration | done |
| FR-M13-06 | MUST | Provide an Audit Log Browser filterable by date range, action type and actor, with CSV… | F2 | Audit log browser with CSV export | done |
| FR-M13-07 | MUST | Service supervision SHALL be provided primarily by Docker restart policies and container… | F2, F4 | Service health snapshot (F2, done); the administrators' SMS when a service is down (F4) | needs B22 |
| FR-M13-08 | MUST | Nightly backup: scheduled pg_dump plus configuration export to the secondary disk, with… | F2 | Backups: newest snapshot age and history | done |
| FR-M13-08a | MUST | Evidence is included in the backup, or its exclusion is a stated decision. pg_dump… | F2 | Backups view states whether evidence is mirrored | done |
| FR-M13-09 | MUST | Provide a non-technical status page showing camera count online, detection running, link… | F2 | Plain-language status page for every role | done |
| FR-M13-10 | MUST | The OpenAPI documentation endpoints (/docs, /redoc) SHALL be disabled or restricted to… | — | no UI surface — backend, done | n/a |
| FR-M13-11 | MUST | Emit structured JSON logs with a correlation_id propagated from frame batch through… | — | no UI surface — backend, done | n/a |
| FR-M13-12 | MUST | Maintain a CI pipeline running tests, lint and type-check on every push, with status… | F1 | Frontend CI: typecheck, lint, tests, API-type drift | done |
| FR-M13-13 | MUST | Provide a one-command bring-up of the full stack with seed data covering all five roles, so… | — | no UI surface — backend, done | n/a |
| FR-M13-14 | SHOULD | Provide manual "restart service" actions with confirmation for each container. | — | Deferred: a browser restart needs the Docker socket, root on the host; Docker's restart policies restart a failed service (B10) | deferred |
| FR-M13-15 | SHOULD | Integrate the UPS shutdown hook so the host powers down cleanly on sustained power loss… | — | deployment: UPS shutdown hook | n/a |
| FR-M13-16 | MUST | What needs the administrator, as counts on the administration tabs and the header's Admin tab… | F2 | Counts on the admin tabs and the header's Admin tab; a missing role named on Accounts | done |
| NFR-PER-1 | NFR | End-to-end detection latency (frame arrival → operator alert delivery) < 3 s under 8+… | F3 | Alert reaches the queue within budget, measured in Playwright | done |
| NFR-PER-2 | NFR | The gatekeeper SHALL reduce frames reaching Tier-2 to < 10 % of input under typical… | — | no UI surface — backend | n/a |
| NFR-PER-3 | NFR | YOLOv8n Bouncer 2 SHALL sustain the throughput required by the frame budget in §3.2.1 at… | — | no UI surface — backend | n/a |
| NFR-PER-4 | NFR | ONNX Runtime SHALL achieve a measured speedup over raw PyTorch for Tier-1 and Tier-2; INT8… | — | no UI surface — backend | n/a |
| NFR-PER-5 | NFR | Capacity: 8–12 cameras on the reference mini-PC, with the per-model CPU budget of §3.2.1… | — | no UI surface — backend | n/a |
| NFR-PER-6 | NFR | Operator and Command Dashboards SHALL load within 2 seconds for authenticated users. | F1, F9 | Dashboards load in 2 s; budget set in F1, audited in F9 | done |
| NFR-PER-7 | NFR | Mobile FCM push SHALL be delivered within 10 seconds of operator verification (connected… | F3 | Push within 10 s of verification | in progress |
| NFR-PER-8 | NFR | Total rolling-buffer memory across all cameras SHALL be bounded and reported at start-up… | — | no UI surface — backend | n/a |
| NFR-ACC-1 | NFR | Event-level weighted-average F1 ≥ 0.70 across the 4 learned classes on the campus… | F6 | Reported on the model-performance screen | needs B9 |
| NFR-ACC-2 | NFR | Per-class P/R/F1 SHALL be reported on all three test sets, transparently, including results… | F6 | Reported on the model-performance screen | needs B9 |
| NFR-ACC-3 | NFR | Person Re-ID SHALL report Rank-1 on MSMT17 and on ≥ 50 site-recorded cross-camera pairs. | F6 | Reported on the model-performance screen | needs B9 |
| NFR-ACC-4 | NFR | Low-light enhancement SHALL improve F1 on genuinely dark real footage by ≥ 40 % versus the… | F6 | Reported on the model-performance screen | needs B9 |
| NFR-ACC-5 | NFR | False-alarm rate ≤ 2 unverified alerts per camera per 8-hour shift on normal footage… | F6 | Reported on the model-performance screen | needs B9 |
| NFR-ACC-6 | NFR | A scene-bias control SHALL be trained and reported for every Tier-1 model version. | F6 | Reported on the model-performance screen | needs B9 |
| NFR-REL-1 | NFR | Stream health SHALL detect a dropped RTSP connection within 30 seconds and notify operators. | F4 | Camera loss shown within 30 s and raised as an incident | done |
| NFR-REL-2 | NFR | The rolling buffer SHALL be flushed to disk on stream disconnection to preserve evidence. | — | no UI surface — backend | n/a |
| NFR-REL-3 | NFR | Notification tasks SHALL retry 3 times with 10-second back-off. | — | no UI surface — backend | n/a |
| NFR-REL-4 | NFR | If all channels fail after retries, the incident SHALL be flagged NOTIFICATION_FAILED with… | F1 | Persistent NOTIFICATION_FAILED banner | done |
| NFR-REL-5 | NFR | Service supervision SHALL recover crashed containers within 30 seconds via restart policies. | — | no UI surface — backend | n/a |
| NFR-REL-6 | NFR | Nightly backup SHALL run automatically, and the restore procedure SHALL have been executed… | F2 | Backups view shows the newest snapshot | done |
| NFR-REL-7 | NFR | Detection events SHALL NOT be lost across a consumer restart — the durable stream and… | — | no UI surface — backend | n/a |
| NFR-REL-8 | NFR | Redis SHALL run with AOF persistence enabled, so the outbound notification queue survives… | — | no UI surface — backend | n/a |
| NFR-SEC-1 | NFR | Passwords stored as bcrypt hashes (cost ≥ 12). | — | no UI surface — backend, done | n/a |
| NFR-SEC-2 | NFR | All evidence served via pre-signed URLs (1-hour expiry). No public object-storage URLs. | F3 | Evidence only via pre-signed URLs; expiry handled | in progress |
| NFR-SEC-3 | NFR | The assistant SHALL access the database exclusively through parameterised templates… | — | no UI surface — backend, done | n/a |
| NFR-SEC-4 | NFR | JWTs stored in HttpOnly, SameSite=Strict cookies (web) or expo-secure-store (mobile), with… | F1, F3 | Web on HttpOnly cookies with CSRF; mobile on secure-store | in progress |
| NFR-SEC-5 | NFR | Socket.IO connections SHALL be authenticated and room membership role-gated (FR-M01-08).… | F1 | Realtime service authenticated and room-scoped | done |
| NFR-SEC-6 | NFR | Per-IP rate limiting SHALL apply to all authentication endpoints, and an administrator… | F1 | Login messaging for rate limit and lockout | done |
| NFR-SEC-7 | NFR | Inter-service and client traffic over HTTPS / TLS 1.3, using an internal CA on isolated… | — | deployment (O-20c); Secure cookies depend on it | n/a |
| NFR-SEC-8 | NFR | RTSP camera URLs encrypted AES-256 (Fernet) at rest and never logged. | — | no UI surface — backend, done | n/a |
| NFR-SEC-9 | NFR | Re-ID embeddings SHALL contain no facial features. | — | no UI surface — backend, done | n/a |
| NFR-SEC-10 | NFR | Face auto-blur SHALL be applied to all evidence shown or exported, with audit-logged unmask… | F3, F5 | Blurred evidence only; unmask requires a reason | done |
| NFR-SEC-11 | NFR | Audit-log entries SHALL be append-only (no UPDATE/DELETE grants), retained ≥ 90 days. | — | no UI surface — backend, done | n/a |
| NFR-SEC-12 | NFR | No video, keyframe or evidence file SHALL be transmitted outside the premises by any… | — | no UI surface — backend, done | n/a |
| NFR-SEC-13 | NFR | API documentation endpoints SHALL be gated in production configuration. | — | no UI surface — backend, done | n/a |
| NFR-OBS-1 | NFR | All services SHALL emit structured JSON logs with level, timestamp, service, and… | — | no UI surface — backend, done | n/a |
| NFR-OBS-2 | NFR | A correlation_id SHALL be traceable from the originating frame batch through detection… | — | no UI surface — backend, done | n/a |
| NFR-OBS-3 | NFR | Gatekeeper and pipeline counters SHALL be persisted so pipeline health can be inspected… | — | no UI surface — backend, done | n/a |
| NFR-USA-1 | NFR | New alerts SHALL appear within 5 seconds of triage without page refresh. | F3 | New alerts appear without refresh, within 5 s | done |
| NFR-USA-2 | NFR | Critical actions SHALL require ≤ 2 clicks from the main view, at symmetric interaction cost… | F3 | At most 2 clicks; verify and dismiss symmetric | done |
| NFR-USA-3 | NFR | The mobile app SHALL be glanceable: crime type, location and suspect description visible… | F3 | Glanceable incident card on a 5.5-inch screen | in progress |
| NFR-USA-4 | NFR | Mobile touch targets ≥ 44 × 44 px with high-contrast text for outdoor readability. | F3 | 44 px touch targets, outdoor contrast | in progress |
| NFR-USA-5 | NFR | The mobile app and assistant output SHALL support Urdu with right-to-left layout. Web… | F3, F5 | Urdu right-to-left in assistant output and the mobile app | done |
| NFR-USA-6 | NFR | Status and priority SHALL NOT be conveyed by colour alone; an icon or text label SHALL… | F0 | Every state colour paired with an icon and label | done |
| NFR-USA-7 | NFR | The operator alert workflow SHALL be operable by keyboard, and modal dialogs SHALL trap… | F3 | Keyboard-operable workflow; focus trap; aria-live | done |
| NFR-MAI-1 | NFR | All backend endpoints SHALL be documented via FastAPI's auto-generated OpenAPI… | F1 | Generated API types consume the OpenAPI schema | done |
| NFR-MAI-2 | NFR | The detection model SHALL be independently replaceable without modifying pipeline code… | — | no UI surface — backend | n/a |
| NFR-MAI-3 | NFR | Minimum 80 % PyTest coverage across backend and AI worker modules, enforced by CI on every… | — | no UI surface — backend | n/a |
| NFR-MAI-4 | NFR | Frontend tests SHALL cover every alert-action flow (verify, dismiss, undo, missed-detection… | F3, F4 | Tests for verify, dismiss, undo, missed report, dispatch | done |
| NFR-MAI-5 | NFR | A CI pipeline SHALL run tests, lint and type-check on every push, with status visible in… | F1 | Frontend CI steps | done |
| NFR-MAI-6 | NFR | The full stack SHALL start from a clean checkout with a single command, with seed data… | — | no UI surface — backend | n/a |
| NFR-MAI-7 | NFR | An RTSP simulator SHALL be available as a development fixture so no surface requires… | — | RTSP simulator exists; F2's Playwright journeys use it | n/a |
| NFR-MAI-8 | NFR | A runbook SHALL document restart, restore, camera-health check and log inspection… | — | no UI surface — backend | n/a |
| NFR-POR-1 | NFR | Backend fully containerised (Docker Compose), deployable on any Ubuntu 22.04 host with… | — | no UI surface — backend | n/a |
| NFR-POR-2 | NFR | React dashboards function on Chrome / Firefox / Edge at minimum 1280×720. | F0, F9 | Chrome, Firefox, Edge at 1280×720 and above | done |
| NFR-POR-3 | NFR | React Native app targets Android 10+ and iOS 14+. | F3 | Android 10+ and iOS 14+ | in progress |
| NFR-SCA-1 | NFR | AI worker pool SHALL support horizontal scaling by adding worker containers without code… | — | no UI surface — backend | n/a |
| NFR-SCA-2 | NFR | Docker Compose deployment SHALL be upgradeable to Kubernetes without architectural change… | — | no UI surface — backend | n/a |
| NFR-SCA-3 | NFR | Stream capacity beyond the measured reference figure SHALL be achieved by adding worker… | — | no UI surface — backend | n/a |
| NFR-PART-1 | NFR | Detection, operator dashboard, command dashboard, mobile app on LAN, and evidence recording… | F1, F3 | No CDN: fonts, icons and map tiles served locally | in progress |
| NFR-PART-2 | NFR | All outbound notifications SHALL persist in a durable queue when the link is down and SHALL… | — | no UI surface — backend | n/a |
| NFR-PART-3 | NFR | A persistent UI banner SHALL indicate the partitioned state on the operator and command… | F1, F4 | Persistent partition banner, web and mobile | done |
| NFR-PART-4 | NFR | An audible siren SHALL fire on the Operator Dashboard for HIGH alerts as the redundant… | F4 | Audible siren for HIGH alerts | done |
| NFR-PART-5 | NFR | The assistant SHALL remain able to execute templated queries and generate briefings while… | F5 | Assistant states its partitioned mode | done |

---

## 9. Endpoint matrix

Every route in the live OpenAPI schema (paths shown without `/api/v1`). Routes
added by §7 are entered here as they land — the CI check fails until they are.

| Route | Phase | Used by | Status |
|---|---|---|---|
| `GET /.well-known/nigraan.json` | F2, F3 | The sign-in panel: the site's name, whether the server answers, and whether a forgotten password is reset by email (B30); mobile LAN discovery | in progress |
| `GET /admin/ai-config` | F2 | AI settings, and whether the running pipeline applied them | done |
| `PATCH /admin/ai-config` | F2 | AI settings | done |
| `GET /admin/backups` | F2 | Backups on the System page | done |
| `GET /admin/health` | F2 | Services and the machine on the System page (B5) | done |
| `GET /admin/audit-logs` | F2 | The audit log browser (B4) | done |
| `GET /admin/audit-logs/actions` | F2 | The audit log's action filter (B4) | done |
| `GET /admin/audit-logs/export` | F2 | The audit log's CSV (B4) | done |
| `GET /admin/exports` | F6 | Active-learning exports | done |
| `GET /admin/users` | F2 | Accounts list (B2); the admin home's account figures | done |
| `GET /admin/users/next-badge` | F2 | The next badge number on the new-account form (FR-M13-02a) | done |
| `POST /admin/users` | F2 | New account, with a first password to be replaced (B2) | done |
| `PATCH /admin/users/{user_id}` | F2 | Name, role and language (B2) | done |
| `POST /admin/users/{user_id}/deactivate` | F2 | Deactivate an account; never deleted (B2) | done |
| `POST /admin/users/{user_id}/lock` | F2 | Lock until an administrator unlocks (B2) | done |
| `POST /admin/users/{user_id}/password` | F2 | Set a new first password (B2) | done |
| `POST /admin/users/{user_id}/invitation` | F2 | Send an invitation again, until the person signs in (B30) | done |
| `GET /admin/email` | F2 | *System, Email*: how the server sends email (B30) | done |
| `POST /admin/email/test` | F2 | *System, Email*: a test to the administrator's own address (B30) | done |
| `POST /admin/users/{user_id}/totp/reset` | F2 | Reset someone else's authenticator (FR-M01-12) | done |
| `POST /admin/users/{user_id}/reactivate` | F2 | Reactivate an account (B2) | done |
| `POST /admin/users/{user_id}/unlock` | F2 | Lift a lock or a pause after wrong passwords (B2) | done |
| `GET /admin/email` | F2 | Whether email is set up, on the System page | done |
| `POST /admin/email/test` | F2 | Send a test email from the System page | done |
| `POST /admin/users/{user_id}/invitation` | F2 | Email an invitation link to set a first password (B2) | done |
| `GET /analytics/heatmap` | F6 | The review's map and the command map's heatmap (B6) | done |
| `GET /analytics/model-review` | F6 | The AI's record (B9, in part) | done |
| `GET /analytics/patrol` | F6 | Patrol planning (B6) | done |
| `GET /analytics/summary` | F6 | Analytics' headline figures against the window before, response times by week, incidents by class | done |
| `GET /analytics/trends` | F6 | Trends and the printed summary (B6) | done |
| `GET /analytics/gatekeeper-funnel` | F6 | Model performance: funnel | done |
| `GET /assistant/usage` | F5 | The hour's questions left (FR-M12-08) | done |
| `POST /assistant/ask` | F5 | Assistant panel | done |
| `GET /assistant/briefing` | F6 | Shift briefing | done |
| `GET /assistant/capabilities` | F5 | Assistant panel | done |
| `GET /assistant/narrate/{incident_id}` | F5 | Narration on incident detail | done |
| `GET /assistant/reports/day` | F6 | Reports: the day report | done |
| `GET /assistant/reports/camera` | F6 | Reports: the camera report | done |
| `GET /assistant/reports/incident/{incident_id}` | F6 | Reports: the incident report | done |
| `POST /auth/login` | F3 | Guard app sign-in (bearer; the web signs in through `/auth/session`) | done |
| `POST /auth/logout` | F3 | Guard app sign-out | done |
| `GET /auth/me` | F3 | Guard app current user after sign-in; the web gets the user from `/auth/session` | done |
| `POST /auth/refresh` | F3 | Guard app token rotation | done |
| `POST /auth/forgot-password` | F2 | Forgot password: email a reset link | done |
| `POST /auth/link` | F2 | Whether an emailed invitation or reset link still works, and whose it is | done |
| `POST /auth/reset-password` | F2 | Choose a password from an emailed link | done |
| `DELETE /auth/session` | F1 | Web sign-out | done |
| `GET /auth/session` | F1 | Session restore on load | done |
| `POST /auth/session` | F1 | Web sign-in | done |
| `POST /auth/session/refresh` | F1 | Session renewal ahead of expiry | done |
| `POST /auth/session/password` | F2 | Choose a new password, forced after an administrator set one (FR-M01-19) | done |
| `POST /auth/forgot-password` | F2 | *Forgotten your password?*: email a link to choose a new one (B30) | done |
| `POST /auth/link` | F2 | The page an emailed link opens: whose link it is, while it works (B30) | done |
| `POST /auth/reset-password` | F2 | Choose a password from an invitation or a reset link (B30) | done |
| `POST /auth/session/code` | F2 | The code step after the password (FR-M01-12) | done |
| `POST /auth/session/enrol` | F2 | Authenticator setup: the key and QR code (FR-M01-12) | done |
| `POST /auth/session/enrol/confirm` | F2 | Authenticator setup: the first code, the recovery codes (FR-M01-12) | done |
| `POST /auth/session/activity` | F2 | A desk role's interaction, for the idle limit (FR-M01-17) | done |
| `GET /cameras` | F1, F2, F3 | Camera names in the shell's banners; camera admin; camera grid; command map | done |
| `POST /cameras` | F2 | Add a camera (B3) | done |
| `PATCH /cameras/{camera_id}` | F2 | Edit a camera, return it to service (B3) | done |
| `DELETE /cameras/{camera_id}` | F2 | Take a camera out of service (B3) | done |
| `POST /cameras/test-connection` | F2 | Test Connection before saving (B3) | done |
| `POST /cameras/{camera_id}/test-connection` | F2 | Test Connection on a saved camera (B3) | done |
| `GET /cameras/{camera_id}` | F3 | Focused camera | todo |
| `GET /cameras/{camera_id}/live/{file}` | F3 | The full-size camera's HLS, relayed from the gateway (B14) | done |
| `GET /cameras/{camera_id}/snapshot` | F2, F3 | The cameras screen's thumbnails; zone-editor still (the camera wall draws `live:frame`, F3) | done |
| `GET /coverage/gaps` | F4 | Coverage-gap view | done |
| `GET /guards/me/duty` | F3 | Guard app duty toggle | done |
| `POST /guards/me/duty` | F3 | Guard app duty toggle | done |
| `GET /guards/me/incidents` | F3, F5 | Guard app assignments; incident history | done |
| `GET /guards/me/lookouts` | F5 | Guard app: people to look out for, with picture and last-seen camera | done |
| `POST /guards/me/location` | F3 | Guard app GPS reporting | done |
| `PUT /guards/me/push-token` | F3 | The guard app's push address (B25) | done |
| `POST /guards/me/panic` | F4 | Guard app panic button | done |
| `GET /guards/nearest` | F3 | Dispatch pre-selection | done |
| `GET /guards/on-duty` | F3 | Command-map guard badges | done |
| `GET /health` | — | Container health check; not a UI concern | n/a |
| `GET /incidents` | F1, F3, F5 | The shell's pending count and banners (B13's filters); alert queue; command map; search | done |
| `POST /incidents` | — | Admin-only manual creation used by probes; not exposed in the UI | n/a |
| `GET /incidents/by-camera` | F3 | The command map's pins (B23) | done |
| `GET /incidents/{incident_id}` | F3, F5 | Alert detail; incident detail | done |
| `GET /incidents/{incident_id}/events` | F5 | Response Log tab | done |
| `GET /incidents/{incident_id}/evidence` | F3 | Evidence panel | done |
| `POST /incidents/{incident_id}/evidence/unmask` | F5 | Unmask dialog | done |
| `POST /incidents/{incident_id}/evidence/hold` | F5 | Keeping this footage panel (admin): place a legal hold | done |
| `POST /incidents/{incident_id}/evidence/hold/release` | F5 | Keeping this footage panel (admin): release the hold | done |
| `POST /incidents/{incident_id}/evidence/case/release` | F5 | Keeping this footage panel (admin): release the case early | done |
| `GET /incidents/{incident_id}/trail` | F5 | Suspect Trail tab | done |
| `GET /incidents/{incident_id}/lookout` | F5 | Suspect trail: whether the chosen people are shared with the guards on duty | done |
| `PUT /incidents/{incident_id}/lookout` | F5 | Suspect trail: share the chosen people with every guard on duty | done |
| `DELETE /incidents/{incident_id}/lookout` | F5 | Suspect trail: stop sharing | done |
| `GET /incidents/{incident_id}/trail/candidates` | F5 | Trail subject picker | done |
| `GET /incidents/{incident_id}/trail/suggested` | F5 | Trail subject picker: suggested people with route previews (operator chooses) | done |
| `POST /incidents/{incident_id}/transitions` | F3, F4 | Every incident action | done |
| `GET /missed-detections` | F6 | Missed-detection reports in the review of the model | done |
| `POST /missed-detections` | F4 | Missed-detection reporting | done |
| `GET /missed-detections/{missed_id}` | F6 | A missed-detection report and its clip | todo |
| `GET /system/status` | F1, F2 | The partition banner on a page that has just loaded; the `system:uplink` event keeps it current (B12); the admin home's link state | done |
| `GET /zones` | F2, F3 | The admin home's zone count; the zone editor; command map | done |
| `POST /zones` | F2 | Zone editor | done |
| `DELETE /zones/{zone_id}` | F2 | Zone editor: remove (kept for incidents) | done |
| `GET /zones/{zone_id}` | F2 | Zone editor | todo |
| `PATCH /zones/{zone_id}` | F2 | Zone editor | done |

---

## 10. Open items this plan closes

- **O-7** — the assistant has no UI → F5.
- **O-17** — backups have no UI → F2.
- ~~**O-19**~~ — tokens in localStorage instead of HttpOnly cookies → B1, **done 2026-10-16**.
- ~~**O-28**~~ — no lock file → B0, **done 2026-10-14**.
- **D38** — the zone editor never opened in a browser → F2.
- **D58** — map search covers only the loaded page → B7 and F5.
- ~~**The SRS conflicts on HIGH's sound**~~ — **decided 2026-10-16.**
  FR-M07-03 gives a HIGH banner "an audible chime"; NFR-PART-4 says "an audible
  siren SHALL fire … for HIGH alerts". The chime plays on arrival, and a HIGH
  still pending after 60 s fires the escalation siren (FR-M06-04), so every
  unanswered HIGH reaches the siren. F2 wires it.

---

## 11. Change log

- **2.20 · 2026-11-27** — **Ready for the final demo: reached from outside,
  email and push** (B29, B30, B31), on branch `feat/remote-access-notifications`.
  The console, API and evidence on one public address through a Cloudflare
  Tunnel; *Forgotten your password?* on the sign-in page and the page an
  emailed link opens (`/forgot-password`, `/set-password`, the token after the
  `#` so no log or proxy sees it); invitations from the new-account dialog,
  whose two choices are *Send an invitation* and *Give a temporary password*,
  with *Invited* and *Invitation expired* among the account states; *System,
  Email*; and push to the guard app, whose *Settings* say whether it is on.
  Six routes added to §9.

- **2.19 · 2026-10-19** — Recorded for after the demo, on the user's review:
  setting a camera's position on the estate map instead of typing it (F9,
  *Still open*). Scene 5's guide loses its last mention of the overview.

- **2.18 · 2026-10-18** — **The accounts filters take several values**, on the
  user's review: roles and states are tick boxes with counts, *Clear* goes
  back to the default (every role; every state but Deactivated, which is what
  *Current accounts* meant). *Authenticator not set up* reads *Authenticator
  set up at next sign-in*, which is what happens: the server sends a Security
  command or administrator account with none to the set-up screen after its
  password, recovery codes included.

- **2.17 · 2026-10-18** — **F2 scene 2 revised again on the user's review:**
  the administrator's overview is gone. Each administration tab carries a
  count of what needs the administrator there (accounts locked or paused,
  cameras offline; a dot when the internet link is down), clearing when the
  cause is fixed; the header's *Admin* tab carries their total; `/admin`
  opens *Accounts*, which names a role nobody holds. SRS 2.10 (FR-M13-16),
  modules 2.19, demo script 1.10. Sign-in's *What is Nigraan?* link removed on
  the same review; the project page waits at `/project`. **Dates:** this
  machine's clock ran four days fast until 18 October; the entries dated 21
  and 22 October carry that clock's dates.

- **2.16 · 2026-10-22** — **F8 and F9 built**, while the user was away (their
  review pending): the project page; the accessibility audit of every
  screen, the load check signed in, Chrome, Firefox and Edge, visual
  baselines, reduced motion, and the consistency pass, which found 27
  requirement rows and 7 route rows still `todo` after F2 and F3 and set them
  from the code. The deployment notes, with a defect found on the way (the
  API trusts a client's `X-Forwarded-For`), in F9. The hand-over in §12.

- **2.15 · 2026-10-22** — **F6 built**, while the user was away (their review
  pending): the briefing, the manager's review with its printed summary, the
  heatmap on the command map, and the AI's record as far as the estate
  records it. B6 done; B9 in part, its evaluation figures waiting for trained
  models. Statuses in §8 and §9; the hand-over in §12. F8 is next.

- **2.14 · 2026-10-22** — **F5 met its exit**, built while the user was away
  (their review pending): the incident's record with its tabs, unmask,
  search across every incident, the assistant in the reader's language, the
  A4 report, the phone's history. B7 and B15 done; B8 and FR-M11-12
  deferred. Statuses in §8 and §9; the hand-over in §12. F6 is next.

- **2.13 · 2026-10-22** — **F4 met its exit**, built while the user was away
  (their review pending): undo and reopen, escalation on screen, the panic
  to every guard, the phone's offline queue and partition banner, coverage,
  the missed-event report. B27 and B28 found and done; B22 deferred; B26
  waits for Tier-2. Statuses in §8 and §9; the hand-over in §12. F5 is next.

- **2.12 · 2026-10-22** — **F3 met its exit**, built while the user was away
  (their review pending): the operator console, the command console on
  self-hosted tiles, and the guard app rebuilt, with what was built, found
  and decided in §6 F3. B14 done (D35 closed); B23, B24 and B25 found and
  done; B26 added for F4. Requirement and route statuses in §8 and §9; the
  hand-over in §12. F4 is next.

- **2.11 · 2026-10-22** — **F2 met its exit**, built while the user was away
  (their review pending). B16 done (`make empty-estate`); the exit journey
  passed on an empty estate; `DEMO_SCRIPT.md` 1.5 adds §1.5. F3 is next.

- **2.10 · 2026-10-22** — **F2 scene 7 done: running the estate**, built while
  the user was away (their review pending). B4 and B5 done, B10 and
  FR-M13-14 deferred (the Docker socket), B22 added for F4 (FR-M13-07's SMS
  has no watcher); FR-M10-09b, FR-M13-06, -08, -08a, -09 and -16 done in §8;
  four routes added in §9.

- **2.9 · 2026-10-22** — **F2 scene 6 done: AI settings**, built while the
  user was away (their review pending). FR-M13-05 and FR-M12-13 done in §8;
  the two AI configuration routes done in §9; the pipeline now acknowledges
  the configuration it applies.

- **2.8 · 2026-10-22** — **F2 scene 5 done: zones**, built while the user was
  away (their review pending). FR-M07-09 done in §8; the zone routes the
  editor uses marked done in §9; D38 closed (IMPLEMENTATION_PLAN 3.72).

- **2.7 · 2026-10-22** — **F2 scene 4 done: cameras**, built while the user
  was away (their review pending). B3 and B11 done; FR-M02-05 and FR-M13-03
  done in §8; five camera routes added in §9; the hand-over in §12 extended.

- **2.6 · 2026-10-22** — **F2 scene 3 done: signing in safely**, built while
  the user was away (their review pending). B18, B19 and B20 done; FR-M01-12,
  FR-M01-16 and FR-M01-17 done in §8; five routes added in §9; SRS v2.9 records
  the administrator's authenticator reset. §12, the hand-over of what to test
  and commit, added so nothing waits on the conversation.

- **2.5 · 2026-10-22** — **F2 scene 2 revised on the user's review.** The
  administrator's home (FR-M13-16, in progress until steps 4 to 7 link their
  screens), badge numbers as staff IDs (FR-M13-02a, `GET
  /admin/users/next-badge`), the console password reset (FR-M01-05a), and the
  accounts screen's changes, recorded in SRS v2.8; `make unlock`'s uncleared
  failure count fixed on the way. Rows added in §8 and §9.

- **2.4 · 2026-10-22** — **F2 scene 2 done: accounts.** B2 and B21 done; the
  forced password change after an administrator sets one (FR-M01-19) and
  deactivation in place of deletion (FR-M13-02 as amended) recorded in SRS
  v2.7, both decided with the user. The accounts routes and the password change
  marked done in §9; FR-M01-18, FR-M01-19 and FR-M13-02 done in §8.

- **2.3 · 2026-10-22** — **Sign-in hardening placed in the plan** (SRS v2.6,
  decided with the user): F2 gains a scene, *signing in safely*, for an
  authenticator code for the administrator and security command, sessions that
  end with the shift and idle sign-out for desk roles; password rules join the
  accounts scene; the guard app's lock joins F3; HTTPS on the estate network is
  confirmed for F9, before any pilot. B18 to B21 added; FR-M01-12 moves from
  deferred to F2, and FR-M01-16, 17 and 18 join the matrix.

- **2.2 · 2026-10-22** — **F2 scene 1 done; B17 done.** The sign-in's split
  layout chosen on review, the name centred, the form centred, the development
  accounts removed. A refresh whose answer is lost no longer signs the user
  out: inside the grace, the same successor is sent again.

- **2.1 · 2026-10-22** — **F2 scene 1 built: the sign-in.** The camera frame's
  dark panel beside the form, with the Nastaliq wordmark and a plate of live
  facts from the public discovery document (the site's name, whether the
  server answers) and the time in Pakistan; a quieter one-column layout kept
  for the user's choice. The discovery route joins the endpoint matrix for F2.
  B17 added: a refresh whose answer is lost signs the user out.

- **2.0 · 2026-10-21** — **Re-planned by user journey; F1 done.** From F2 the
  phases follow the people who use the system, in real-life order, decided with
  the user: F2 set up and run the estate, F3 respond to an incident, F4 when
  things go wrong, F5 investigate and report, F6 review and improve; F7 retired
  into F3 and F4; F8 and F9 unchanged. Every requirement row and route re-mapped
  by hand, the backend items given their new phases, and three gaps the
  re-plan's backend check found added: B14 (no camera stream address, D35), B15
  (the assistant answers only in English, O-6) and B16 (no empty-estate start).
  F1 closed on the user's review, with the sign-in's redesign moved to F2's
  first scene.

- **1.10 · 2026-10-21** — **F1 reopened for a close-out.** A review found six
  defects in F1's own work (revocation-test isolation, sign-in load in the
  browser suite, skipped socket recovery, an untested live path for the
  partition banner, a residual sign-in stall, and O-29); each is fixed in F1
  before it closes, followed by a clean browser run and sign-off on the shell.
  The full backend suite then found a part 3b regression (B12's timer missing
  from the schedule test) and a container assumption in the new uplink test;
  both fixed. Items for later phases written into F2, F5 and F9. The phase order after F1
  is to be reviewed before F2.

- **1.9 · 2026-10-21** — **F1 done (part 3b); B12 and B13 done.** The app
  shell: status header, navigation and route guards by role, error boundaries,
  the partition, failed-notification and no-guard banners, the shared query
  states, screens loaded on demand under a 200 KB budget. Revocation and
  re-authorisation tested end to end. A sign-in no longer freezes the API
  while bcrypt runs. Seven requirement rows to done
  (FR-M01-02/13/14, FR-M06-04b, FR-M06-11, FR-M07-11, NFR-REL-4) and two to in
  progress (NFR-PER-6, NFR-PART-3). Endpoint matrix gains `GET /system/status`;
  `GET /auth/me` moves to F7. B2 now names the session revocation its account
  changes owe FR-M01-13, and B5 extends B12's status route.

- **1.8 · 2026-10-16** — **F1 part 3a.** 35 dead files and 25 unused packages
  removed; Tailwind's default palette replaced by the tokens, with the legacy
  colour names aliased to them; `video` and `on-video` tokens for footage; the
  theme on `<html>`; the landing page removed and sign-in rebuilt on the design
  system; the source organised by domain with the old screens under
  `src/legacy/`; one realtime service in the app shell. B12 and B13 added: the
  partition banner and the persistent incident banners had no backend support.

- **1.7 · 2026-10-16** — **F1 part 2, B1 done.** Web session on `HttpOnly`
  cookies with CSRF; rotation that issues a successor, with replay detection;
  server-side sign-out; socket on the cookie. Endpoint matrix gains the four
  `/auth/session` operations and moves the bearer routes to F7. O-19 closed.

- **1.6 · 2026-10-16** — **F1 part 1, the checks.** API drift check (snapshot,
  `make openapi`, a test on each side); guardrails for copy, offline loading,
  palette and raw hex, each with a shrink-only legacy list; `tailwind-merge`
  configured; fonts self-hosted for every screen and the Google CDN removed;
  Playwright with axe-core in CI.

- **1.5 · 2026-10-16** — **F0 done.** Signed off on the specimen; axe-core
  clean in both themes and with the CRITICAL dialog open. NFR-USA-6 done;
  NFR-POR-2 in progress (1280×720 verified in Chromium, the other browsers are
  F9). The HIGH-sound conflict decided as proposed.

- **1.4 · 2026-10-16** — **Type and sound approved on review.** Atkinson
  Hyperlegible Next and Mono replace Archivo and IBM Plex Mono; the condensed
  width is gone and monospace is limited to machine data. The cues were judged
  right in pattern but too loud: the siren voice is now a low-passed triangle
  (energy above 2 kHz down 12 dB), the CRITICAL loop rests between wails and
  starts 6 dB down, rising only if ignored, and the chime is 5 dB quieter.

- **1.3 · 2026-10-16** — **F0 revised after review.** Colour approved. Sounds
  remapped so the siren family means act now and the chime means look
  (CRITICAL wail until acknowledged, HIGH two-tone chime, escalation yelp),
  measured offline; the SRS conflict on HIGH's sound recorded in §10. Interface
  text purged of em dashes and slogans, guarded by `copy.test.ts`; seed rename
  added as B11. The typeface put under review, with Atkinson Hyperlegible
  proposed.

- **1.2 · 2026-10-15** — **F0 built, awaiting sign-off.** The `sev-critical`
  fix resolved (`#E7555A`, filled badge, dark text on it); `line-strong` and
  `on-critical` added; light HIGH and MEDIUM darkened after the contrast test
  caught them at 4.11 and 4.15 on their own tint; the colour-blind note
  corrected for the light theme; `DESIGN_SYSTEM.md` written.

- **1.1 · 2026-10-14** — **B0 done.** `nigraan-backend/requirements.lock` pins the 98
  packages the stack and CI actually ran; CI and the Dockerfile install it, then the
  project with `--no-deps`. `make lock` refreshes it inside python:3.11-slim.

- **1.0 · 2026-10-14** — Created. Design direction and typography approved.
  Matrices generated from `SRS_v2.md` (247 requirements) and the live OpenAPI
  schema (43 routes). Mechanically classifying every requirement surfaced
  **eight M10 model-performance requirements the first draft of the roadmap had
  missed**, now F6 — the reason the matrix covers the whole SRS rather than a
  hand-picked subset.

## 12. Hand-over: what to test, and what to commit

Written as each step lands, so the user can test and commit when they return
without the conversation. Steps marked *pending review* were built while the
user was away; anything decided then is listed in the step's entry in §6.

**Every step, how to test:** `make demo` brings the stack up; the web console
runs at `http://localhost:5173` (`pnpm -C nigraan-frontend dev`). Development
accounts are `admin@`, `operator@`, `command@`, `guard@` and
`manager@nigraan.example`, password `nigraan-dev-1234`. **`admin@` and
`command@` now give an authenticator code:** add the key
`NIGRAANDEVSEEDTOTPKEY234567ABCDE` to Google Authenticator (or any TOTP app)
once, as account "Nigraan dev".

**The browser suite on this machine:** `pnpm -C nigraan-frontend exec
playwright test --workers=1`. With two workers, the demo stack's pipeline and
the journeys compete for the processors and the slower ones time out.

### F2 scene 2, revised on review — pending review

1. *Admin* opens on *Accounts*; the tabs read Accounts, Cameras, Zones, AI
   settings, System, Audit log, with no overview. **The counts:** lock a test
   account (*Manage → Lock*): *Accounts* shows 1 in amber, and the header's
   *Admin* tab shows the total, from any screen; unlock it and both go. A
   camera offline counts on *Cameras*; the internet link down puts a dot on
   *System*. If a role has no active account, Accounts says so above the list.
2. `/admin/accounts`: staff numbers (`NG-0001`…) under each person; *Role*
   and *Status* each take several values by tick box, with counts, and
   *Clear* (try Operator + Field guard; tick Deactivated to see those too); states as a dot and a word (locked in red), the
   three-dot menu centred in its row, the dropdown arrows inside their fields,
   and the banner in the page's column.
3. *New account* shows the next badge number, read-only, and a generated
   first password of four groups with a digit; the success dialog shows both.
4. `make reset-password EMAIL=<a test account>` prints a temporary password
   that must be replaced at the next sign-in.

### F2 scene 3, signing in safely — pending review

1. Sign in as `admin@`: the code page follows the password; the code from
   the app lets you in. *Lost your phone? Use a recovery code* switches modes.
2. Create a *Security command* account on the accounts screen and sign in as
   it in a private window: authenticator setup (QR code, key, first code),
   then the ten recovery codes (copy, download, *I have saved these codes*),
   then choosing a password, then `/command`.
3. On the accounts screen that account shows *Authenticator not set up* until
   it is; *Manage → Reset authenticator* signs it out, and its next sign-in
   sets a new one up. `make reset-totp EMAIL=…` does the same from the server.
4. Idle limit (administrator, command, manager): leave the page untouched for
   14 minutes and "Still there?" appears with a countdown; *Stay signed in*
   keeps you; at 15 minutes the sign-in page says you were signed out for
   inactivity. The operator console never asks.
5. Twelve-hour limit (everyone): five minutes before, a notice says when the
   session ends; at the end the sign-in page says so. To see both without
   waiting, the browser journey `e2e/signing-in-safely.spec.ts` moves a
   session's record in Redis.

### F2 scene 4, cameras — pending review

1. *Admin → Cameras*: every camera with its current frame, health, when it
   was last heard from (seconds ago for a working one), stream and position.
2. *Add camera*: type `rtsp://rtsp:8554/nothing` and *Test connection* says it
   could not connect; `rtsp://rtsp:8554/cam-06` shows the frame and its size.
   Add it: within a minute its own frame replaces "No picture" in the list.
3. *Manage → Edit details*: the saved address field is empty; a new name
   saves alone. *Test connection* from the menu tests the saved address.
4. *Take out of service*: it leaves the default list, appears under *Out of
   service*, and *Return to service* brings it back. A camera out of service
   is not counted as offline on the *Cameras* tab.

### F2 scene 5, zones — pending review

1. *Admin → Zones*: cameras on the left with their zone counts; pick *North
   wall west* to see its zone drawn over what it sees now.
2. Pick *Community hall*, *New zone*: click four points over the frame, drag
   one, double-click one to remove it and click it back; name it, pick a
   priority, tick *Guard zone*, and see the default hours (every day, 22:00 to
   06:00) with the note that they run past midnight.
3. *Save zone*: it appears under the frame with its hours and priority; the
   pipeline's log shows `zones reloaded` within seconds
   (`docker compose logs pipeline --since 1m`).
4. *Edit* brings back the shape and hours; *Remove* asks first and keeps the
   zone for the incidents that name it.

### F2 scene 6, AI settings — pending review

1. *Admin → AI settings*: the line at the top says when the running pipeline
   applied the settings. The four "Acts now" settings change the gatekeeper;
   the others say "Stored for later".
2. Change *Chaotic movement* by half a point and *Save settings*: within a few
   seconds the top line shows a new "applied at" time. Put it back.
3. *Allow a cloud model to write summaries*: off; the sentence beside it says
   exactly what is and is not sent. With no cloud model configured, switching
   it on changes nothing, and the sentence says so.
4. Stop the pipeline (`docker compose stop pipeline`) and reload: the line
   says no pipeline is running. `docker compose start pipeline` brings it back.

### F2 scene 7, running the estate — pending review

1. *Status* in the top bar (every console role): cameras watched, detection,
   the internet link, the disk and the export's size, in sentences.
2. *Admin → System*: six services, each "Working" with a reason; the queue,
   streams, load, memory and disk; the backups' newest snapshot and whether
   evidence is copied. The line under the services says why restarting from
   here is not offered.
3. *Admin → Audit log*: pick *Action → LOGIN*, a person, or dates; *Older* and
   *Newer* page through; *Download CSV* saves the matching rows, and choosing
   *AUDIT_LOG_EXPORTED* then shows your download recorded.
4. Sign in as `operator@`: *Status* opens; `/admin/system` does not.

### F2's exit: the estate from empty — pending review

To see the whole of F2 as the demo will show it (`DEMO_SCRIPT.md` §1.5),
either wipe the development stack with `make empty-estate` (destructive;
`make reseed` restores the demo data) and follow §1.5, or run the exit
journey on an empty estate beside the development stack, which leaves it
untouched:

```bash
docker compose exec -T postgres sh -c 'psql -U "$POSTGRES_USER" -d postgres -c "CREATE DATABASE nigraan_exit OWNER nigraan"'
E="-e DATABASE_URL=postgresql+asyncpg://nigraan_app:nigraan_app@postgres:5432/nigraan_exit
   -e OWNER_DATABASE_URL=postgresql+asyncpg://nigraan:nigraan@postgres:5432/nigraan_exit
   -e READONLY_DATABASE_URL=postgresql+asyncpg://nigraan_readonly:nigraan_readonly@postgres:5432/nigraan_exit
   -e REDIS_URL=redis://redis:6379/1 -e ALLOWED_ORIGINS=[\"http://localhost:5197\"]"
docker compose run --rm $E api sh -c "alembic upgrade head && python -m app.seed --empty"
docker compose run -d --name nigraan-exit-api -p 8001:8000 $E api uvicorn app.main:app --host 0.0.0.0 --port 8000
docker compose run -d --name nigraan-exit-pipeline $E pipeline
cd nigraan-frontend
VITE_API_TARGET=http://localhost:8001 node node_modules/vite/bin/vite.js --port 5197 &
EXIT_BASE=http://localhost:5197 EXIT_PIPELINE=nigraan-exit-pipeline npx playwright test e2e/f2-exit.spec.ts
# afterwards: docker rm -f nigraan-exit-api nigraan-exit-pipeline; redis-cli -n 1 FLUSHDB; DROP DATABASE nigraan_exit
```

### F3, before testing: the guard account and the guard app

- **The guard account.** `guard@` (Imran Shah) was locked by an
  administrator while you tested F2. The run lifted the lock to drive the
  guard's journeys and **put it back at the end of F9**, with its original
  time; `make unlock EMAIL=guard@nigraan.example`, or *Accounts → Unlock*,
  lifts it for your own testing. The guard journeys need it lifted.
- **The guard app in a browser**, at a phone's size (the journeys use this):

  ```bash
  cd nigraan-mobile
  EXPO_PUBLIC_API_URL=http://localhost:8000/api/v1 npx expo start --web --port 8081
  ```

  Open `http://localhost:8081`, and in the browser's device toolbar pick a
  phone. The API allows this origin (`ALLOWED_ORIGINS`).
- **On a phone** (Expo Go, same Wi-Fi as this machine):
  `EXPO_PUBLIC_API_URL=http://<this machine's LAN address>:8000/api/v1 npx
  expo start`, and scan the QR code. The fingerprint, push, the GPS and the
  phone's map need a real handset; push needs the server's Firebase service
  account before anything is sent (§6 F3).

### F3 scenes 1 to 3, the operator console — pending review

1. Sign in as `operator@`: `/operator` shows the camera wall (frames moving
   in every tile) and the queue, *Needs a decision* then *In progress*, each
   with its total from the server.
2. **G** cycles 2×2, 3×3, 4×4; select an incident and **F** shows its camera
   full size, with HLS video; **Esc** comes back.
3. With the console open, publish a HIGH (`DEMO_SCRIPT.md` §2's command,
   `crime_class=CrimeClass.ROBBERY`): the row appears within a second, the
   banner with its chime; with source `PANIC`, the CRITICAL dialog and siren
   until *Acknowledge*. After a reload the strip *Alert sounds are off until
   you click* shows until you click; the footer's *Sound on* / *Sound off*
   is remembered.
4. Open a pending incident: the evidence (keyframes, or *being prepared*),
   **V** then **Enter** verifies; **D**, a reason by **1** to **5**, then
   **Enter** dismisses. After verifying, *Dispatch a guard* lists the guards
   on duty with the nearest chosen.

### F3 scene 4, the command console — pending review

1. Sign in as `command@`: `/command` draws the estate's streets from the
   console's own tiles (try it with the internet off), cameras as squares
   (filled when they have an active zone; hover for the zones), and one pin
   per camera with open incidents, its count, and its state by glyph as well
   as colour (the key above the map).
2. The line above the map gives the server's totals and the guards on duty;
   a guard's badge sits at their last position, greyed when it is old, and
   moves within 30 s of the guard app sending a new one.
3. Click a pin: its camera's most urgent incident opens in the panel. Verify
   and dispatch from there; the pin turns to *Guard dispatched*.
4. Light theme: the map follows the theme switch in the top bar.

### F3 scene 5, the guard app — pending review

1. Open the app (above): *English* | *اردو* first. Choose Urdu: the screen
   reads right to left. Back to English, sign in as `guard@`.
2. Home: name and staff number, *Connected*, *Duty* with *Go on duty* /
   *Go off duty* (on duty, the command map shows the guard within 30 s).
3. From the console (as `operator@` or `command@`) verify an incident and
   dispatch it to Imran Shah: within a few seconds the phone shows *New
   assignment* with what and where. *Open*, *Accept*, *I am on scene*,
   *Resolve*, pick what was found, *Resolve*: the console's lists and the
   map follow at each step.
4. *Cannot go* on a new assignment: pick a reason, *Return it to the control
   room*; the incident is back in the console as verified.
5. Leave the app untouched five minutes: *Locked*; the password opens it.
   On a phone with a fingerprint set up, the app offers it after signing in
   and the lock opens with it.
6. *Settings*: language, fingerprint, the server's address, *Sign out* (which
   takes the guard off duty first).

### F3's exit — pending review

`e2e/f3-exit.spec.ts` with the guard app running: the operator console by
keyboard alone, the phone resolving; it prints the time from dispatch to the
phone. `DEMO_SCRIPT.md` §6 is the same journey to perform.

### F4, when things go wrong — pending review

1. **Undo and reopen** (as `operator@`): dismiss a pending incident; the
   strip *Dismissing … Sent in 10 s* with *Undo* (or press **U**) puts it back
   untouched. Let one run out: *Dismissed*. *Dismissed in the last day* below
   the queue opens it; type a reason, *Reopen*: it awaits a decision again.
2. **Nobody answers**: publish a detection (`DEMO_SCRIPT.md` §2) and leave it a
   minute: the siren sounds once and *Unattended for over a minute* appears,
   with *Open*. A verified incident left 90 seconds: *Nobody dispatched … the
   nearest guard was assigned*, and that guard's phone shows the assignment.
3. **Banners group repeats**: the no-guard banner reads like "Fighting at Rear
   service lane, 24 since 23:56".
4. **A colleague's panic**: with the guard app open as `guard@`, have another
   guard press panic (the journey `guard-app.spec.ts` makes two temporary
   guards for this): the phone buzzes and shows *A guard needs help*, who
   pressed it and where.
5. **Offline on the phone**: open an assignment, turn the browser's network
   off (DevTools → Network → Offline) or the phone's Wi-Fi, *Accept*: the
   screen moves on and says *Accept: Waiting for the connection*, also under
   *Not yet sent* on Home. Back online: *Sent* within seconds.
6. **The internet cut**: `e2e/f4-exit.spec.ts` does it (it swaps the worker
   for one whose uplink probe points nowhere, and puts it back); by hand:

   ```bash
   docker compose stop worker
   docker compose run -d --name nigraan-cut-worker -e 'UPLINK_PROBE_TARGETS=["10.255.255.1:443"]' worker
   # within about 30 s: "Internet link down." on the console, "The estate's internet is down." on the phone
   docker rm -f nigraan-cut-worker && docker compose start worker
   ```
7. **Coverage**: *Status* → *Coverage*: pick a window and a camera; *Rear
   service lane* shows *Still not watching*.
8. **A missed event**: *Report a missed event* in the console's footer:
   camera, when, what; the answer says whether a clip was kept.

### F5, investigating and reporting — pending review

1. **Search** (as `command@`): the box above the map; type a camera
   ("main gate"), a class ("robbery") or the first characters of an id; the
   count is the server's, and a result opens the record.
2. **The record**: *Full record* in the decision panel, or a search result:
   *Evidence*, *Suspect trail* (it says no one was recorded: no
   re-identification model yet), *Response log* (the phases and each step),
   *Narration* (*Write the account*; the line under it says how many
   questions are left this hour).
3. **See faces** (command and administrator only): the button stays disabled
   until a reason is typed; the original appears with when its link expires;
   *Admin → Audit log*, action *UNMASK_REQUESTED*, shows it with the reason.
4. **Print report**: the browser's print preview shows the report alone on
   A4, white paper, blurred stills only.
5. **The assistant** (*Assistant* in the top bar): try the example questions;
   a table with incidents linked to their records; "what is the weather"
   lists what it can answer. To see Urdu, set an account's language to Urdu
   (*Admin → Accounts → Edit*) and ask as it: the answer reads right to left.
6. **The phone's history**: *History* → *All*, *Open*, *Closed*, and the search
   box.

### F6, the review — pending review

1. **The review** (as `manager@`, or `command@`): *Analytics*: *Start of
   shift* (the briefing), *Where* (circles on the estate map; try *Class →
   Robbery*), *When* (the peaks named under the bars), *Patrol planning*
   (counts and how recently), *Print summary*.
2. **The window**: *Over → The last 90 days*, then print: the summary is
   headed 90 days and carries the 90 days' counts.
3. **The AI**: *The AI* tab: *Accuracy* says no evaluation exists yet and
   quotes the matching rule; the funnel's stages; shadow mode's false alarms
   (or that it has not run: switch it on in *Admin → AI settings* to collect
   them); alerts per zone; dismissals by day; the missed events reported. As
   `admin@`, the active-learning exports too.
4. **The command map**: *Heatmap, 30 days* above the map lays the circles on
   it, and again takes them off.

### F8, the project page — pending review

1. **Signed out**, open `http://localhost:5173/project`: the headline, the
   five steps with three screenshots, *When the internet goes*, *Where it
   stands*, the programme. Toggle the theme: both read.
2. **The link**: *Sign in to the console* goes to sign-in. The sign-in page
   no longer links here (unlinked on review; the page is to be reworked).

### F9, hardening — pending review

1. **The checks**, from `nigraan-frontend` with `make demo` up (one worker,
   as always):
   - `npx playwright test e2e/accessibility.spec.ts --workers=1`: every
     screen, every role.
   - `CROSS_BROWSER=1 npx playwright test e2e/browsers.spec.ts --workers=1`
     (once: `npx playwright install firefox`).
   - `npx playwright test e2e/visual.spec.ts --workers=1`.
   - The load: `pnpm build`, `npx vite preview --port 4173`, `docker compose
     stop pipeline`, then `PERF_BASE=http://localhost:4173 npx playwright
     test e2e/load-time.spec.ts --project=chromium --workers=1`; start the
     pipeline again after.
2. **Reduced motion by hand**: turn off *Animation effects* in Windows
   *Settings → Accessibility → Visual effects* and reload: any loading
   spinner stands still, and on `/command` a searched camera's map jumps to
   it rather than flying. Turn it back on after.
3. **The consistency fixes**: the header's *Pending* count has its comma;
   the consoles' footer at 1280×720 keeps *Report a missed event* and *Sound
   on* whole on one line under the keyboard hint.
4. **Read the deployment notes** in F9, especially the `X-Forwarded-For`
   finding, which needs a decision on the backend.

### Commits waiting (oldest first)

Run from the repository root. Subject lines only.

```
git add docs
git commit -m "docs: a camera's position on the estate map, for after the demo; frontend plan 2.19"
```
