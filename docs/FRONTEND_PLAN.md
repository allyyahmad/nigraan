# Nigraan — Frontend Plan (task 6.0)

> **Version:** 2.5
> **Date:** 2026-10-22
> **Branch:** `feat/fe-restructure`
> **Status:** **F0 done 2026-10-16; F1 done 2026-10-21**, closed on the user's
> review with the sign-in's redesign moved to F2. **The phases after F1 are
> re-planned by user journey, in the order people meet the system** (§6): F2
> sets up the estate, F3 answers an incident end to end, F4 shows it failing
> safely, F5 investigates, F6 reviews. F2 is next.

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
- **F2** Set up and run the estate — 23
- **F3** Respond to an incident — 54
- **F4** When things go wrong — 21
- **F5** Investigate and report — 26
- **F6** Review and improve — 24
- **F7** Retired — 0
- **F8** Project page — 0
- **F9** Hardening — 2
- **—** no UI surface — 90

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
   **Revised 2026-10-22, on the user's review.** The administrator gains a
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
4. **Cameras.** The eight cameras are added with Test Connection, a location and
   the sub-stream choice. The RTSP address is never shown again (FR-M02-05), and
   a new camera reaches the running pipeline without a restart (B3).
5. **Zones.** Zones and tripwires are drawn over each camera's still, scheduled,
   given a default priority and the guard-zone flag, and the running pipeline
   picks them up. This is the zone editor's first session in a real browser
   (D38).
6. **AI configuration.** Thresholds, K and N and the rest, each showing when it
   has applied; cloud generation off by default, with its plain-language
   disclosure.
7. **Running the estate.** The plain-language status page for every role,
   service health, the audit log with CSV, backups (the newest snapshot, and
   whether evidence is mirrored), and restarts with confirmation.

- **Backend it needs:** B2, B3, B4, B5, B10, B18, B19, B20, B21, and B16 for
  the empty start; B11 where the seed is still used.
- **Exit:** from an empty estate, a browser journey signs in as the
  administrator, enrols the authenticator, creates the accounts, adds a camera
  that turns HEALTHY, draws a zone the pipeline loads, and reads the status
  page; separate journeys show a session ending at its limit and a desk role
  signed out when idle; `DEMO_SCRIPT.md` §1.5 is written from a run of it.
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

### F7 — Retired · 6.0h

The mobile phase of the first order. The guard app's response work is in F3 and
its failure work in F4. The ID is kept so the matrices and
`IMPLEMENTATION_PLAN.md` keep their numbering.

### F8 — Project page · 6.0i

- Replaces the current landing page, outside the console's login flow, built
  from the finished design system.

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

---

## 7. Backend work the frontend needs

Built alongside the frontend phases so none of them waits.

| Item | Scope | Requirements | Needed by | Status |
|---|---|---|---|---|
| **B0** | Lock file for the backend's Python dependencies (O-28), installed by CI and the Dockerfile. **Done 2026-10-14**: 98 pins, each the version the 1,443-test suite ran on; all six images rebuilt from it with zero differences; `test_dependency_lock.py` keeps it in step with `pyproject.toml` | O-28 | everything | done |
| **B1** | HttpOnly `SameSite=Strict` cookies + CSRF double-submit for the web; a bearer-token path kept for the mobile app; socket auth working with both. **Done 2026-10-16**: `/auth/session` for the web (sign in, restore, refresh, sign out), CSRF enforced in the one dependency every protected route runs, rotation that issues a successor with replay detection, the socket accepting the cookie; 23 live tests and 4 browser journeys | FR-M01-01/07/09, NFR-SEC-4, O-19 | F1 | done |
| **B2** | Users: create, update role, lock/unlock, password reset, each audited. **Done 2026-10-22**: `/admin/users` lists, creates and edits; lock, unlock, deactivate, reactivate and a new password are actions of their own; no `DELETE` (FR-M13-02 as amended); a first password must be replaced (FR-M01-19); an administrator cannot act on their own account; migration 020 adds `must_change_password` and an administrator's lock apart from the automatic pause. 8 live tests, one shown to fail with the server-side refusal removed. A role change, a lock or a deactivation also calls `revoke_sessions`, as the failed-login lockout already does, so the change reaches open sessions and sockets within FR-M01-13's five seconds | FR-M13-02, FR-M01-13 | F2 | done |
| **B3** | Cameras: create, update, delete, Test Connection (RTSP + one frame). Each change publishes the `cameras` topic on the config channel, which the pipeline already listens for, so a new camera goes live without a restart | FR-M13-03, FR-M02-05 | F2 | todo |
| **B4** | Audit log query by date, action and actor, with CSV | FR-M13-06 | F2 | todo |
| **B5** | Service health snapshot and plain-language status data, including export size. `MODULES_v2.md` names the route `GET /status`; B12's `GET /system/status` already serves the uplink to every role, so B5 extends it rather than adding a second status route | FR-M13-07/09, FR-M10-09b | F2 | todo |
| **B6** | Analytics aggregates: heatmap, trends, patrol planning, on indexed tables | FR-M09-01…04, FR-M08-07 | F6 | todo |
| **B7** | Server-side incident search by ID, location, class | FR-M08-08, D58 | F5 | todo |
| **B8** | Person unlink on a trail | FR-M04-10, FR-M07-14 | F5 | todo |
| **B9** | Model-performance data: evaluation reports, shadow false-alarm rate, per-zone alert rate, dismissal trend, version history, Re-ID Rank-1 | FR-M10-01/02/04/05/06/08/10/11/12, FR-M04-08, NFR-ACC-1…6 | F6 | todo |
| **B10** | Restart-service actions with confirmation (SHOULD) | FR-M13-14 | F2 | todo |
| **B12** | **Partition signal**, found missing in F1: nothing on the server knows whether the internet link is up, so FR-M07-11's partition banner and NFR-PART-3 have nothing real to show (the legacy console's "offline" banner was a local toggle). An uplink probe on a schedule, its state in Redis, a socket event when it changes, and a status endpoint for a page that has just loaded. **Done 2026-10-21**: a Celery beat task opens a TCP connection to each of `UPLINK_PROBE_TARGETS` every 15 seconds; the link counts as down after two failed rounds and up after one success, so a single lost probe does not flash the banner. The state lives in Redis under `system:uplink`, a change is broadcast as the `system:uplink` socket event, and `GET /system/status` answers any signed-in role. 14 tests, among them the probe against a real listening and a closed port | FR-M07-11, NFR-PART-3 | F1 | done |
| **B13** | **Incident filters for the persistent banners**: `notification_failed` and `unassignable` on `GET /incidents`, so FR-M06-11's banner shows every affected incident, not those that happen to be in the latest page. **Done 2026-10-21**: both flags, and `open` to leave out resolved and dismissed incidents. A live test flags a real incident and compares the API's total with a count in the database | FR-M06-11, NFR-REL-4, FR-M06-04b | F1 | done |
| **B11** | Seed names without em dashes ("Main gate — entry" becomes "Main gate entry"), in `app/seed.py`, the assistant's name matcher and its tests, so the console shows what the specimen shows | voice rule, `DESIGN_SYSTEM.md` §10 | F2 | todo |
| **B14** | **Camera stream address (D35)**, found in the re-plan: `CameraOut` gives the browser no way to address a camera's video, and the RTSP URL carries credentials it must never see; `useHls` is wired with no source. A safe stream key or playback URL the HLS gateway understands, for the grid and the focused view | FR-M07-01, M07-R1 | F3 | todo |
| **B15** | **The assistant answers in the user's language (O-6)**: all three skills answer in English though `users.language` is stored and seeded; Urdu for templated queries, narration and the briefing | FR-M12-09, NFR-USA-5 | F5 | todo |
| **B16** | **An empty estate to start from**, for the journey order: the seed has only `--reset`; a mode that creates the administrator alone, so F2 and the demo begin with nothing configured, while the full seed stays for tests and resets | F2's exit, `DEMO_SCRIPT.md` §1.5 | F2 | todo |
| **B17** | **A refresh whose answer is lost signs the user out**, found 2026-10-22 by the browser suite: if a page reloads, or the network drops, while a token refresh is in flight, the server has already rotated the token (`TOKEN_REFRESHED` logged) but the browser never stores the successor, presents the old token, is refused as already used, and signs out. Rare (a window of about 0.1 s in each fourteen minutes of keep-alive), but real. The remedy keeps theft detection: inside the 20-second grace, answer the superseded token with the same successor it was already given, and treat a use after the grace as theft as now. **Done 2026-10-22, pulled forward into F2 with the sign-in:** the superseded record keeps its successor, and a token back inside the grace gets that successor again while it is unspent, with a fresh access token; once it is spent, the old token is only refused, and after the grace a replay still revokes every session. One backend test shows the resend and the refusal (and failed with the resend disabled); a browser journey recreates the lost answer and stays signed in | FR-M01-07, NFR-SEC-4 | F2 | done |
| **B18** | **Sessions end with the shift** (FR-M01-16, SRS v2.6): the time of the password sign-in travels with every rotated refresh token, a refresh past twelve hours is refused, and the session answer carries when it ends so the page can warn five minutes before | FR-M01-16 | F2 | todo |
| **B19** | **Idle sign-out for desk roles** (FR-M01-17): the page reports interaction, the server keeps the last one per session and refuses a refresh after fifteen idle minutes for `ADMIN`, `SECURITY_COMMAND` and `SOCIETY_MANAGER`; `OPERATOR` exempt. The exact signal is settled in the build | FR-M01-17 | F2 | todo |
| **B20** | **A TOTP second factor for `ADMIN` and `SECURITY_COMMAND`** (FR-M01-12): enrolment with a secret shown as a QR code drawn in the page (no outside service), the code checked at every password sign-in, hashed single-use recovery codes, a console reset needing no working sign-in, every step audited, and attempts rate-limited | FR-M01-12 | F2 | todo |
| **B21** | **Password rules** (FR-M01-18): at least 12 characters, at most 72 bytes, not on a list of common passwords shipped with the server; one check used wherever a password is set, with the reason for a refusal. **Done 2026-10-22**: `app/auth/password_policy.py`, with a list of about a hundred long common passwords (and the published development password) shipped with the server; 5 unit tests | FR-M01-18 | F2 | done |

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
| FR-M01-11 | MUST | Biometric re-login and an app lock on mobile: the phone's own biometric after the password sign-in; locks after 5 idle minutes… | F3 | Guard app: biometric re-login; locks after five idle minutes | todo |
| FR-M01-12 | MUST | A TOTP second factor for ADMIN and SECURITY_COMMAND at every password sign-in, with recovery codes and a console reset… | F2 | Authenticator enrolment and the code step at sign-in for admin and command; recovery codes | needs B20 |
| FR-M01-16 | MUST | Sessions end with the shift: no later than 12 hours after the password sign-in, however active… | F2 | A warning five minutes before the session ends; signed out at twelve hours | needs B18 |
| FR-M01-17 | MUST | Idle sign-out after 15 minutes for ADMIN, SECURITY_COMMAND and SOCIETY_MANAGER; OPERATOR consoles exempt… | F2 | An idle warning a minute before, then sign-out, for admin, command and manager | needs B19 |
| FR-M01-18 | MUST | Password rules: at least 12 characters, at most 72 bytes, not a commonly used password… | F2 | The password rules shown, and a refusal's reason, wherever a password is set | done |
| FR-M01-19 | MUST | A password an administrator set is replaced at the next sign-in; until then the server refuses everything else… | F2 | Choose-your-password screen after a first sign-in; nothing else opens | done |
| FR-M02-01 | MUST | Maintain a persistent RTSP connection to each registered camera, automatically reconnecting… | — | no UI surface — backend | n/a |
| FR-M02-02 | MUST | Maintain a rolling pre-incident buffer per camera with an explicit memory budget of ≤ 150… | — | no UI surface — backend | n/a |
| FR-M02-02a | MUST | Guaranteed pre-roll. Within that budget the buffer SHALL retain at least 30 seconds of… | — | no UI surface — backend | n/a |
| FR-M02-03 | MUST | Prefer each camera's low-resolution sub-stream profile where available; where unavailable… | — | no UI surface — backend; its toggle lives in camera admin (FR-M13-03) | n/a |
| FR-M02-04 | MUST | Classify each stream as HEALTHY / DEGRADED (frame rate < 80 % of nominal) / OFFLINE and… | F3 | Camera tile health state; status-header count | todo |
| FR-M02-04a | MUST | Camera loss is a security event, not only a UI state. When a camera enters OFFLINE, the… | F4 | CAMERA_OFFLINE arrives in the queue as a system incident | todo |
| FR-M02-04b | MUST | Coverage gaps SHALL be queryable and visible. The operator and command dashboards SHALL be… | F4 | Coverage-gap view for any time range, operator and command | todo |
| FR-M02-05 | MUST | Store RTSP URLs AES-256 encrypted at rest; plaintext URLs SHALL NOT appear in logs, API… | F2 | Camera admin never displays the RTSP URL | needs B3 |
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
| FR-M03-11 | MUST | A non-suppressed weapon signal SHALL elevate the priority of an existing action or zone… | F3 | Weapon flag on the incident and its evidence | todo |
| FR-M03-12 | MUST | Every dropped frame SHALL be logged with the dropping stage and reason; counts SHALL be… | — | no UI surface — backend; shown through the funnel chart (FR-M10-03) | n/a |
| FR-M03-13 | MUST | Every gate threshold SHALL be tuned for high recall (target recall ≥ 0.95 per stage)… | — | no UI surface — backend | n/a |
| FR-M03-14 | SHOULD | Achieve event-level weighted-average F1 ≥ 0.70 across the 4 learned classes on the campus… | — | no UI surface — backend | n/a |
| FR-M03-15 | SHOULD | The gatekeeper SHALL filter ≥ 90 % of frames before Tier-1 and ≥ 99 % before Tier-2. | — | no UI surface — backend; shown through the funnel chart (FR-M10-03) | n/a |
| FR-M03-16 | MUST | Consume hot-configuration updates from M13 (gatekeeper thresholds, K/N, confidence cutoffs… | F2 | AI configuration shows when a change has applied | todo |
| FR-M03-17 | MUST | Tier-2 unavailable or timed out. If Tier-2 exceeds its budget (default 1.5 s), errors, or… | F3 | UNCLASSIFIED incidents shown distinctly in the queue | todo |
| FR-M03-18 | MUST | Cross-source duplicate suppression. Before publishing, M03 SHALL suppress an event that… | F3 | Corroborated incidents show both contributing sources | todo |
| FR-M04-01 | MUST | Extract a 128-dimensional appearance embedding (OSNet) from person crops produced by M03… | — | no UI surface — backend | n/a |
| FR-M04-02 | MUST | Bound embedding extraction cost: maintain a lightweight IoU tracker per camera and extract… | — | no UI surface — backend | n/a |
| FR-M04-03 | MUST | Store embeddings in a Redis-backed index keyed by {camera_id, timestamp, person_uuid} with… | — | no UI surface — backend | n/a |
| FR-M04-04 | MUST | On CRITICAL or HIGH alert, query the index for the last 30 minutes across all cameras with… | F5 | Suspect Trail tab; inert until O-25's threshold is calibrated | todo |
| FR-M04-04a | MUST | The subject of a trail SHALL be chosen explicitly. A detection frame typically contains… | F5 | Trail tab: choose the subject from the candidates | todo |
| FR-M04-05 | MUST | Persist a person_sightings row for every matched or new person, including bbox… | — | no UI surface — backend | n/a |
| FR-M04-06 | MUST | Annotate trails with blind-spot markers where the gap between consecutive sightings exceeds… | F5 | Trail timeline marks blind spots | todo |
| FR-M04-07 | MUST | Re-ID SHALL NOT use any facial features. Embeddings encode clothing, body shape and gait… | — | no UI surface — backend | n/a |
| FR-M04-08 | SHOULD | Report Rank-1 accuracy on MSMT17 (multi-camera, multi-time including night) and on a set of… | F6 | Re-ID Rank-1 on the model-performance screen | needs B9 |
| FR-M04-09 | SHOULD | Purge embeddings older than 90 days unless linked to an unresolved incident. persons rows… | — | no UI surface — backend | n/a |
| FR-M04-10 | SHOULD | Provide a manual unlink action (from M07) when two people are incorrectly merged into one… | F5 | Unlink action on the trail (same as FR-M07-14) | needs B8 |
| FR-M05-01 | MUST | On HIGH, MEDIUM or CRITICAL incident creation, asynchronously extract a clip from M02's… | — | no UI surface — backend | n/a |
| FR-M05-01a | MUST | Anchor the evidence window to event onset, not to incident creation. The DetectionEvent… | — | no UI surface — backend | n/a |
| FR-M05-01b | MUST | Extraction SHALL be deferred by a post-roll delay (default 20 s) after incident creation so… | F3 | Evidence panel shows 'being prepared' during the post-roll | todo |
| FR-M05-02 | MUST | Extract 3 keyframe JPEG snapshots at onset − 10 s, onset and onset + 10 s with bounding-box… | F3 | Keyframes with bounding boxes in the evidence panel | todo |
| FR-M05-03 | MUST | Auto-blur all detected bystander faces (Gaussian blur σ ≥ 30) on both the clip and the… | — | no UI surface — backend | n/a |
| FR-M05-04 | MUST | Upload blurred evidence to MinIO; expose only via pre-signed URL with 1-hour expiry. | F3 | Evidence player re-fetches expired pre-signed URLs | todo |
| FR-M05-04a | MUST | Retain the unblurred original. The pre-blur clip and keyframes SHALL be written to a… | — | no UI surface — backend | n/a |
| FR-M05-04b | MUST | Originals SHALL follow a shorter retention than blurred evidence (default 30 days versus… | — | no UI surface — backend | n/a |
| FR-M05-05 | MUST | Provide an unmask endpoint returning the unblurred original from FR-M05-04a. It SHALL… | F5 | Unmask dialog with mandatory reason, command roles | todo |
| FR-M05-06 | MUST | Complete evidence extraction, blurring and upload within 10 seconds of the post-roll delay… | — | no UI surface — backend | n/a |
| FR-M05-07 | MUST | Degrade gracefully under burst load: if clip extraction exceeds its time budget, produce… | F4 | Evidence panel shows 'keyframes only — partial' | todo |
| FR-M05-08 | SHOULD | Retain evidence for 90 days via a bucket lifecycle policy. PostgreSQL incident metadata is… | — | no UI surface — backend | n/a |
| FR-M06-01 | MUST | The Triage Agent SHALL run as a dedicated consumer process reading the detection Redis… | — | no UI surface — backend | n/a |
| FR-M06-02 | MUST | Create an Incident record within 1 second of consuming a DetectionEvent or ZoneEvent… | — | no UI surface — backend | n/a |
| FR-M06-02a | MUST | Priority-tiered routing (BDR-008). Priority SHALL determine the routing path, not merely… | F3 | CRITICAL arrives already verified and dispatched, labelled so | todo |
| FR-M06-02b | MUST | Recall of an auto-verified incident. Any OPERATOR or SECURITY_COMMAND user SHALL be able to… | F4 | Recall action on an auto-dispatched CRITICAL | todo |
| FR-M06-03 | MUST | Enforce a strict state machine: DETECTED → PENDING_VERIFICATION → VERIFIED → DISPATCHED →… | F3 | Only valid next actions offered for each state | todo |
| FR-M06-03a | MUST | Dispatch authority. VERIFIED → DISPATCHED SHALL be permitted to both OPERATOR and… | F3 | Dispatch available to operator and command | todo |
| FR-M06-04 | MUST | Escalate unattended alerts. If an incident remains in PENDING_VERIFICATION beyond a… | F4 | Unattended-alert siren and escalation indicator | todo |
| FR-M06-04a | MUST | Escalate undispatched incidents. If an incident remains in VERIFIED beyond a configurable… | F4 | Auto-assigned guard shown after undispatched escalation | todo |
| FR-M06-04b | MUST | No on-duty guard available. If auto-assignment finds no on-duty guard, the incident SHALL… | F1 | Persistent UNASSIGNABLE banner, operator and command | done |
| FR-M06-05 | MUST | Expose transitions through a single endpoint POST /api/v1/incidents/{id}/transitions with… | F3 | Every incident action uses the transitions endpoint | todo |
| FR-M06-06 | MUST | Idempotent transitions. When client_action_id is supplied, a repeated request with the same… | F3 | Client sends client_action_id with every action | todo |
| FR-M06-07 | MUST | Emit Socket.IO event incident:created to authorised subscribers within 500 ms of incident… | F1 | Realtime service delivers incident:created | done |
| FR-M06-08 | MUST | Record every state transition in incident_events with actor_id, actor_role, prev_status… | F5 | Response Log tab from incident_events | todo |
| FR-M06-09 | MUST | On VERIFIED, fan out notifications in parallel via Celery. FCM Push and SMS ship as live… | — | no UI surface — backend | n/a |
| FR-M06-09a | MUST | LAN-primary guard dispatch (BDR-009). Dispatch to a guard SHALL be delivered over the… | F3 | Mobile receives dispatch over LAN Socket.IO | todo |
| FR-M06-09b | MUST | Dispatch delivery acknowledgement. The mobile app SHALL acknowledge receipt of a dispatch… | F3 | Mobile acknowledges dispatch delivery | todo |
| FR-M06-10 | MUST | When the link is unavailable, ALL outbound notifications SHALL persist to a durable Redis… | — | no UI surface — backend | n/a |
| FR-M06-11 | MUST | If all channels fail after retries, flag the incident NOTIFICATION_FAILED and emit a… | F1 | Persistent NOTIFICATION_FAILED banner, operator and command | done |
| FR-M06-12 | MUST | On DISPATCHED, delivery to the assigned guard SHALL arrive within 10 seconds — over LAN… | F3 | Dispatch reaches the guard's device within 10 s | todo |
| FR-M06-13 | MUST | Reopening a dismissal. A DISMISSED incident SHALL be reopenable to PENDING_VERIFICATION by… | F4 | Reopen a dismissal within 24 h, with reason | todo |
| FR-M06-14 | MUST | Stale-event handling. If the Triage Consumer processes an event whose detection timestamp… | F4 | Stale incidents marked as stale in the queue | todo |
| FR-M06-16 | MUST | Accept a guard outcome on the RESOLVED transition — one of REAL_INCIDENT, NOTHING_FOUND… | F3, F5 | Outcome prompt on resolve (mobile); shown in Response Log | todo |
| FR-M06-17 | MUST | Support assignment rejection: an assigned guard may decline with a bounded reason… | F4 | Decline with bounded reason (mobile); returned state shown | todo |
| FR-M06-15 | COULD | When enabled by feature flag and the link is available, push incident metadata only to a… | — | Cloud metadata push is COULD; not planned | deferred |
| FR-M07-01 | MUST | Display a live camera grid at minimum 5 FPS per tile, with switchable layouts (2×2, 3×3… | F3 | Camera grid: 2×2, 3×3, 4×4, fullscreen; off-screen pause | needs B14 |
| FR-M07-02 | MUST | Show new alerts in the queue panel within 1 second of broadcast, with priority badge, crime… | F3 | Alert queue: badge, class, confidence, camera, elapsed | todo |
| FR-M07-03 | MUST | Reserve the blocking modal for CRITICAL alerts only. HIGH alerts SHALL present a prominent… | F3 | CRITICAL blocking modal; HIGH banner with chime | todo |
| FR-M07-04 | MUST | Define behaviour for concurrent alerts: simultaneous alerts queue in priority order with a… | F3 | Concurrent alerts in priority order with a pending count | todo |
| FR-M07-05 | MUST | Verify and Dismiss SHALL each be reachable in ≤ 2 clicks from the main view and SHALL cost… | F3 | Verify and dismiss at equal cost, at most 2 clicks | todo |
| FR-M07-06 | MUST | Operator dismissal SHALL capture a bounded reason from a fixed set (Friends/playful, Camera… | F3 | Bounded dismissal reasons | todo |
| FR-M07-07 | MUST | Provide a 10-second undo window on dismissal. Because dismissals feed the retraining… | F4 | 10-second undo on dismissal | todo |
| FR-M07-08 | MUST | Provide missed-detection reporting: an action allowing the operator to record that a real… | F4 | Missed-detection reporting | todo |
| FR-M07-09 | MUST | Provide a zone / tripwire editor: draw, edit and delete polygons over a still frame from… | F2 | Zone editor over a camera still (D38) | todo |
| FR-M07-10 | MUST | The evidence panel SHALL play the pre-incident clip with controls… | F3, F5 | Evidence player, keyframes, trail timeline | todo |
| FR-M07-11 | MUST | Display a system-status header: connection state, partition banner when the link is down… | F1 | System-status header in the app shell | done |
| FR-M07-12 | SHOULD | Indicate a verification-in-progress state on the relevant camera tile while Tier-2 is… | F3 | 'Verifying' state on the camera tile | todo |
| FR-M07-13 | SHOULD | Provide keyboard shortcuts for the alert workflow (verify, dismiss, next/previous alert).… | F3 | Keyboard shortcuts for the alert workflow | todo |
| FR-M07-14 | SHOULD | Provide a manual person-unlink action on the suspect trail for incorrectly merged… | F5 | Person unlink on the suspect trail | needs B8 |
| FR-M07-15 | COULD | Operator settings: alert sound on/off, auto-expand behaviour, show LOW alerts. | F3 | Operator settings: sound, auto-expand, LOW alerts | todo |
| FR-M07-16 | MUST | Dispatch from the operator surface (BDR-008). After verifying, the operator SHALL be able… | F3 | Dispatch from the operator surface | todo |
| FR-M07-17 | MUST | Recall an auto-dispatched CRITICAL in one action (FR-M06-02b), and reopen a dismissal… | F4 | Recall and reopen from the operator surface | todo |
| FR-M08-01 | MUST | Display an interactive Leaflet map with OSM tiles, camera icons, zone polygons, and… | F3 | Command map: cameras, zones, status pins with a second encoding | todo |
| FR-M08-02 | MUST | Show on-duty guard location badges updated every 30 seconds from M11 GPS pings. | F3 | On-duty guard badges, refreshed every 30 s | todo |
| FR-M08-03 | MUST | Allow assignment of a guard to a verified incident; the transition triggers DISPATCHED in… | F3 | Assign a guard to a verified incident | todo |
| FR-M08-04 | MUST | Pre-select the nearest on-duty guard as the default assignment, computed from the most… | F3 | Nearest on-duty guard pre-selected | todo |
| FR-M08-05 | MUST | Display per-incident detail tabs: Evidence (clip + keyframes), Suspect Trail (timeline +… | F5 | Detail tabs: Evidence, Suspect Trail, Response Log | todo |
| FR-M08-06 | MUST | Produce a downloadable incident report containing summary, keyframes, suspect trail… | F5 | Printable incident report | todo |
| FR-M08-07 | SHOULD | Heatmap toggle overlaying historical incident density. | F6 | Heatmap toggle on the command map | needs B6 |
| FR-M08-08 | SHOULD | Map search by incident ID, location, or crime type. | F5 | Map search across all incidents (D58) | needs B7 |
| FR-M09-01 | MUST | Render a crime heatmap from verified incident locations, filterable by date range (7/30/90… | F6 | Crime heatmap with date and class filters | needs B6 |
| FR-M09-02 | MUST | Display temporal trend charts (hour-of-day, day-of-week, month) with peak-time annotation. | F6 | Trend charts with peak annotation | needs B6 |
| FR-M09-03 | MUST | Provide a patrol-planning view presenting busiest hours and busiest zones derived directly… | F6 | Patrol-planning view from counts and recency | needs B6 |
| FR-M09-04 | SHOULD | Provide a downloadable analytics summary for a selected period, via the same… | F6 | Printable analytics summary | needs B6 |
| FR-M09-06 | COULD | Feed the weekly figures used by M12's shift briefing. | — | no UI surface — backend; feeds M12's briefing | n/a |
| FR-M09-05 | SHOULD | Analytics queries SHALL execute against indexed tables (§7.4). Materialised views are not… | — | no UI surface — backend; constrains B6's queries | n/a |
| FR-M10-01 | MUST | Display per-class Precision / Recall / F1 for the active model with Pass/Fail badges (Pass… | F6 | Per-class P/R/F1 with pass/fail badges | needs B9 |
| FR-M10-02 | MUST | Render a confusion matrix heatmap over the 4 learned classes plus Normal. | F6 | Confusion-matrix heatmap | needs B9 |
| FR-M10-03 | MUST | Display the gatekeeper funnel chart: percentage of frames passing each stage, with live… | F6 | Live gatekeeper funnel chart | todo |
| FR-M10-04 | MUST | Report three-test-set evaluation side by side per class: UCF-Crime test split, campus… | F6 | Three test sets side by side, per class | needs B9 |
| FR-M10-05 | MUST | Compute every accuracy metric against the event-level matching rule defined in Chapter 9 … | F6 | Event-level matching rule stated on the screen | needs B9 |
| FR-M10-06 | MUST | Report the false-alarm rate in alerts per camera per hour on normal footage, measured in… | F6 | False-alarm rate per camera-hour from shadow mode | needs B9 |
| FR-M10-07 | MUST | Support a shadow mode in which the pipeline runs and logs every candidate alert to… | — | no UI surface — backend, done | n/a |
| FR-M10-08 | MUST | Report the scene-bias ablation: accuracy of a control model trained on frames with person… | F6 | Scene-bias ablation beside the full model | needs B9 |
| FR-M10-09 | MUST | Active-learning export SHALL package three label sources into a retraining-ready structure… | F6 | Active-learning exports list | todo |
| FR-M10-09a | MUST | The export SHALL use the blurred public copies, never the retained unblurred originals… | — | no UI surface — backend, done | n/a |
| FR-M10-09b | MUST | The export directory SHALL have a bounded retention (default 180 days) with automatic… | F2 | Export size on the status page | needs B5 |
| FR-M10-10 | SHOULD | Track model version history and allow comparison of two evaluation runs. | F6 | Model version history and run comparison | needs B9 |
| FR-M10-12 | SHOULD | Display the per-zone alert rate, so a misconfigured zone flooding intrusion alerts is… | F6 | Per-zone alert rate | needs B9 |
| FR-M10-11 | SHOULD | Display the operator dismissal-rate trend as a false-positive proxy, annotating when the… | F6 | Dismissal-rate trend, flagged above 30 % | needs B9 |
| FR-M11-01 | MUST | Receive push notifications via FCM within 10 seconds of the DISPATCHED transition, with a… | F3 | Push with a deep link to the incident | todo |
| FR-M11-02 | MUST | Login screen supports email + password, and biometric login on subsequent sessions. Tokens… | F3 | Login, biometric re-login, tokens in secure-store | todo |
| FR-M11-03 | MUST | Home screen displays: duty toggle (On Duty / Off Duty / On Scene), active-assignment card… | F3 | Home: duty toggle, active assignment, recent, notifications | todo |
| FR-M11-04 | MUST | Incident detail screen displays: crime type header, embedded map, suspect description, and… | F3 | Incident detail: class, map, suspect, status actions | todo |
| FR-M11-05 | MUST | Allow the guard to accept or reject an assignment. Rejection captures a bounded reason and… | F3, F4 | Accept or decline an assignment | todo |
| FR-M11-06 | MUST | On RESOLVED, prompt for the on-scene outcome (Real incident / Nothing found / Already… | F3 | Outcome prompt on resolve | todo |
| FR-M11-07 | MUST | Panic Button: full-screen action which, after a short confirm-or-cancel window, writes a… | F4 | Panic button with a confirm-or-cancel window | todo |
| FR-M11-07a | MUST | Panic fan-out to other guards SHALL use the LAN Socket.IO channel as primary, exactly as… | F4 | Panic fan-out received over LAN Socket.IO | todo |
| FR-M11-08 | MUST | Offline-first operation. All status transitions SHALL be written to a local queue with a… | F4 | Offline-first action queue with client_action_id | todo |
| FR-M11-09 | MUST | Display queue state per action — pending, syncing, confirmed, failed — so the guard can see… | F4 | Per-action queue state shown | todo |
| FR-M11-10 | MUST | Provide the full interface in English and Urdu, including right-to-left layout when Urdu is… | F3 | Full English and Urdu, right-to-left | todo |
| FR-M11-11 | MUST | Transmit GPS coordinates at a maximum 30-second interval while the app is in the foreground… | F3 | GPS every 30 s in the foreground | todo |
| FR-M11-12 | SHOULD | Video evidence player with a bounded local cache (oldest-first eviction). | F5 | Evidence player with a bounded cache | todo |
| FR-M11-13 | SHOULD | Incident history with status filter tabs, search, pull-to-refresh and pagination. | F5 | Incident history: filters, search, refresh, paging | todo |
| FR-M12-01 | MUST | Route each request to one of three skills via intent classification: templated analytics… | F5 | Capability list shown for unrecognised requests | todo |
| FR-M12-02 | MUST | Templated query skill. The model SHALL select one of a fixed set of pre-written… | F5 | Templated-query results rendered as tables | todo |
| FR-M12-03 | MUST | Narration skill. Generate plain-English incident narrative from a bounded structured… | F5 | Narration on incident detail | todo |
| FR-M12-04 | MUST | Shift briefing skill. Generate a scheduled daily briefing summarising overnight incidents… | F6 | Shift-briefing view | todo |
| FR-M12-05 | MUST | Partition behaviour. When the link is unavailable: templated queries SHALL execute and… | F5 | Partitioned mode and expected-duration indicator | todo |
| FR-M12-06 | MUST | Execute all queries through a PostgreSQL role holding GRANT SELECT only, as defence in… | — | no UI surface — backend, done | n/a |
| FR-M12-07 | MUST | Log every request, resolved intent, template identifier, bound parameters, row count and… | — | no UI surface — backend, done | n/a |
| FR-M12-08 | MUST | Enforce a rate limit of 30 requests per hour per user. | F5 | Rate-limit state shown, 30 per hour | todo |
| FR-M12-09 | MUST | Answer in the user's selected language, including Urdu, for all three skills. | F5 | Urdu answers rendered right-to-left in Nastaliq | needs B15 |
| FR-M12-10 | SHOULD | Cite source incident IDs in narration and query responses. | F5 | Cited incident IDs link to the incident | todo |
| FR-M12-11 | SHOULD | Display example query chips on first use. | F5 | Example query chips on first use | todo |
| FR-M12-12 | MUST | Incident specifics SHALL NOT leave the premises by default. Result phrasing, narration and… | F5 | Engine that answered (local or cloud) disclosed | todo |
| FR-M12-13 | MUST | Cloud generation MAY be enabled as an explicit, admin-controlled, off-by-default setting.… | F2 | Cloud-generation setting with plain-language disclosure | todo |
| FR-M12-14 | MUST | Every assistant request SHALL record which engine served it (LOCAL / CLOUD / NONE) in… | — | no UI surface — backend, done | n/a |
| FR-M13-01 | MUST | All /admin/* endpoints SHALL require ADMIN role; non-admin requests receive HTTP 403. | F1 | Admin routes gated in the client; the server enforces | done |
| FR-M13-02 | MUST | Users: create, read and update, role, lock and unlock, deactivate and reactivate, a new password; never deleted… | F2 | The accounts screen | done |
| FR-M13-02a | MUST | Badge numbers are staff IDs: assigned by the server in order, role-neutral, never reused or… | F2 | The next number on the new-account form; the number on every account | done |
| FR-M13-03 | MUST | Provide CRUD for cameras (RTSP URL encrypted at rest, GPS, sub-stream preference… | F2 | Cameras with Test Connection | needs B3 |
| FR-M13-04 | MUST | Provide CRUD for zones — polygon, active schedule, default priority, guard-zone flag — with… | F2 | Zones list and editor | todo |
| FR-M13-05 | MUST | Provide AI pipeline configuration: gatekeeper thresholds, Tier-1 confidence, aggregator K… | F2 | AI pipeline configuration | todo |
| FR-M13-06 | MUST | Provide an Audit Log Browser filterable by date range, action type and actor, with CSV… | F2 | Audit log browser with CSV export | needs B4 |
| FR-M13-07 | MUST | Service supervision SHALL be provided primarily by Docker restart policies and container… | F2 | Service health snapshot | needs B5 |
| FR-M13-08 | MUST | Nightly backup: scheduled pg_dump plus configuration export to the secondary disk, with… | F2 | Backups: newest snapshot age and history | todo |
| FR-M13-08a | MUST | Evidence is included in the backup, or its exclusion is a stated decision. pg_dump… | F2 | Backups view states whether evidence is mirrored | todo |
| FR-M13-09 | MUST | Provide a non-technical status page showing camera count online, detection running, link… | F2 | Plain-language status page for every role | needs B5 |
| FR-M13-10 | MUST | The OpenAPI documentation endpoints (/docs, /redoc) SHALL be disabled or restricted to… | — | no UI surface — backend, done | n/a |
| FR-M13-11 | MUST | Emit structured JSON logs with a correlation_id propagated from frame batch through… | — | no UI surface — backend, done | n/a |
| FR-M13-12 | MUST | Maintain a CI pipeline running tests, lint and type-check on every push, with status… | F1 | Frontend CI: typecheck, lint, tests, API-type drift | done |
| FR-M13-13 | MUST | Provide a one-command bring-up of the full stack with seed data covering all five roles, so… | — | no UI surface — backend, done | n/a |
| FR-M13-14 | SHOULD | Provide manual "restart service" actions with confirmation for each container. | F2 | Restart-service actions with confirmation | needs B10 |
| FR-M13-15 | SHOULD | Integrate the UPS shutdown hook so the host powers down cleanly on sustained power loss… | — | deployment: UPS shutdown hook | n/a |
| FR-M13-16 | MUST | The administrator's overview: what needs attention, and each part of the estate with its… | F2 | The admin home, `/admin` | in progress |
| NFR-PER-1 | NFR | End-to-end detection latency (frame arrival → operator alert delivery) < 3 s under 8+… | F3 | Alert reaches the queue within budget, measured in Playwright | todo |
| NFR-PER-2 | NFR | The gatekeeper SHALL reduce frames reaching Tier-2 to < 10 % of input under typical… | — | no UI surface — backend | n/a |
| NFR-PER-3 | NFR | YOLOv8n Bouncer 2 SHALL sustain the throughput required by the frame budget in §3.2.1 at… | — | no UI surface — backend | n/a |
| NFR-PER-4 | NFR | ONNX Runtime SHALL achieve a measured speedup over raw PyTorch for Tier-1 and Tier-2; INT8… | — | no UI surface — backend | n/a |
| NFR-PER-5 | NFR | Capacity: 8–12 cameras on the reference mini-PC, with the per-model CPU budget of §3.2.1… | — | no UI surface — backend | n/a |
| NFR-PER-6 | NFR | Operator and Command Dashboards SHALL load within 2 seconds for authenticated users. | F1, F9 | Dashboards load in 2 s; budget set in F1, audited in F9 | in progress |
| NFR-PER-7 | NFR | Mobile FCM push SHALL be delivered within 10 seconds of operator verification (connected… | F3 | Push within 10 s of verification | todo |
| NFR-PER-8 | NFR | Total rolling-buffer memory across all cameras SHALL be bounded and reported at start-up… | — | no UI surface — backend | n/a |
| NFR-ACC-1 | NFR | Event-level weighted-average F1 ≥ 0.70 across the 4 learned classes on the campus… | F6 | Reported on the model-performance screen | needs B9 |
| NFR-ACC-2 | NFR | Per-class P/R/F1 SHALL be reported on all three test sets, transparently, including results… | F6 | Reported on the model-performance screen | needs B9 |
| NFR-ACC-3 | NFR | Person Re-ID SHALL report Rank-1 on MSMT17 and on ≥ 50 site-recorded cross-camera pairs. | F6 | Reported on the model-performance screen | needs B9 |
| NFR-ACC-4 | NFR | Low-light enhancement SHALL improve F1 on genuinely dark real footage by ≥ 40 % versus the… | F6 | Reported on the model-performance screen | needs B9 |
| NFR-ACC-5 | NFR | False-alarm rate ≤ 2 unverified alerts per camera per 8-hour shift on normal footage… | F6 | Reported on the model-performance screen | needs B9 |
| NFR-ACC-6 | NFR | A scene-bias control SHALL be trained and reported for every Tier-1 model version. | F6 | Reported on the model-performance screen | needs B9 |
| NFR-REL-1 | NFR | Stream health SHALL detect a dropped RTSP connection within 30 seconds and notify operators. | F4 | Camera loss shown within 30 s and raised as an incident | todo |
| NFR-REL-2 | NFR | The rolling buffer SHALL be flushed to disk on stream disconnection to preserve evidence. | — | no UI surface — backend | n/a |
| NFR-REL-3 | NFR | Notification tasks SHALL retry 3 times with 10-second back-off. | — | no UI surface — backend | n/a |
| NFR-REL-4 | NFR | If all channels fail after retries, the incident SHALL be flagged NOTIFICATION_FAILED with… | F1 | Persistent NOTIFICATION_FAILED banner | done |
| NFR-REL-5 | NFR | Service supervision SHALL recover crashed containers within 30 seconds via restart policies. | — | no UI surface — backend | n/a |
| NFR-REL-6 | NFR | Nightly backup SHALL run automatically, and the restore procedure SHALL have been executed… | F2 | Backups view shows the newest snapshot | todo |
| NFR-REL-7 | NFR | Detection events SHALL NOT be lost across a consumer restart — the durable stream and… | — | no UI surface — backend | n/a |
| NFR-REL-8 | NFR | Redis SHALL run with AOF persistence enabled, so the outbound notification queue survives… | — | no UI surface — backend | n/a |
| NFR-SEC-1 | NFR | Passwords stored as bcrypt hashes (cost ≥ 12). | — | no UI surface — backend, done | n/a |
| NFR-SEC-2 | NFR | All evidence served via pre-signed URLs (1-hour expiry). No public object-storage URLs. | F3 | Evidence only via pre-signed URLs; expiry handled | todo |
| NFR-SEC-3 | NFR | The assistant SHALL access the database exclusively through parameterised templates… | — | no UI surface — backend, done | n/a |
| NFR-SEC-4 | NFR | JWTs stored in HttpOnly, SameSite=Strict cookies (web) or expo-secure-store (mobile), with… | F1, F3 | Web on HttpOnly cookies with CSRF; mobile on secure-store | in progress |
| NFR-SEC-5 | NFR | Socket.IO connections SHALL be authenticated and room membership role-gated (FR-M01-08).… | F1 | Realtime service authenticated and room-scoped | done |
| NFR-SEC-6 | NFR | Per-IP rate limiting SHALL apply to all authentication endpoints, and an administrator… | F1 | Login messaging for rate limit and lockout | done |
| NFR-SEC-7 | NFR | Inter-service and client traffic over HTTPS / TLS 1.3, using an internal CA on isolated… | — | deployment (O-20c); Secure cookies depend on it | n/a |
| NFR-SEC-8 | NFR | RTSP camera URLs encrypted AES-256 (Fernet) at rest and never logged. | — | no UI surface — backend, done | n/a |
| NFR-SEC-9 | NFR | Re-ID embeddings SHALL contain no facial features. | — | no UI surface — backend, done | n/a |
| NFR-SEC-10 | NFR | Face auto-blur SHALL be applied to all evidence shown or exported, with audit-logged unmask… | F3, F5 | Blurred evidence only; unmask requires a reason | todo |
| NFR-SEC-11 | NFR | Audit-log entries SHALL be append-only (no UPDATE/DELETE grants), retained ≥ 90 days. | — | no UI surface — backend, done | n/a |
| NFR-SEC-12 | NFR | No video, keyframe or evidence file SHALL be transmitted outside the premises by any… | — | no UI surface — backend, done | n/a |
| NFR-SEC-13 | NFR | API documentation endpoints SHALL be gated in production configuration. | — | no UI surface — backend, done | n/a |
| NFR-OBS-1 | NFR | All services SHALL emit structured JSON logs with level, timestamp, service, and… | — | no UI surface — backend, done | n/a |
| NFR-OBS-2 | NFR | A correlation_id SHALL be traceable from the originating frame batch through detection… | — | no UI surface — backend, done | n/a |
| NFR-OBS-3 | NFR | Gatekeeper and pipeline counters SHALL be persisted so pipeline health can be inspected… | — | no UI surface — backend, done | n/a |
| NFR-USA-1 | NFR | New alerts SHALL appear within 5 seconds of triage without page refresh. | F3 | New alerts appear without refresh, within 5 s | todo |
| NFR-USA-2 | NFR | Critical actions SHALL require ≤ 2 clicks from the main view, at symmetric interaction cost… | F3 | At most 2 clicks; verify and dismiss symmetric | todo |
| NFR-USA-3 | NFR | The mobile app SHALL be glanceable: crime type, location and suspect description visible… | F3 | Glanceable incident card on a 5.5-inch screen | todo |
| NFR-USA-4 | NFR | Mobile touch targets ≥ 44 × 44 px with high-contrast text for outdoor readability. | F3 | 44 px touch targets, outdoor contrast | todo |
| NFR-USA-5 | NFR | The mobile app and assistant output SHALL support Urdu with right-to-left layout. Web… | F3, F5 | Urdu right-to-left in assistant output and the mobile app | todo |
| NFR-USA-6 | NFR | Status and priority SHALL NOT be conveyed by colour alone; an icon or text label SHALL… | F0 | Every state colour paired with an icon and label | done |
| NFR-USA-7 | NFR | The operator alert workflow SHALL be operable by keyboard, and modal dialogs SHALL trap… | F3 | Keyboard-operable workflow; focus trap; aria-live | todo |
| NFR-MAI-1 | NFR | All backend endpoints SHALL be documented via FastAPI's auto-generated OpenAPI… | F1 | Generated API types consume the OpenAPI schema | done |
| NFR-MAI-2 | NFR | The detection model SHALL be independently replaceable without modifying pipeline code… | — | no UI surface — backend | n/a |
| NFR-MAI-3 | NFR | Minimum 80 % PyTest coverage across backend and AI worker modules, enforced by CI on every… | — | no UI surface — backend | n/a |
| NFR-MAI-4 | NFR | Frontend tests SHALL cover every alert-action flow (verify, dismiss, undo, missed-detection… | F3, F4 | Tests for verify, dismiss, undo, missed report, dispatch | todo |
| NFR-MAI-5 | NFR | A CI pipeline SHALL run tests, lint and type-check on every push, with status visible in… | F1 | Frontend CI steps | done |
| NFR-MAI-6 | NFR | The full stack SHALL start from a clean checkout with a single command, with seed data… | — | no UI surface — backend | n/a |
| NFR-MAI-7 | NFR | An RTSP simulator SHALL be available as a development fixture so no surface requires… | — | RTSP simulator exists; F2's Playwright journeys use it | n/a |
| NFR-MAI-8 | NFR | A runbook SHALL document restart, restore, camera-health check and log inspection… | — | no UI surface — backend | n/a |
| NFR-POR-1 | NFR | Backend fully containerised (Docker Compose), deployable on any Ubuntu 22.04 host with… | — | no UI surface — backend | n/a |
| NFR-POR-2 | NFR | React dashboards function on Chrome / Firefox / Edge at minimum 1280×720. | F0, F9 | Chrome, Firefox, Edge at 1280×720 and above | in progress |
| NFR-POR-3 | NFR | React Native app targets Android 10+ and iOS 14+. | F3 | Android 10+ and iOS 14+ | todo |
| NFR-SCA-1 | NFR | AI worker pool SHALL support horizontal scaling by adding worker containers without code… | — | no UI surface — backend | n/a |
| NFR-SCA-2 | NFR | Docker Compose deployment SHALL be upgradeable to Kubernetes without architectural change… | — | no UI surface — backend | n/a |
| NFR-SCA-3 | NFR | Stream capacity beyond the measured reference figure SHALL be achieved by adding worker… | — | no UI surface — backend | n/a |
| NFR-PART-1 | NFR | Detection, operator dashboard, command dashboard, mobile app on LAN, and evidence recording… | F1, F3 | No CDN: fonts, icons and map tiles served locally | in progress |
| NFR-PART-2 | NFR | All outbound notifications SHALL persist in a durable queue when the link is down and SHALL… | — | no UI surface — backend | n/a |
| NFR-PART-3 | NFR | A persistent UI banner SHALL indicate the partitioned state on the operator and command… | F1, F4 | Persistent partition banner, web and mobile | in progress |
| NFR-PART-4 | NFR | An audible siren SHALL fire on the Operator Dashboard for HIGH alerts as the redundant… | F4 | Audible siren for HIGH alerts | todo |
| NFR-PART-5 | NFR | The assistant SHALL remain able to execute templated queries and generate briefings while… | F5 | Assistant states its partitioned mode | todo |

---

## 9. Endpoint matrix

Every route in the live OpenAPI schema (paths shown without `/api/v1`). Routes
added by §7 are entered here as they land — the CI check fails until they are.

| Route | Phase | Used by | Status |
|---|---|---|---|
| `GET /.well-known/nigraan.json` | F2, F3 | The sign-in panel: the site's name and whether the server answers; mobile LAN discovery | in progress |
| `GET /admin/ai-config` | F2 | AI configuration | todo |
| `PATCH /admin/ai-config` | F2 | AI configuration | todo |
| `GET /admin/backups` | F2 | Backups | todo |
| `GET /admin/exports` | F6 | Active-learning exports | todo |
| `GET /admin/users` | F2 | Accounts list (B2); the admin home's account figures | done |
| `GET /admin/users/next-badge` | F2 | The next badge number on the new-account form (FR-M13-02a) | done |
| `POST /admin/users` | F2 | New account, with a first password to be replaced (B2) | done |
| `PATCH /admin/users/{user_id}` | F2 | Name, role and language (B2) | done |
| `POST /admin/users/{user_id}/deactivate` | F2 | Deactivate an account; never deleted (B2) | done |
| `POST /admin/users/{user_id}/lock` | F2 | Lock until an administrator unlocks (B2) | done |
| `POST /admin/users/{user_id}/password` | F2 | Set a new first password (B2) | done |
| `POST /admin/users/{user_id}/reactivate` | F2 | Reactivate an account (B2) | done |
| `POST /admin/users/{user_id}/unlock` | F2 | Lift a lock or a pause after wrong passwords (B2) | done |
| `GET /analytics/gatekeeper-funnel` | F6 | Model performance: funnel | todo |
| `POST /assistant/ask` | F5 | Assistant panel | todo |
| `GET /assistant/briefing` | F6 | Shift briefing | todo |
| `GET /assistant/capabilities` | F5 | Assistant panel | todo |
| `GET /assistant/narrate/{incident_id}` | F5 | Narration on incident detail | todo |
| `POST /auth/login` | F3 | Guard app sign-in (bearer; the web signs in through `/auth/session`) | todo |
| `POST /auth/logout` | F3 | Guard app sign-out | todo |
| `GET /auth/me` | F3 | Guard app current user after sign-in; the web gets the user from `/auth/session` | todo |
| `POST /auth/refresh` | F3 | Guard app token rotation | todo |
| `DELETE /auth/session` | F1 | Web sign-out | done |
| `GET /auth/session` | F1 | Session restore on load | done |
| `POST /auth/session` | F1 | Web sign-in | done |
| `POST /auth/session/refresh` | F1 | Session renewal ahead of expiry | done |
| `POST /auth/session/password` | F2 | Choose a new password, forced after an administrator set one (FR-M01-19) | done |
| `GET /cameras` | F1, F2, F3 | Camera names in the shell's banners; camera admin; camera grid; command map | in progress |
| `GET /cameras/{camera_id}` | F3 | Focused camera | todo |
| `GET /cameras/{camera_id}/snapshot` | F2, F3 | Zone-editor still; camera tile | todo |
| `GET /coverage/gaps` | F4 | Coverage-gap view | todo |
| `GET /guards/me/duty` | F3 | Guard app duty toggle | todo |
| `POST /guards/me/duty` | F3 | Guard app duty toggle | todo |
| `GET /guards/me/incidents` | F3, F5 | Guard app assignments; incident history | todo |
| `POST /guards/me/location` | F3 | Guard app GPS reporting | todo |
| `POST /guards/me/panic` | F4 | Guard app panic button | todo |
| `GET /guards/nearest` | F3 | Dispatch pre-selection | todo |
| `GET /guards/on-duty` | F3 | Command-map guard badges | todo |
| `GET /health` | — | Container health check; not a UI concern | n/a |
| `GET /incidents` | F1, F3, F5 | The shell's pending count and banners (B13's filters); alert queue; command map; search | in progress |
| `POST /incidents` | — | Admin-only manual creation used by probes; not exposed in the UI | n/a |
| `GET /incidents/{incident_id}` | F3, F5 | Alert detail; incident detail | todo |
| `GET /incidents/{incident_id}/events` | F5 | Response Log tab | todo |
| `GET /incidents/{incident_id}/evidence` | F3 | Evidence panel | todo |
| `POST /incidents/{incident_id}/evidence/unmask` | F5 | Unmask dialog | todo |
| `GET /incidents/{incident_id}/trail` | F5 | Suspect Trail tab | todo |
| `GET /incidents/{incident_id}/trail/candidates` | F5 | Trail subject picker | todo |
| `POST /incidents/{incident_id}/transitions` | F3, F4 | Every incident action | todo |
| `GET /missed-detections` | F4 | Missed-detection reports | todo |
| `POST /missed-detections` | F4 | Missed-detection reporting | todo |
| `GET /missed-detections/{missed_id}` | F4 | Missed-detection report detail | todo |
| `GET /system/status` | F1, F2 | The partition banner on a page that has just loaded; the `system:uplink` event keeps it current (B12); the admin home's link state | done |
| `GET /zones` | F2, F3 | The admin home's zone count; zones list; command map | in progress |
| `POST /zones` | F2 | Zone editor | todo |
| `DELETE /zones/{zone_id}` | F2 | Zone editor | todo |
| `GET /zones/{zone_id}` | F2 | Zone editor | todo |
| `PATCH /zones/{zone_id}` | F2 | Zone editor | todo |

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
