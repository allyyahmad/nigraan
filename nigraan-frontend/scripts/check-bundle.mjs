/**
 * The load budget (NFR-PER-6: dashboards load within 2 s; the budget is set in
 * F1 and audited in F9).
 *
 *   pnpm build && pnpm budget
 *
 * Sums the gzipped size of everything the browser must download before the
 * first screen can render: the entry chunk and every chunk it imports
 * statically. Chunks loaded on demand (each screen, since F1's code split) are
 * listed but not counted, because nobody waits for them until they open that
 * screen. Fails when the total exceeds `bundle-budget.json`.
 *
 * Set at F1: before the split the app was one 444 KB (gzip) file; after it the
 * entry measured 182 KB, and the budget allows 10% growth over that. Raising it
 * is a decision to record, not a number to bump.
 */

import { readFileSync } from "node:fs";
import { join } from "node:path";
import { gzipSync } from "node:zlib";

const dist = process.argv[2] ?? "dist";
const manifest = JSON.parse(readFileSync(join(dist, ".vite", "manifest.json"), "utf8"));
const budget = JSON.parse(readFileSync("bundle-budget.json", "utf8"));

const gzipKb = (file) => gzipSync(readFileSync(join(dist, file))).length / 1024;

const entryKey = Object.keys(manifest).find((k) => manifest[k].isEntry);
if (!entryKey) throw new Error("no entry chunk in the manifest; was the build run with build.manifest?");

const initial = new Set();
(function walk(key) {
  if (initial.has(key)) return;
  initial.add(key);
  for (const next of manifest[key].imports ?? []) walk(next);
})(entryKey);

let total = 0;
for (const key of initial) {
  const size = gzipKb(manifest[key].file);
  total += size;
  console.log(`  initial   ${size.toFixed(1).padStart(7)} KB  ${manifest[key].file}`);
}
for (const [key, chunk] of Object.entries(manifest)) {
  if (initial.has(key) || !chunk.file.endsWith(".js")) continue;
  console.log(`  on demand ${gzipKb(chunk.file).toFixed(1).padStart(7)} KB  ${chunk.file}`);
}

const limit = budget.entryGzipKb;
console.log(`\ninitial download ${total.toFixed(1)} KB gzip, budget ${limit} KB`);
if (total > limit) {
  console.error(`over budget by ${(total - limit).toFixed(1)} KB: split it, or record why the budget rises`);
  process.exit(1);
}
