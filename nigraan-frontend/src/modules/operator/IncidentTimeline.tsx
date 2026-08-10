import { motion } from "framer-motion";
import { cn } from "@/lib/utils";
import {
  Eye,
  Inbox,
  ShieldCheck,
  Send,
  CheckCircle2,
  MapPin,
  Flag,
  XCircle,
  type LucideIcon,
} from "lucide-react";

export type IncidentState =
  | "DETECTED"
  | "PENDING_VERIFICATION"
  | "VERIFIED"
  | "DISPATCHED"
  | "ACKNOWLEDGED"
  | "ON_SCENE"
  | "RESOLVED"
  | "DISMISSED";

export interface TimelineEvent {
  state: IncidentState;
  at?: string; // ISO; missing = not yet reached
  by?: string;
}

interface NodeMeta {
  label: string;
  icon: LucideIcon;
}

const NODES: Record<Exclude<IncidentState, "DISMISSED">, NodeMeta> = {
  DETECTED: { label: "Detected", icon: Eye },
  PENDING_VERIFICATION: { label: "Queued", icon: Inbox },
  VERIFIED: { label: "Verified", icon: ShieldCheck },
  DISPATCHED: { label: "Dispatched", icon: Send },
  ACKNOWLEDGED: { label: "Acknowledged", icon: CheckCircle2 },
  ON_SCENE: { label: "On scene", icon: MapPin },
  RESOLVED: { label: "Resolved", icon: Flag },
};

const ORDER: Array<keyof typeof NODES> = [
  "DETECTED",
  "PENDING_VERIFICATION",
  "VERIFIED",
  "DISPATCHED",
  "ACKNOWLEDGED",
  "ON_SCENE",
  "RESOLVED",
];

const fmt = (iso?: string) => (iso ? new Date(iso).toLocaleTimeString("en-GB", { hour12: false }) : "—");

interface Props {
  events: TimelineEvent[];
  className?: string;
}

/**
 * Visualises the M06 incident state machine. Renders horizontal nodes
 * for the happy-path progression; collapses to a single dismissed marker
 * if the incident terminated as a false positive.
 */
export const IncidentTimeline = ({ events, className }: Props) => {
  const dismissed = events.find((e) => e.state === "DISMISSED");
  if (dismissed) {
    return (
      <div
        className={cn(
          "flex items-center gap-3 rounded-sm border border-border bg-surface px-3 py-2 text-xs",
          className,
        )}
      >
        <span className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-muted text-muted-foreground">
          <XCircle className="h-4 w-4" />
        </span>
        <div>
          <div className="font-semibold">Dismissed as false positive</div>
          <div className="font-mono text-[10px] text-muted-foreground">
            {fmt(dismissed.at)} {dismissed.by ? `· ${dismissed.by}` : ""}
          </div>
        </div>
      </div>
    );
  }

  const byState = new Map(events.map((e) => [e.state, e]));
  const lastDoneIdx = ORDER.reduce((max, key, i) => (byState.get(key)?.at ? i : max), -1);

  return (
    <div className={cn("rounded-sm border border-border bg-surface p-3", className)}>
      <div className="mb-2 flex items-center justify-between">
        <h3 className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">Lifecycle</h3>
        <span className="font-mono text-[10px] text-muted-foreground">M06 · state machine</span>
      </div>
      <ol className="relative flex items-start justify-between">
        {ORDER.map((key, i) => {
          const evt = byState.get(key);
          const reached = i <= lastDoneIdx;
          const current = i === lastDoneIdx;
          const future = i > lastDoneIdx;
          const meta = NODES[key];
          const Icon = meta.icon;
          return (
            <li key={key} className="relative flex flex-1 flex-col items-center gap-1.5">
              {i > 0 && (
                <span
                  aria-hidden
                  className={cn(
                    "absolute right-1/2 top-3 h-px w-full -translate-y-1/2",
                    i <= lastDoneIdx ? "bg-primary" : "bg-border",
                  )}
                />
              )}
              <motion.span
                initial={{ scale: 0.85, opacity: 0 }}
                animate={{ scale: 1, opacity: 1 }}
                transition={{ delay: i * 0.04 }}
                className={cn(
                  "relative z-10 inline-flex h-6 w-6 items-center justify-center rounded-full border text-[11px]",
                  reached && !current && "border-primary bg-primary text-primary-foreground",
                  current && "border-primary bg-primary text-primary-foreground ring-4 ring-primary/20",
                  future && "border-border bg-surface text-muted-foreground",
                )}
              >
                <Icon className="h-3 w-3" />
              </motion.span>
              <span
                className={cn(
                  "text-center text-[10px] font-medium",
                  reached ? "text-foreground" : "text-muted-foreground",
                )}
              >
                {meta.label}
              </span>
              <span className="font-mono text-[9px] text-muted-foreground">{fmt(evt?.at)}</span>
            </li>
          );
        })}
      </ol>
    </div>
  );
};

/** Derive a plausible event log for a mock alert based on its current status. */
export function deriveEvents(args: {
  status: "PENDING_VERIFICATION" | "VERIFIED" | "DISMISSED";
  createdAt: string;
}): TimelineEvent[] {
  const t0 = new Date(args.createdAt).getTime();
  const at = (offsetSec: number) => new Date(t0 + offsetSec * 1000).toISOString();

  if (args.status === "DISMISSED") {
    return [
      { state: "DETECTED", at: at(0) },
      { state: "PENDING_VERIFICATION", at: at(2) },
      { state: "DISMISSED", at: at(18), by: "OP-204" },
    ];
  }

  const events: TimelineEvent[] = [
    { state: "DETECTED", at: at(0) },
    { state: "PENDING_VERIFICATION", at: at(2) },
  ];
  if (args.status === "VERIFIED") {
    events.push(
      { state: "VERIFIED", at: at(22), by: "OP-204" },
      { state: "DISPATCHED", at: at(24) },
      { state: "ACKNOWLEDGED", at: at(41), by: "GUARD-09" },
    );
    // future states left empty
  }
  return events;
}
