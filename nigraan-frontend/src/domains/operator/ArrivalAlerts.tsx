import { TriangleAlert, VolumeX } from "lucide-react";

import { pakistanTime } from "@/app/time";
import { Banner, Button, cx, incidentName, CriticalAlertDialog, sourceLabel } from "@/design-system";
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
          <span className="ml-auto shrink-0 whitespace-nowrap font-medium underline underline-offset-2">
            Turn sound on
          </span>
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
                ? `Unattended for over a minute: ${incidentName(escalation.incident)} at ${where(escalation.incident)}`
                : `Nobody dispatched ${incidentName(escalation.incident)} at ${where(escalation.incident)} in 90 seconds`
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
      title={`Critical: ${incidentName(critical)} at ${where(critical)}`}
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
  // A named MEDIUM shares the card (one chime, no full-size switch), in its own
  // colour: amber is HIGH's, and a MEDIUM dressed as one would overstate it.
  const medium = incident.priority === "MEDIUM";
  const tone = medium
    ? { ring: "ring-sev-medium", head: "bg-sev-medium/10", text: "text-sev-medium", word: "Medium" }
    : { ring: "ring-sev-high", head: "bg-sev-high/10", text: "text-sev-high", word: "High" };
  return (
    <div
      role="alert"
      aria-label={`${tone.word} alert: ${incidentName(incident)} at ${where}`}
      // The camera area's bottom right, clear of everything that takes a
      // click: at the window's top corner it covered the queue's first rows,
      // and at the camera area's top it covered the banners' Open buttons.
      className={cx(
        "fixed bottom-6 right-[416px] z-40 w-[340px] overflow-hidden rounded-soft bg-canvas shadow-lg ring-2",
        tone.ring,
      )}
    >
      <div className={cx("flex items-center gap-2 px-3 py-2", tone.head)}>
        <TriangleAlert aria-hidden className={cx("size-5 shrink-0", tone.text)} />
        <p className={cx("text-body font-semibold", tone.text)}>
          {tone.word}: {incidentName(incident)}
        </p>
        <span className="ml-auto font-data text-caption tabular-nums text-ink-muted">
          {pakistanTime(new Date(incident.detection_time)).slice(0, 8)}
        </span>
      </div>
      <div className="space-y-2 px-3 py-2">
        <p className="text-label">
          <span className="font-medium">{where}</span>
          <span className="text-ink-muted"> · {sourceLabel(incident)}</span>
        </p>
        <div className="flex items-center gap-2">
          <Button size="sm" variant="primary" onClick={onOpen}>
            Open
          </Button>
          <Button size="sm" variant="quiet" onClick={onLater}>
            Later
          </Button>
          {waiting > 0 && (
            <span className="ml-auto text-caption font-medium text-ink-muted">{waiting} more waiting</span>
          )}
        </div>
      </div>
    </div>
  );
}
