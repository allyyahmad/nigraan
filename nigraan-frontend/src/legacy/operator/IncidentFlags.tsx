import { AlertTriangle, Clock, Crosshair, Layers, ShieldAlert, UserX } from "lucide-react";

import { cn } from "@/lib/utils";
import type { Incident } from "@/types";
import { canRecall, hasMeaningfulConfidence, isRuleRaised, sourceLabel } from "./view";

/**
 * The fields the operator surface has never shown — task 2.5.5.
 *
 * Each is a MUST requirement with, until now, no pixel anywhere:
 *
 * - **`source`** (BDR-003) — the only way to see that an Intrusion came from
 *   the zone rule rather than the classifier. Read the class alone and a
 *   deterministic finding and a model guess look identical.
 * - **`weapon_signal`** (BDR-007) — it raised this incident's priority by a
 *   level. An operator deciding how hard to lean on a dispatch should know that.
 * - **`is_stale`** (FR-M06-14) — replayed from a backlog. Showing it as live
 *   sends a guard running at something that finished an hour ago.
 * - **`auto_verified`** (FR-M06-02b) — nobody has looked at this yet, and it is
 *   already dispatched. The Recall action is required while it holds.
 * - **`unassignable`** (FR-M06-04b) — escalation found nobody. Not "dispatch
 *   pending": nobody is coming.
 * - **`contributing_sources`** (FR-M03-18) — a zone rule and the classifier
 *   both fired for one occurrence and the duplicate was suppressed. Two
 *   independent mechanisms agreeing is stronger evidence than either alone.
 */

const chip = "inline-flex items-center gap-1 rounded-sm px-1.5 py-0.5 text-[10px] font-semibold";

export const IncidentFlags = ({ incident, className }: { incident: Incident; className?: string }) => {
  const flags = [];

  if (isRuleRaised(incident)) {
    flags.push(
      <span key="rule" className={cn(chip, "bg-primary/15 text-primary")} title="BDR-003">
        <Crosshair className="h-3 w-3" /> Zone rule
      </span>,
    );
  } else if (incident.source !== "MODEL") {
    flags.push(
      <span key="src" className={cn(chip, "bg-muted text-muted-foreground")}>
        {sourceLabel(incident.source)}
      </span>,
    );
  }

  // FR-M03-18. A zone rule and the classifier both fired for one real
  // occurrence, and M03 suppressed the duplicate rather than raising two
  // incidents. Worth showing: two independent mechanisms agreeing is stronger
  // evidence than either alone, and an operator triaging a queue should be able
  // to see which rows have it.
  const corroborating = (incident.contributing_sources ?? []).filter((s) => s !== incident.source);
  if (corroborating.length > 0) {
    flags.push(
      <span
        key="corroborated"
        className={cn(chip, "bg-success/15 text-success")}
        title={`One occurrence, confirmed by ${corroborating
          .map(sourceLabel)
          .join(" and ")} as well (FR-M03-18)`}
      >
        <Layers className="h-3 w-3" /> Corroborated
      </span>,
    );
  }

  if (incident.weapon_signal) {
    flags.push(
      <span
        key="weapon"
        className={cn(chip, "bg-destructive/15 text-destructive")}
        title="A weapon signal raised this incident's priority by one level (BDR-007)"
      >
        <ShieldAlert className="h-3 w-3" /> Weapon
      </span>,
    );
  }

  if (incident.is_stale) {
    flags.push(
      <span
        key="stale"
        className={cn(chip, "bg-warning/20 text-warning-foreground")}
        title="Replayed from a backlog, so this is not live (FR-M06-14)"
      >
        <Clock className="h-3 w-3" /> Stale
      </span>,
    );
  }

  if (canRecall(incident)) {
    flags.push(
      <span
        key="auto"
        className={cn(chip, "bg-destructive/15 text-destructive")}
        title="Created verified and dispatched without human review (BDR-008). Recall is available."
      >
        <AlertTriangle className="h-3 w-3" /> Auto-verified
      </span>,
    );
  }

  if (incident.unassignable) {
    flags.push(
      <span
        key="unassignable"
        className={cn(chip, "bg-destructive text-destructive-foreground")}
        title="Escalation found no on-duty guard (FR-M06-04b)"
      >
        <UserX className="h-3 w-3" /> Nobody assigned
      </span>,
    );
  }

  if (flags.length === 0) return null;
  return <div className={cn("flex flex-wrap gap-1", className)}>{flags}</div>;
};

/**
 * Confidence, shown only where it means something.
 *
 * `confidence` is a model output. For a zone rule, a panic press or a system
 * event there is no model, and rendering "0%" next to a correct deterministic
 * finding reads as a failed detection (BDR-003).
 */
export const ConfidenceReadout = ({ incident, className }: { incident: Incident; className?: string }) => {
  if (!hasMeaningfulConfidence(incident)) {
    return (
      <span className={cn("font-mono text-[11px] text-muted-foreground", className)}>Deterministic</span>
    );
  }
  return (
    <span className={cn("font-mono text-[11px]", className)}>
      Confidence <span className="font-bold">{Math.round(incident.confidence * 100)}%</span>
    </span>
  );
};
