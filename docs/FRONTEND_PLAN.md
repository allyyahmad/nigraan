# Nigraan — Frontend Plan (task 6.0)

> **Version:** 1.10
> **Date:** 2026-10-21
> **Branch:** `feat/fe-restructure`
> **Status:** **F0 done 2026-10-16.** F1, the foundation (6.0b), built
> 2026-10-21 and reopened the same day for a close-out: six defects found in
> review are fixed in F1, then a clean browser run and the user's sign-off on
> the shell (§6, F1 close-out). The order of the phases after F1 is reviewed
> before F2 starts.

This is the single record for the frontend restructure. `IMPLEMENTATION_PLAN.md`
tracks 6.0 as ten one-line rows (6.0a–6.0j, one per phase below); everything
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

F0 and F1 run strictly in order. F2 comes next because it is the product's
reason to exist and exercises every foundation piece. The web phases precede
the mobile app (F7), which reuses F0's tokens; the project page (F8) reuses the
finished system; hardening (F9) is the final pass over everything.

Each phase exits only when its Playwright journey passes against the running
stack, axe is clean, screenshots are reviewed in both themes, the design-review
checklist (§4) passes, and its rows in §8 are marked `done`.

**Requirement rows per phase** (a row spanning two phases counts in both):

- **F0** Design language — 2
- **F1** Foundation — 23
- **F2** Operator console — 44
- **F3** Zones and command map — 20
- **F4** Assistant — 12
- **F5** Admin and status page — 15
- **F6** Analytics and model performance — 21
- **F7** Mobile and Urdu — 27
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
     analytics placeholder, in both themes). **The user's review: pending.**

### F2 — Operator console (M07) · 6.0c

- Camera grid (2×2 / 3×3 / 4×4 / fullscreen, off-screen pause, health and
  "verifying" states), alert queue (priority order, pending count), CRITICAL
  modal vs HIGH banner with chime, verify and dismiss at equal cost, bounded
  dismissal reasons, 10-second undo, recall and reopen, dispatch from the
  operator surface, evidence player with keyframes and partial/preparing
  states, missed-detection reporting, coverage-gap view, keyboard shortcuts,
  operator settings.
- **Exit:** a detection from the RTSP simulator driven to *dispatched*, once by
  mouse and once keyboard-only.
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
  - At F2's start, re-measure FR-M06-07 (the server emits `incident:created`
    within 500 ms of the incident) on a quiet machine; a miss there is a
    backend defect to record, not a frontend one.
  - B11's seed names, and alert sound armed after a reload
    (`DESIGN_SYSTEM.md` §13).

### F3 — Zone editor and command map (M08) · 6.0d

- Zone editor opened in a real browser for the first time (D38): draw, save,
  confirm the pipeline reloads.
- Command map themed to match, on self-hosted tiles (evaluate Protomaps
  PMTiles via `protomaps-leaflet`); camera icons, zone polygons, incident pins
  with a secondary encoding, guard badges every 30 s, nearest guard
  pre-selected.
- Detail tabs (Evidence, Suspect Trail with subject picker and blind spots,
  Response Log), unmask with reason, printable incident report, heatmap toggle,
  search across all incidents (D58), person unlink.
- **Exit:** the report prints cleanly on A4; search finds an incident beyond
  the first 100 loaded; the map renders with the internet disconnected.
- **Carried from F1:** the legacy command map reports "0 live incidents" while
  the shell counts 1,892 pending and 383 with no guard to dispatch (F1's
  sign-off screenshots), and its OpenStreetMap tiles drew nothing; the rebuilt
  map counts from the server, on self-hosted tiles.

### F4 — Assistant (M12) · 6.0e

- Ask panel with example chips, expected-duration indicator, rate-limit state,
  engine disclosure, cited incidents; narration on incident detail; shift
  briefing; partitioned-mode notice.
- **Exit:** an Urdu answer renders right-to-left in Nastaliq inside the English
  page.

### F5 — Admin panel and status page (M13) · 6.0f

- Users, cameras with Test Connection, AI configuration (with applied state and
  the cloud-generation disclosure), audit log browser with CSV, service health,
  backups (including the evidence-mirror statement), exports, restart actions.
- The plain-language status page, readable by **every** role (FR-M13-09).
- **Depends on** B2–B5 and B10.
- **Carried from F1:** B2's role change, lock and deactivation call
  `revoke_sessions`, so FR-M01-13 holds for an administrator's action as it
  already does for a lockout; B5 extends B12's `GET /system/status` rather than
  adding a second status route.

### F6 — Analytics and model performance (M09, M10) · 6.0g

- Crime heatmap, hour/day/month trends with peaks, patrol-planning view from
  counts and recency (no risk score), printable summary.
- Model performance: per-class P/R/F1 with pass/fail, confusion matrix, three
  test sets side by side, the event-level rule stated, false-alarm rate from
  shadow mode, scene-bias ablation, Re-ID Rank-1, version history, per-zone
  alert rate, dismissal-rate trend, live gatekeeper funnel.
- **Depends on** B6 and B9.

### F7 — Mobile guard app and Urdu (M11) · 6.0h

- Same tokens, tuned for outdoors. Login with biometric re-login and
  secure-store tokens; home with duty toggle and active assignment; glanceable
  incident detail; accept or decline; outcome on resolve; panic button;
  offline-first action queue with visible per-action state; GPS every 30 s;
  push deep links; LAN discovery; full English and Urdu, RTL.

### F8 — Project page · 6.0i

- Replaces the current landing page, outside the console's login flow, built
  from the finished design system.

### F9 — Hardening · 6.0j

- Full accessibility audit, performance budgets, visual regression, Chrome /
  Firefox / Edge at 1280×720 and above, print, reduced motion, a final
  consistency pass across every surface.
- **Carried from F1:** NFR-PER-6's two seconds measured against the 200 KB
  first-download budget F1 set; the deployment notes from part 2 (one origin
  behind a reverse proxy, `COOKIE_SECURE` on with TLS).

---

## 7. Backend work the frontend needs

Built alongside the frontend phases so none of them waits.

| Item | Scope | Requirements | Needed by | Status |
|---|---|---|---|---|
| **B0** | Lock file for the backend's Python dependencies (O-28), installed by CI and the Dockerfile. **Done 2026-10-14**: 98 pins, each the version the 1,443-test suite ran on; all six images rebuilt from it with zero differences; `test_dependency_lock.py` keeps it in step with `pyproject.toml` | O-28 | everything | done |
| **B1** | HttpOnly `SameSite=Strict` cookies + CSRF double-submit for the web; a bearer-token path kept for the mobile app; socket auth working with both. **Done 2026-10-16**: `/auth/session` for the web (sign in, restore, refresh, sign out), CSRF enforced in the one dependency every protected route runs, rotation that issues a successor with replay detection, the socket accepting the cookie; 23 live tests and 4 browser journeys | FR-M01-01/07/09, NFR-SEC-4, O-19 | F1 | done |
| **B2** | Users: create, update role, lock/unlock, password reset, each audited. A role change, a lock or a deactivation also calls `revoke_sessions`, as the failed-login lockout already does, so the change reaches open sessions and sockets within FR-M01-13's five seconds | FR-M13-02, FR-M01-13 | F5 | todo |
| **B3** | Cameras: create, update, delete, Test Connection (RTSP + one frame) | FR-M13-03, FR-M02-05 | F5 | todo |
| **B4** | Audit log query by date, action and actor, with CSV | FR-M13-06 | F5 | todo |
| **B5** | Service health snapshot and plain-language status data, including export size. `MODULES_v2.md` names the route `GET /status`; B12's `GET /system/status` already serves the uplink to every role, so B5 extends it rather than adding a second status route | FR-M13-07/09, FR-M10-09b | F5 | todo |
| **B6** | Analytics aggregates: heatmap, trends, patrol planning, on indexed tables | FR-M09-01…04, FR-M08-07 | F3, F6 | todo |
| **B7** | Server-side incident search by ID, location, class | FR-M08-08, D58 | F3 | todo |
| **B8** | Person unlink on a trail | FR-M04-10, FR-M07-14 | F3 | todo |
| **B9** | Model-performance data: evaluation reports, shadow false-alarm rate, per-zone alert rate, dismissal trend, version history, Re-ID Rank-1 | FR-M10-01/02/04/05/06/08/10/11/12, FR-M04-08, NFR-ACC-1…6 | F6 | todo |
| **B10** | Restart-service actions with confirmation (SHOULD) | FR-M13-14 | F5 | todo |
| **B12** | **Partition signal**, found missing in F1: nothing on the server knows whether the internet link is up, so FR-M07-11's partition banner and NFR-PART-3 have nothing real to show (the legacy console's "offline" banner was a local toggle). An uplink probe on a schedule, its state in Redis, a socket event when it changes, and a status endpoint for a page that has just loaded. **Done 2026-10-21**: a Celery beat task opens a TCP connection to each of `UPLINK_PROBE_TARGETS` every 15 seconds; the link counts as down after two failed rounds and up after one success, so a single lost probe does not flash the banner. The state lives in Redis under `system:uplink`, a change is broadcast as the `system:uplink` socket event, and `GET /system/status` answers any signed-in role. 14 tests, among them the probe against a real listening and a closed port | FR-M07-11, NFR-PART-3 | F1 | done |
| **B13** | **Incident filters for the persistent banners**: `notification_failed` and `unassignable` on `GET /incidents`, so FR-M06-11's banner shows every affected incident, not those that happen to be in the latest page. **Done 2026-10-21**: both flags, and `open` to leave out resolved and dismissed incidents. A live test flags a real incident and compares the API's total with a count in the database | FR-M06-11, NFR-REL-4, FR-M06-04b | F1 | done |
| **B11** | Seed names without em dashes ("Main gate — entry" becomes "Main gate entry"), in `app/seed.py`, the assistant's name matcher and its tests, so the console shows what the specimen shows | voice rule, `DESIGN_SYSTEM.md` §10 | F2 | todo |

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
| FR-M01-06 | MUST | Passwords SHALL be stored as bcrypt hashes with cost factor ≥ 12. Plaintext storage… | — | no UI surface — backend, done | n/a |
| FR-M01-07 | MUST | Rotate the refresh token on every refresh; add the superseded token to a Redis blacklist. | F1 | Auth client survives refresh-token rotation | done |
| FR-M01-08 | MUST | Authenticate the Socket.IO handshake by validating a JWT presented at connect time, and… | F1 | Realtime service authenticates the socket handshake | done |
| FR-M01-09 | MUST | Protect all state-changing HTTP routes against CSRF via SameSite=Strict cookies plus a… | F1 | Auth client sends the CSRF double-submit token | done |
| FR-M01-10 | MUST | Apply the role guard as a FastAPI dependency at router level for the /admin/*, /operator/*… | — | no UI surface — backend, done | n/a |
| FR-M01-13 | MUST | Immediate revocation. When an account is deactivated, locked, deleted, or has its role… | F1 | Forced sign-out on revocation: 401 to login, socket closed | done |
| FR-M01-14 | MUST | Re-authorise long-lived connections. Socket.IO sessions SHALL revalidate the bearer token… | F1 | Realtime service handles re-authorisation drops | done |
| FR-M01-15 | MUST | Every revocation event SHALL be written to audit_logs as SESSION_REVOKED with… | — | no UI surface — backend, done | n/a |
| FR-M01-11 | SHOULD | Support biometric login on mobile (Face ID / fingerprint) on sessions after the initial… | F7 | Mobile biometric re-login | todo |
| FR-M01-12 | COULD | Support TOTP-based MFA without schema migration. | — | TOTP MFA is COULD; schema already allows it later | deferred |
| FR-M02-01 | MUST | Maintain a persistent RTSP connection to each registered camera, automatically reconnecting… | — | no UI surface — backend | n/a |
| FR-M02-02 | MUST | Maintain a rolling pre-incident buffer per camera with an explicit memory budget of ≤ 150… | — | no UI surface — backend | n/a |
| FR-M02-02a | MUST | Guaranteed pre-roll. Within that budget the buffer SHALL retain at least 30 seconds of… | — | no UI surface — backend | n/a |
| FR-M02-03 | MUST | Prefer each camera's low-resolution sub-stream profile where available; where unavailable… | — | no UI surface — backend; its toggle lives in camera admin (FR-M13-03) | n/a |
| FR-M02-04 | MUST | Classify each stream as HEALTHY / DEGRADED (frame rate < 80 % of nominal) / OFFLINE and… | F2 | Camera tile health state; status-header count | todo |
| FR-M02-04a | MUST | Camera loss is a security event, not only a UI state. When a camera enters OFFLINE, the… | F2 | CAMERA_OFFLINE arrives in the queue as a system incident | todo |
| FR-M02-04b | MUST | Coverage gaps SHALL be queryable and visible. The operator and command dashboards SHALL be… | F2 | Coverage-gap view for any time range, operator and command | todo |
| FR-M02-05 | MUST | Store RTSP URLs AES-256 encrypted at rest; plaintext URLs SHALL NOT appear in logs, API… | F5 | Camera admin never displays the RTSP URL | needs B3 |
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
| FR-M03-11 | MUST | A non-suppressed weapon signal SHALL elevate the priority of an existing action or zone… | F2 | Weapon flag on the incident and its evidence | todo |
| FR-M03-12 | MUST | Every dropped frame SHALL be logged with the dropping stage and reason; counts SHALL be… | — | no UI surface — backend; shown through the funnel chart (FR-M10-03) | n/a |
| FR-M03-13 | MUST | Every gate threshold SHALL be tuned for high recall (target recall ≥ 0.95 per stage)… | — | no UI surface — backend | n/a |
| FR-M03-14 | SHOULD | Achieve event-level weighted-average F1 ≥ 0.70 across the 4 learned classes on the campus… | — | no UI surface — backend | n/a |
| FR-M03-15 | SHOULD | The gatekeeper SHALL filter ≥ 90 % of frames before Tier-1 and ≥ 99 % before Tier-2. | — | no UI surface — backend; shown through the funnel chart (FR-M10-03) | n/a |
| FR-M03-16 | MUST | Consume hot-configuration updates from M13 (gatekeeper thresholds, K/N, confidence cutoffs… | F5 | AI configuration shows when a change has applied | todo |
| FR-M03-17 | MUST | Tier-2 unavailable or timed out. If Tier-2 exceeds its budget (default 1.5 s), errors, or… | F2 | UNCLASSIFIED incidents shown distinctly in the queue | todo |
| FR-M03-18 | MUST | Cross-source duplicate suppression. Before publishing, M03 SHALL suppress an event that… | F2 | Corroborated incidents show both contributing sources | todo |
| FR-M04-01 | MUST | Extract a 128-dimensional appearance embedding (OSNet) from person crops produced by M03… | — | no UI surface — backend | n/a |
| FR-M04-02 | MUST | Bound embedding extraction cost: maintain a lightweight IoU tracker per camera and extract… | — | no UI surface — backend | n/a |
| FR-M04-03 | MUST | Store embeddings in a Redis-backed index keyed by {camera_id, timestamp, person_uuid} with… | — | no UI surface — backend | n/a |
| FR-M04-04 | MUST | On CRITICAL or HIGH alert, query the index for the last 30 minutes across all cameras with… | F3 | Suspect Trail tab; inert until O-25's threshold is calibrated | todo |
| FR-M04-04a | MUST | The subject of a trail SHALL be chosen explicitly. A detection frame typically contains… | F3 | Trail tab: choose the subject from the candidates | todo |
| FR-M04-05 | MUST | Persist a person_sightings row for every matched or new person, including bbox… | — | no UI surface — backend | n/a |
| FR-M04-06 | MUST | Annotate trails with blind-spot markers where the gap between consecutive sightings exceeds… | F3 | Trail timeline marks blind spots | todo |
| FR-M04-07 | MUST | Re-ID SHALL NOT use any facial features. Embeddings encode clothing, body shape and gait… | — | no UI surface — backend | n/a |
| FR-M04-08 | SHOULD | Report Rank-1 accuracy on MSMT17 (multi-camera, multi-time including night) and on a set of… | F6 | Re-ID Rank-1 on the model-performance screen | needs B9 |
| FR-M04-09 | SHOULD | Purge embeddings older than 90 days unless linked to an unresolved incident. persons rows… | — | no UI surface — backend | n/a |
| FR-M04-10 | SHOULD | Provide a manual unlink action (from M07) when two people are incorrectly merged into one… | F3 | Unlink action on the trail (same as FR-M07-14) | needs B8 |
| FR-M05-01 | MUST | On HIGH, MEDIUM or CRITICAL incident creation, asynchronously extract a clip from M02's… | — | no UI surface — backend | n/a |
| FR-M05-01a | MUST | Anchor the evidence window to event onset, not to incident creation. The DetectionEvent… | — | no UI surface — backend | n/a |
| FR-M05-01b | MUST | Extraction SHALL be deferred by a post-roll delay (default 20 s) after incident creation so… | F2 | Evidence panel shows 'being prepared' during the post-roll | todo |
| FR-M05-02 | MUST | Extract 3 keyframe JPEG snapshots at onset − 10 s, onset and onset + 10 s with bounding-box… | F2 | Keyframes with bounding boxes in the evidence panel | todo |
| FR-M05-03 | MUST | Auto-blur all detected bystander faces (Gaussian blur σ ≥ 30) on both the clip and the… | — | no UI surface — backend | n/a |
| FR-M05-04 | MUST | Upload blurred evidence to MinIO; expose only via pre-signed URL with 1-hour expiry. | F2 | Evidence player re-fetches expired pre-signed URLs | todo |
| FR-M05-04a | MUST | Retain the unblurred original. The pre-blur clip and keyframes SHALL be written to a… | — | no UI surface — backend | n/a |
| FR-M05-04b | MUST | Originals SHALL follow a shorter retention than blurred evidence (default 30 days versus… | — | no UI surface — backend | n/a |
| FR-M05-05 | MUST | Provide an unmask endpoint returning the unblurred original from FR-M05-04a. It SHALL… | F3 | Unmask dialog with mandatory reason, command roles | todo |
| FR-M05-06 | MUST | Complete evidence extraction, blurring and upload within 10 seconds of the post-roll delay… | — | no UI surface — backend | n/a |
| FR-M05-07 | MUST | Degrade gracefully under burst load: if clip extraction exceeds its time budget, produce… | F2 | Evidence panel shows 'keyframes only — partial' | todo |
| FR-M05-08 | SHOULD | Retain evidence for 90 days via a bucket lifecycle policy. PostgreSQL incident metadata is… | — | no UI surface — backend | n/a |
| FR-M06-01 | MUST | The Triage Agent SHALL run as a dedicated consumer process reading the detection Redis… | — | no UI surface — backend | n/a |
| FR-M06-02 | MUST | Create an Incident record within 1 second of consuming a DetectionEvent or ZoneEvent… | — | no UI surface — backend | n/a |
| FR-M06-02a | MUST | Priority-tiered routing (BDR-008). Priority SHALL determine the routing path, not merely… | F2 | CRITICAL arrives already verified and dispatched, labelled so | todo |
| FR-M06-02b | MUST | Recall of an auto-verified incident. Any OPERATOR or SECURITY_COMMAND user SHALL be able to… | F2 | Recall action on an auto-dispatched CRITICAL | todo |
| FR-M06-03 | MUST | Enforce a strict state machine: DETECTED → PENDING_VERIFICATION → VERIFIED → DISPATCHED →… | F2 | Only valid next actions offered for each state | todo |
| FR-M06-03a | MUST | Dispatch authority. VERIFIED → DISPATCHED SHALL be permitted to both OPERATOR and… | F2 | Dispatch available to operator and command | todo |
| FR-M06-04 | MUST | Escalate unattended alerts. If an incident remains in PENDING_VERIFICATION beyond a… | F2 | Unattended-alert siren and escalation indicator | todo |
| FR-M06-04a | MUST | Escalate undispatched incidents. If an incident remains in VERIFIED beyond a configurable… | F2 | Auto-assigned guard shown after undispatched escalation | todo |
| FR-M06-04b | MUST | No on-duty guard available. If auto-assignment finds no on-duty guard, the incident SHALL… | F1 | Persistent UNASSIGNABLE banner, operator and command | done |
| FR-M06-05 | MUST | Expose transitions through a single endpoint POST /api/v1/incidents/{id}/transitions with… | F2 | Every incident action uses the transitions endpoint | todo |
| FR-M06-06 | MUST | Idempotent transitions. When client_action_id is supplied, a repeated request with the same… | F2 | Client sends client_action_id with every action | todo |
| FR-M06-07 | MUST | Emit Socket.IO event incident:created to authorised subscribers within 500 ms of incident… | F1 | Realtime service delivers incident:created | done |
| FR-M06-08 | MUST | Record every state transition in incident_events with actor_id, actor_role, prev_status… | F3 | Response Log tab from incident_events | todo |
| FR-M06-09 | MUST | On VERIFIED, fan out notifications in parallel via Celery. FCM Push and SMS ship as live… | — | no UI surface — backend | n/a |
| FR-M06-09a | MUST | LAN-primary guard dispatch (BDR-009). Dispatch to a guard SHALL be delivered over the… | F7 | Mobile receives dispatch over LAN Socket.IO | todo |
| FR-M06-09b | MUST | Dispatch delivery acknowledgement. The mobile app SHALL acknowledge receipt of a dispatch… | F7 | Mobile acknowledges dispatch delivery | todo |
| FR-M06-10 | MUST | When the link is unavailable, ALL outbound notifications SHALL persist to a durable Redis… | — | no UI surface — backend | n/a |
| FR-M06-11 | MUST | If all channels fail after retries, flag the incident NOTIFICATION_FAILED and emit a… | F1 | Persistent NOTIFICATION_FAILED banner, operator and command | done |
| FR-M06-12 | MUST | On DISPATCHED, delivery to the assigned guard SHALL arrive within 10 seconds — over LAN… | F7 | Dispatch reaches the guard's device within 10 s | todo |
| FR-M06-13 | MUST | Reopening a dismissal. A DISMISSED incident SHALL be reopenable to PENDING_VERIFICATION by… | F2 | Reopen a dismissal within 24 h, with reason | todo |
| FR-M06-14 | MUST | Stale-event handling. If the Triage Consumer processes an event whose detection timestamp… | F2 | Stale incidents marked as stale in the queue | todo |
| FR-M06-16 | MUST | Accept a guard outcome on the RESOLVED transition — one of REAL_INCIDENT, NOTHING_FOUND… | F7, F3 | Outcome prompt on resolve (mobile); shown in Response Log | todo |
| FR-M06-17 | MUST | Support assignment rejection: an assigned guard may decline with a bounded reason… | F7, F2 | Decline with bounded reason (mobile); returned state shown | todo |
| FR-M06-15 | COULD | When enabled by feature flag and the link is available, push incident metadata only to a… | — | Cloud metadata push is COULD; not planned | deferred |
| FR-M07-01 | MUST | Display a live camera grid at minimum 5 FPS per tile, with switchable layouts (2×2, 3×3… | F2 | Camera grid: 2×2, 3×3, 4×4, fullscreen; off-screen pause | todo |
| FR-M07-02 | MUST | Show new alerts in the queue panel within 1 second of broadcast, with priority badge, crime… | F2 | Alert queue: badge, class, confidence, camera, elapsed | todo |
| FR-M07-03 | MUST | Reserve the blocking modal for CRITICAL alerts only. HIGH alerts SHALL present a prominent… | F2 | CRITICAL blocking modal; HIGH banner with chime | todo |
| FR-M07-04 | MUST | Define behaviour for concurrent alerts: simultaneous alerts queue in priority order with a… | F2 | Concurrent alerts in priority order with a pending count | todo |
| FR-M07-05 | MUST | Verify and Dismiss SHALL each be reachable in ≤ 2 clicks from the main view and SHALL cost… | F2 | Verify and dismiss at equal cost, at most 2 clicks | todo |
| FR-M07-06 | MUST | Operator dismissal SHALL capture a bounded reason from a fixed set (Friends/playful, Camera… | F2 | Bounded dismissal reasons | todo |
| FR-M07-07 | MUST | Provide a 10-second undo window on dismissal. Because dismissals feed the retraining… | F2 | 10-second undo on dismissal | todo |
| FR-M07-08 | MUST | Provide missed-detection reporting: an action allowing the operator to record that a real… | F2 | Missed-detection reporting | todo |
| FR-M07-09 | MUST | Provide a zone / tripwire editor: draw, edit and delete polygons over a still frame from… | F3 | Zone editor over a camera still (D38) | todo |
| FR-M07-10 | MUST | The evidence panel SHALL play the pre-incident clip with controls… | F2 | Evidence player, keyframes, trail timeline | todo |
| FR-M07-11 | MUST | Display a system-status header: connection state, partition banner when the link is down… | F1 | System-status header in the app shell | done |
| FR-M07-12 | SHOULD | Indicate a verification-in-progress state on the relevant camera tile while Tier-2 is… | F2 | 'Verifying' state on the camera tile | todo |
| FR-M07-13 | SHOULD | Provide keyboard shortcuts for the alert workflow (verify, dismiss, next/previous alert).… | F2 | Keyboard shortcuts for the alert workflow | todo |
| FR-M07-14 | SHOULD | Provide a manual person-unlink action on the suspect trail for incorrectly merged… | F3 | Person unlink on the suspect trail | needs B8 |
| FR-M07-15 | COULD | Operator settings: alert sound on/off, auto-expand behaviour, show LOW alerts. | F2 | Operator settings: sound, auto-expand, LOW alerts | todo |
| FR-M07-16 | MUST | Dispatch from the operator surface (BDR-008). After verifying, the operator SHALL be able… | F2 | Dispatch from the operator surface | todo |
| FR-M07-17 | MUST | Recall an auto-dispatched CRITICAL in one action (FR-M06-02b), and reopen a dismissal… | F2 | Recall and reopen from the operator surface | todo |
| FR-M08-01 | MUST | Display an interactive Leaflet map with OSM tiles, camera icons, zone polygons, and… | F3 | Command map: cameras, zones, status pins with a second encoding | todo |
| FR-M08-02 | MUST | Show on-duty guard location badges updated every 30 seconds from M11 GPS pings. | F3 | On-duty guard badges, refreshed every 30 s | todo |
| FR-M08-03 | MUST | Allow assignment of a guard to a verified incident; the transition triggers DISPATCHED in… | F3 | Assign a guard to a verified incident | todo |
| FR-M08-04 | MUST | Pre-select the nearest on-duty guard as the default assignment, computed from the most… | F3 | Nearest on-duty guard pre-selected | todo |
| FR-M08-05 | MUST | Display per-incident detail tabs: Evidence (clip + keyframes), Suspect Trail (timeline +… | F3 | Detail tabs: Evidence, Suspect Trail, Response Log | todo |
| FR-M08-06 | MUST | Produce a downloadable incident report containing summary, keyframes, suspect trail… | F3 | Printable incident report | todo |
| FR-M08-07 | SHOULD | Heatmap toggle overlaying historical incident density. | F3 | Heatmap toggle on the command map | needs B6 |
| FR-M08-08 | SHOULD | Map search by incident ID, location, or crime type. | F3 | Map search across all incidents (D58) | needs B7 |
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
| FR-M10-09 | MUST | Active-learning export SHALL package three label sources into a retraining-ready structure… | F5 | Active-learning exports list | todo |
| FR-M10-09a | MUST | The export SHALL use the blurred public copies, never the retained unblurred originals… | — | no UI surface — backend, done | n/a |
| FR-M10-09b | MUST | The export directory SHALL have a bounded retention (default 180 days) with automatic… | F5 | Export size on the status page | needs B5 |
| FR-M10-10 | SHOULD | Track model version history and allow comparison of two evaluation runs. | F6 | Model version history and run comparison | needs B9 |
| FR-M10-12 | SHOULD | Display the per-zone alert rate, so a misconfigured zone flooding intrusion alerts is… | F6 | Per-zone alert rate | needs B9 |
| FR-M10-11 | SHOULD | Display the operator dismissal-rate trend as a false-positive proxy, annotating when the… | F6 | Dismissal-rate trend, flagged above 30 % | needs B9 |
| FR-M11-01 | MUST | Receive push notifications via FCM within 10 seconds of the DISPATCHED transition, with a… | F7 | Push with a deep link to the incident | todo |
| FR-M11-02 | MUST | Login screen supports email + password, and biometric login on subsequent sessions. Tokens… | F7 | Login, biometric re-login, tokens in secure-store | needs B1 |
| FR-M11-03 | MUST | Home screen displays: duty toggle (On Duty / Off Duty / On Scene), active-assignment card… | F7 | Home: duty toggle, active assignment, recent, notifications | todo |
| FR-M11-04 | MUST | Incident detail screen displays: crime type header, embedded map, suspect description, and… | F7 | Incident detail: class, map, suspect, status actions | todo |
| FR-M11-05 | MUST | Allow the guard to accept or reject an assignment. Rejection captures a bounded reason and… | F7 | Accept or decline an assignment | todo |
| FR-M11-06 | MUST | On RESOLVED, prompt for the on-scene outcome (Real incident / Nothing found / Already… | F7 | Outcome prompt on resolve | todo |
| FR-M11-07 | MUST | Panic Button: full-screen action which, after a short confirm-or-cancel window, writes a… | F7 | Panic button with a confirm-or-cancel window | todo |
| FR-M11-07a | MUST | Panic fan-out to other guards SHALL use the LAN Socket.IO channel as primary, exactly as… | F7 | Panic fan-out received over LAN Socket.IO | todo |
| FR-M11-08 | MUST | Offline-first operation. All status transitions SHALL be written to a local queue with a… | F7 | Offline-first action queue with client_action_id | todo |
| FR-M11-09 | MUST | Display queue state per action — pending, syncing, confirmed, failed — so the guard can see… | F7 | Per-action queue state shown | todo |
| FR-M11-10 | MUST | Provide the full interface in English and Urdu, including right-to-left layout when Urdu is… | F7 | Full English and Urdu, right-to-left | todo |
| FR-M11-11 | MUST | Transmit GPS coordinates at a maximum 30-second interval while the app is in the foreground… | F7 | GPS every 30 s in the foreground | todo |
| FR-M11-12 | SHOULD | Video evidence player with a bounded local cache (oldest-first eviction). | F7 | Evidence player with a bounded cache | todo |
| FR-M11-13 | SHOULD | Incident history with status filter tabs, search, pull-to-refresh and pagination. | F7 | Incident history: filters, search, refresh, paging | todo |
| FR-M12-01 | MUST | Route each request to one of three skills via intent classification: templated analytics… | F4 | Capability list shown for unrecognised requests | todo |
| FR-M12-02 | MUST | Templated query skill. The model SHALL select one of a fixed set of pre-written… | F4 | Templated-query results rendered as tables | todo |
| FR-M12-03 | MUST | Narration skill. Generate plain-English incident narrative from a bounded structured… | F4 | Narration on incident detail | todo |
| FR-M12-04 | MUST | Shift briefing skill. Generate a scheduled daily briefing summarising overnight incidents… | F4 | Shift-briefing view | todo |
| FR-M12-05 | MUST | Partition behaviour. When the link is unavailable: templated queries SHALL execute and… | F4 | Partitioned mode and expected-duration indicator | todo |
| FR-M12-06 | MUST | Execute all queries through a PostgreSQL role holding GRANT SELECT only, as defence in… | — | no UI surface — backend, done | n/a |
| FR-M12-07 | MUST | Log every request, resolved intent, template identifier, bound parameters, row count and… | — | no UI surface — backend, done | n/a |
| FR-M12-08 | MUST | Enforce a rate limit of 30 requests per hour per user. | F4 | Rate-limit state shown, 30 per hour | todo |
| FR-M12-09 | MUST | Answer in the user's selected language, including Urdu, for all three skills. | F4 | Urdu answers rendered right-to-left in Nastaliq | todo |
| FR-M12-10 | SHOULD | Cite source incident IDs in narration and query responses. | F4 | Cited incident IDs link to the incident | todo |
| FR-M12-11 | SHOULD | Display example query chips on first use. | F4 | Example query chips on first use | todo |
| FR-M12-12 | MUST | Incident specifics SHALL NOT leave the premises by default. Result phrasing, narration and… | F4 | Engine that answered (local or cloud) disclosed | todo |
| FR-M12-13 | MUST | Cloud generation MAY be enabled as an explicit, admin-controlled, off-by-default setting.… | F5 | Cloud-generation setting with plain-language disclosure | todo |
| FR-M12-14 | MUST | Every assistant request SHALL record which engine served it (LOCAL / CLOUD / NONE) in… | — | no UI surface — backend, done | n/a |
| FR-M13-01 | MUST | All /admin/* endpoints SHALL require ADMIN role; non-admin requests receive HTTP 403. | F1 | Admin routes gated in the client; the server enforces | done |
| FR-M13-02 | MUST | Provide CRUD for users (role assignment, lock/unlock, password reset), each write producing… | F5 | Users: create, role, lock and unlock, reset | needs B2 |
| FR-M13-03 | MUST | Provide CRUD for cameras (RTSP URL encrypted at rest, GPS, sub-stream preference… | F5 | Cameras with Test Connection | needs B3 |
| FR-M13-04 | MUST | Provide CRUD for zones — polygon, active schedule, default priority, guard-zone flag — with… | F3 | Zones list and editor | todo |
| FR-M13-05 | MUST | Provide AI pipeline configuration: gatekeeper thresholds, Tier-1 confidence, aggregator K… | F5 | AI pipeline configuration | todo |
| FR-M13-06 | MUST | Provide an Audit Log Browser filterable by date range, action type and actor, with CSV… | F5 | Audit log browser with CSV export | needs B4 |
| FR-M13-07 | MUST | Service supervision SHALL be provided primarily by Docker restart policies and container… | F5 | Service health snapshot | needs B5 |
| FR-M13-08 | MUST | Nightly backup: scheduled pg_dump plus configuration export to the secondary disk, with… | F5 | Backups: newest snapshot age and history | todo |
| FR-M13-08a | MUST | Evidence is included in the backup, or its exclusion is a stated decision. pg_dump… | F5 | Backups view states whether evidence is mirrored | todo |
| FR-M13-09 | MUST | Provide a non-technical status page showing camera count online, detection running, link… | F5 | Plain-language status page for every role | needs B5 |
| FR-M13-10 | MUST | The OpenAPI documentation endpoints (/docs, /redoc) SHALL be disabled or restricted to… | — | no UI surface — backend, done | n/a |
| FR-M13-11 | MUST | Emit structured JSON logs with a correlation_id propagated from frame batch through… | — | no UI surface — backend, done | n/a |
| FR-M13-12 | MUST | Maintain a CI pipeline running tests, lint and type-check on every push, with status… | F1 | Frontend CI: typecheck, lint, tests, API-type drift | done |
| FR-M13-13 | MUST | Provide a one-command bring-up of the full stack with seed data covering all five roles, so… | — | no UI surface — backend, done | n/a |
| FR-M13-14 | SHOULD | Provide manual "restart service" actions with confirmation for each container. | F5 | Restart-service actions with confirmation | needs B10 |
| FR-M13-15 | SHOULD | Integrate the UPS shutdown hook so the host powers down cleanly on sustained power loss… | — | deployment: UPS shutdown hook | n/a |
| NFR-PER-1 | NFR | End-to-end detection latency (frame arrival → operator alert delivery) < 3 s under 8+… | F2 | Alert reaches the queue within budget, measured in Playwright | todo |
| NFR-PER-2 | NFR | The gatekeeper SHALL reduce frames reaching Tier-2 to < 10 % of input under typical… | — | no UI surface — backend | n/a |
| NFR-PER-3 | NFR | YOLOv8n Bouncer 2 SHALL sustain the throughput required by the frame budget in §3.2.1 at… | — | no UI surface — backend | n/a |
| NFR-PER-4 | NFR | ONNX Runtime SHALL achieve a measured speedup over raw PyTorch for Tier-1 and Tier-2; INT8… | — | no UI surface — backend | n/a |
| NFR-PER-5 | NFR | Capacity: 8–12 cameras on the reference mini-PC, with the per-model CPU budget of §3.2.1… | — | no UI surface — backend | n/a |
| NFR-PER-6 | NFR | Operator and Command Dashboards SHALL load within 2 seconds for authenticated users. | F1, F9 | Dashboards load in 2 s; budget set in F1, audited in F9 | in progress |
| NFR-PER-7 | NFR | Mobile FCM push SHALL be delivered within 10 seconds of operator verification (connected… | F7 | Push within 10 s of verification | todo |
| NFR-PER-8 | NFR | Total rolling-buffer memory across all cameras SHALL be bounded and reported at start-up… | — | no UI surface — backend | n/a |
| NFR-ACC-1 | NFR | Event-level weighted-average F1 ≥ 0.70 across the 4 learned classes on the campus… | F6 | Reported on the model-performance screen | needs B9 |
| NFR-ACC-2 | NFR | Per-class P/R/F1 SHALL be reported on all three test sets, transparently, including results… | F6 | Reported on the model-performance screen | needs B9 |
| NFR-ACC-3 | NFR | Person Re-ID SHALL report Rank-1 on MSMT17 and on ≥ 50 site-recorded cross-camera pairs. | F6 | Reported on the model-performance screen | needs B9 |
| NFR-ACC-4 | NFR | Low-light enhancement SHALL improve F1 on genuinely dark real footage by ≥ 40 % versus the… | F6 | Reported on the model-performance screen | needs B9 |
| NFR-ACC-5 | NFR | False-alarm rate ≤ 2 unverified alerts per camera per 8-hour shift on normal footage… | F6 | Reported on the model-performance screen | needs B9 |
| NFR-ACC-6 | NFR | A scene-bias control SHALL be trained and reported for every Tier-1 model version. | F6 | Reported on the model-performance screen | needs B9 |
| NFR-REL-1 | NFR | Stream health SHALL detect a dropped RTSP connection within 30 seconds and notify operators. | F2 | Camera loss shown within 30 s and raised as an incident | todo |
| NFR-REL-2 | NFR | The rolling buffer SHALL be flushed to disk on stream disconnection to preserve evidence. | — | no UI surface — backend | n/a |
| NFR-REL-3 | NFR | Notification tasks SHALL retry 3 times with 10-second back-off. | — | no UI surface — backend | n/a |
| NFR-REL-4 | NFR | If all channels fail after retries, the incident SHALL be flagged NOTIFICATION_FAILED with… | F1 | Persistent NOTIFICATION_FAILED banner | done |
| NFR-REL-5 | NFR | Service supervision SHALL recover crashed containers within 30 seconds via restart policies. | — | no UI surface — backend | n/a |
| NFR-REL-6 | NFR | Nightly backup SHALL run automatically, and the restore procedure SHALL have been executed… | F5 | Backups view shows the newest snapshot | todo |
| NFR-REL-7 | NFR | Detection events SHALL NOT be lost across a consumer restart — the durable stream and… | — | no UI surface — backend | n/a |
| NFR-REL-8 | NFR | Redis SHALL run with AOF persistence enabled, so the outbound notification queue survives… | — | no UI surface — backend | n/a |
| NFR-SEC-1 | NFR | Passwords stored as bcrypt hashes (cost ≥ 12). | — | no UI surface — backend, done | n/a |
| NFR-SEC-2 | NFR | All evidence served via pre-signed URLs (1-hour expiry). No public object-storage URLs. | F2 | Evidence only via pre-signed URLs; expiry handled | todo |
| NFR-SEC-3 | NFR | The assistant SHALL access the database exclusively through parameterised templates… | — | no UI surface — backend, done | n/a |
| NFR-SEC-4 | NFR | JWTs stored in HttpOnly, SameSite=Strict cookies (web) or expo-secure-store (mobile), with… | F1, F7 | Web on HttpOnly cookies with CSRF; mobile on secure-store | in progress |
| NFR-SEC-5 | NFR | Socket.IO connections SHALL be authenticated and room membership role-gated (FR-M01-08).… | F1 | Realtime service authenticated and room-scoped | done |
| NFR-SEC-6 | NFR | Per-IP rate limiting SHALL apply to all authentication endpoints, and an administrator… | F1 | Login messaging for rate limit and lockout | done |
| NFR-SEC-7 | NFR | Inter-service and client traffic over HTTPS / TLS 1.3, using an internal CA on isolated… | — | deployment (O-20c); Secure cookies depend on it | n/a |
| NFR-SEC-8 | NFR | RTSP camera URLs encrypted AES-256 (Fernet) at rest and never logged. | — | no UI surface — backend, done | n/a |
| NFR-SEC-9 | NFR | Re-ID embeddings SHALL contain no facial features. | — | no UI surface — backend, done | n/a |
| NFR-SEC-10 | NFR | Face auto-blur SHALL be applied to all evidence shown or exported, with audit-logged unmask… | F2, F3 | Blurred evidence only; unmask requires a reason | todo |
| NFR-SEC-11 | NFR | Audit-log entries SHALL be append-only (no UPDATE/DELETE grants), retained ≥ 90 days. | — | no UI surface — backend, done | n/a |
| NFR-SEC-12 | NFR | No video, keyframe or evidence file SHALL be transmitted outside the premises by any… | — | no UI surface — backend, done | n/a |
| NFR-SEC-13 | NFR | API documentation endpoints SHALL be gated in production configuration. | — | no UI surface — backend, done | n/a |
| NFR-OBS-1 | NFR | All services SHALL emit structured JSON logs with level, timestamp, service, and… | — | no UI surface — backend, done | n/a |
| NFR-OBS-2 | NFR | A correlation_id SHALL be traceable from the originating frame batch through detection… | — | no UI surface — backend, done | n/a |
| NFR-OBS-3 | NFR | Gatekeeper and pipeline counters SHALL be persisted so pipeline health can be inspected… | — | no UI surface — backend, done | n/a |
| NFR-USA-1 | NFR | New alerts SHALL appear within 5 seconds of triage without page refresh. | F2 | New alerts appear without refresh, within 5 s | todo |
| NFR-USA-2 | NFR | Critical actions SHALL require ≤ 2 clicks from the main view, at symmetric interaction cost… | F2 | At most 2 clicks; verify and dismiss symmetric | todo |
| NFR-USA-3 | NFR | The mobile app SHALL be glanceable: crime type, location and suspect description visible… | F7 | Glanceable incident card on a 5.5-inch screen | todo |
| NFR-USA-4 | NFR | Mobile touch targets ≥ 44 × 44 px with high-contrast text for outdoor readability. | F7 | 44 px touch targets, outdoor contrast | todo |
| NFR-USA-5 | NFR | The mobile app and assistant output SHALL support Urdu with right-to-left layout. Web… | F4, F7 | Urdu right-to-left in assistant output and the mobile app | todo |
| NFR-USA-6 | NFR | Status and priority SHALL NOT be conveyed by colour alone; an icon or text label SHALL… | F0 | Every state colour paired with an icon and label | done |
| NFR-USA-7 | NFR | The operator alert workflow SHALL be operable by keyboard, and modal dialogs SHALL trap… | F2 | Keyboard-operable workflow; focus trap; aria-live | todo |
| NFR-MAI-1 | NFR | All backend endpoints SHALL be documented via FastAPI's auto-generated OpenAPI… | F1 | Generated API types consume the OpenAPI schema | done |
| NFR-MAI-2 | NFR | The detection model SHALL be independently replaceable without modifying pipeline code… | — | no UI surface — backend | n/a |
| NFR-MAI-3 | NFR | Minimum 80 % PyTest coverage across backend and AI worker modules, enforced by CI on every… | — | no UI surface — backend | n/a |
| NFR-MAI-4 | NFR | Frontend tests SHALL cover every alert-action flow (verify, dismiss, undo, missed-detection… | F2 | Tests for verify, dismiss, undo, missed report, dispatch | todo |
| NFR-MAI-5 | NFR | A CI pipeline SHALL run tests, lint and type-check on every push, with status visible in… | F1 | Frontend CI steps | done |
| NFR-MAI-6 | NFR | The full stack SHALL start from a clean checkout with a single command, with seed data… | — | no UI surface — backend | n/a |
| NFR-MAI-7 | NFR | An RTSP simulator SHALL be available as a development fixture so no surface requires… | — | RTSP simulator exists; F2's Playwright journeys use it | n/a |
| NFR-MAI-8 | NFR | A runbook SHALL document restart, restore, camera-health check and log inspection… | — | no UI surface — backend | n/a |
| NFR-POR-1 | NFR | Backend fully containerised (Docker Compose), deployable on any Ubuntu 22.04 host with… | — | no UI surface — backend | n/a |
| NFR-POR-2 | NFR | React dashboards function on Chrome / Firefox / Edge at minimum 1280×720. | F0, F9 | Chrome, Firefox, Edge at 1280×720 and above | in progress |
| NFR-POR-3 | NFR | React Native app targets Android 10+ and iOS 14+. | F7 | Android 10+ and iOS 14+ | todo |
| NFR-SCA-1 | NFR | AI worker pool SHALL support horizontal scaling by adding worker containers without code… | — | no UI surface — backend | n/a |
| NFR-SCA-2 | NFR | Docker Compose deployment SHALL be upgradeable to Kubernetes without architectural change… | — | no UI surface — backend | n/a |
| NFR-SCA-3 | NFR | Stream capacity beyond the measured reference figure SHALL be achieved by adding worker… | — | no UI surface — backend | n/a |
| NFR-PART-1 | NFR | Detection, operator dashboard, command dashboard, mobile app on LAN, and evidence recording… | F1, F3 | No CDN: fonts, icons and map tiles served locally | in progress |
| NFR-PART-2 | NFR | All outbound notifications SHALL persist in a durable queue when the link is down and SHALL… | — | no UI surface — backend | n/a |
| NFR-PART-3 | NFR | A persistent UI banner SHALL indicate the partitioned state on the operator and command… | F1, F7 | Persistent partition banner, web and mobile | in progress |
| NFR-PART-4 | NFR | An audible siren SHALL fire on the Operator Dashboard for HIGH alerts as the redundant… | F2 | Audible siren for HIGH alerts | todo |
| NFR-PART-5 | NFR | The assistant SHALL remain able to execute templated queries and generate briefings while… | F4 | Assistant states its partitioned mode | todo |

---

## 9. Endpoint matrix

Every route in the live OpenAPI schema (paths shown without `/api/v1`). Routes
added by §7 are entered here as they land — the CI check fails until they are.

| Route | Phase | Used by | Status |
|---|---|---|---|
| `GET /.well-known/nigraan.json` | F7 | Mobile LAN discovery | todo |
| `GET /admin/ai-config` | F5 | AI configuration | todo |
| `PATCH /admin/ai-config` | F5 | AI configuration | todo |
| `GET /admin/backups` | F5 | Backups | todo |
| `GET /admin/exports` | F5 | Active-learning exports | todo |
| `GET /analytics/gatekeeper-funnel` | F6 | Model performance: funnel | todo |
| `POST /assistant/ask` | F4 | Assistant panel | todo |
| `GET /assistant/briefing` | F4 | Shift briefing | todo |
| `GET /assistant/capabilities` | F4 | Assistant panel | todo |
| `GET /assistant/narrate/{incident_id}` | F4 | Narration on incident detail | todo |
| `POST /auth/login` | F7 | Mobile sign-in (bearer; the web signs in through `/auth/session`) | todo |
| `POST /auth/logout` | F7 | Mobile sign-out | todo |
| `GET /auth/me` | F7 | Mobile current user after sign-in; the web gets the user from `/auth/session` | todo |
| `POST /auth/refresh` | F7 | Mobile token rotation | todo |
| `DELETE /auth/session` | F1 | Web sign-out | done |
| `GET /auth/session` | F1 | Session restore on load | done |
| `POST /auth/session` | F1 | Web sign-in | done |
| `POST /auth/session/refresh` | F1 | Session renewal ahead of expiry | done |
| `GET /cameras` | F1, F2 | Camera names in the shell's banners; camera grid; command map | in progress |
| `GET /cameras/{camera_id}` | F2 | Focused camera | todo |
| `GET /cameras/{camera_id}/snapshot` | F2, F3 | Camera tile; zone-editor still | todo |
| `GET /coverage/gaps` | F2 | Coverage-gap view | todo |
| `GET /guards/me/duty` | F7 | Mobile duty toggle | todo |
| `POST /guards/me/duty` | F7 | Mobile duty toggle | todo |
| `GET /guards/me/incidents` | F7 | Mobile assignments and history | todo |
| `POST /guards/me/location` | F7 | Mobile GPS reporting | todo |
| `POST /guards/me/panic` | F7 | Mobile panic button | todo |
| `GET /guards/nearest` | F2, F3 | Dispatch pre-selection | todo |
| `GET /guards/on-duty` | F3 | Command-map guard badges | todo |
| `GET /health` | — | Container health check; not a UI concern | n/a |
| `GET /incidents` | F1, F2, F3 | The shell's pending count and banners (B13's filters); alert queue; command map | in progress |
| `POST /incidents` | — | Admin-only manual creation used by probes; not exposed in the UI | n/a |
| `GET /incidents/{incident_id}` | F2 | Incident detail | todo |
| `GET /incidents/{incident_id}/events` | F3 | Response Log tab | todo |
| `GET /incidents/{incident_id}/evidence` | F2 | Evidence panel | todo |
| `POST /incidents/{incident_id}/evidence/unmask` | F3 | Unmask dialog | todo |
| `GET /incidents/{incident_id}/trail` | F3 | Suspect Trail tab | todo |
| `GET /incidents/{incident_id}/trail/candidates` | F3 | Trail subject picker | todo |
| `POST /incidents/{incident_id}/transitions` | F2, F3, F7 | Every incident action | todo |
| `GET /missed-detections` | F2 | Missed-detection reports | todo |
| `POST /missed-detections` | F2 | Missed-detection reporting | todo |
| `GET /missed-detections/{missed_id}` | F2 | Missed-detection report detail | todo |
| `GET /system/status` | F1 | The partition banner on a page that has just loaded; the `system:uplink` event keeps it current (B12) | done |
| `GET /zones` | F3 | Zones list; command map | todo |
| `POST /zones` | F3 | Zone editor | todo |
| `DELETE /zones/{zone_id}` | F3 | Zone editor | todo |
| `GET /zones/{zone_id}` | F3 | Zone editor | todo |
| `PATCH /zones/{zone_id}` | F3 | Zone editor | todo |

---

## 10. Open items this plan closes

- **O-7** — the assistant has no UI → F4.
- **O-17** — backups have no UI → F5.
- ~~**O-19**~~ — tokens in localStorage instead of HttpOnly cookies → B1, **done 2026-10-16**.
- ~~**O-28**~~ — no lock file → B0, **done 2026-10-14**.
- **D38** — the zone editor never opened in a browser → F3.
- **D58** — map search covers only the loaded page → B7 and F3.
- ~~**The SRS conflicts on HIGH's sound**~~ — **decided 2026-10-16.**
  FR-M07-03 gives a HIGH banner "an audible chime"; NFR-PART-4 says "an audible
  siren SHALL fire … for HIGH alerts". The chime plays on arrival, and a HIGH
  still pending after 60 s fires the escalation siren (FR-M06-04), so every
  unanswered HIGH reaches the siren. F2 wires it.

---

## 11. Change log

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
