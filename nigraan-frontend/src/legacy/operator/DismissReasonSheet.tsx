import { useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { AlertTriangle } from "lucide-react";
import type { IncidentView } from "./view";
import { crimeLabel } from "./utils";

/**
 * Bounded dismissal-reason capture (FR-M07-06).
 *
 * Operators MUST select one of five canonical reasons (FR-M07-06). The reason
 * is persisted to the active-learning pipeline — R6's mitigation, because free
 * text cannot be grouped, counted, or turned into training labels.
 *
 * **The values are the API's own, and that is not a style choice.** This file
 * used to declare its own lowercase set — `"friends_playful"` and friends —
 * and `OperatorPage` cast it with `as never` to get past the type error that
 * caused. The cast worked; the request did not. **Every dismissal from this
 * dashboard was rejected with a 422**, measured against the running API, and
 * nothing in the client said so. Aliasing the generated `DismissalReason` means
 * the compiler now checks what the server accepts — and note `ANIMAL_VEHICLE`,
 * which is not what upper-casing the old value would have produced.
 *
 * **Selecting a reason submits.** FR-M07-05 requires Verify and Dismiss to cost
 * the same number of interactions, because an asymmetry that makes verifying
 * cheaper engineers R6's over-trust failure. Measured, the old flow was one
 * click to verify against three to dismiss.
 */

import type { DismissalReason } from "@/types";

export type DismissReason = DismissalReason;

interface Props {
  alert: IncidentView | null;
  onCancel: () => void;
  onSubmit: (reason: DismissReason, note?: string) => void;
}

const REASONS: { value: DismissReason; label: string; hint: string }[] = [
  {
    value: "FRIENDS_PLAYFUL",
    label: "Friends / playful",
    hint: "Looked aggressive but wasn't a real incident.",
  },
  {
    value: "CAMERA_ARTEFACT",
    label: "Camera artefact",
    hint: "Glare, motion blur, weather, or compression noise tricked the model.",
  },
  {
    value: "ANIMAL_VEHICLE",
    label: "Animal or vehicle",
    hint: "Non-human movement triggered the detector.",
  },
  {
    value: "LOW_VIDEO_QUALITY",
    label: "Low video quality",
    hint: "Too dark, too blurry, or the subject was occluded.",
  },
  { value: "OTHER", label: "Other", hint: "None of the above." },
];

export function DismissReasonSheet({ alert, onCancel, onSubmit }: Props) {
  const [reason, setReason] = useState<DismissReason | null>(null);

  // **The reset is a `key` at the call site, not an effect here.**
  //
  // Clearing the form by calling `setReason(null)` inside `useEffect` renders
  // once with the previous incident's reason still selected, then again with it
  // cleared — a cascading render React 19 flags, and a real hazard on a form
  // whose whole job is attributing a bounded reason to the right incident.
  // Remounting on `incident_id` gives fresh state before the first paint.
  // See `OperatorPage`.

  // **Choosing the reason *is* the dismissal.** FR-M07-05 wants Verify and
  // Dismiss to cost the same; a separate confirm button made dismissing three
  // clicks against verifying's one, which is precisely the asymmetry R6 warns
  // engineers over-trust. Two clicks either way now: open, then choose.
  const choose = (value: DismissReason) => {
    setReason(value);
    onSubmit(value);
  };

  return (
    <Dialog open={!!alert} onOpenChange={(o) => !o && onCancel()}>
      <DialogContent className="max-w-md p-0">
        <DialogHeader className="border-b border-border px-5 py-4">
          <div className="flex items-start gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-warning/15 text-warning">
              <AlertTriangle className="h-4 w-4" />
            </div>
            <div className="flex-1 text-left">
              <DialogTitle className="text-[15px] font-semibold">Why is this not an incident?</DialogTitle>
              <DialogDescription className="mt-0.5 text-[12px] leading-relaxed text-muted-foreground">
                {alert ? (
                  <>
                    Logging the reason for{" "}
                    <span className="font-mono text-foreground/85">{alert.incident_id}</span> (
                    {crimeLabel(alert.crime_class)}) helps the next model release.
                  </>
                ) : (
                  "Help the model learn from false positives."
                )}
              </DialogDescription>
            </div>
          </div>
        </DialogHeader>

        <div className="px-5 py-4">
          <RadioGroup value={reason ?? ""} onValueChange={(v) => choose(v as DismissReason)}>
            <div className="space-y-2">
              {REASONS.map((r) => {
                const selected = reason === r.value;
                return (
                  <Label
                    key={r.value}
                    htmlFor={`reason-${r.value}`}
                    className={`flex cursor-pointer items-start gap-3 rounded-md border px-3 py-2.5 transition-colors ${
                      selected
                        ? "border-primary/50 bg-primary/[0.06]"
                        : "border-border bg-card hover:border-border hover:bg-muted/40"
                    }`}
                  >
                    <RadioGroupItem id={`reason-${r.value}`} value={r.value} className="mt-0.5" />
                    <div className="flex-1">
                      <div className="text-[13px] font-medium text-foreground">{r.label}</div>
                      <div className="mt-0.5 text-[11.5px] leading-snug text-muted-foreground">{r.hint}</div>
                    </div>
                  </Label>
                );
              })}
            </div>
          </RadioGroup>

          <p className="mt-4 text-[11px] leading-snug text-muted-foreground/85">
            This reason is logged to the active-learning queue and reviewed before any model retraining.
            Choosing one dismisses the alert; you have ten seconds to undo.
          </p>
        </div>

        <DialogFooter className="border-t border-border bg-muted/30 px-5 py-3">
          {/* No submit button: the reason is the submit. Cancel stays, because
              opening the sheet and deciding not to act must remain possible. */}
          <Button variant="ghost" size="sm" onClick={onCancel} className="text-muted-foreground">
            Cancel
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
