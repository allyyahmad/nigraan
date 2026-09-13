import { describe, expect, it } from "vitest";

import { LEGEND, cameraIcon, guardIcon, incidentIcon, statusMark } from "./markers";

/**
 * The map's encodings — FR-M08-01, task 4.8.
 *
 * **FR-M08-01 asks for pins "colour-coded by status **with a secondary shape or
 * icon encoding**", and that second clause is the one worth testing.** Roughly
 * one man in twelve has some form of red-green colour blindness; this is a
 * night-shift surface where the difference between a verified incident and a
 * dismissed one decides whether anybody is sent. A map that encodes status in
 * hue alone is unreadable to that operator and looks perfect to everyone else,
 * which is exactly the kind of defect no screenshot review catches.
 *
 * So: every status must differ in **glyph** as well as colour, and the map must
 * still be readable with the colour stripped out.
 */

describe("incident status encoding", () => {
  it("gives every status a distinct glyph, not just a distinct colour", () => {
    const glyphs = LEGEND.map((e) => e.glyph);
    expect(new Set(glyphs).size).toBe(LEGEND.length);
  });

  it("gives every status a distinct colour too", () => {
    const colours = LEGEND.map((e) => e.colour);
    expect(new Set(colours).size).toBe(LEGEND.length);
  });

  it("covers every status the incident state machine can reach", () => {
    /** FR-M06-03's machine, plus DISMISSED. A pin with no mark falls back to a
     *  question mark, which on a security map means "we do not know" — fine as
     *  a guard, wrong as the normal case. */
    const reachable = [
      "DETECTED",
      "PENDING_VERIFICATION",
      "VERIFIED",
      "DISPATCHED",
      "ACKNOWLEDGED",
      "ON_SCENE",
      "RESOLVED",
      "DISMISSED",
    ];
    for (const status of reachable) {
      expect(LEGEND.map((e) => e.status)).toContain(status);
    }
  });

  it("falls back rather than throwing on a status it does not know", () => {
    const mark = statusMark("SOMETHING_NEW");
    expect(mark.glyph).toBeTruthy();
    expect(mark.label).toBe("Unknown");
  });

  it("labels each pin for a screen reader", () => {
    /** A div marker is a `<span>`; without an accessible name it is announced
     *  as nothing at all. */
    const html = incidentIcon("VERIFIED").options.html as string;
    expect(html).toContain('role="img"');
    expect(html).toContain('aria-label="Verified"');
  });
});

describe("camera markers", () => {
  it("shows an armed camera differently from an unarmed one", () => {
    /** The honest stand-in for FR-M08-01's zone polygons — those are stored in
     *  normalised *frame* coordinates and have no position on the earth
     *  (drift item D55). Which camera owns an armed zone is true and drawable;
     *  a polygon on the ground would be invented. */
    const armed = cameraIcon(true, true).options.html as string;
    const plain = cameraIcon(true, false).options.html as string;
    expect(armed).not.toBe(plain);
    expect(armed).toContain("armed zone");
  });

  it("shows an offline camera differently from a healthy one", () => {
    const healthy = cameraIcon(true, false).options.html as string;
    const offline = cameraIcon(false, false).options.html as string;
    expect(healthy).not.toBe(offline);
    expect(offline).toContain("offline");
  });
});

describe("guard badges", () => {
  it("draws a stale position differently from a fresh one", () => {
    /**
     * **The property that keeps a badge honest.** The backend refuses to rank a
     * guard by distance from an old fix; a badge that looks equally confident
     * either way undoes that on the one surface where somebody acts on it.
     */
    const fresh = guardIcon(false, true).options.html as string;
    const stale = guardIcon(false, false).options.html as string;
    expect(fresh).not.toBe(stale);
    expect(stale).toContain("dashed");
    expect(stale).toContain("out of date");
  });

  it("distinguishes a guard already on scene", () => {
    const onDuty = guardIcon(false, true).options.html as string;
    const onScene = guardIcon(true, true).options.html as string;
    expect(onDuty).not.toBe(onScene);
    expect(onScene).toContain("on scene");
  });
});

describe("stacked incidents", () => {
  /**
   * **Found by opening the page, not by any test here.** 94 incidents rendered
   * as 94 markers occupying **8 positions** — every incident at a camera
   * stacked exactly on its neighbours — and 0 of the 8 camera markers were
   * visible underneath. The operator saw eight things and there were
   * ninety-four, and the map looked complete.
   */
  it("shows a count when a camera holds more than one incident", () => {
    const html = incidentIcon("VERIFIED", 22).options.html as string;
    expect(html).toContain("22");
    expect(html).toContain("22 incidents");
  });

  it("shows no count for a single incident", () => {
    const html = incidentIcon("VERIFIED", 1).options.html as string;
    expect(html).not.toMatch(/>1</);
    expect(html).toContain('aria-label="Verified"');
  });

  it("caps an absurd count rather than breaking the badge", () => {
    expect(incidentIcon("VERIFIED", 1200).options.html as string).toContain("99+");
  });

  it("lifts the pin clear of the camera beneath it", () => {
    /**
     * A *pixel* anchor, not a coordinate offset. The first attempt nudged the
     * pin ~2 m north, which measured four pixels at street zoom — still
     * covering the camera — and would detach the pin entirely when zoomed out.
     */
    const pin = incidentIcon("VERIFIED");
    const camera = cameraIcon(true, false);
    const pinAnchor = (pin.options.iconAnchor as [number, number])[1];
    const cameraAnchor = (camera.options.iconAnchor as [number, number])[1];
    expect(pinAnchor).toBeGreaterThan(cameraAnchor + 20);
  });
});
