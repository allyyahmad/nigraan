import { Eye } from "lucide-react";
import { useState } from "react";

import { Button } from "@/design-system";
import { useUnmaskEvidenceMutation } from "@/domains/evidence/api";
import { refusal } from "@/store/refusal";

/**
 * The unblurred original (F5, scene 2; FR-M05-05, NFR-SEC-10): security
 * command and administrators only, behind a reason in their own words that
 * goes into the audit log against their name before the link exists. The link
 * lasts minutes, and nothing unblurred is ever printed with the report.
 */
export function UnmaskPanel({ incidentId }: { incidentId: string }) {
  const [unmask, state] = useUnmaskEvidenceMutation();
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const result = state.data;
  const stills = result?.original_keyframe_urls ?? [];

  if (result) {
    const minutes = Math.max(1, Math.round(result.expires_in / 60));
    return (
      <section
        aria-labelledby="unmasked"
        className="space-y-2 rounded-soft bg-panel p-4 ring-1 ring-inset ring-line"
      >
        <h2 id="unmasked" className="text-body font-semibold">
          The unblurred original
        </h2>
        {result.original_clip_url ? (
          <video
            controls
            muted
            playsInline
            src={result.original_clip_url}
            aria-label="The unblurred clip"
            className="aspect-video w-full rounded-soft bg-video"
          />
        ) : (
          <p className="text-label text-ink-muted">No unblurred clip was kept for this incident.</p>
        )}
        {stills.length > 0 && (
          <ul aria-label="Unblurred keyframes" className="grid grid-cols-3 gap-1.5">
            {stills.map((src, n) => (
              <li key={src}>
                <img
                  src={src}
                  alt={`Unblurred keyframe ${n + 1}`}
                  className="aspect-video w-full rounded-tight object-cover"
                />
              </li>
            ))}
          </ul>
        )}
        <p className="text-caption text-ink-muted">
          These links stop working in {minutes} {minutes === 1 ? "minute" : "minutes"}. Recorded in the audit
          log: “{result.reason}”.
        </p>
      </section>
    );
  }

  return (
    <section
      aria-labelledby="unmask"
      className="space-y-2 rounded-soft bg-panel p-4 ring-1 ring-inset ring-line"
    >
      <h2 id="unmask" className="text-body font-semibold">
        See faces
      </h2>
      <p className="text-label text-ink-muted">
        The evidence above is blurred. The original is shown for a reason, which is recorded against your
        name.
      </p>
      <label className="block space-y-1 text-label">
        <span className="font-medium">Reason</span>
        <textarea
          value={reason}
          onChange={(e) => setReason(e.target.value)}
          rows={2}
          className="w-full rounded-tight bg-raised px-2 py-1.5 text-body ring-1 ring-inset ring-line-strong focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
        />
      </label>
      <Button
        icon={<Eye aria-hidden className="size-4" />}
        disabled={reason.trim().length < 5 || state.isLoading}
        onClick={async () => {
          setError(null);
          try {
            await unmask({ incidentId, reason: reason.trim() }).unwrap();
          } catch (err) {
            setError(refusal(err, "The original could not be shown."));
          }
        }}
      >
        Show the original
      </Button>
      {error && (
        <p role="alert" className="text-label text-sev-high">
          {error}
        </p>
      )}
    </section>
  );
}
