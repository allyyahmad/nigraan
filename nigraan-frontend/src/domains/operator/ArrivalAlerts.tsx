import { TriangleAlert, VolumeX } from "lucide-react";

import { pakistanTime } from "@/app/time";
import { Banner, Button, CLASS_LABEL, CriticalAlertDialog, SEVERITY, sourceLabel } from "@/design-system";
import type { Incident } from "@/types";

import type { Arrivals } from "./useArrivals";

/** The strips above the screen's main view: sound not yet armed, and a HIGH alert. */
export function ArrivalStrips({
  arrivals,
  where,
  onOpen,
}: {
  arrivals: Arrivals;
  where: (i: Incident) => string;
  onOpen: (incidentId: string) => void;
}) {
  const { sound, armed, arm, high, highsWaiting, clearHigh, escalation, clearEscalation } = arrivals;
  return (
    <>
      {!armed && sound && (
        <button
          type="button"
          onClick={arm}
          className="flex items-center gap-2 border-b border-line bg-sev-medium/10 px-4 py-2 text-left text-label"
        >
          <VolumeX aria-hidden className="size-4 shrink-0" />
          Alert sounds are off until you click anywhere on this screen, as the browser requires after a
          reload.
          <span className="ml-auto font-medium underline underline-offset-2">Turn sound on</span>
        </button>
      )}
      {high && (
        <HighAlertPopup
          incident={high}
          where={where(high)}
          waiting={highsWaiting}
          onOpen={() => {
            onOpen(high.incident_id);
            clearHigh();
          }}
          onLater={clearHigh}
        />
      )}
      {escalation && (
        <div className="border-b border-line">
          <Banner
            kind={escalation.kind}
            title={
              escalation.kind === "unattended"
                ? `Unattended for over a minute: ${CLASS_LABEL[escalation.incident.crime_class]} at ${where(escalation.incident)}`
                : `Nobody dispatched ${CLASS_LABEL[escalation.incident.crime_class]} at ${where(escalation.incident)} in 90 seconds`
            }
            action={
              <div className="flex gap-1">
                <Button
                  size="sm"
                  onClick={() => {
                    onOpen(escalation.incident.incident_id);
                    clearEscalation();
                  }}
                >
                  Open
                </Button>
                <Button size="sm" variant="quiet" onClick={clearEscalation}>
                  Later
                </Button>
              </div>
            }
          >
            {escalation.kind === "unattended"
              ? "Security command has been told as well."
              : "The nearest guard on duty was assigned automatically."}
          </Banner>
        </div>
      )}
    </>
  );
}

/** The CRITICAL dialog, until acknowledged. */
export function ArrivalDialog({
  arrivals,
  where,
  onOpen,
  onRecall,
}: {
  arrivals: Arrivals;
  where: (i: Incident) => string;
  onOpen: (incidentId: string) => void;
  onRecall: (incidentId: string) => void;
}) {
  const { critical, clearCritical } = arrivals;
  if (!critical) return null;
  return (
    <CriticalAlertDialog
      open
      title={`Critical: ${CLASS_LABEL[critical.crime_class]} at ${where(critical)}`}
      summary={
        critical.auto_verified
          ? "Verified and dispatched already; a critical incident does not wait for a decision. Recall it if it is not real."
          : "A critical incident needs a decision now."
      }
      facts={[
        { label: "Camera", value: where(critical) },
        { label: "Time", value: pakistanTime(new Date(critical.detection_time)) },
        { label: "Source", value: sourceLabel(critical) },
      ]}
      onAcknowledge={() => {
        onOpen(critical.incident_id);
        clearCritical();
      }}
      onRecall={
        critical.auto_verified
          ? () => {
              onRecall(critical.incident_id);
              clearCritical();
            }
          : undefined
      }
    />
  );
}

/**
 * A HIGH alert (FR-M07-03): **prominent and non-blocking.** The console puts
 * the camera full size (D65) and this card over its corner names what and
 * where; nothing is modal — the blocking dialog is CRITICAL's alone. It was a
 * strip of text above the wall, and a HIGH fight went unnoticed in the demo.
 */
function HighAlertPopup({
  incident,
  where,
  waiting,
  onOpen,
  onLater,
}: {
  incident: Incident;
  where: string;
  waiting: number;
  onOpen: () => void;
  onLater: () => void;
}) {
  return (
    <div
      role="alert"
      aria-label={`${SEVERITY[incident.priority].label} alert: ${CLASS_LABEL[incident.crime_class]} at ${where}`}
      // In the flow above the wall, not floating: floating at the top right it
      // covered the first rows of the queue. Loud enough not to be missed: the
      // severity colour across the full width, a thick edge and the chime.
      className="flex flex-wrap items-center gap-x-3 gap-y-1 border-b-2 border-sev-high bg-sev-high/15 px-4 py-2"
    >
      <TriangleAlert aria-hidden className="size-5 shrink-0 text-sev-high" />
      <p className="text-body font-semibold text-sev-high">
        {SEVERITY[incident.priority].label}: {CLASS_LABEL[incident.crime_class]}
      </p>
      <p className="min-w-0 truncate text-label">
        <span className="font-medium">{where}</span>
        <span className="text-ink-muted"> · {sourceLabel(incident)} · </span>
        <span className="font-data tabular-nums text-ink-muted">
          {pakistanTime(new Date(incident.detection_time)).slice(0, 8)}
        </span>
      </p>
      <div className="ml-auto flex items-center gap-2">
        {waiting > 0 && (
          <span className="text-caption font-medium text-sev-high">{waiting} more waiting</span>
        )}
        <Button size="sm" variant="primary" onClick={onOpen}>
          Open
        </Button>
        <Button size="sm" variant="quiet" onClick={onLater}>
          Later
        </Button>
      </div>
    </div>
  );
}
