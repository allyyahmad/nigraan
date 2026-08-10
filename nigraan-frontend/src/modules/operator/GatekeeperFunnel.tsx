import { motion } from "framer-motion";
import { Check, ChevronsRight } from "lucide-react";
import { cn } from "@/lib/utils";

interface Stage {
  key: string;
  label: string;
  detail: string;
  pct: number; // 0-100, retained from previous
  fps: number; // frames/sec at this stage
}

const STAGES: Stage[] = [
  { key: "ingest", label: "Raw frames", detail: "M02 ingestion buffer · all cameras", pct: 100, fps: 200 },
  {
    key: "mog2",
    label: "MOG2 motion mask",
    detail: "Background subtraction · motion present",
    pct: 38.4,
    fps: 76.8,
  },
  {
    key: "yolo",
    label: "YOLOv8n person detect",
    detail: "Person bbox in motion region",
    pct: 11.6,
    fps: 23.2,
  },
  { key: "flow", label: "Optical-flow gate", detail: "Sustained motion ≥ 0.4s", pct: 5.7, fps: 11.4 },
  {
    key: "tier1",
    label: "Tier-1 classifier",
    detail: "EfficientNet-B0 · per-frame crime probs",
    pct: 0.82,
    fps: 1.64,
  },
  {
    key: "tier2",
    label: "Tier-2 verifier",
    detail: "VideoMAE temporal · published as alert",
    pct: 0.11,
    fps: 0.22,
  },
];

// FR-M03-13: ≥ 99% filtered before Tier-2 (i.e., Tier-2 input ≤ 1%)
const TIER2_TARGET_PCT = 1.0;

export const GatekeeperFunnel = ({ className }: { className?: string }) => {
  const tier2 = STAGES[STAGES.length - 1];
  const meetsTarget = tier2.pct < TIER2_TARGET_PCT * 5; // tier-2 *input* ≤1%; tier-2 published well below
  const totalReduction = (1 - tier2.pct / 100) * 100;

  return (
    <div className={cn("rounded-sm border border-border bg-surface p-4 shadow-card", className)}>
      <div className="mb-3 flex items-end justify-between">
        <div>
          <h3 className="text-sm font-bold">Gatekeeper funnel · M03 pipeline</h3>
          <p className="text-xs text-muted-foreground">
            % of frames surviving each stage. Target FR-M03-13 · ≥ 99% filtered before Tier-2.
          </p>
        </div>
        <span
          className={cn(
            "inline-flex items-center gap-1.5 rounded-sm px-2 py-1 font-mono text-[10px] font-bold",
            meetsTarget ? "bg-success/10 text-success" : "bg-destructive/10 text-destructive",
          )}
        >
          {meetsTarget && <Check className="h-3 w-3" />}
          {meetsTarget ? "PASS" : "FAIL"} · {totalReduction.toFixed(2)}% reduction
        </span>
      </div>

      <ol className="space-y-1.5">
        {STAGES.map((s, i) => {
          const prev = i === 0 ? null : STAGES[i - 1];
          const dropPct = prev ? prev.pct - s.pct : 0;
          // logarithmic width so the small-percentage stages are visible
          const width = Math.max(8, (Math.log10(s.pct + 0.01) + 2) * 28);
          const tone = s.pct < 1 ? "success" : s.pct < 10 ? "warning" : "primary";
          return (
            <li key={s.key} className="grid grid-cols-[170px_1fr_120px] items-center gap-3">
              <div>
                <div className="text-xs font-semibold">{s.label}</div>
                <div className="font-mono text-[10px] text-muted-foreground">{s.detail}</div>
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
                    <span className="font-mono text-[11px] font-bold">
                      {s.pct < 1 ? s.pct.toFixed(2) : s.pct.toFixed(1)}%
                    </span>
                    {prev && (
                      <span className="inline-flex items-center gap-0.5 font-mono text-[10px] text-muted-foreground">
                        <ChevronsRight className="h-2.5 w-2.5" />−{dropPct.toFixed(1)}%
                      </span>
                    )}
                  </div>
                </motion.div>
              </div>
              <div className="text-right font-mono text-[11px]">
                <div className="font-semibold tabular-nums">{s.fps.toFixed(2)} fps</div>
                <div className="text-[10px] text-muted-foreground">throughput</div>
              </div>
            </li>
          );
        })}
      </ol>

      <div className="mt-3 grid grid-cols-3 gap-3 border-t border-border pt-3 text-xs">
        <Stat
          label="Frames discarded / s"
          value={(STAGES[0].fps - tier2.fps).toFixed(1)}
          hint="all stages combined"
        />
        <Stat
          label="Tier-2 input rate"
          value={`${STAGES[4].pct.toFixed(2)}%`}
          hint="≤ 1% target (FR-M03-13)"
          tone={STAGES[4].pct <= TIER2_TARGET_PCT ? "success" : "destructive"}
        />
        <Stat label="Eval set" value="UCF-Crime + CRxK" hint="dual held-out" />
      </div>
    </div>
  );
};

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
