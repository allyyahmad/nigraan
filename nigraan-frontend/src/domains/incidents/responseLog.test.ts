import { describe, expect, it } from "vitest";

import type { IncidentEvent } from "@/types";
import { humanDuration, phaseDurations, totalElapsed } from "./responseLog";

/**
 * Phase durations — FR-M08-05's Response Log, task 4.8.
 *
 * **Interval arithmetic over an event log has three classic ways to be wrong,
 * and not one of them throws.** Each has its own test here:
 *
 * - reading the *last* entry into a status instead of the first, which matters
 *   because `DISMISSED → PENDING_VERIFICATION` is a legal reopen (FR-M06-13);
 * - reporting a phase that never happened as `0s`, which reads as an instant
 *   response rather than one that never occurred;
 * - assuming the log arrives in order, which silently yields negative durations.
 */

let seq = 0;
const at = (iso: string, status: string, prev?: string): IncidentEvent =>
  ({
    event_id: `e${seq++}`,
    ts: iso,
    event_type: "TRANSITION",
    new_status: status,
    prev_status: prev ?? null,
  }) as unknown as IncidentEvent;

describe("phase durations", () => {
  it("measures each segment the incident actually moved through", () => {
    const phases = phaseDurations([
      at("2026-09-14T22:00:00Z", "PENDING_VERIFICATION"),
      at("2026-09-14T22:00:30Z", "VERIFIED"),
      at("2026-09-14T22:02:30Z", "DISPATCHED"),
    ]);

    expect(phases.map((p) => p.label)).toEqual(["Detected → verified", "Verified → dispatched"]);
    expect(phases[0].seconds).toBe(30);
    expect(phases[1].seconds).toBe(120);
  });

  it("omits a phase the incident never entered rather than calling it zero", () => {
    /** A dismissed incident never reaches ON_SCENE. "on scene → resolved: 0s"
     *  would read as an instant response instead of one that never happened. */
    const phases = phaseDurations([
      at("2026-09-14T22:00:00Z", "PENDING_VERIFICATION"),
      at("2026-09-14T22:00:10Z", "DISMISSED"),
    ]);
    expect(phases).toEqual([]);
  });

  it("measures from the first entry into a status, not the last", () => {
    /** **FR-M06-13 makes a reopen legal within 24 hours**, so a status can be
     *  entered twice. Measuring from the second makes the response look
     *  minutes faster than it was — flattering, and false. */
    const phases = phaseDurations([
      at("2026-09-14T22:00:00Z", "PENDING_VERIFICATION"),
      at("2026-09-14T22:05:00Z", "DISMISSED"),
      at("2026-09-14T22:10:00Z", "PENDING_VERIFICATION"),
      at("2026-09-14T22:11:00Z", "VERIFIED"),
    ]);
    // 11 minutes from the *first* detection, not 1 minute from the reopen.
    expect(phases[0].seconds).toBe(660);
  });

  it("does not depend on the order the log arrives in", () => {
    const forwards = phaseDurations([
      at("2026-09-14T22:00:00Z", "PENDING_VERIFICATION"),
      at("2026-09-14T22:00:45Z", "VERIFIED"),
    ]);
    const backwards = phaseDurations([
      at("2026-09-14T22:00:45Z", "VERIFIED"),
      at("2026-09-14T22:00:00Z", "PENDING_VERIFICATION"),
    ]);
    expect(backwards).toEqual(forwards);
    expect(backwards[0].seconds).toBe(45);
  });

  it("never reports a negative duration", () => {
    for (const phase of phaseDurations([
      at("2026-09-14T22:05:00Z", "PENDING_VERIFICATION"),
      at("2026-09-14T22:00:00Z", "VERIFIED"),
    ])) {
      expect(phase.seconds).toBeGreaterThanOrEqual(0);
    }
  });

  it("handles an empty log", () => {
    expect(phaseDurations([])).toEqual([]);
  });
});

describe("total elapsed", () => {
  it("spans the first event to the last", () => {
    const total = totalElapsed([
      at("2026-09-14T22:00:00Z", "PENDING_VERIFICATION"),
      at("2026-09-14T22:03:00Z", "VERIFIED"),
    ]);
    expect(total?.seconds).toBe(180);
  });

  it("is null for a single event, because one event spans nothing", () => {
    expect(totalElapsed([at("2026-09-14T22:00:00Z", "PENDING_VERIFICATION")])).toBeNull();
  });
});

describe("human duration", () => {
  it("reads naturally at every scale an incident reaches", () => {
    expect(humanDuration(0.4)).toBe("<1s");
    expect(humanDuration(45)).toBe("45s");
    expect(humanDuration(60)).toBe("1m");
    expect(humanDuration(95)).toBe("1m 35s");
    expect(humanDuration(3900)).toBe("1h 5m");
  });
});
