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
 * Operators MUST select one of five canonical reasons. Free-text "other"
 * gets a single short note. The reason is persisted to the active-learning
 * pipeline (R6 mitigation: bounded reasons prevent label drift).
 */

export type DismissReason =
  "friends_playful" | "camera_artefact" | "animal_or_vehicle" | "low_video_quality" | "other";

interface Props {
  alert: IncidentView | null;
  onCancel: () => void;
  onSubmit: (reason: DismissReason, note?: string) => void;
}

const REASONS: { value: DismissReason; label: string; hint: string }[] = [
  {
    value: "friends_playful",
    label: "Friends / playful",
    hint: "Looked aggressive but wasn't a real incident.",
  },
  {
    value: "camera_artefact",
    label: "Camera artefact",
    hint: "Glare, motion blur, weather, or compression noise tricked the model.",
  },
  {
    value: "animal_or_vehicle",
    label: "Animal or vehicle",
    hint: "Non-human movement triggered the detector.",
  },
  {
    value: "low_video_quality",
    label: "Low video quality",
    hint: "Too dark, too blurry, or the subject was occluded.",
  },
  { value: "other", label: "Other", hint: "Describe in one short sentence." },
];

export function DismissReasonSheet({ alert, onCancel, onSubmit }: Props) {
  const [reason, setReason] = useState<DismissReason | null>(null);
  const [note, setNote] = useState("");

  // **The reset is a `key` at the call site, not an effect here.**
  //
  // Clearing the form by calling `setReason(null)` inside `useEffect` renders
  // once with the previous incident's reason still selected, then again with it
  // cleared — a cascading render React 19 flags, and a real hazard on a form
  // whose whole job is attributing a bounded reason to the right incident.
  // Remounting on `incident_id` gives fresh state before the first paint.
  // See `OperatorPage`.

  const submit = () => {
    if (!reason) return;
    onSubmit(reason, reason === "other" ? note.trim() : undefined);
  };

  const canSubmit = reason !== null && (reason !== "other" || note.trim().length >= 4);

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
          <RadioGroup value={reason ?? ""} onValueChange={(v) => setReason(v as DismissReason)}>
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

          {reason === "other" && (
            <div className="mt-3">
              <textarea
                value={note}
                onChange={(e) => setNote(e.target.value.slice(0, 200))}
                placeholder="Briefly describe the false positive…"
                rows={2}
                className="w-full resize-none rounded-md border border-border bg-card px-3 py-2 text-[13px] text-foreground placeholder:text-muted-foreground/70 focus:border-primary/60 focus:outline-none focus:ring-2 focus:ring-ring/40"
              />
              <div className="mt-1 flex justify-between text-[10px] text-muted-foreground">
                <span>{note.trim().length < 4 ? "Add at least 4 characters" : "Looks good"}</span>
                <span className="font-mono">{note.length}/200</span>
              </div>
            </div>
          )}

          <p className="mt-4 text-[11px] leading-snug text-muted-foreground/85">
            This reason is logged to the active-learning queue and reviewed before any model retraining. No
            free-form text is stored beyond the box above.
          </p>
        </div>

        <DialogFooter className="border-t border-border bg-muted/30 px-5 py-3">
          <Button variant="ghost" size="sm" onClick={onCancel} className="text-muted-foreground">
            Cancel
          </Button>
          <Button
            size="sm"
            onClick={submit}
            disabled={!canSubmit}
            className="bg-primary text-primary-foreground hover:bg-primary/90 disabled:opacity-50"
          >
            Mark as false positive
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
