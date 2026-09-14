import { CheckCircle2, FileSearch, Shield, Undo2, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { ConfidenceReadout, IncidentFlags } from "./IncidentFlags";
import { PriorityBadge } from "./PriorityBadge";
import {
  canRecall,
  crimeLabel,
  formatRelative,
  isAwaitingDispatch,
  needsVerification,
  sortIncidents,
} from "./view";
import type { IncidentView } from "./view";

interface Props {
  incidents: IncidentView[];
  onVerify: (i: IncidentView) => void;
  onDismiss: (i: IncidentView) => void;
  onRecall: (i: IncidentView) => void;
  onView: (i: IncidentView) => void;
}

/**
 * The operator's working queue.
 *
 * **Two lists, not one.** Everything awaiting a verdict, and separately anything
 * `auto_verified` — a CRITICAL that was dispatched before a human saw it
 * (BDR-008). The second group is not "pending" in any sense the operator can
 * act on the same way: the only action is **Recall**, and FR-M06-02b requires
 * it be one action away. Folding them together would either hide the recall or
 * put a Verify button on something already verified.
 */
export const AlertQueue = ({ incidents, onVerify, onDismiss, onRecall, onView }: Props) => {
  const pending = sortIncidents(incidents.filter(needsVerification));
  // Auto-verified and dispatched: Recall is the action (FR-M06-02b).
  const recallable = sortIncidents(incidents.filter(canRecall));
  // Auto-verified and *not* dispatched, because D33 has no duty roster. There
  // is no legal transition back, so this group is surfaced to be seen rather
  // than acted on — a CRITICAL nobody has been sent to.
  const awaitingDispatch = sortIncidents(incidents.filter(isAwaitingDispatch));
  const awaitingReview = [...recallable, ...awaitingDispatch];

  const total = pending.length + awaitingReview.length;

  return (
    <aside className="flex h-full w-full flex-col border-l border-border bg-surface lg:w-[360px]">
      <header className="flex items-center justify-between border-b border-border px-4 py-3">
        <div>
          <h2 className="font-mono text-xs uppercase tracking-[0.2em] text-muted-foreground">Alert Queue</h2>
          <p className="text-sm font-semibold">Live AI Detections</p>
        </div>
        <span className="inline-flex h-6 min-w-6 items-center justify-center rounded-full bg-destructive px-2 text-xs font-bold text-destructive-foreground">
          {total}
        </span>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto">
        {total === 0 ? (
          <div className="flex h-full flex-col items-center justify-center gap-3 px-6 text-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-full bg-success/10 text-success">
              <CheckCircle2 className="h-6 w-6" />
            </div>
            <div>
              <p className="text-sm font-semibold">No active alerts</p>
              <p className="text-xs text-muted-foreground">System is monitoring all feeds.</p>
            </div>
          </div>
        ) : (
          <>
            {awaitingReview.length > 0 && (
              <section aria-labelledby="auto-verified-heading">
                <h3
                  id="auto-verified-heading"
                  className="bg-destructive/10 px-4 py-1.5 font-mono text-[10px] uppercase tracking-[0.2em] text-destructive"
                >
                  Verified without review · {awaitingReview.length}
                </h3>
                <ul className="divide-y divide-border">
                  {awaitingReview.map((incident) => (
                    <QueueRow
                      key={incident.incident_id}
                      incident={incident}
                      onView={onView}
                      // No action where none is legal. Dispatch needs a
                      // `guard_id` and D33 has no duty roster, so a Dispatch
                      // button here would post a transition that cannot succeed.
                      primary={
                        canRecall(incident)
                          ? {
                              label: "Recall",
                              icon: <Undo2 className="h-3 w-3" />,
                              onClick: () => onRecall(incident),
                              tone: "warning" as const,
                            }
                          : undefined
                      }
                      note={
                        canRecall(incident)
                          ? undefined
                          : incident.unassignable
                            ? "Verified automatically. Nobody is on shift, so it could not be assigned (FR-M06-04b)."
                            : incident.guard_id
                              ? undefined
                              : // The roster exists as of D33; an unassigned
                                // incident is now waiting for a dispatch, not
                                // for the feature. The old copy said the roster
                                // "is not built yet" long after it was.
                                "Verified automatically. Awaiting dispatch."
                      }
                    />
                  ))}
                </ul>
              </section>
            )}

            {pending.length > 0 && (
              <section aria-labelledby="pending-heading">
                {awaitingReview.length > 0 && (
                  <h3
                    id="pending-heading"
                    className="bg-surface-muted px-4 py-1.5 font-mono text-[10px] uppercase tracking-[0.2em] text-muted-foreground"
                  >
                    Awaiting verification · {pending.length}
                  </h3>
                )}
                <ul className="divide-y divide-border">
                  {pending.map((incident) => (
                    <QueueRow
                      key={incident.incident_id}
                      incident={incident}
                      onView={onView}
                      primary={{
                        label: "Verify",
                        icon: <Shield className="h-3 w-3" />,
                        onClick: () => onVerify(incident),
                        tone: "success",
                      }}
                      onDismiss={() => onDismiss(incident)}
                    />
                  ))}
                </ul>
              </section>
            )}
          </>
        )}
      </div>
    </aside>
  );
};

interface RowProps {
  incident: IncidentView;
  onView: (i: IncidentView) => void;
  primary?: {
    label: string;
    icon: React.ReactNode;
    onClick: () => void;
    tone: "success" | "warning";
  };
  note?: string;
  onDismiss?: () => void;
}

const QueueRow = ({ incident, onView, primary, note, onDismiss }: RowProps) => (
  <li
    className={cn(
      "p-3 transition-colors hover:bg-surface-muted",
      (incident.priority === "HIGH" || incident.priority === "CRITICAL") && "border-l-2 border-destructive",
    )}
  >
    <div className="mb-2 flex items-center justify-between gap-2">
      <div className="flex min-w-0 items-center gap-2">
        <PriorityBadge priority={incident.priority} />
        <span className="truncate font-mono text-[10px] text-muted-foreground">
          {incident.incident_id.slice(0, 8)}
        </span>
      </div>
      <span className="shrink-0 font-mono text-[10px] text-muted-foreground">
        {formatRelative(incident.detection_time)}
      </span>
    </div>

    <div className="mb-2">
      <p className="truncate text-sm font-bold">{crimeLabel(incident.crime_class)}</p>
      <p className="truncate text-xs text-muted-foreground">{incident.cameraName}</p>
      <ConfidenceReadout incident={incident} className="mt-0.5 block" />
      <IncidentFlags incident={incident} className="mt-1.5" />
    </div>

    {note && <p className="mb-2 text-[11px] leading-snug text-muted-foreground">{note}</p>}

    <div className="flex gap-1.5">
      {primary && (
        <Button
          size="sm"
          className={cn(
            "h-7 flex-1 gap-1 text-[11px]",
            primary.tone === "success"
              ? "bg-success text-success-foreground hover:bg-success/90"
              : "bg-warning text-warning-foreground hover:bg-warning/90",
          )}
          onClick={primary.onClick}
        >
          {primary.icon} {primary.label}
        </Button>
      )}
      <Button size="sm" variant="outline" className="h-7 gap-1 text-[11px]" onClick={() => onView(incident)}>
        <FileSearch className="h-3 w-3" /> Evidence
      </Button>
      {onDismiss && (
        <Button
          size="sm"
          variant="ghost"
          className="h-7 gap-1 text-[11px] text-muted-foreground hover:text-destructive"
          onClick={onDismiss}
        >
          <X className="h-3 w-3" /> Dismiss
        </Button>
      )}
    </div>
  </li>
);
