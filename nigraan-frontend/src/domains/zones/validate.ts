import type { ZoneSchedule } from "@/types";

/**
 * The API's zone rules, restated as reason-or-null — FR-M07-09.
 *
 * **Why mirror server validation at all.** Normally duplicating a validator is
 * how two sides drift apart. Here the cost of *not* doing it is worse: a
 * malformed zone is a steady stream of false intrusions (risk M03-R6), and
 * because Intrusion is a deterministic predicate rather than a model output
 * (BDR-003) there is no confidence score to filter them out afterwards. The
 * server rejects a bad shape with a 422 the operator has to interpret; this
 * turns it into a disabled button and a sentence.
 *
 * The server remains authoritative — nothing here weakens a check, and the
 * corresponding rules live in `app/schemas/zone.py`. If they disagree, that
 * file wins.
 *
 * Its own module rather than living beside the components, because these are
 * pure functions over data and a `.tsx` exporting both a component and a
 * helper breaks fast refresh for the whole file.
 */

export type Point = [number, number];

/** Straight-line distance between two normalised points. Exported because
 *  the canvas uses it to reject a click that would land on the previous
 *  vertex — rule 3 prevented at source rather than reported after. */
export const distance = ([ax, ay]: Point, [bx, by]: Point) => Math.hypot(ax - bx, ay - by);

/**
 * Why this polygon cannot be saved, or `null`.
 *
 * Mirrors `_validate_polygon`: three points minimum, every coordinate inside
 * the frame, no two *consecutive* vertices identical, and no explicit closing
 * vertex — the ring closes on its own, so repeating the first point at the end
 * is itself a degenerate edge.
 */
export function polygonProblem(points: Point[]): string | null {
  if (points.length < 3) return "A zone needs at least three points.";
  if (points.some(([x, y]) => x < 0 || x > 1 || y < 0 || y > 1))
    return "Every point must sit inside the frame.";
  for (let i = 1; i < points.length; i++) {
    if (distance(points[i], points[i - 1]) === 0) return "Two points in a row are identical. Remove one.";
  }
  if (distance(points[0], points[points.length - 1]) === 0)
    return "The shape closes on its own; remove the duplicated last point.";
  return null;
}

/** The backend's anchored `HH:MM` pattern: rejects `9:00` and `24:00` alike. */
export const isClockTime = (value: string) => /^([01]\d|2[0-3]):([0-5]\d)$/.test(value);

/**
 * Why this schedule cannot be saved, or `null`.
 *
 * Mirrors `ZoneSchedule`'s validators. An **empty** schedule is deliberately
 * valid: a zone that is never active is a draft, not an error, and forbidding
 * it would mean an operator could not draw a zone before deciding its hours.
 *
 * A window that **wraps midnight is also valid** and deliberately so —
 * `22:00–06:00` is the overnight shift and the single most likely thing anyone
 * configures. Rejecting it would force two windows and a day offset that the
 * editor would get wrong.
 */
export function scheduleProblem(schedule: ZoneSchedule[]): string | null {
  for (const [i, window] of schedule.entries()) {
    const which = schedule.length > 1 ? ` in window ${i + 1}` : "";
    if (window.days.length === 0) return `Pick at least one day${which}.`;
    if (window.days.some((d) => d < 0 || d > 6)) return `Days must be 0 to 6${which}.`;
    if (!isClockTime(window.start_time) || !isClockTime(window.end_time))
      return `Times must be 24-hour HH:MM${which}.`;
    if (window.start_time === window.end_time)
      return `Start and end are identical${which}, so it covers no time.`;
  }
  return null;
}

/**
 * Does this window run past midnight?
 *
 * String comparison, exactly as the backend's `wraps_midnight` does it — both
 * times are zero-padded 24-hour `HH:MM`, so lexical order is chronological
 * order. Kept here so the editor's wording and the rule engine's behaviour
 * come from one definition.
 */
export const wrapsMidnight = (window: ZoneSchedule) => window.end_time < window.start_time;
