import { VolumeX } from "lucide-react";

import { pakistanTime } from "@/app/time";
import { Banner, Button, CLASS_LABEL, CriticalAlertDialog, sourceLabel } from "@/design-system";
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
  const { sound, armed, arm, high, clearHigh, escalation, clearEscalation } = arrivals;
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
        <div className="border-b border-line">
          <Banner
            kind="high-alert"
            title={`High: ${CLASS_LABEL[high.crime_class]} at ${where(high)}, ${pakistanTime(new Date(high.detection_time)).slice(0, 5)}`}
            action={
              <div className="flex gap-1">
                <Button
                  size="sm"
                  onClick={() => {
                    onOpen(high.incident_id);
                    clearHigh();
                  }}
                >
                  Open
                </Button>
                <Button size="sm" variant="quiet" onClick={clearHigh}>
                  Later
                </Button>
              </div>
            }
          >
            {sourceLabel(high)}
          </Banner>
        </div>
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
