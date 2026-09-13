import { useState } from "react";
import { AlertTriangle, Send, ShieldQuestion } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useNearestGuardQuery } from "@/store/api/guardsApi";
import type { Incident } from "@/types";

/**
 * Assigning a guard to a verified incident — FR-M08-03, FR-M08-04.
 *
 * **The nearest guard is pre-selected, and the operator may override.** That is
 * FR-M08-04 exactly, and the override is a choice between named people rather
 * than a free-text box, because the thing being chosen is a person who will be
 * sent somewhere.
 *
 * **`by_distance` is shown, not hidden.** The backend ranks by distance only
 * when a guard's GPS fix is recent enough to mean something (see
 * `app/incidents/duty.py`); when none is, it still offers somebody on shift and
 * says the ordering was not a measurement. An operator overriding a guess
 * deserves to know it was one — presenting "nearest" over a forty-minute-old
 * ping is how somebody is sent to the wrong gate with confidence.
 */

interface Props {
  incident: Incident;
  onDispatch: (guardId: string) => void;
  pending?: boolean;
}

export function DispatchPanel({ incident, onDispatch, pending }: Props) {
  const { data, isFetching } = useNearestGuardQuery(incident.camera_id);
  const [chosen, setChosen] = useState<string | null>(null);

  // **The reset on a new incident is a `key` at the call site, not an effect
  // here** — the same decision `DismissReasonSheet` documents. Clearing with
  // `setChosen(null)` inside `useEffect` renders once with the previous
  // incident's guard still selected and again with it cleared, which React 19
  // flags as a cascading render and which on *this* form means a dispatch
  // button briefly naming the wrong person. Remounting gives fresh state before
  // the first paint. See `CommandPage`.

  const candidates = data?.candidates ?? [];
  const selected = chosen ?? data?.nearest?.user_id ?? null;
  const byDistance = data?.nearest?.by_distance ?? false;

  if (isFetching && !data) {
    return <p className="p-4 text-[12.5px] text-muted-foreground">Finding guards…</p>;
  }

  if (candidates.length === 0) {
    return (
      <div className="flex items-start gap-2 rounded-md border border-warning/40 bg-warning/10 p-3">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warning" />
        <div className="text-[12.5px]">
          <div className="font-medium">Nobody is on duty</div>
          <p className="mt-0.5 text-muted-foreground">
            This incident will be flagged unassignable. Escalation will retry as guards come on shift.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {!byDistance && (
        <div className="flex items-start gap-2 rounded-md border border-border bg-muted/40 p-2.5">
          <ShieldQuestion className="mt-0.5 h-3.5 w-3.5 shrink-0 text-muted-foreground" />
          <p className="text-[11.5px] leading-snug text-muted-foreground">
            No guard has reported a recent position, so this is <strong>not</strong> ordered by distance —
            everyone listed is simply on shift.
          </p>
        </div>
      )}

      <ul className="space-y-1.5">
        {candidates.map((guard) => {
          const active = selected === guard.user_id;
          return (
            <li key={guard.user_id}>
              <button
                type="button"
                onClick={() => setChosen(guard.user_id)}
                aria-pressed={active}
                className={`flex w-full items-center justify-between rounded-md border px-3 py-2 text-left transition-colors ${
                  active ? "border-primary/50 bg-primary/[0.06]" : "border-border bg-card hover:bg-muted/40"
                }`}
              >
                <span className="text-[13px] font-medium">{guard.full_name}</span>
                <span className="text-[11.5px] text-muted-foreground">
                  {guard.duty_status === "ON_SCENE" ? "on another incident · " : ""}
                  {guard.metres != null ? `${Math.round(guard.metres)} m` : "position unknown"}
                </span>
              </button>
            </li>
          );
        })}
      </ul>

      <Button
        size="sm"
        className="w-full gap-1.5"
        disabled={!selected || pending}
        onClick={() => selected && onDispatch(selected)}
      >
        <Send className="h-3.5 w-3.5" />
        {pending ? "Dispatching…" : "Dispatch"}
      </Button>
    </div>
  );
}
