import { useState } from "react";
import type { IncidentView } from "./view";
import { Button } from "@/components/ui/button";
import {
  ArrowLeft,
  Download,
  EyeOff,
  FileText,
  Flag,
  Play,
  Send,
  ShieldCheck,
  Pause,
  Maximize,
  SkipForward,
} from "lucide-react";
import { crimeLabel } from "./utils";
import { cn } from "@/lib/utils";
import { IncidentTimeline } from "./IncidentTimeline";
import { toTimeline } from "./timeline";
import { useIncidentEventsQuery } from "@/store/api/incidentsApi";
import { UnmaskRequestDialog } from "./UnmaskRequestDialog";

interface Props {
  alert: IncidentView | null;
  onBack: () => void;
}

export const EvidencePanel = ({ alert, onBack }: Props) => {
  // The append-only truth, rather than a plausible reconstruction.
  const { data: events } = useIncidentEventsQuery(alert?.incident_id ?? "", {
    skip: !alert,
  });
  const [unmaskFor, setUnmaskFor] = useState<string | null>(null);
  if (!alert) {
    return (
      <div className="flex h-full flex-1 flex-col items-center justify-center bg-background p-8 text-center text-muted-foreground">
        <FileText className="mb-3 h-10 w-10 opacity-40" />
        <p className="text-sm">Select an alert from the queue to view evidence.</p>
      </div>
    );
  }

  // Stable mock counts derived from incident ID so the same alert always
  // shows the same blur metadata across renders. Real value comes from M05.
  const hash = alert.incident_id.split("").reduce((s, c) => s + c.charCodeAt(0), 0);
  const blurredFaces = (hash % 4) + 1;
  const blurredPlates = hash % 3;

  const meta: [string, string][] = [
    ["Incident ID", alert.incident_id],
    ["Crime type", crimeLabel(alert.crime_class)],
    ["Confidence", `${Math.round(alert.confidence * 100)}%`],
    ["Camera", `${alert.camera_id} · ${alert.cameraName}`],
    ["Zone", alert.zoneLabel],
    ["Detected at", new Date(alert.detection_time).toLocaleString("en-GB")],
    ["Status", alert.status === "VERIFIED" ? "Verified · forwarded" : "Pending review"],
    ["Operator", "Officer J. Mitchell · OP-204"],
  ];

  return (
    <div className="flex min-h-0 flex-1 flex-col bg-background">
      <div className="flex items-center gap-3 border-b border-border bg-surface px-4 py-2">
        <Button variant="ghost" size="sm" className="h-8 gap-1.5" onClick={onBack}>
          <ArrowLeft className="h-4 w-4" /> Back to dashboard
        </Button>
        <div className="ml-2">
          <h2 className="text-sm font-bold">{alert.incident_id} · Evidence Review</h2>
        </div>
        <div className="ml-auto flex items-center gap-4 font-mono text-[11px] text-muted-foreground">
          <span className="inline-flex items-center gap-1.5">
            <span className="h-1.5 w-1.5 rounded-full bg-success" /> SYSTEM ONLINE
          </span>
          <span className="inline-flex items-center gap-1.5">
            <span className="h-1.5 w-1.5 rounded-full bg-success" /> AI ANALYSIS COMPLETE
          </span>
        </div>
      </div>

      <div className="grid min-h-0 flex-1 gap-4 overflow-auto p-4 lg:grid-cols-[1fr_320px]">
        <div className="flex flex-col gap-4">
          {/* Video player */}
          <div className="overflow-hidden rounded-sm border border-border bg-black shadow-card">
            <div className="relative aspect-video">
              <img src={undefined} alt="evidence" className="h-full w-full object-cover" />
              <div className="absolute inset-0 scanlines pointer-events-none" />
              <div className="absolute left-1/3 top-1/4 h-1/2 w-1/3 border-2 border-destructive">
                <span className="absolute -top-5 left-0 rounded-sm bg-destructive px-1.5 py-0.5 text-[10px] font-bold text-destructive-foreground">
                  {crimeLabel(alert.crime_class)} · {Math.round(alert.confidence * 100)}%
                </span>
              </div>
              <div className="absolute right-3 top-3 rounded-sm bg-black/60 px-2 py-1 font-mono text-[10px] text-white">
                30s pre-incident clip · {alert.incident_id}
              </div>
              <div className="absolute left-3 top-3 inline-flex items-center gap-1.5 rounded-sm border border-warning/60 bg-black/70 px-2 py-1 font-mono text-[10px] text-warning">
                <EyeOff className="h-3 w-3" />
                PRIVACY · {blurredFaces} {blurredFaces === 1 ? "face" : "faces"}
                {blurredPlates > 0 && ` · ${blurredPlates} ${blurredPlates === 1 ? "plate" : "plates"}`}{" "}
                blurred
              </div>
            </div>
            <div className="flex items-center gap-2 border-t border-border bg-surface-muted px-3 py-2">
              <Button size="sm" variant="ghost" className="h-7 w-7 p-0">
                <Play className="h-3.5 w-3.5" />
              </Button>
              <Button size="sm" variant="ghost" className="h-7 w-7 p-0">
                <Pause className="h-3.5 w-3.5" />
              </Button>
              <Button size="sm" variant="ghost" className="h-7 w-7 p-0">
                <SkipForward className="h-3.5 w-3.5" />
              </Button>
              <div className="relative mx-2 h-1 flex-1 rounded-full bg-border">
                <div className="absolute inset-y-0 left-0 w-1/3 rounded-full bg-primary" />
                <div className="absolute -top-1 left-1/3 h-3 w-3 -translate-x-1/2 rounded-full bg-primary" />
              </div>
              <span className="font-mono text-[11px] text-muted-foreground">00:12 / 00:30</span>
              <Button size="sm" variant="ghost" className="h-7 w-7 p-0">
                <Maximize className="h-3.5 w-3.5" />
              </Button>
              <Button size="sm" variant="ghost" className="h-7 w-7 p-0">
                <Download className="h-3.5 w-3.5" />
              </Button>
            </div>
          </div>

          {/* Lifecycle timeline */}
          <IncidentTimeline events={toTimeline(events)} />

          {/* Keyframe strip */}
          <div>
            <h3 className="mb-2 font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
              Detection key frames
            </h3>
            <div className="grid grid-cols-3 gap-2 sm:grid-cols-6">
              {Array.from({ length: 6 }).map((_, i) => {
                const isPeak = i === 2 || i === 3;
                return (
                  <div
                    key={i}
                    className={cn(
                      "group relative cursor-pointer overflow-hidden rounded-sm border",
                      isPeak ? "border-destructive" : "border-border",
                    )}
                  >
                    <img src={undefined} alt={`frame ${i}`} className="aspect-video w-full object-cover" />
                    {/* Mock auto-blur regions (M05) */}
                    <div
                      className="pointer-events-none absolute"
                      style={{
                        left: "18%",
                        top: "30%",
                        width: "22%",
                        height: "26%",
                        backdropFilter: "blur(6px)",
                        WebkitBackdropFilter: "blur(6px)",
                        background: "rgba(0,0,0,0.05)",
                      }}
                    />
                    {i % 2 === 0 && (
                      <div
                        className="pointer-events-none absolute"
                        style={{
                          left: "55%",
                          top: "55%",
                          width: "18%",
                          height: "16%",
                          backdropFilter: "blur(5px)",
                          WebkitBackdropFilter: "blur(5px)",
                          background: "rgba(0,0,0,0.05)",
                        }}
                      />
                    )}
                    <div className="absolute inset-x-1 bottom-1 flex items-center justify-between font-mono text-[9px] text-white">
                      <span className="rounded-sm bg-black/60 px-1">
                        +{(i * 5).toString().padStart(2, "0")}s
                      </span>
                      <span
                        className={cn("rounded-sm px-1 font-bold", isPeak ? "bg-destructive" : "bg-black/60")}
                      >
                        {Math.max(40, Math.min(95, Math.round(alert.confidence * 100) - 10 + i * 4))}%
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        {/* Right meta + actions */}
        <div className="flex flex-col gap-4">
          <div className="rounded-sm border border-border bg-surface p-3 shadow-card">
            <h3 className="mb-2 font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
              Incident metadata
            </h3>
            <dl className="space-y-1.5 text-xs">
              {meta.map(([k, v]) => (
                <div
                  key={k}
                  className="flex justify-between gap-3 border-b border-border/60 pb-1 last:border-0"
                >
                  <dt className="text-muted-foreground">{k}</dt>
                  <dd className="text-right font-medium">{v}</dd>
                </div>
              ))}
            </dl>
          </div>

          <div className="rounded-sm border border-border bg-surface p-3 shadow-card">
            <h3 className="mb-2 font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
              Evidence actions
            </h3>
            <div className="flex flex-col gap-2">
              <Button variant="outline" size="sm" className="justify-start gap-2">
                <FileText className="h-3.5 w-3.5" /> Download evidence report (PDF)
              </Button>
              <Button variant="outline" size="sm" className="justify-start gap-2">
                <Download className="h-3.5 w-3.5" /> Export video clip
              </Button>
              <Button variant="outline" size="sm" className="justify-start gap-2">
                <Send className="h-3.5 w-3.5" /> Share with officials
              </Button>
              <Button variant="outline" size="sm" className="justify-start gap-2">
                <ShieldCheck className="h-3.5 w-3.5" /> Mark as reviewed
              </Button>
              <Button
                variant="outline"
                size="sm"
                className="justify-start gap-2 text-warning hover:text-warning"
                onClick={() => setUnmaskFor(alert.incident_id)}
              >
                <EyeOff className="h-3.5 w-3.5" /> Request unmask (audit-logged)
              </Button>
              <Button
                variant="outline"
                size="sm"
                className="justify-start gap-2 text-destructive hover:text-destructive"
              >
                <Flag className="h-3.5 w-3.5" /> Flag for priority review
              </Button>
            </div>
          </div>
        </div>
      </div>
      <UnmaskRequestDialog incidentId={unmaskFor} onClose={() => setUnmaskFor(null)} />
    </div>
  );
};
