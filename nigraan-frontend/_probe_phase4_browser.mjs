/**
 * Phase 4's operator and command screens, driven the way a person drives them.
 *
 * Not a component test: a real browser, against the real API, on the incidents
 * the backend walkthrough just created. Everything the page does wrong in a
 * browser and nowhere else shows up here — a 422 swallowed by a cast, a marker
 * that never mounts, a video element pointed at a URL that 403s.
 *
 * Console errors and failed requests are collected for the whole run and
 * reported at the end, because the interesting ones happen while something
 * still *looks* fine.
 */
import { chromium } from "playwright";

const APP = "http://localhost:5173";
const API = "http://localhost:8000/api/v1";
const PASSWORD = "nigraan-dev-1234";
const SHOTS = "/tmp/phase4-shots";

const fails = [];
const ok = (c, label) => {
  console.log((c ? "  [ok] " : "  [!!] ") + label);
  if (!c) fails.push(label);
};
const note = (t) => console.log("  ... " + t);
const heading = (t) => console.log("\n== " + t + " ==");

const consoleErrors = [];
const badRequests = [];

function watch(page, who) {
  page.on("console", (m) => {
    if (m.type() === "error") consoleErrors.push(`[${who}] ${m.text().slice(0, 220)}`);
  });
  page.on("pageerror", (e) => consoleErrors.push(`[${who}] uncaught: ${e.message.slice(0, 220)}`));
  page.on("response", (r) => {
    const u = r.url();
    if (r.status() >= 400 && !u.includes("/@vite") && !u.includes("favicon")) {
      badRequests.push(`[${who}] ${r.status()} ${r.request().method()} ${u.slice(0, 150)}`);
    }
  });
}

async function login(page, who) {
  await page.goto(`${APP}/login`, { waitUntil: "networkidle" });
  await page.fill("#email", `${who}@nigraan.example`);
  await page.fill("#password", PASSWORD);
  await page.click('button[type="submit"]');
  await page.waitForURL((u) => !u.pathname.includes ("/login"), { timeout: 25000 }).catch(() => {});
}

/** An incident the API will actually serve a clip for. FR-M05-01 cuts evidence
 *  for CRITICAL/HIGH/MEDIUM only, so most of the queue legitimately has none —
 *  clicking rows at random and finding nothing proves nothing. */
async function anIncidentWithAClip() {
  const auth = await fetch(`${API}/auth/login`, {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ email: "operator@nigraan.example", password: PASSWORD }),
  }).then((r) => r.json());
  const h = { Authorization: `Bearer ${auth.access_token}` };
  const page = await fetch(`${API}/incidents?page_size=100`, { headers: h }).then((r) => r.json());
  // The operator's queue is filtered to what still needs verifying, so a
  // DISPATCHED incident with a perfectly good clip never appears in it — which
  // is why targeting one by id kept selecting nothing.
  const queued = page.items.filter((i) => i.status === "PENDING_VERIFICATION");
  for (const incident of [...queued, ...page.items]) {
    const r = await fetch(`${API}/incidents/${incident.incident_id}/evidence`, { headers: h });
    if (!r.ok) continue;
    const body = await r.json();
    if (body.clip_url) return { id: incident.incident_id, status: incident.status, body };
  }
  return null;
}

const run = async () => {
  const browser = await chromium.launch();

  // ── operator ───────────────────────────────────────────────────────────────
  heading("the operator's screen (FR-M07)");
  const opCtx = await browser.newContext({ viewport: { width: 1600, height: 950 } });
  const op = await opCtx.newPage();
  watch(op, "operator");
  await login(op, "operator");
  ok(op.url().includes("/operator"), `landed on ${new URL(op.url()).pathname}`);
  await op.waitForTimeout(4000);
  await op.screenshot({ path: `${SHOTS}/01-operator.png`, fullPage: false });

  // The console opens on the camera grid. The queue and the evidence viewer are
  // sidebar destinations — clicking a crime name on the grid selects a tile,
  // not an incident, which is what made an earlier version of this script
  // report 47 "incident rows" that were camera tiles.
  const bodyText = await op.locator("body").innerText();
  ok(/Camera Grid|Alert Queue/.test(bodyText), "the console shell rendered");
  ok(/\d+ active feeds · \d+ cameras/.test(bodyText),
     (bodyText.match(/\d+ active feeds · \d+ cameras/) || ["feed count missing"])[0]);

  await op.locator("text=Alert Queue").first().click();
  await op.waitForTimeout(3000);
  await op.screenshot({ path: `${SHOTS}/01-queue.png` });
  const queueText = await op.locator("body").innerText();
  ok(/PENDING|VERIFIED|DISPATCHED|CRITICAL|HIGH|MEDIUM/.test(queueText),
     "the queue is showing real incident state, not an empty shell");
  for (const word of ["Fighting", "Robbery", "Intrusion", "Camera offline", "CAMERA_OFFLINE"]) {
    if (queueText.includes(word)) note(`queue shows ${word}`);
  }

  // Walk alerts until one has a clip behind it. Most do not: FR-M05-01 cuts
  // evidence for CRITICAL, HIGH and MEDIUM only, so a queue full of LOW and
  // camera-loss incidents legitimately has nothing to play.
  const alerts = op.locator("text=/Fighting|Robbery|Assault|Shooting|Intrusion/i");
  const n = await alerts.count();
  note(`${n} alerts in the queue`);

  const target = await anIncidentWithAClip();
  ok(target !== null, "the API can serve a clip for at least one queued incident");
  let played = null;
  if (target) {
    note(`driving incident ${target.id.slice(0, 8)} (${target.status})`);
    // The queue is a list of cards, each showing the id's first eight
    // characters — not the table elsewhere on the page, and not the crime name,
    // which matched the already-selected card every time and is why 51 attempts
    // all requested the same incident.
    // Each card carries a "View" button, and that is what routes to the
    // evidence viewer — `EvidencePanel` renders `evidenceAlert ?? pending[0]`,
    // so clicking the card body alone leaves it on whatever was first.
    const short = target.id.slice(0, 8);
    const card = op.locator(`li:has-text("${short}")`).last();
    if (await card.count()) {
      await card.scrollIntoViewIfNeeded().catch(() => {});
      // Scoped to the card: the sidebar has an "Evidence" destination too, and
      // the button on the card is what carries the incident with it.
      const open = card.getByRole("button", { name: /evidence/i }).first();
      ok(await open.count() > 0, "the alert card offers a way into its evidence");
      await open.click({ timeout: 8000 }).catch(() => {});
    } else {
      note(`incident ${short} is not on the visible page of the queue`);
    }
    await op.waitForTimeout(3000);

    const video = op.locator("video").first();
    if (await video.count()) {
      played = await video.evaluate(async (v) => {
        if (v.readyState < 1) {
          await new Promise((r) => {
            v.addEventListener("loadedmetadata", r, { once: true });
            v.addEventListener("error", r, { once: true });
            setTimeout(r, 15000);
          });
        }
        return { src: v.currentSrc || v.src || "", ready: v.readyState, w: v.videoWidth,
                 h: v.videoHeight, dur: v.duration,
                 err: v.error ? v.error.message || String(v.error.code) : null };
      });
      note(`video: ${played.w}x${played.h}, ${Number(played.dur).toFixed(1)}s, ` +
           `readyState ${played.ready}${played.err ? ", error: " + played.err : ""}`);
      try { note(`  signed for host ${new URL(played.src).host}`); } catch {}
    }
  }

  await op.screenshot({ path: `${SHOTS}/02-evidence.png` });
  ok(played !== null && played.src, "the operator's evidence view has a clip loaded");
  if (played) {
    ok(played.src.length > 0, "the player has a source attached");
    ok(!played.err, played.err ? `the browser could not load it: ${played.err}` : "no media error");
    ok(played.w > 0 && played.h > 0, `the clip decodes in the browser (${played.w}x${played.h})`);
    ok(played.dur > 1, `and has real duration (${Number(played.dur).toFixed(1)}s)`);
    ok(!played.src.includes("restricted/"), "pointed at the blurred copy, not the original");
    ok(!played.src.includes("minio:9000"), "signed for an address a browser can resolve (D50)");
    const stills = await op.locator('img[alt="Approach"], img[alt="At onset"], img[alt="Aftermath"]').count();
    note(`${stills} of FR-M05-02's three stills on screen`);
    ok(stills > 0, "the real keyframes are rendered, not six invented ones");
  }

  // ── command ────────────────────────────────────────────────────────────────
  heading("the command map (FR-M08)");
  const cmdCtx = await browser.newContext({ viewport: { width: 1600, height: 950 } });
  const cmd = await cmdCtx.newPage();
  watch(cmd, "command");
  await login(cmd, "command");
  ok(cmd.url().includes("/command"), `landed on ${new URL(cmd.url()).pathname}`);
  await cmd.waitForTimeout(6000);
  await cmd.screenshot({ path: `${SHOTS}/03-command-map.png` });

  const tiles = await cmd.locator("img.leaflet-tile").count();
  const markers = await cmd.locator(".leaflet-marker-icon").count();
  note(`${tiles} map tiles, ${markers} markers`);
  ok(tiles > 0, "the map actually rendered tiles");
  ok(markers > 0, `markers are on it (${markers})`);

  const cameraPins = await cmd.locator(".leaflet-marker-icon").evaluateAll((els) =>
    els.filter((e) => /camera|cam-/i.test(e.outerHTML)).length);
  note(`${cameraPins} of those look like camera pins`);

  // Search — FR-M08-08. Found by its accessible name: it is a plain text input
  // with no `type="search"` and no "search" in its placeholder, so the obvious
  // selectors miss it and the page looks like it has no search at all.
  const search = cmd.getByLabel(/search incidents/i).first();
  ok(await search.count() > 0, "the command page has a search box");
  if (await search.count()) {
    for (const [term, why] of [["gate", "a place"], ["Fighting", "a crime type"], ["critical", "a priority"]]) {
      await search.fill(term);
      await cmd.waitForTimeout(1200);
      const results = await cmd.locator("body").innerText();
      const hit = new RegExp(term, "i").test(results);
      ok(hit, `searching ${why} ("${term}") returns something`);
    }
    // An id prefix, which is the case the module short-circuits for. Resolved
    // in node: a fetch from inside the page hits the Vite dev server, not the
    // API, and comes back as index.html.
    const anyId = target?.id ?? null;
    if (anyId) {
      await search.fill(anyId.slice(0, 8));
      await cmd.waitForTimeout(1200);
      ok((await cmd.locator("body").innerText()).includes(anyId.slice(0, 8)),
         "and an eight-character id prefix finds its incident");
    }
    await cmd.screenshot({ path: `${SHOTS}/04-search.png` });
    await search.fill("");
  }

  await browser.close();

  heading("what the browser reported");
  if (consoleErrors.length === 0) console.log("  no console errors");
  else { console.log(`  ${consoleErrors.length} console error(s):`); consoleErrors.slice(0, 12).forEach((e) => console.log("    " + e)); }
  if (badRequests.length === 0) console.log("  no failed requests");
  else { console.log(`  ${badRequests.length} failed request(s):`); badRequests.slice(0, 15).forEach((e) => console.log("    " + e)); }
  ok(consoleErrors.length === 0, "the pages ran clean");
  ok(badRequests.length === 0, "every request the pages made succeeded");

  console.log("\n" + "=".repeat(60));
  console.log(fails.length ? `FAILED (${fails.length}):\n  - ` + fails.join("\n  - ") : "all checks passed");
  process.exit(fails.length ? 1 : 0);
};

run().catch((e) => { console.error(e); process.exit(1); });
