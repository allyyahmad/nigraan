import { Check, ShieldAlert, Undo2, X } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { pakistanDateTime } from "@/app/time";
import {
  Button,
  CLASS_LABEL,
  Kbd,
  SEVERITY,
  SeverityBadge,
  StateBlock,
  cx,
  sourceLabel,
} from "@/design-system";
import { EvidenceView } from "@/domains/evidence/EvidenceView";
import { TrailTab } from "@/domains/incidents/TrailTab";
import { useNearestGuardQuery } from "@/domains/guards/api";
import { useIncidentQuery, useTransitionMutation } from "@/domains/incidents/api";
import { refusal } from "@/store/refusal";
import type { Camera, DismissalReason, Incident } from "@/types";

import { REASONS } from "./queue";

/**
 * The decision (F3, scenes 3 and 4; FR-M07-04 to -07, FR-M06-02b, FR-M07-16).
 *
 * The evidence first: the clip and the keyframes M05 produced, with faces
 * blurred, or a plain "being prepared" until they exist. Then the decision at
 * **equal cost**: verifying and dismissing are each two steps (choose, then
 * confirm), because a one-click verify against a three-click dismiss is the
 * asymmetry operators learn to lean on. A dismissal needs one of five bounded
 * reasons, never free text. A verified incident is dispatched from here, the
 * nearest on-duty guard pre-selected; a CRITICAL arrives verified and
 * dispatched already, says so, and can be recalled.
 *
 * Keyboard: V verify, D dismiss, 1 to 5 the reason, Enter confirm, Esc back.
 */

export type Step = "idle" | "verify" | "dismiss" | "recall";

const STATUS_WORDS: Partial<Record<Incident["status"], string>> = {
  VERIFIED: "Verified, waiting for a guard",
  DISPATCHED: "Guard dispatched",
  ACKNOWLEDGED: "Guard on the way",
  ON_SCENE: "Guard on scene",
  RESOLVED: "Resolved",
};

interface Props {
  incidentId: string;
  cameras: Map<string, Camera>;
  /** Operator and command decide; an administrator watches. */
  canDecide: boolean;
  step: Step;
  onStep: (step: Step) => void;
  reason: DismissalReason | null;
  onReason: (reason: DismissalReason | null) => void;
  onClose: () => void;
  /** `stay`: keep the incident open, as after verifying, when dispatch comes next. */
  onDone: (message: string, stay?: boolean) => void;
  /** Hold a dismissal for the undo window instead of sending it (FR-M07-07). */
  onHoldDismissal?: (incident: Incident, reason: DismissalReason, where: string) => void;
}

export function DecisionPanel({
  incidentId,
  cameras,
  canDecide,
  step,
  onStep,
  reason,
  onReason,
  onClose,
  onDone,
  onHoldDismissal,
}: Props) {
  const incident = useIncidentQuery(incidentId, { pollingInterval: 10_000 });
  const i = incident.data;
  if (!i) {
    return (
      <Panel onClose={onClose} title="Loading the incident">
        <StateBlock
          state={incident.isError ? "error" : "loading"}
          title={incident.isError ? "Could not load it" : "Loading"}
        />
      </Panel>
    );
  }
  const camera = cameras.get(i.camera_id);
  return (
    <Panel
      onClose={onClose}
      title={`${CLASS_LABEL[i.crime_class]} at ${camera?.name ?? "an unknown camera"}`}
      footer={
        canDecide ? (
          <Actions
            incident={i}
            camera={camera}
            step={step}
            onStep={onStep}
            reason={reason}
            onReason={onReason}
            onDone={onDone}
            onHoldDismissal={onHoldDismissal}
          />
        ) : (
          <p className="text-label text-ink-muted">
            The operator and security command decide; an administrator watches.
          </p>
        )
      }
    >
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-label text-ink-muted">
        <SeverityBadge priority={i.priority} />
        <span>{pakistanDateTime(new Date(i.detection_time))}</span>
        <span>{sourceLabel(i)}</span>
        {i.weapon_signal && <span className="text-sev-high">Weapon signal</span>}
        <Link
          to={`/incidents/${i.incident_id}`}
          className="ml-auto underline underline-offset-2 hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
        >
          Full record
        </Link>
      </div>
      {i.crime_class === "UNCLASSIFIED" && (
        // FR-M03-17: something moved that the screener flagged, and the model
        // could not say what in time. The footage is the only answer.
        <p className="text-label text-ink-muted">
          The model could not name a crime in time. Review the footage before deciding.
        </p>
      )}
      <EvidenceView incidentId={i.incident_id} priority={i.priority} />
      {/* FR-M04-04 and -04a, where the operator is deciding: on a CRITICAL or
          HIGH alert, who was in frame, to choose one and follow them across
          cameras. It was on the full record only, one click away from the
          moment it matters. */}
      {(i.priority === "HIGH" || i.priority === "CRITICAL") && (
        <section aria-label="Follow a person across cameras" className="space-y-2">
          <h3 className="text-body font-semibold">Follow a person across cameras</h3>
          <TrailTab incidentId={i.incident_id} cameras={[...cameras.values()]} />
        </section>
      )}
    </Panel>
  );
}

function Panel({
  title,
  onClose,
  children,
  footer,
}: {
  title: string;
  onClose: () => void;
  children: React.ReactNode;
  /** The decision itself, kept in view under the evidence. Below the person
   *  photos it was a scroll away, and the reasons ran off the screen. */
  footer?: React.ReactNode;
}) {
  return (
    <section aria-label="Decision" className="flex h-full min-h-0 flex-col">
      <header className="flex items-start justify-between gap-3 border-b border-line bg-panel px-4 py-3">
        <h2 className="text-title">{title}</h2>
        <Button
          size="sm"
          variant="quiet"
          aria-label="Close the decision (Esc)"
          icon={<X aria-hidden className="size-4" />}
          onClick={onClose}
        />
      </header>
      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-4">{children}</div>
      {footer && (
        <div className="max-h-[60%] shrink-0 overflow-y-auto border-t border-line bg-panel px-4 py-3">
          {footer}
        </div>
      )}
    </section>
  );
}

function Actions({
  incident: i,
  camera,
  step,
  onStep,
  reason,
  onReason,
  onDone,
  onHoldDismissal,
}: {
  incident: Incident;
  camera: Camera | undefined;
  step: Step;
  onStep: (step: Step) => void;
  reason: DismissalReason | null;
  onReason: (reason: DismissalReason | null) => void;
  /** `stay`: keep the incident open, as after verifying, when dispatch comes next. */
  onDone: (message: string, stay?: boolean) => void;
  onHoldDismissal?: (incident: Incident, reason: DismissalReason, where: string) => void;
}) {
  const [transition, busy] = useTransitionMutation();
  const [error, setError] = useState<string | null>(null);
  const [guard, setGuard] = useState<string | null>(null);
  const verified = i.status === "VERIFIED";
  const nearest = useNearestGuardQuery(i.camera_id, { skip: !verified });
  const candidates = nearest.data?.candidates ?? [];
  const chosen = guard ?? nearest.data?.nearest?.user_id ?? null;
  const where = camera?.name ?? "the camera";

  const move = async (body: Parameters<typeof transition>[0]["body"], done: string, stay = false) => {
    setError(null);
    try {
      await transition({
        id: i.incident_id,
        body: { ...body, client_action_id: crypto.randomUUID() },
      }).unwrap();
      onStep("idle");
      onReason(null);
      onDone(done, stay);
    } catch (err) {
      setError(refusal(err, "That did not go through. Try again."));
    }
  };

  if (i.status === "PENDING_VERIFICATION") {
    return (
      <div className="space-y-3">
        {step === "idle" && (
          <div className="grid grid-cols-2 gap-2">
            <Button
              variant="primary"
              className="h-11 justify-center"
              icon={<Check aria-hidden className="size-4" />}
              onClick={() => onStep("verify")}
            >
              Verify <Kbd>V</Kbd>
            </Button>
            <Button
              className="h-11 justify-center"
              icon={<X aria-hidden className="size-4" />}
              onClick={() => onStep("dismiss")}
            >
              Dismiss <Kbd>D</Kbd>
            </Button>
          </div>
        )}
        {step === "verify" && (
          <Confirm
            question={`Verify this as a real ${CLASS_LABEL[i.crime_class].toLowerCase()} at ${where}? It goes to security command and to dispatch.`}
            confirm="Confirm verify"
            busy={busy.isLoading}
            onConfirm={() =>
              void move({ to: "VERIFIED" }, `Verified: ${CLASS_LABEL[i.crime_class]} at ${where}.`, true)
            }
            onBack={() => onStep("idle")}
          />
        )}
        {(step === "dismiss" || step === "recall") && (
          <ReasonPicker
            reason={reason}
            onReason={onReason}
            busy={busy.isLoading}
            confirm="Confirm dismiss"
            onConfirm={() => {
              if (!reason) return;
              if (onHoldDismissal) {
                onStep("idle");
                onReason(null);
                onHoldDismissal(i, reason, where);
              } else
                void move(
                  { to: "DISMISSED", reason },
                  `Dismissed: ${CLASS_LABEL[i.crime_class]} at ${where}.`,
                );
            }}
            onBack={() => {
              onStep("idle");
              onReason(null);
            }}
          />
        )}
        {error && <Refusal text={error} />}
      </div>
    );
  }

  if (i.status === "DISMISSED") {
    return <Reopen incident={i} where={where} onDone={onDone} />;
  }

  const recallable = i.status === "VERIFIED" || i.status === "DISPATCHED";
  return (
    <div className="space-y-3">
      {i.auto_verified && (
        <p className="flex items-start gap-2 rounded-soft bg-sev-critical/10 px-3 py-2 text-label ring-1 ring-inset ring-sev-critical/40">
          <ShieldAlert aria-hidden className="mt-0.5 size-4 shrink-0 text-sev-critical" />
          Arrived verified{i.status === "DISPATCHED" ? " and dispatched" : ""}: a{" "}
          {SEVERITY[i.priority].label.toLowerCase()} incident does not wait for a decision. Recall it if it is
          not real.
        </p>
      )}
      <p className="flex items-center gap-2 text-label text-ink-muted">
        Status
        <span className="rounded-full bg-action/15 px-2.5 py-0.5 font-medium text-ink">
          {STATUS_WORDS[i.status] ?? i.status.replaceAll("_", " ").toLowerCase()}
        </span>
      </p>
      {verified && step === "idle" && (
        <fieldset className="space-y-2">
          <legend className="sr-only">Dispatch a guard</legend>
          <p className="text-label font-medium">Dispatch a guard</p>
          {nearest.isLoading ? (
            <p className="text-label text-ink-muted">Finding the nearest guard…</p>
          ) : candidates.length === 0 ? (
            <p className="text-label text-sev-high">
              No guard is on duty. Put one on duty, or call the guard room.
            </p>
          ) : (
            <ul className="space-y-1" role="radiogroup" aria-label="Guards on duty">
              {candidates.map((g) => (
                <li key={g.user_id}>
                  <label className="flex items-center gap-2 text-label">
                    <input
                      type="radio"
                      name="guard"
                      checked={chosen === g.user_id}
                      onChange={() => setGuard(g.user_id)}
                      className="accent-action"
                    />
                    <span className="font-medium">{g.full_name}</span>
                    <span className="text-ink-muted">
                      {g.metres !== null && g.metres !== undefined
                        ? `${Math.round(g.metres)} m away`
                        : "position not known"}
                      {g.user_id === nearest.data?.nearest?.user_id && " · nearest"}
                    </span>
                  </label>
                </li>
              ))}
            </ul>
          )}
          <Button
            variant="primary"
            disabled={!chosen || busy.isLoading}
            onClick={() =>
              void move(
                { to: "DISPATCHED", guard_id: chosen },
                `Dispatched to ${candidates.find((g) => g.user_id === chosen)?.full_name ?? "the guard"}.`,
              )
            }
          >
            Dispatch
          </Button>
        </fieldset>
      )}
      {recallable && step === "idle" && (
        <Button icon={<Undo2 aria-hidden className="size-4" />} onClick={() => onStep("recall")}>
          {i.status === "DISPATCHED" ? "Recall the guard" : "Stand down"}
        </Button>
      )}
      {step === "recall" && (
        <ReasonPicker
          reason={reason}
          onReason={onReason}
          busy={busy.isLoading}
          confirm={i.status === "DISPATCHED" ? "Confirm recall" : "Confirm stand down"}
          onConfirm={() =>
            reason &&
            void move({ to: "DISMISSED", reason }, `Recalled: ${CLASS_LABEL[i.crime_class]} at ${where}.`)
          }
          onBack={() => {
            onStep("idle");
            onReason(null);
          }}
        />
      )}
      {error && <Refusal text={error} />}
    </div>
  );
}

/**
 * Reopening a dismissal (FR-M06-13): for a day after it, with a reason in the
 * operator's own words, since a judgement reversed does not reduce to a list.
 * The server holds the window and says when it has closed.
 */
function Reopen({
  incident: i,
  where,
  onDone,
}: {
  incident: Incident;
  where: string;
  onDone: (message: string, stay?: boolean) => void;
}) {
  const [transition, busy] = useTransitionMutation();
  const [why, setWhy] = useState("");
  const [error, setError] = useState<string | null>(null);
  const reason = REASONS.find((r) => r.value === i.dismissal_reason)?.label;
  return (
    <div className="space-y-3">
      <p className="text-label">
        Dismissed{reason ? <>: {reason.toLowerCase()}</> : null}.{" "}
        <span className="text-ink-muted">It can be reopened for a day after the dismissal.</span>
      </p>
      <label className="block space-y-1 text-label">
        <span className="font-medium">Why reopen it?</span>
        <textarea
          value={why}
          onChange={(e) => setWhy(e.target.value)}
          rows={2}
          className="w-full rounded-tight bg-raised px-2 py-1.5 text-body ring-1 ring-inset ring-line-strong focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
        />
      </label>
      <Button
        variant="primary"
        disabled={!why.trim() || busy.isLoading}
        onClick={async () => {
          setError(null);
          try {
            await transition({
              id: i.incident_id,
              body: { to: "PENDING_VERIFICATION", notes: why.trim(), client_action_id: crypto.randomUUID() },
            }).unwrap();
            onDone(`Reopened: ${CLASS_LABEL[i.crime_class]} at ${where}. It awaits a decision again.`, true);
          } catch (err) {
            setError(refusal(err, "It could not be reopened."));
          }
        }}
      >
        Reopen
      </Button>
      {error && <Refusal text={error} />}
    </div>
  );
}

function Confirm({
  question,
  confirm,
  busy,
  onConfirm,
  onBack,
}: {
  question: string;
  confirm: string;
  busy: boolean;
  onConfirm: () => void;
  onBack: () => void;
}) {
  return (
    <div className="space-y-3">
      <p className="text-body">{question}</p>
      <div className="flex gap-2">
        <Button variant="primary" data-confirm disabled={busy} onClick={onConfirm}>
          {confirm} <Kbd>Enter</Kbd>
        </Button>
        <Button onClick={onBack}>
          Back <Kbd>Esc</Kbd>
        </Button>
      </div>
    </div>
  );
}

function ReasonPicker({
  reason,
  onReason,
  confirm,
  busy,
  onConfirm,
  onBack,
}: {
  reason: DismissalReason | null;
  onReason: (r: DismissalReason) => void;
  confirm: string;
  busy: boolean;
  onConfirm: () => void;
  onBack: () => void;
}) {
  return (
    <div className="space-y-3">
      <p className="text-body font-medium">Why is it not real?</p>
      <div role="radiogroup" aria-label="Reason" className="space-y-1">
        {REASONS.map((r, n) => (
          <button
            key={r.value}
            type="button"
            role="radio"
            aria-checked={reason === r.value}
            onClick={() => onReason(r.value)}
            className={cx(
              "flex w-full items-center gap-3 rounded-tight px-2 py-1.5 text-left text-label ring-1 ring-inset focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus",
              reason === r.value
                ? "bg-action/15 font-medium text-ink ring-2 ring-action"
                : "ring-line hover:bg-raised",
            )}
          >
            <Kbd>{String(n + 1)}</Kbd>
            {r.label}
          </button>
        ))}
      </div>
      <div className="flex gap-2">
        <Button variant="primary" data-confirm disabled={!reason || busy} onClick={onConfirm}>
          {confirm} <Kbd>Enter</Kbd>
        </Button>
        <Button onClick={onBack}>
          Back <Kbd>Esc</Kbd>
        </Button>
      </div>
    </div>
  );
}

function Refusal({ text }: { text: string }) {
  return (
    <p
      role="alert"
      className="rounded-soft bg-sev-high/10 px-3 py-2 text-label ring-1 ring-inset ring-sev-high/40"
    >
      {text}
    </p>
  );
}
