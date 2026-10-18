// The command map's own tiles (F3, scene 4): the estate's few square kilometres
// of OpenStreetMap vector tiles, read out of a Protomaps planet build by range
// requests and saved as plain files the console serves itself, so the map draws
// with the internet link down and no outside tile server ever learns where the
// estate is or when it is being watched.
//
//   node scripts/fetch-estate-tiles.mjs [build] [south,west,north,east]
//
// Run once when the estate changes; the tiles are committed. The build defaults
// to the one this was made from; the bounding box to the seeded estate's
// cameras with a margin. Map data © OpenStreetMap contributors (ODbL), built by
// Protomaps.
import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import { PMTiles } from "pmtiles";

const BUILD = process.argv[2] ?? "https://build.protomaps.com/20261017.pmtiles";
const [south, west, north, east] = (process.argv[3] ?? "33.6760,73.0380,33.6920,73.0580").split(",").map(Number);
const ZOOMS = [10, 11, 12, 13, 14, 15];
const OUT = join(dirname(fileURLToPath(import.meta.url)), "..", "public", "tiles", "estate");

function tileX(lng, z) {
  return Math.floor(((lng + 180) / 360) * 2 ** z);
}
function tileY(lat, z) {
  const r = (lat * Math.PI) / 180;
  return Math.floor(((1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2) * 2 ** z);
}

const archive = new PMTiles(BUILD);
let count = 0;
let bytes = 0;
for (const z of ZOOMS) {
  for (let x = tileX(west, z); x <= tileX(east, z); x++) {
    for (let y = tileY(north, z); y <= tileY(south, z); y++) {
      const tile = await archive.getZxy(z, x, y);
      if (!tile?.data) continue;
      const file = join(OUT, String(z), String(x), `${y}.mvt`);
      mkdirSync(dirname(file), { recursive: true });
      writeFileSync(file, Buffer.from(tile.data));
      count += 1;
      bytes += tile.data.byteLength;
    }
  }
}
writeFileSync(
  join(OUT, "README.txt"),
  `Vector tiles for the command map, zooms ${ZOOMS[0]} to ${ZOOMS.at(-1)}, bbox ${south},${west},${north},${east}.\n` +
    `From ${BUILD} by scripts/fetch-estate-tiles.mjs.\nMap data (c) OpenStreetMap contributors, ODbL; tiles by Protomaps.\n`,
);
console.log(`${count} tiles, ${(bytes / 1024).toFixed(0)} KB, in ${OUT}`);
