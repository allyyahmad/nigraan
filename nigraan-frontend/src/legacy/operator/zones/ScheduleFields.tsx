import { Moon, Plus, Trash2 } from "lucide-react";
import { cn } from "@/lib/utils";
import type { ZoneSchedule } from "@/types";
import { wrapsMidnight } from "@/domains/zones/validate";

/**
 * Active-hours editor — FR-M07-09, FR-M03-08.
 *
 * Two things about this schema are easy to get wrong and expensive when wrong,
 * so both are stated on the surface rather than left in a docstring:
 *
 * **`days` is `0 = Sunday`**, matching `Date.getDay()`. The backend converts
 * Python's `weekday()` specifically so the two agree; the labels below are
 * indexed in that order and must stay that way.
 *
 * **`days` is the day the window *starts*.** A `22:00–06:00` window listed for
 * Monday is armed from Monday 22:00 until Tuesday 06:00 — it is *not* armed on
 * Tuesday evening. That is the overnight shift, the single most likely thing
 * anyone configures, and the other reading arms the wrong night. The component
 * says so, in words, whenever a window wraps.
 *
 * An **empty schedule means never active**. That is a legitimate state — a
 * zone drawn but not yet armed — and it is also the state an operator lands in
 * by accident, so it is labelled rather than silently equivalent to "always".
 */

/** Indexed by `Date.getDay()`. Order is load-bearing; do not sort. */
const DAY_LABELS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"] as const;

const WEEKNIGHTS = [0, 1, 2, 3, 4] as const; // Sun–Thu evenings: the working week's nights
const WEEKEND = [5, 6] as const; // Fri, Sat

interface Props {
  schedule: ZoneSchedule[];
  onChange: (schedule: ZoneSchedule[]) => void;
}

export const ScheduleFields = ({ schedule, onChange }: Props) => {
  const update = (index: number, patch: Partial<ZoneSchedule>) =>
    onChange(schedule.map((w, i) => (i === index ? { ...w, ...patch } : w)));

  const toggleDay = (index: number, day: number) => {
    const days = schedule[index].days.includes(day)
      ? schedule[index].days.filter((d) => d !== day)
      : [...schedule[index].days, day].sort((a, b) => a - b);
    update(index, { days });
  };

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between">
        <label className="text-xs font-semibold">Active hours</label>
        <button
          type="button"
          onClick={() =>
            onChange([
              ...schedule,
              { days: [...WEEKNIGHTS, ...WEEKEND], start_time: "22:00", end_time: "06:00" },
            ])
          }
          className="inline-flex items-center gap-1 rounded-sm border border-border px-2 py-1 text-[11px] hover:bg-surface-muted"
        >
          <Plus className="h-3 w-3" /> Add window
        </button>
      </div>

      {schedule.length === 0 && (
        <p className="rounded-sm border border-dashed border-warning/50 bg-warning/5 px-3 py-2 text-[11px] text-warning">
          <strong>No windows: this zone is never active.</strong> It will be saved and will raise nothing
          until you add one. That is a valid way to draw a zone before arming it.
        </p>
      )}

      {schedule.map((window, i) => {
        const wraps = wrapsMidnight(window);
        const sameTime = window.end_time === window.start_time;

        return (
          <div key={i} className="space-y-2 rounded-sm border border-border bg-surface-muted p-2">
            <div className="flex flex-wrap gap-1">
              {DAY_LABELS.map((label, day) => (
                <button
                  key={day}
                  type="button"
                  onClick={() => toggleDay(i, day)}
                  aria-pressed={window.days.includes(day)}
                  className={cn(
                    "w-10 rounded-sm border px-1 py-1 font-mono text-[10px] font-bold",
                    window.days.includes(day)
                      ? "border-primary bg-primary/15 text-primary"
                      : "border-border text-muted-foreground hover:bg-surface",
                  )}
                >
                  {label}
                </button>
              ))}
            </div>

            <div className="flex items-center gap-2">
              <input
                type="time"
                value={window.start_time}
                onChange={(e) => update(i, { start_time: e.target.value })}
                className="rounded-sm border border-border bg-surface px-2 py-1 font-mono text-xs"
                aria-label="Window start"
              />
              <span className="text-xs text-muted-foreground">to</span>
              <input
                type="time"
                value={window.end_time}
                onChange={(e) => update(i, { end_time: e.target.value })}
                className="rounded-sm border border-border bg-surface px-2 py-1 font-mono text-xs"
                aria-label="Window end"
              />
              <button
                type="button"
                onClick={() => onChange(schedule.filter((_, at) => at !== i))}
                className="ml-auto rounded-sm border border-border p-1 text-muted-foreground hover:bg-surface hover:text-destructive"
                aria-label="Remove this window"
              >
                <Trash2 className="h-3 w-3" />
              </button>
            </div>

            {window.days.length === 0 && (
              <p className="text-[11px] text-warning">Pick at least one day, or this window is ignored.</p>
            )}

            {sameTime && (
              <p className="text-[11px] text-destructive">
                Start and end are the same, so this window covers no time at all. For "all day", use 00:00 to
                23:59.
              </p>
            )}

            {/* The whole reason this component has prose in it. */}
            {wraps && window.days.length > 0 && (
              <p className="flex items-start gap-1.5 text-[11px] text-muted-foreground">
                <Moon className="mt-0.5 h-3 w-3 shrink-0" />
                <span>
                  Runs past midnight. Armed from{" "}
                  <strong>
                    {window.days.map((d) => DAY_LABELS[d]).join(", ")} {window.start_time}
                  </strong>{" "}
                  until{" "}
                  <strong>
                    {window.days.map((d) => DAY_LABELS[nextDay(d)]).join(", ")} {window.end_time}
                  </strong>
                  . The days you pick are the <em>evenings</em> it starts on.
                </span>
              </p>
            )}
          </div>
        );
      })}
    </div>
  );
};

const nextDay = (day: number) => (day + 1) % 7;
