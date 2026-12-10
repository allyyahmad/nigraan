import { Check, MapPin, UserRound } from "lucide-react";
import type { ReactNode } from "react";

import { pakistanTime } from "@/app/time";
import { cx } from "@/design-system";
import { useGuardsOnDutyQuery } from "@/domains/guards/api";
import { REASONS } from "@/domains/operator/queue";
import type { Camera, Incident } from "@/types";

import { useIncidentEventsQuery } from "./api";
import { firstEntry, phaseDurations, totalElapsed } from "./responseLog";

/**
 * The incident at a glance, beside its record: how far the response has got,
 * where the minutes went, where it happened and how it ended.
 */

const OUTCOME: Record<string, string> = {
  REAL_INCIDENT: "A real incident",
  NOTHING_FOUND: "Nothing there",
  ALREADY_RESOLVED: "Over before the guard arrived",
};

const RESPONSE = [
  { status: "DETECTED", label: "Detected" },
  { status: "VERIFIED", label: "Verified" },
  { status: "DISPATCHED", label: "Guard dispatched" },
  { status: "ACKNOWLEDGED", label: "Guard on the way" },
  { status: "ON_SCENE", label: "Guard on scene" },
  { status: "RESOLVED", label: "Resolved" },
] as const;

export function IncidentSummary({ incident, camera }: { incident: Incident; camera?: Camera }) {
  const events = useIncidentEventsQuery(incident.incident_id).data ?? [];
  const guards = useGuardsOnDutyQuery(undefined, { skip: !incident.guard_id }).data ?? [];
  const reached = firstEntry(events);
  reached.set("DETECTED", new Date(incident.detection_time).getTime());
  const phases = phaseDurations(events);
  const total = totalElapsed(events);
  const guard = guards.find((g) => g.user_id === incident.guard_id);
  const dismissed = incident.status === "DISMISSED";
  const steps = dismissed
    ? [
        { status: "DETECTED", label: "Detected" },
        { status: "DISMISSED", label: "Dismissed" },
      ]
    : RESPONSE;
  // Still waiting for a decision: the response is at its first step.
  const at = incident.status === "PENDING_VERIFICATION" ? "DETECTED" : incident.status;
  const current = steps.findIndex((s) => s.status === at);

  return (
    <div className="space-y-4">
      <Card title="Progress">
        <ol aria-label="Progress" className="space-y-0">
          {steps.map((s, n) => {
            const at = reached.get(s.status);
            const done = at !== undefined || n <= current;
            const now = n === current;
            const last = n === steps.length - 1;
            return (
              <li
                key={s.status}
                aria-current={now ? "step" : undefined}
                className="relative grid grid-cols-[1.25rem_1fr_auto] items-start gap-x-3 pb-3 last:pb-0"
              >
                <span aria-hidden className="relative flex h-full justify-center">
                  {!last && (
                    <span
                      className={cx(
                        "absolute bottom-[-0.75rem] top-5 w-0.5 rounded-full",
                        done && n < current ? "bg-action/60" : "bg-line",
                      )}
                    />
                  )}
                  <span
                    className={cx(
                      "relative grid size-5 place-items-center rounded-full",
                      now
                        ? "bg-action text-on-action ring-4 ring-action/20"
                        : done
                          ? "bg-action/20 text-action"
                          : "bg-panel ring-1 ring-inset ring-line-strong",
                    )}
                  >
                    {done && !now && <Check className="size-3" strokeWidth={3} />}
                  </span>
                </span>
                <span className={cx("text-label", now ? "font-semibold" : done ? "" : "text-ink-muted")}>
                  {s.label}
                </span>
                <span className="text-label tabular-nums text-ink-muted">
                  {at !== undefined ? pakistanTime(new Date(at)) : ""}
                </span>
              </li>
            );
          })}
        </ol>
      </Card>

      {phases.length > 0 && (
        <Card title="Response times">
          <dl className="grid grid-cols-2 gap-3">
            {total && (
              <div className="col-span-2 rounded-soft bg-action/10 px-3 py-2.5 ring-1 ring-inset ring-action/25">
                <dt className="text-caption text-ink-muted">Detection to last step</dt>
                <dd className="text-headline tabular-nums">{total.human}</dd>
              </div>
            )}
            {phases.map((p) => (
              <div key={p.label} className="rounded-soft bg-canvas/60 px-3 py-2 ring-1 ring-inset ring-line">
                <dt className="text-caption text-ink-muted">{p.label}</dt>
                <dd className="text-title tabular-nums">{p.human}</dd>
              </div>
            ))}
          </dl>
        </Card>
      )}

      <Card title="Where">
        <p className="flex items-start gap-2 text-body">
          <MapPin aria-hidden className="mt-0.5 size-4 shrink-0 text-ink-muted" />
          <span>
            <span className="block font-medium">{camera?.name ?? "An unknown camera"}</span>
            {camera?.area && <span className="block text-label text-ink-muted">{camera.area}</span>}
            {camera && (
              <span className="block text-caption tabular-nums text-ink-muted">
                {camera.gps_lat.toFixed(4)}, {camera.gps_lng.toFixed(4)}
              </span>
            )}
          </span>
        </p>
      </Card>

      {(incident.guard_id || incident.guard_outcome || incident.dismissal_reason) && (
        <Card title={dismissed ? "Why it was dismissed" : "The response"}>
          <div className="space-y-2 text-body">
            {incident.guard_id && (
              <p className="flex items-center gap-2">
                <UserRound aria-hidden className="size-4 text-ink-muted" />
                {guard ? (
                  <span>
                    <span className="font-medium">{guard.full_name}</span>{" "}
                    <span className="text-label text-ink-muted">{guard.badge_number}</span>
                  </span>
                ) : (
                  <span>A field guard</span>
                )}
              </p>
            )}
            {incident.guard_outcome && (
              <p>
                <span className="text-ink-muted">The guard found: </span>
                <span className="font-medium">
                  {OUTCOME[incident.guard_outcome] ?? incident.guard_outcome}
                </span>
              </p>
            )}
            {incident.dismissal_reason && (
              <p className="font-medium">
                {REASONS.find((r) => r.value === incident.dismissal_reason)?.label ??
                  incident.dismissal_reason}
              </p>
            )}
          </div>
        </Card>
      )}
    </div>
  );
}

function Card({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="rounded-soft bg-panel p-4 ring-1 ring-inset ring-line">
      <h2 className="mb-3 text-caption font-semibold uppercase tracking-[0.08em] text-ink-muted">{title}</h2>
      {children}
    </section>
  );
}
