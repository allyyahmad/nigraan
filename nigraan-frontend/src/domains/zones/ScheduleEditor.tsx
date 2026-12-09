import { Moon, Plus, Trash2 } from "lucide-react";

import { Button, FIELD, cx } from "@/design-system";
import type { ZoneSchedule } from "@/types";

import { DAY_LABELS } from "./schedule";
import { wrapsMidnight } from "./validate";

/**
 * When a zone is armed (F2, scene 5; FR-M07-09, FR-M03-08). Rebuilt from the
 * legacy editor, keeping the two things it said in words because getting them
 * wrong arms the wrong night:
 *
 * - **`days` is `0 = Sunday`**, as `Date.getDay()`; the labels are in that order.
 * - **`days` are the days a window starts.** `22:00 to 06:00` on Monday is
 *   armed from Monday night until Tuesday morning, and the editor says so
 *   whenever a window runs past midnight.
 *
 * No windows at all means never armed: a valid draft, labelled as such.
 */

const EVERY_DAY = [0, 1, 2, 3, 4, 5, 6];

export function ScheduleEditor({
  schedule,
  onChange,
}: {
  schedule: ZoneSchedule[];
  onChange: (schedule: ZoneSchedule[]) => void;
}) {
  const update = (index: number, patch: Partial<ZoneSchedule>) =>
    onChange(schedule.map((w, i) => (i === index ? { ...w, ...patch } : w)));
  const toggleDay = (index: number, day: number) => {
    const days = schedule[index].days.includes(day)
      ? schedule[index].days.filter((d) => d !== day)
      : [...schedule[index].days, day].sort((a, b) => a - b);
    update(index, { days });
  };

  return (
    <fieldset className="space-y-2">
      <div className="flex items-center justify-between">
        <legend className="text-label font-medium">Armed</legend>
        <Button
          size="sm"
          icon={<Plus aria-hidden className="size-3.5" />}
          onClick={() => onChange([...schedule, { days: EVERY_DAY, start_time: "22:00", end_time: "06:00" }])}
        >
          Add hours
        </Button>
      </div>

      {schedule.length === 0 && (
        <p className="rounded-soft bg-sev-medium/10 px-3 py-2 text-caption ring-1 ring-inset ring-sev-medium/40">
          <strong>Never armed.</strong> The zone is saved but raises nothing until it has hours, which is a
          fine way to draw it first and arm it later.
        </p>
      )}

      {schedule.map((window, i) => {
        const wraps = wrapsMidnight(window);
        return (
          <div key={i} className="space-y-2 rounded-soft bg-panel p-3 ring-1 ring-inset ring-line">
            <div className="flex flex-wrap gap-1" role="group" aria-label={`Days for hours ${i + 1}`}>
              {DAY_LABELS.map((label, day) => (
                <button
                  key={day}
                  type="button"
                  onClick={() => toggleDay(i, day)}
                  aria-pressed={window.days.includes(day)}
                  className={cx(
                    "h-8 w-11 rounded-tight text-caption font-medium ring-1 ring-inset focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus",
                    window.days.includes(day)
                      ? "bg-action/15 text-ink ring-2 ring-action"
                      : "text-ink-muted ring-line-strong hover:text-ink",
                  )}
                >
                  {label}
                </button>
              ))}
            </div>
            <div className="flex items-center gap-2">
              <input
                type="time"
                aria-label={`Hours ${i + 1} start`}
                value={window.start_time}
                onChange={(e) => update(i, { start_time: e.target.value })}
                className={cx(FIELD, "w-[120px] font-data")}
              />
              <span className="text-label text-ink-muted">to</span>
              <input
                type="time"
                aria-label={`Hours ${i + 1} end`}
                value={window.end_time}
                onChange={(e) => update(i, { end_time: e.target.value })}
                className={cx(FIELD, "w-[120px] font-data")}
              />
              <Button
                size="sm"
                variant="quiet"
                className="ml-auto"
                aria-label={`Remove hours ${i + 1}`}
                icon={<Trash2 aria-hidden className="size-4" />}
                onClick={() => onChange(schedule.filter((_, at) => at !== i))}
              />
            </div>
            {window.days.length === 0 && (
              <p className="text-caption text-sev-high">Pick at least one day, or these hours are ignored.</p>
            )}
            {window.start_time === window.end_time && (
              <p className="text-caption text-sev-high">
                Start and end are the same, so these hours cover no time. For all day, use 00:00 to 23:59.
              </p>
            )}
            {wraps && window.days.length > 0 && (
              <p className="flex items-start gap-1.5 text-caption text-ink-muted">
                <Moon aria-hidden className="mt-0.5 size-3.5 shrink-0" />
                <span>
                  Runs past midnight: armed from the evening of each day picked until {window.end_time} the
                  next morning.
                </span>
              </p>
            )}
          </div>
        );
      })}
    </fieldset>
  );
}
