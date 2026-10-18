import { useState } from "react";

import { Button, CLASS_LABEL, Dialog, Select } from "@/design-system";
import { refusal } from "@/store/refusal";
import type { Camera } from "@/types";

import { useReportMissedMutation, type MissedDetectionCreate } from "./api";

/**
 * Reporting what the AI missed (FR-M07-08; F4, scene 6): the camera, about
 * when, and what it was. The server keeps a clip from the camera's buffer
 * when it still holds the moment, and the report joins the next training
 * export. Named classes only: an operator who watched it can say what it was,
 * and "something" teaches a model nothing.
 */

const CLASSES: MissedDetectionCreate["crime_class"][] = [
  "Fighting",
  "Assault",
  "Robbery",
  "Shooting",
  "Intrusion",
];

const WHEN = [
  { value: "0", label: "Just now" },
  { value: "1", label: "A minute ago" },
  { value: "2", label: "2 minutes ago" },
  { value: "5", label: "5 minutes ago" },
  { value: "10", label: "10 minutes ago" },
  { value: "30", label: "30 minutes ago" },
];

export function MissedReportDialog({
  open,
  onOpenChange,
  cameras,
  initialCamera,
  onReported,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  cameras: Camera[];
  initialCamera: string | null;
  onReported: (message: string) => void;
}) {
  const [report, sending] = useReportMissedMutation();
  const [camera, setCamera] = useState(initialCamera ?? "");
  const [minutes, setMinutes] = useState("0");
  const [what, setWhat] = useState<MissedDetectionCreate["crime_class"] | "">("");
  const [error, setError] = useState<string | null>(null);
  const name = cameras.find((c) => c.camera_id === camera)?.name ?? "the camera";

  const submit = async () => {
    if (!camera || !what) return;
    setError(null);
    try {
      const at = minutes === "0" ? undefined : new Date(Date.now() - Number(minutes) * 60_000).toISOString();
      const saved = await report({
        camera_id: camera,
        crime_class: what,
        ...(at ? { event_ts: at } : {}),
      }).unwrap();
      onReported(
        saved.clip_expected
          ? `Missed ${CLASS_LABEL[what].toLowerCase()} at ${name} recorded; a clip is being kept from the camera's buffer.`
          : `Missed ${CLASS_LABEL[what].toLowerCase()} at ${name} recorded. The camera's buffer had moved on, so there is no clip.`,
      );
      onOpenChange(false);
      setWhat("");
      setMinutes("0");
    } catch (err) {
      setError(refusal(err, "The report did not go through."));
    }
  };

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title="Report a missed event"
      description="Something happened that the system did not alert on. The report becomes a training example."
    >
      <div className="space-y-4">
        <label className="block space-y-1 text-label">
          <span className="font-medium">Camera</span>
          <Select value={camera} onChange={(e) => setCamera(e.target.value)} className="w-full">
            <option value="">Choose a camera</option>
            {cameras.map((c) => (
              <option key={c.camera_id} value={c.camera_id}>
                {c.name}
              </option>
            ))}
          </Select>
        </label>
        <label className="block space-y-1 text-label">
          <span className="font-medium">When</span>
          <Select value={minutes} onChange={(e) => setMinutes(e.target.value)} className="w-full">
            {WHEN.map((w) => (
              <option key={w.value} value={w.value}>
                {w.label}
              </option>
            ))}
          </Select>
        </label>
        <fieldset className="space-y-1 text-label">
          <legend className="font-medium">What was it?</legend>
          <div role="radiogroup" aria-label="What was it?" className="flex flex-wrap gap-2 pt-1">
            {CLASSES.map((c) => (
              <button
                key={c}
                type="button"
                role="radio"
                aria-checked={what === c}
                onClick={() => setWhat(c)}
                className={
                  what === c
                    ? "rounded-tight bg-ink px-3 py-1.5 text-canvas"
                    : "rounded-tight px-3 py-1.5 ring-1 ring-inset ring-line-strong hover:bg-line/40"
                }
              >
                {CLASS_LABEL[c]}
              </button>
            ))}
          </div>
        </fieldset>
        {error && (
          <p
            role="alert"
            className="rounded-soft bg-sev-high/10 px-3 py-2 text-label ring-1 ring-inset ring-sev-high/40"
          >
            {error}
          </p>
        )}
        <div className="flex justify-end gap-2">
          <Button variant="quiet" onClick={() => onOpenChange(false)}>
            Cancel
          </Button>
          <Button variant="primary" disabled={!camera || !what || sending.isLoading} onClick={submit}>
            Report
          </Button>
        </div>
      </div>
    </Dialog>
  );
}
