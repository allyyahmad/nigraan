import type { KeyboardEvent } from "react";

import { cx } from "../cx";
import { CLASS_LABEL, INCIDENT_FLAGS, elapsed, sourceLabel, type Incident } from "../incident-format";
import { SeverityBadge } from "./SeverityBadge";

const STATUS_LABEL: Partial<Record<Incident["status"], string>> = {
  VERIFIED: "Verified",
  DISPATCHED: "Dispatched",
  ACKNOWLEDGED: "Acknowledged",
  ON_SCENE: "On scene",
  RESOLVED: "Resolved",
  DISMISSED: "Dismissed",
};

interface IncidentRowProps {
  incident: Incident;
  /** `IncidentOut` carries the camera id only; the console joins the name. */
  cameraName: string;
  zoneName?: string | null;
  now: Date;
  selected?: boolean;
  onSelect?: () => void;
}

/**
 * One entry in the alert queue (FR-M07-02): priority badge, class, camera,
 * elapsed time and source. Condensed width, tabular numerals — sixteen of these
 * stack in the queue and the times have to line up to be compared at a glance.
 */
export function IncidentRow({
  incident,
  cameraName,
  zoneName,
  now,
  selected = false,
  onSelect,
}: IncidentRowProps) {
  const flags = INCIDENT_FLAGS.filter((flag) => flag.applies(incident));
  const status = STATUS_LABEL[incident.status];
  const onKey = (e: KeyboardEvent) => {
    if (e.key === "Enter" || e.key === " ") {
      e.preventDefault();
      onSelect?.();
    }
  };
  return (
    <div
      role="option"
      aria-selected={selected}
      tabIndex={0}
      onClick={onSelect}
      onKeyDown={onKey}
      className={cx(
        // A fixed badge column, so the class starts at the same x on every row.
        // With `auto` the column took each badge's own width — CRITICAL is wider
        // than LOW — and the scan line the queue exists for zig-zagged. Seen in
        // the specimen's first screenshot.
        "grid cursor-default grid-cols-[5.75rem_1fr_auto] items-center gap-x-3 px-3 py-2",
        "border-b border-line transition-colors duration-150 ease-out",
        "outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-focus",
        selected ? "bg-raised shadow-[inset_2px_0_0_rgb(var(--n-focus))]" : "hover:bg-raised/60",
      )}
    >
      <SeverityBadge priority={incident.priority} />

      <div className="min-w-0">
        <div className="flex items-baseline gap-2">
          <span className="stretch-condensed truncate text-body font-medium text-ink">
            {CLASS_LABEL[incident.crime_class]}
          </span>
          {status && (
            <span className="text-caption text-ink-muted">
              {incident.auto_verified && incident.status === "DISPATCHED" ? "Auto-dispatched" : status}
            </span>
          )}
        </div>
        <div className="stretch-condensed truncate text-caption text-ink-muted">
          {cameraName}
          {zoneName ? ` · ${zoneName}` : ""}
        </div>
      </div>

      <div className="flex flex-col items-end gap-0.5">
        <time
          dateTime={incident.detection_time}
          title={new Date(incident.detection_time).toLocaleString("en-GB", { timeZone: "Asia/Karachi" })}
          className="font-data text-label tabular-nums text-ink"
        >
          {elapsed(incident.detection_time, now)}
        </time>
        <div className="flex items-center gap-1.5">
          {flags.map(({ icon: Icon, label }) => (
            <Icon key={label} aria-label={label} role="img" className="size-3 text-ink-muted" strokeWidth={2}>
              <title>{label}</title>
            </Icon>
          ))}
          <span className="font-data text-caption tabular-nums text-ink-muted">{sourceLabel(incident)}</span>
        </div>
      </div>
    </div>
  );
}
