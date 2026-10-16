import { motion } from "framer-motion";
import { AlertTriangle, Check, ChevronsRight } from "lucide-react";
import { cn } from "@/lib/utils";
import { useGatekeeperFunnelQuery } from "@/store/api/analyticsApi";
import { CASCADE_ORDER, type GatekeeperFunnelStage, type GatekeeperStage } from "@/types";

/**
 * The gatekeeper funnel — FR-M10-03.
 *
 * **Every number here now comes from `/analytics/gatekeeper-funnel`.** This
 * component previously held six literal stages with invented percentages and
 * rendered them behind a green `PASS` badge and a "99.89 % reduction" figure
 * derived from those constants; it also claimed an evaluation set
 * ("UCF-Crime + CRxK · dual held-out") for a model that does not exist and an
 * `EVAL_PLAN.md` that is unwritten Phase 5 work.
 *
 * The panel answers one question, and it is an operations question rather than
 * a marketing one: **where are frames being discarded, and is any stage
 * discarding too many?** Risk R11 is that a cascade multiplies recall loss if
 * any single stage is precision-tuned, and per-stage drop rates are the only
 * way that becomes visible before a missed incident makes it visible.
 */

const STAGE_LABELS: Record<GatekeeperStage, { label: string; detail: string }> = {
  FRAME_SKIP: { label: "Frame skip", detail: "Every nth frame · not a judgement, a decision not to look" },
  MOTION: { label: "MOG2 motion", detail: "Inside the 2 to 60% band · above it the camera moved" },
  PERSON: { label: "YOLOv8n person", detail: "Feeds the zone rules · no model, no Intrusion" },
  CHAOS: { label: "Optical-flow chaos", detail: "Speed × direction disagreement · gates Tier-1 only" },
  TIER1: { label: "Tier-1 screener", detail: "Binary normal / anomalous · assigns no class" },
  TIER2: { label: "Tier-2 verifier", detail: "VideoMAE · four classes" },
};

/** FR-M03-15: filter ≥ 90 % of frames before Tier-1, so ≤ 10 % may reach it. */
const TIER1_BUDGET = 0.1;

/** `BUCKET_MINUTES` in `app/pipeline/gatekeeper/metrics.py`. There is nothing
 *  newer to fetch inside one bucket. */
const BUCKET_MINUTES = 5;

export const GatekeeperFunnel = ({ className }: { className?: string }) => {
  const { data, isLoading, isError } = useGatekeeperFunnelQuery(
    { hours: 24 },
    // **Matched to the flush cadence, not chosen for feel.** The pipeline
    // accumulates counters in memory and writes one row per stage per camera
    // every five minutes, so polling faster returns the same numbers and
    // polling not at all leaves a control-room panel showing whatever was true
    // when the page loaded.
    { pollingInterval: BUCKET_MINUTES * 60_000 },
  );

  const ordered = data
    ? CASCADE_ORDER.map((stage) => data.stages.find((s) => s.stage === stage)).filter(
        (s): s is GatekeeperFunnelStage => s !== undefined,
      )
    : [];

  const entered = data?.frames_in ?? 0;
  const withinBudget = (data?.reaching_tier1_ratio ?? 0) <= TIER1_BUDGET;

  return (
    <div className={cn("rounded-sm border border-border bg-surface p-4 shadow-card", className)}>
      <div className="mb-3 flex items-end justify-between gap-3">
        <div>
          <h3 className="text-sm font-bold">Gatekeeper funnel · M03 pipeline</h3>
          <p className="text-xs text-muted-foreground">
            Frames surviving each stage, last 24 h. Target FR-M03-15 · ≥ 90 % filtered before Tier-1.
          </p>
        </div>
        {data && entered > 0 && (
          <span
            className={cn(
              "inline-flex shrink-0 items-center gap-1.5 rounded-sm px-2 py-1 font-mono text-[10px] font-bold",
              withinBudget ? "bg-success/10 text-success" : "bg-destructive/10 text-destructive",
            )}
          >
            {withinBudget ? <Check className="h-3 w-3" /> : <AlertTriangle className="h-3 w-3" />}
            {withinBudget ? "WITHIN BUDGET" : "OVER BUDGET"} · {(data.reaching_tier1_ratio * 100).toFixed(2)}%
            reach Tier-1
          </span>
        )}
      </div>

      {isLoading && <Placeholder>Reading counters…</Placeholder>}

      {isError && (
        <Placeholder tone="destructive">
          Could not read the funnel. The counters live in Postgres, so this is an API problem rather than a
          pipeline one.
        </Placeholder>
      )}

      {/* **Not an empty chart.** No rows means the pipeline is not running or
          has not reached its first five-minute flush — which is a different
          thing from a pipeline that is discarding everything, and a funnel
          drawn with zeroes cannot tell you which. */}
      {data && ordered.length === 0 && (
        <Placeholder>
          No counters recorded in this window. The pipeline flushes in five-minute buckets, so a service that
          has just started has not written one yet.
        </Placeholder>
      )}

      {ordered.length > 0 && (
        <ol className="space-y-1.5">
          {ordered.map((stage, i) => {
            const previous = i === 0 ? null : ordered[i - 1];
            // Share of *all* frames still alive at this stage — what a funnel
            // means. `pass_rate` is the stage's own rate, shown separately;
            // the two answer different questions and the old component
            // conflated them.
            const share = entered > 0 ? stage.frames_in / entered : 0;
            const dropped = stage.frames_in - stage.frames_passed;
            const meta = STAGE_LABELS[stage.stage];
            // Logarithmic, so a stage passing 0.1 % is still a visible bar
            // rather than a hairline.
            const width = Math.max(8, (Math.log10(share * 100 + 0.01) + 2) * 28);
            const tone = share < 0.01 ? "success" : share < 0.1 ? "warning" : "primary";

            return (
              <li key={stage.stage} className="grid grid-cols-[190px_1fr_130px] items-center gap-3">
                <div>
                  <div className="text-xs font-semibold">{meta.label}</div>
                  <div className="font-mono text-[10px] text-muted-foreground">{meta.detail}</div>
                </div>
                <div className="relative h-7">
                  <motion.div
                    initial={{ width: 0 }}
                    animate={{ width: `${width}%` }}
                    transition={{ duration: 0.8, delay: i * 0.08, ease: "easeOut" }}
                    className={cn(
                      "h-7 rounded-sm border",
                      tone === "primary" && "border-primary/40 bg-primary/15",
                      tone === "warning" && "border-warning/40 bg-warning/15",
                      tone === "success" && "border-success/40 bg-success/15",
                    )}
                  >
                    <div className="flex h-full items-center justify-between px-2">
                      <span className="font-mono text-[11px] font-bold tabular-nums">
                        {formatShare(share)}
                      </span>
                      {previous && (
                        <span className="inline-flex items-center gap-0.5 font-mono text-[10px] text-muted-foreground">
                          <ChevronsRight className="h-2.5 w-2.5" />
                          {(stage.pass_rate * 100).toFixed(1)}% through
                        </span>
                      )}
                    </div>
                  </motion.div>
                </div>
                <div className="text-right font-mono text-[11px]">
                  <div className="font-semibold tabular-nums">{stage.frames_in.toLocaleString()} in</div>
                  <div className="text-[10px] text-muted-foreground tabular-nums">
                    {dropped.toLocaleString()} dropped here
                  </div>
                </div>
              </li>
            );
          })}
        </ol>
      )}

      {data && entered > 0 && (
        <div className="mt-3 grid grid-cols-3 gap-3 border-t border-border pt-3 text-xs">
          <Stat label="Frames in" value={entered.toLocaleString()} hint="all cameras, 24 h" />
          <Stat
            label="Reaching Tier-1"
            value={`${(data.reaching_tier1_ratio * 100).toFixed(2)}%`}
            hint="≤ 10% target (FR-M03-15)"
            tone={withinBudget ? "success" : "destructive"}
          />
          <Stat
            label="Discarded"
            value={(entered - data.reaching_tier1).toLocaleString()}
            hint="before any model ran"
          />
        </div>
      )}
    </div>
  );
};

/** Below 1 % two decimals matter; above it they are noise. */
function formatShare(share: number): string {
  const pct = share * 100;
  return pct < 1 ? `${pct.toFixed(2)}%` : `${pct.toFixed(1)}%`;
}

const Placeholder = ({ children, tone }: { children: React.ReactNode; tone?: "destructive" }) => (
  <p
    className={cn(
      "rounded-sm border border-dashed border-border bg-surface-muted px-3 py-6 text-center text-xs",
      tone === "destructive" ? "text-destructive" : "text-muted-foreground",
    )}
  >
    {children}
  </p>
);

const Stat = ({
  label,
  value,
  hint,
  tone,
}: {
  label: string;
  value: string;
  hint: string;
  tone?: "success" | "destructive";
}) => (
  <div className="rounded-sm border border-border bg-surface-muted px-3 py-2">
    <div className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">{label}</div>
    <div
      className={cn(
        "mt-0.5 text-base font-bold tabular-nums",
        tone === "success" && "text-success",
        tone === "destructive" && "text-destructive",
      )}
    >
      {value}
    </div>
    <div className="font-mono text-[10px] text-muted-foreground">{hint}</div>
  </div>
);
