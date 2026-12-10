import type { IncidentEvent } from "@/types";

/**
 * How long each phase of the response took — FR-M08-05's Response Log.
 *
 * **The durations are the point, not the timestamps.** A list of times tells a
 * reviewer when things happened; what a post-incident review asks is *where did
 * the minutes go* — detection to verification, verification to dispatch,
 * dispatch to a guard on scene. Those are the numbers SC-1's alert-latency
 * claim and FR-M06-04's escalation timers are ultimately judged on.
 *
 * Pure and separate from the component so it can be tested without rendering,
 * because interval arithmetic over an event log has three classic ways to be
 * wrong and none of them throws: reading the *last* occurrence of a status
 * instead of the first, counting a phase that never happened as zero, and
 * assuming the log arrives in order.
 */

export interface Phase {
  label: string;
  seconds: number;
  human: string;
}

/** The transitions worth measuring, in the order a response moves through. */
const SEGMENTS: { label: string; from: string; to: string }[] = [
  { label: "Detected → verified", from: "PENDING_VERIFICATION", to: "VERIFIED" },
  { label: "Verified → dispatched", from: "VERIFIED", to: "DISPATCHED" },
  { label: "Dispatched → acknowledged", from: "DISPATCHED", to: "ACKNOWLEDGED" },
  { label: "Acknowledged → on scene", from: "ACKNOWLEDGED", to: "ON_SCENE" },
  { label: "On scene → resolved", from: "ON_SCENE", to: "RESOLVED" },
];

export function humanDuration(seconds: number): string {
  if (seconds < 1) return "<1s";
  if (seconds < 60) return `${Math.round(seconds)}s`;
  const mins = Math.floor(seconds / 60);
  const rest = Math.round(seconds % 60);
  if (mins < 60) return rest === 0 ? `${mins}m` : `${mins}m ${rest}s`;
  const hours = Math.floor(mins / 60);
  return `${hours}h ${mins % 60}m`;
}

/**
 * When the incident *first* reached each status.
 *
 * **First, not last.** `DISMISSED → PENDING_VERIFICATION` is a legal reopen
 * within 24 hours (FR-M06-13), so a status can be entered twice; measuring from
 * the later one would report a response that looks minutes faster than it was.
 */
export function firstEntry(events: IncidentEvent[]): Map<string, number> {
  const when = new Map<string, number>();
  // Sorted rather than trusted: the log is returned newest-first by some
  // callers and oldest-first by others, and interval arithmetic over a
  // reversed list silently produces negative durations.
  const ordered = [...events].sort((a, b) => a.ts.localeCompare(b.ts));
  for (const event of ordered) {
    if (event.new_status && !when.has(event.new_status)) {
      when.set(event.new_status, new Date(event.ts).getTime());
    }
  }
  return when;
}

export function phaseDurations(events: IncidentEvent[]): Phase[] {
  const when = firstEntry(events);
  const out: Phase[] = [];

  for (const segment of SEGMENTS) {
    const start = when.get(segment.from);
    const end = when.get(segment.to);
    // A phase the incident never entered is **omitted, not zero**. A dismissed
    // incident never reaches `ON_SCENE`, and a row reading "on scene → resolved:
    // 0s" would read as an instant response rather than as one that never
    // happened.
    if (start === undefined || end === undefined || end < start) continue;
    const seconds = (end - start) / 1000;
    out.push({ label: segment.label, seconds, human: humanDuration(seconds) });
  }

  return out;
}

/** Total time from the first recorded event to the last, or `null` if there is
 *  only one — a single event spans nothing, and reporting "0s" implies it did. */
export function totalElapsed(events: IncidentEvent[]): Phase | null {
  if (events.length < 2) return null;
  const times = events.map((e) => new Date(e.ts).getTime()).sort((a, b) => a - b);
  const seconds = (times[times.length - 1] - times[0]) / 1000;
  return { label: "Total", seconds, human: humanDuration(seconds) };
}

/** What each recorded step was, in words (the response log and the summary). */
const STEP_WORDS: Record<string, string> = {
  QUEUED: "Raised for a decision",
  AUTO_PENDING: "Raised for a decision",
  AUTO_VERIFIED: "Verified automatically, as a critical",
  VERIFIED: "Verified",
  DISPATCHED: "Guard dispatched",
  AUTO_DISPATCHED: "Nearest guard dispatched automatically",
  AUTO_DISPATCH_FAILED: "No guard free to dispatch automatically",
  ACKNOWLEDGED: "Guard accepted and is on the way",
  ON_SCENE: "Guard arrived on scene",
  RESOLVED: "Resolved",
  DISMISSED: "Dismissed",
  TIMEOUT_ESCALATED: "Unattended for over a minute; security command told",
  DISPATCH_TIMEOUT_ESCALATED: "No answer from the guard; escalated",
  ASSIGNMENT_REJECTED: "Guard could not go",
  INCIDENT_REOPENED: "Reopened",
  CORROBORATED: "Another source saw it too",
  WEAPON_SIGNAL: "A weapon was seen",
};

const ACTOR_WORDS: Record<string, string> = {
  SYSTEM: "the system",
  OPERATOR: "the operator",
  SECURITY_COMMAND: "security command",
  FIELD_GUARD: "the guard",
  ADMIN: "an administrator",
  SOCIETY_MANAGER: "the society manager",
};

export function stepWords(event: IncidentEvent): string {
  const known = STEP_WORDS[event.event_type];
  if (known) return known;
  const to = event.new_status.replaceAll("_", " ").toLowerCase();
  return event.prev_status ? `${event.prev_status.replaceAll("_", " ").toLowerCase()} to ${to}` : to;
}

export function actorWords(event: IncidentEvent): string {
  return ACTOR_WORDS[event.actor_role] ?? event.actor_role.replaceAll("_", " ").toLowerCase();
}
