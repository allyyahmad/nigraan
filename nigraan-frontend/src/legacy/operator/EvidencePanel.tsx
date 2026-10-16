import { useState } from "react";
import type { IncidentView } from "./view";
import { Button } from "@/components/ui/button";
import { ArrowLeft, Download, EyeOff, FileText, Flag, Send, ShieldCheck, Maximize } from "lucide-react";
import { crimeLabel } from "./utils";
import { cn } from "@/lib/utils";
import { IncidentTimeline } from "./IncidentTimeline";
import { toTimeline } from "./timeline";
import { useIncidentEventsQuery } from "@/domains/incidents/api";
import { useEvidenceQuery } from "@/domains/evidence/api";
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
  // The clip and stills M05 actually produced. Until task 4.5a this panel drew
  // an `<img src={undefined}>`, six invented keyframes with CSS blur rectangles
  // painted over them, and a face count derived from a hash of the incident id
  // — a screen that told an operator "3 faces blurred" without anything having
  // looked at a frame. Every number below now comes from the response or is
  // not shown.
  const { data: evidence, isFetching: evidenceLoading } = useEvidenceQuery(alert?.incident_id ?? "", {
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

  const keyframes = evidence?.keyframe_urls ?? [];

  const meta: [string, string][] = [
    ["Incident ID", alert.incident_id],
    ["Crime type", crimeLabel(alert.crime_class)],
    ["Confidence", `${Math.round(alert.confidence * 100)}%`],
    ["Camera", `${alert.camera_id} · ${alert.cameraName}`],
    ["Zone", alert.zoneLabel],
    ["Detected at", new Date(alert.detection_time).toLocaleString("en-GB")],
    ["Status", alert.status === "VERIFIED" ? "Verified · forwarded" : "Pending review"],
    // The id, not a name: there is no user lookup on this surface yet, and the
    // line used to read "Officer J. Mitchell · OP-204" on every incident in the
    // estate. An honest id beats a convincing invention on an evidence record.
    ["Reviewed by", alert.operator_id ? alert.operator_id.slice(0, 8) : "Not yet reviewed"],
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
          {/* Video player. `controls` rather than buttons of our own: the old
              transport bar was decorative — a play icon wired to nothing and a
              hardcoded "00:12 / 00:30" under a clip that is forty seconds. */}
          <div className="overflow-hidden rounded-sm border border-border bg-video shadow-card">
            <div className="relative aspect-video">
              {evidence?.clip_url ? (
                <video
                  key={evidence.clip_url}
                  src={evidence.clip_url}
                  controls
                  preload="metadata"
                  className="h-full w-full object-contain"
                />
              ) : (
                <div className="flex h-full w-full items-center justify-center px-6 text-center">
                  <p className="font-mono text-[11px] text-muted-foreground">
                    {evidenceLoading
                      ? "Fetching evidence…"
                      : evidence && !evidence.is_blurred
                        ? "This clip was never blurred, so there is no copy that may be shown here. The original is reachable only through an audited unmask."
                        : "No clip was produced for this incident."}
                  </p>
                </div>
              )}
              {evidence?.clip_url && (
                <div className="pointer-events-none absolute right-3 top-3 rounded-sm bg-video/60 px-2 py-1 font-mono text-[10px] text-on-video">
                  {alert.incident_id}
                </div>
              )}
              {/* The privacy badge states what the record says, and says nothing
                  when there is nothing to state. It used to report a face count
                  computed from the incident id. */}
              {evidence?.is_blurred && (
                <div className="pointer-events-none absolute left-3 top-3 inline-flex items-center gap-1.5 rounded-sm border border-warning/60 bg-video/70 px-2 py-1 font-mono text-[10px] text-warning">
                  <EyeOff className="h-3 w-3" />
                  PRIVACY · faces blurred
                </div>
              )}
            </div>
            <div className="flex items-center gap-2 border-t border-border bg-surface-muted px-3 py-2">
              <span className="font-mono text-[11px] text-muted-foreground">
                {evidence?.is_partial
                  ? "Partial clip: the buffer could not supply the whole window"
                  : evidence?.clip_url
                    ? "Blurred copy · pre-signed link"
                    : ""}
              </span>
              <div className="flex-1" />
              <Button size="sm" variant="ghost" className="h-7 w-7 p-0" asChild>
                <a
                  href={evidence?.clip_url ?? undefined}
                  target="_blank"
                  rel="noreferrer"
                  aria-label="Open clip in a new tab"
                >
                  <Maximize className="h-3.5 w-3.5" />
                </a>
              </Button>
            </div>
          </div>

          {/* Lifecycle timeline */}
          <IncidentTimeline events={toTimeline(events)} />

          {/* Keyframe strip — FR-M05-02's three stills, in the order that makes
              them a story: approach, the act, aftermath. There used to be six
              here, none of them real, each wearing two CSS `backdrop-filter`
              rectangles standing in for a blur that had not run. */}
          <div>
            <h3 className="mb-2 font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
              Detection key frames
            </h3>
            {keyframes.length > 0 ? (
              <div className="grid grid-cols-3 gap-2">
                {keyframes.map((url, i) => {
                  const label = ["Approach", "At onset", "Aftermath"][i] ?? `Frame ${i + 1}`;
                  return (
                    <div
                      key={url}
                      className={cn(
                        "relative overflow-hidden rounded-sm border",
                        i === 1 ? "border-destructive" : "border-border",
                      )}
                    >
                      <img src={url} alt={label} className="aspect-video w-full object-cover" />
                      <div className="absolute inset-x-1 bottom-1 flex items-center justify-between font-mono text-[9px] text-on-video">
                        <span className="rounded-sm bg-video/60 px-1">{label}</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <p className="font-mono text-[11px] text-muted-foreground">
                {evidenceLoading ? "Fetching stills…" : "No stills were produced for this incident."}
              </p>
            )}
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
