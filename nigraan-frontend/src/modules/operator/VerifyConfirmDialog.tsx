import { ShieldCheck } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import type { IncidentView } from "./view";

/**
 * The second click on the verify path — FR-M07-05, task 4.6.
 *
 * **This exists to make verifying cost what dismissing costs, and that is the
 * requirement rather than a preference.** FR-M07-05: Verify and Dismiss SHALL
 * each be reachable in two clicks or fewer *and shall cost the same number of
 * interactions*, because "an asymmetry that makes verification cheaper than
 * dismissal would engineer the operator over-trust failure mode" — risk **R6**,
 * where an operator learns to wave everything through because waving it
 * through is the path of least resistance.
 *
 * Measured before this landed: **one click to verify, three to dismiss.**
 * Dismissal now submits on choosing a reason, which is two, and this makes
 * verification two as well.
 *
 * It is deliberately a single button and not a "are you sure?" — the friction
 * is meant to be *equal*, not punitive, and a dialog that argues with the
 * operator would push them back toward the cheaper action.
 */
interface Props {
  alert: IncidentView | null;
  onCancel: () => void;
  onConfirm: () => void;
}

export function VerifyConfirmDialog({ alert, onCancel, onConfirm }: Props) {
  return (
    <Dialog open={!!alert} onOpenChange={(o) => !o && onCancel()}>
      <DialogContent className="max-w-md p-0">
        <DialogHeader className="border-b border-border px-5 py-4">
          <div className="flex items-start gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-success/15 text-success">
              <ShieldCheck className="h-4 w-4" />
            </div>
            <div className="flex-1 text-left">
              <DialogTitle className="text-[15px]">Confirm this is real</DialogTitle>
              <DialogDescription className="mt-0.5 text-[12.5px]">
                {alert
                  ? `${alert.crime_class} on ${alert.cameraName ?? "this camera"}.`
                  : "Verifying forwards this incident for dispatch."}
              </DialogDescription>
            </div>
          </div>
        </DialogHeader>

        <div className="px-5 py-4">
          <p className="text-[12.5px] leading-snug text-muted-foreground">
            Verifying forwards this incident for dispatch and records it as a true positive for retraining.
          </p>
        </div>

        <DialogFooter className="border-t border-border bg-muted/30 px-5 py-3">
          <Button variant="ghost" size="sm" onClick={onCancel} className="text-muted-foreground">
            Cancel
          </Button>
          <Button
            size="sm"
            onClick={onConfirm}
            className="gap-1.5 bg-success text-success-foreground hover:bg-success/90"
          >
            <ShieldCheck className="h-3.5 w-3.5" /> Verify
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
