import { Lock, LockOpen } from "lucide-react";
import { useState } from "react";

import { pakistanDate, pakistanDateTime } from "@/app/time";
import { Button } from "@/design-system";
import { type KeepingAction, useEvidenceQuery, useKeepEvidenceMutation } from "@/domains/evidence/api";
import { refusal } from "@/store/refusal";

/**
 * Keeping an incident's footage past its retention, or letting it go sooner.
 * Administrators only, each with a reason in the audit log against their name.
 *
 * - **Legal hold**: nothing of the incident's footage is deleted, not the
 *   unblurred original at 30 days and not the case copies at a year, until the
 *   hold is released.
 * - **Release the case**: a verified incident's copies go back to the ordinary
 *   90 days from upload. Refused by the server while a hold is on.
 */
export function LegalHoldPanel({ incidentId }: { incidentId: string }) {
  const evidence = useEvidenceQuery(incidentId);
  const [keep, state] = useKeepEvidenceMutation();
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const e = evidence.data;
  if (!e) return null;

  const run = async (action: KeepingAction, message: string) => {
    setError(null);
    setDone(null);
    try {
      await keep({ incidentId, action, reason: reason.trim() }).unwrap();
      setReason("");
      setDone(message);
    } catch (err) {
      setError(refusal(err, "That could not be done."));
    }
  };
  const ready = reason.trim().length >= 10 && !state.isLoading;

  return (
    <section
      aria-labelledby="keeping"
      className="space-y-2 rounded-soft bg-panel p-4 ring-1 ring-inset ring-line"
    >
      <h2 id="keeping" className="text-body font-semibold">
        Keeping this footage
      </h2>
      {e.held ? (
        <p className="text-label">
          <span className="font-medium">On legal hold</span>
          {e.hold_at && (
            <span className="text-ink-muted"> since {pakistanDateTime(new Date(e.hold_at))}</span>
          )}
          {e.hold_reason && <span className="text-ink-muted">: “{e.hold_reason}”</span>}. Nothing is deleted
          until the hold is released.
        </p>
      ) : (
        <p className="text-label text-ink-muted">
          {e.preserved && e.case_expires_at
            ? `In the case file until ${pakistanDate(new Date(e.case_expires_at))}. `
            : "Blurred footage is kept 90 days. "}
          The unblurred original is kept 30 days. A legal hold keeps everything until it is released.
        </p>
      )}
      <label className="block space-y-1 text-label">
        <span className="font-medium">Reason</span>
        <textarea
          value={reason}
          onChange={(ev) => setReason(ev.target.value)}
          rows={2}
          placeholder="At least 10 characters. Recorded in the audit log."
          className="w-full rounded-tight bg-raised px-2 py-1.5 text-body ring-1 ring-inset ring-line-strong focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
        />
      </label>
      <div className="flex flex-wrap gap-2">
        {e.held ? (
          <Button
            icon={<LockOpen aria-hidden className="size-4" />}
            disabled={!ready}
            onClick={() => run("hold/release", "Hold released. Footage past its retention goes tonight.")}
          >
            Release the hold
          </Button>
        ) : (
          <>
            <Button
              icon={<Lock aria-hidden className="size-4" />}
              disabled={!ready}
              onClick={() => run("hold", "Legal hold placed.")}
            >
              Place a legal hold
            </Button>
            {e.preserved && (
              <Button
                variant="quiet"
                disabled={!ready}
                onClick={() => run("case/release", "Case released: back to the usual 90 days.")}
              >
                Release the case
              </Button>
            )}
          </>
        )}
      </div>
      {done && (
        <p role="status" className="text-label">
          {done}
        </p>
      )}
      {error && (
        <p role="alert" className="text-label text-sev-high">
          {error}
        </p>
      )}
    </section>
  );
}
