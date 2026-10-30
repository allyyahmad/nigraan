import type { ZoneSchedule } from "@/types";

/** Indexed by `Date.getDay()`, as the API's `days` are. The order is load-bearing; do not sort. */
export const DAY_LABELS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"] as const;

/** "Every day, 22:00 to 06:00" or "Mon, Tue, 08:00 to 17:00"; "Never armed" for none. */
export function scheduleSummary(schedule: ZoneSchedule[]): string {
  if (schedule.length === 0) return "Never armed";
  return schedule
    .map((w) => {
      const days = w.days.length === 7 ? "Every day" : w.days.map((d) => DAY_LABELS[d]).join(", ");
      return `${days}, ${w.start_time} to ${w.end_time}`;
    })
    .join("; ");
}
