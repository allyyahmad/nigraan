import { describe, expect, it } from "vitest";
import type { ZoneSchedule } from "@/types";
import { polygonProblem, scheduleProblem, wrapsMidnight } from "./validate";

/**
 * The zone editor's pre-flight checks — FR-M07-09, task 3.6.
 *
 * **These mirror server-side validators, and a mirror that silently permits
 * more than the original is worse than no mirror at all**: the operator gets a
 * 422 they cannot interpret, having been told the shape was fine. So every test
 * here is anchored to a specific rule in `app/schemas/zone.py`, and the
 * `wraps_midnight` behaviour is anchored to `ScheduleMatcher`.
 *
 * The stakes are why this is checked twice. A malformed zone is a steady stream
 * of false intrusions (risk M03-R6), and because Intrusion is a deterministic
 * predicate rather than a model output (BDR-003) there is no confidence score
 * to filter them out afterwards. A bad zone is bad alerts until somebody edits
 * it.
 */

const SQUARE: [number, number][] = [
  [0.25, 0.25],
  [0.75, 0.25],
  [0.75, 0.75],
  [0.25, 0.75],
];

const always = (over: Partial<ZoneSchedule> = {}): ZoneSchedule => ({
  days: [0, 1, 2, 3, 4, 5, 6],
  start_time: "00:00",
  end_time: "23:59",
  ...over,
});

describe("polygonProblem", () => {
  it("accepts a well-formed square", () => {
    expect(polygonProblem(SQUARE)).toBeNull();
  });

  it("rejects fewer than three points", () => {
    // `Field(min_length=3)`: three is the minimum that encloses any area.
    expect(polygonProblem([])).toMatch(/three points/);
    expect(
      polygonProblem([
        [0.1, 0.1],
        [0.2, 0.2],
      ]),
    ).toMatch(/three points/);
  });

  it("accepts exactly three points", () => {
    expect(
      polygonProblem([
        [0.1, 0.1],
        [0.9, 0.1],
        [0.5, 0.9],
      ]),
    ).toBeNull();
  });

  it("rejects coordinates outside the frame", () => {
    // Outside [0,1] places part of the zone where no pixel exists — accepted
    // silently by a naive implementation, then never matched.
    expect(polygonProblem([[1.2, 0.5], ...SQUARE.slice(1)])).toMatch(/inside the frame/);
    expect(polygonProblem([[-0.1, 0.5], ...SQUARE.slice(1)])).toMatch(/inside the frame/);
    expect(polygonProblem([[0.5, 1.000001], ...SQUARE.slice(1)])).toMatch(/inside the frame/);
  });

  it("accepts the frame's exact edges", () => {
    // Inclusive at both ends, matching `0.0 <= x <= 1.0`. A zone covering the
    // whole frame is legitimate — an entire restricted courtyard.
    expect(
      polygonProblem([
        [0, 0],
        [1, 0],
        [1, 1],
        [0, 1],
      ]),
    ).toBeNull();
  });

  it("rejects two identical points in a row", () => {
    // Duplicate consecutive vertices give Shapely a degenerate ring.
    expect(
      polygonProblem([
        [0.2, 0.2],
        [0.2, 0.2],
        [0.8, 0.8],
      ]),
    ).toMatch(/identical/);
  });

  it("allows a repeat that is not consecutive", () => {
    /**
     * **The rule is about *consecutive* vertices, not uniqueness.** A
     * figure-eight revisits a point and is a legal ring; rejecting all repeats
     * would refuse shapes the server accepts, which is the failure direction
     * that makes a mirror actively harmful.
     */
    expect(
      polygonProblem([
        [0.2, 0.2],
        [0.8, 0.2],
        [0.2, 0.2],
        [0.8, 0.8],
      ]),
    ).toBeNull();
  });

  it("rejects an explicit closing vertex", () => {
    // The ring closes implicitly, so repeating the first point at the end is
    // itself a degenerate edge.
    expect(polygonProblem([...SQUARE, SQUARE[0]])).toMatch(/closes on its own/);
  });
});

describe("scheduleProblem", () => {
  it("accepts an always-on window", () => {
    expect(scheduleProblem([always()])).toBeNull();
  });

  it("accepts an empty schedule", () => {
    /**
     * **Deliberately valid.** An empty schedule means "never active", which is
     * a zone drawn but not yet armed. Forbidding it would stop an operator
     * sketching a zone before deciding its hours — and the editor labels the
     * state rather than letting it read as "always".
     */
    expect(scheduleProblem([])).toBeNull();
  });

  it("accepts a window that wraps midnight", () => {
    /**
     * The overnight shift, and the single most likely thing anyone configures.
     * `end_time < start_time` is explicitly *not* an error: rejecting it would
     * force two windows and a day offset the editor would get wrong.
     */
    expect(scheduleProblem([always({ start_time: "22:00", end_time: "06:00" })])).toBeNull();
  });

  it("rejects a window with no days", () => {
    expect(scheduleProblem([always({ days: [] })])).toMatch(/at least one day/);
  });

  it("rejects days outside 0-6", () => {
    expect(scheduleProblem([always({ days: [7] })])).toMatch(/0 to 6/);
    expect(scheduleProblem([always({ days: [-1] })])).toMatch(/0 to 6/);
  });

  it("rejects times that are not 24-hour HH:MM", () => {
    // The backend pattern is anchored, so both of these fail there too.
    expect(scheduleProblem([always({ start_time: "9:00" })])).toMatch(/HH:MM/);
    expect(scheduleProblem([always({ end_time: "24:00" })])).toMatch(/HH:MM/);
    expect(scheduleProblem([always({ end_time: "22:60" })])).toMatch(/HH:MM/);
  });

  it("rejects a window covering no time", () => {
    // Identical start and end is not "all day" — it is zero minutes, and it
    // looks armed in the list while raising nothing.
    expect(scheduleProblem([always({ start_time: "08:00", end_time: "08:00" })])).toMatch(/covers no time/);
  });

  it("names which window is wrong when there are several", () => {
    const problem = scheduleProblem([always(), always({ days: [] })]);
    expect(problem).toMatch(/window 2/);
  });

  it("checks every window, not just the first", () => {
    expect(scheduleProblem([always(), always(), always({ start_time: "bad" })])).not.toBeNull();
  });
});

describe("wrapsMidnight", () => {
  it("is true only when the end is earlier than the start", () => {
    expect(wrapsMidnight(always({ start_time: "22:00", end_time: "06:00" }))).toBe(true);
    expect(wrapsMidnight(always({ start_time: "06:00", end_time: "22:00" }))).toBe(false);
    expect(wrapsMidnight(always({ start_time: "00:00", end_time: "23:59" }))).toBe(false);
  });

  it("compares as strings, which is what makes it agree with the backend", () => {
    /**
     * Both times are zero-padded 24-hour `HH:MM`, so lexical order *is*
     * chronological order — and the backend's `wraps_midnight` does exactly
     * this comparison. Parsing to minutes here would be equivalent today and
     * a second definition to keep in step forever.
     */
    expect(wrapsMidnight(always({ start_time: "09:00", end_time: "10:00" }))).toBe(false);
    expect(wrapsMidnight(always({ start_time: "10:00", end_time: "09:00" }))).toBe(true);
  });
});
