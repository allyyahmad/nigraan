import type { CameraView, IncidentView } from "./view";
import { crimeLabel, formatRelative, sortIncidents } from "./view";
import { PriorityBadge } from "./PriorityBadge";
import { AlertTriangle, CheckCircle2, ShieldAlert, Activity } from "lucide-react";
import { cn } from "@/lib/utils";

export const AlertsOverview = ({
  incidents,
  cameras,
}: {
  incidents: IncidentView[];
  cameras: CameraView[];
}) => {
  const alerts = incidents;
  const pending = alerts.filter((a) => a.status === "PENDING_VERIFICATION");
  const verified = alerts.filter((a) => a.status === "VERIFIED");
  const dismissed = alerts.filter((a) => a.status === "DISMISSED");
  const high = pending.filter((a) => a.priority === "HIGH").length;
  const medium = pending.filter((a) => a.priority === "MEDIUM").length;
  const low = pending.filter((a) => a.priority === "LOW").length;
  const recent = sortIncidents(alerts).slice(0, 8);

  // crime-type breakdown of pending
  const byType = pending.reduce<Record<string, number>>((acc, a) => {
    acc[a.crime_class] = (acc[a.crime_class] ?? 0) + 1;
    return acc;
  }, {});

  return (
    <div className="min-h-0 flex-1 overflow-y-auto bg-background p-4">
      <div className="mb-3 flex items-end justify-between">
        <div>
          <h2 className="font-mono text-xs uppercase tracking-widest text-muted-foreground">
            Incident Operations
          </h2>
          <p className="text-lg font-bold">Alert Centre — Live AI Detections</p>
        </div>
        <span className="font-mono text-[11px] text-muted-foreground">
          Monitoring {cameras.filter((c) => c.status === "HEALTHY").length}/{cameras.length} feeds
        </span>
      </div>

      {/* KPI cards */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Kpi
          icon={ShieldAlert}
          label="Pending"
          value={pending.length}
          tone="destructive"
          sub={`${high} HIGH · ${medium} MED · ${low} LOW`}
        />
        <Kpi
          icon={CheckCircle2}
          label="Verified today"
          value={verified.length}
          tone="success"
          sub="Forwarded to police"
        />
        <Kpi
          icon={AlertTriangle}
          label="False positives"
          value={dismissed.length}
          tone="warning"
          sub="Logged for retraining"
        />
        <Kpi
          icon={Activity}
          label="Total detections"
          value={alerts.length}
          tone="primary"
          sub="Past 24 hours"
        />
      </div>

      <div className="mt-4 grid flex-1 grid-cols-1 gap-4 lg:grid-cols-3">
        {/* Priority distribution */}
        <section className="rounded-sm border border-border bg-surface p-4 shadow-card">
          <h3 className="mb-3 text-sm font-bold">Pending priority distribution</h3>
          <Bar label="HIGH" value={high} total={Math.max(pending.length, 1)} color="bg-destructive" />
          <Bar label="MEDIUM" value={medium} total={Math.max(pending.length, 1)} color="bg-warning" />
          <Bar label="LOW" value={low} total={Math.max(pending.length, 1)} color="bg-muted-foreground/40" />

          <h3 className="mb-2 mt-5 text-sm font-bold">By crime type</h3>
          {Object.keys(byType).length === 0 ? (
            <p className="text-xs text-muted-foreground">No pending detections.</p>
          ) : (
            <ul className="space-y-1.5">
              {(Object.entries(byType) as [string, number][])
                .sort((a, b) => b[1] - a[1])
                .map(([k, v]) => (
                  <li
                    key={k}
                    className="flex items-center justify-between rounded-sm border border-border/60 bg-surface-muted px-2.5 py-1.5"
                  >
                    <span className="text-xs font-medium">{crimeLabel(k)}</span>
                    <span className="font-mono text-xs font-bold">{v}</span>
                  </li>
                ))}
            </ul>
          )}
        </section>

        {/* Recent activity */}
        <section className="rounded-sm border border-border bg-surface p-4 shadow-card lg:col-span-2">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-bold">Recent activity log</h3>
            <span className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
              Last 8 events
            </span>
          </div>
          <div className="overflow-hidden rounded-sm border border-border">
            <table className="w-full text-xs">
              <thead className="bg-surface-muted text-left font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
                <tr>
                  <th className="px-3 py-2">Priority</th>
                  <th className="px-3 py-2">Incident</th>
                  <th className="px-3 py-2">Camera</th>
                  <th className="px-3 py-2">Confidence</th>
                  <th className="px-3 py-2">Time</th>
                  <th className="px-3 py-2">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {recent.map((a) => (
                  <tr key={a.incident_id} className="hover:bg-surface-muted/60">
                    <td className="px-3 py-2">
                      <PriorityBadge priority={a.priority} />
                    </td>
                    <td className="px-3 py-2">
                      <div className="font-semibold">{crimeLabel(a.crime_class)}</div>
                      <div className="font-mono text-[10px] text-muted-foreground">{a.incident_id}</div>
                    </td>
                    <td className="px-3 py-2">
                      <span className="font-mono">{a.camera_id}</span>
                      <div className="text-muted-foreground">{a.cameraName}</div>
                    </td>
                    <td className="px-3 py-2 font-mono">{Math.round(a.confidence * 100)}%</td>
                    <td className="px-3 py-2 font-mono text-muted-foreground">
                      {formatRelative(a.detection_time)}
                    </td>
                    <td className="px-3 py-2">
                      <StatusPill status={a.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </div>
  );
};

const Kpi = ({
  icon: Icon,
  label,
  value,
  sub,
  tone,
}: {
  icon: React.ElementType;
  label: string;
  value: number;
  sub: string;
  tone: "destructive" | "success" | "warning" | "primary";
}) => {
  const toneMap = {
    destructive: "text-destructive bg-destructive/10",
    success: "text-success bg-success/10",
    warning: "text-warning bg-warning/10",
    primary: "text-primary bg-primary/10",
  };
  return (
    <div className="rounded-sm border border-border bg-surface p-3 shadow-card">
      <div className="flex items-center justify-between">
        <span className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">{label}</span>
        <span className={cn("flex h-7 w-7 items-center justify-center rounded-sm", toneMap[tone])}>
          <Icon className="h-4 w-4" />
        </span>
      </div>
      <p className="mt-1 text-2xl font-bold tabular-nums">{value}</p>
      <p className="text-[11px] text-muted-foreground">{sub}</p>
    </div>
  );
};

const Bar = ({
  label,
  value,
  total,
  color,
}: {
  label: string;
  value: number;
  total: number;
  color: string;
}) => (
  <div className="mb-2">
    <div className="mb-1 flex items-center justify-between text-[11px]">
      <span className="font-mono text-muted-foreground">{label}</span>
      <span className="font-mono font-bold">{value}</span>
    </div>
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-muted">
      <div
        className={cn("h-full rounded-full transition-all", color)}
        style={{ width: `${(value / total) * 100}%` }}
      />
    </div>
  </div>
);

const StatusPill = ({ status }: { status: string }) => {
  const map: Record<string, string> = {
    PENDING_VERIFICATION: "border-destructive/40 bg-destructive/10 text-destructive",
    VERIFIED: "border-success/40 bg-success/10 text-success",
    DISMISSED: "border-muted-foreground/30 bg-muted text-muted-foreground",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-sm border px-1.5 py-0.5 font-mono text-[10px] font-bold uppercase",
        map[status],
      )}
    >
      {status}
    </span>
  );
};
