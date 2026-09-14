import { AnimatePresence, motion } from "framer-motion";
import type { IncidentView } from "./view";
import { Button } from "@/components/ui/button";
import { AlertTriangle, ShieldCheck, X } from "lucide-react";
import { ConfidenceReadout, IncidentFlags } from "./IncidentFlags";
import { crimeLabel, formatRelative, formatTime } from "./view";

interface Props {
  alert: IncidentView | null;
  onVerify: () => void;
  onDismiss: () => void;
  onClose: () => void;
}

/**
 * High-priority alert toast (FR-M07-03). Bottom-right slide-in so the
 * operator can keep watching the grid while deciding. The X collapses
 * the toast without acting on the alert; explicit Verify or Dismiss
 * remain the only ways to clear the underlying incident.
 */
export const AlertPopup = ({ alert, onVerify, onDismiss, onClose }: Props) => {
  return (
    <AnimatePresence>
      {alert && (
        <motion.div
          key={alert.incident_id}
          initial={{ opacity: 0, x: 60, y: 12 }}
          animate={{ opacity: 1, x: 0, y: 0 }}
          exit={{ opacity: 0, x: 60, y: 12 }}
          transition={{ type: "spring", stiffness: 320, damping: 28 }}
          className="pointer-events-auto fixed bottom-4 right-4 z-50 w-[380px] max-w-[calc(100vw-2rem)] overflow-hidden rounded-sm border-2 border-destructive bg-surface shadow-popup"
          role="alertdialog"
          aria-labelledby="alert-popup-title"
        >
          {/* Title bar */}
          <div className="flex items-center gap-2 bg-destructive px-3 py-2 text-destructive-foreground">
            <AlertTriangle className="h-3.5 w-3.5 animate-blink" />
            <span id="alert-popup-title" className="font-mono text-[10px] uppercase tracking-[0.2em]">
              High-Priority Alert
            </span>
            <button
              onClick={onClose}
              aria-label="Hide popup (alert remains in queue)"
              title="Hide popup (alert remains in queue)"
              className="ml-auto rounded-sm p-0.5 hover:bg-destructive-foreground/15"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>

          {/* Body */}
          <div className="p-3">
            <div className="flex gap-3">
              {/* Still no frame, and now for a different reason. Evidence exists
                  as of task 4.4/4.5, but extraction runs
                  `EVIDENCE_EXTRACT_DELAY_SECONDS` *after* the incident so the
                  post-roll is in the buffer — this popup fires on creation, when
                  there is genuinely nothing cut yet. Saying "No clip" is
                  accurate here; the Evidence view has the real one. A stock CCTV
                  photograph would read as this incident's own footage, which is
                  the kind of thing a panel is right to ask about. */}
              <div className="relative flex h-16 w-24 shrink-0 items-center justify-center overflow-hidden rounded-sm border border-border bg-black">
                <span className="font-mono text-[9px] uppercase tracking-wider text-muted-foreground">
                  No clip
                </span>
                <div className="absolute inset-0 scanlines pointer-events-none" />
              </div>
              <div className="min-w-0 flex-1">
                <div className="truncate text-sm font-bold uppercase tracking-wide text-destructive">
                  {crimeLabel(alert.crime_class)}
                </div>
                <div className="mt-0.5 font-mono text-[10px] text-muted-foreground">
                  {alert.incident_id.slice(0, 8)} · <ConfidenceReadout incident={alert} />
                </div>
                <div className="mt-1 truncate text-xs text-muted-foreground">{alert.cameraName}</div>
                <div className="font-mono text-[10px] text-muted-foreground">
                  {formatTime(alert.detection_time)} · {formatRelative(alert.detection_time)}
                </div>
                <IncidentFlags incident={alert} className="mt-1" />
              </div>
            </div>

            <div className="mt-3 flex gap-2">
              <Button variant="outline" size="sm" className="h-8 flex-1 gap-1.5 text-xs" onClick={onDismiss}>
                <X className="h-3.5 w-3.5" /> Dismiss
              </Button>
              <Button
                size="sm"
                className="h-8 flex-1 gap-1.5 bg-success text-xs text-success-foreground hover:bg-success/90"
                onClick={onVerify}
              >
                <ShieldCheck className="h-3.5 w-3.5" /> Verify
              </Button>
            </div>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};
