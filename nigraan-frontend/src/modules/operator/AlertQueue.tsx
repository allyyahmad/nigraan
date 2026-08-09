import type { Alert } from "@/data/mock";
import { Button } from "@/components/ui/button";
import { CheckCircle2, FileSearch, Shield, X } from "lucide-react";
import { PriorityBadge } from "./PriorityBadge";
import { crimeLabel, formatRelative, sortAlerts } from "./utils";
import { cn } from "@/lib/utils";

interface Props {
  alerts: Alert[];
  onVerify: (a: Alert) => void;
  onDismiss: (a: Alert) => void;
  onView: (a: Alert) => void;
}

export const AlertQueue = ({ alerts, onVerify, onDismiss, onView }: Props) => {
  const pending = sortAlerts(alerts.filter((a) => a.status === "PENDING_VERIFICATION"));

  return (
    <aside className="flex h-full w-full flex-col border-l border-border bg-surface lg:w-[360px]">
      <header className="flex items-center justify-between border-b border-border px-4 py-3">
        <div>
          <h2 className="font-mono text-xs uppercase tracking-[0.2em] text-muted-foreground">Alert Queue</h2>
          <p className="text-sm font-semibold">Live AI Detections</p>
        </div>
        <span className="inline-flex h-6 min-w-6 items-center justify-center rounded-full bg-destructive px-2 text-xs font-bold text-destructive-foreground">
          {pending.length}
        </span>
      </header>

      <div className="min-h-0 flex-1 overflow-y-auto">
        {pending.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center gap-3 px-6 text-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-full bg-success/10 text-success">
              <CheckCircle2 className="h-6 w-6" />
            </div>
            <div>
              <p className="text-sm font-semibold">No active alerts</p>
              <p className="text-xs text-muted-foreground">System is monitoring all feeds.</p>
            </div>
          </div>
        ) : (
          <ul className="divide-y divide-border">
            {pending.map((a) => (
              <li
                key={a.id}
                className={cn(
                  "p-3 transition-colors hover:bg-surface-muted",
                  a.priority === "HIGH" && "border-l-2 border-destructive",
                )}
              >
                <div className="mb-2 flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <PriorityBadge priority={a.priority} />
                    <span className="font-mono text-[10px] text-muted-foreground">{a.id}</span>
                  </div>
                  <span className="font-mono text-[10px] text-muted-foreground">
                    {formatRelative(a.createdAt)}
                  </span>
                </div>

                <div className="mb-2 flex gap-3">
                  <img
                    src={a.thumbnail}
                    alt={a.cameraName}
                    className="h-14 w-20 shrink-0 rounded-sm object-cover"
                  />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-bold">{crimeLabel(a.crimeType)}</p>
                    <p className="text-xs text-muted-foreground">
                      <span className="font-mono">{a.cameraId}</span> · {a.cameraName}
                    </p>
                    <p className="mt-0.5 font-mono text-[11px]">
                      Confidence{" "}
                      <span
                        className={cn(
                          "font-bold",
                          a.priority === "HIGH" ? "text-destructive" : "text-warning",
                        )}
                      >
                        {Math.round(a.confidence * 100)}%
                      </span>
                    </p>
                  </div>
                </div>

                <div className="flex gap-1.5">
                  <Button
                    size="sm"
                    className="h-7 flex-1 gap-1 bg-success text-success-foreground hover:bg-success/90 text-[11px]"
                    onClick={() => onVerify(a)}
                  >
                    <Shield className="h-3 w-3" /> Verify
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    className="h-7 gap-1 text-[11px]"
                    onClick={() => onView(a)}
                  >
                    <FileSearch className="h-3 w-3" /> Evidence
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    className="h-7 gap-1 text-[11px] text-muted-foreground hover:text-destructive"
                    onClick={() => onDismiss(a)}
                  >
                    <X className="h-3 w-3" /> Dismiss
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </aside>
  );
};
