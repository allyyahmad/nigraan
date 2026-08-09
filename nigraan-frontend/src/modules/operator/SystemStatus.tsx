import { cameras } from "@/data/mock";
import { Button } from "@/components/ui/button";
import { RefreshCw } from "lucide-react";
import { StatusDot } from "./StatusDot";
import { formatRelative } from "./utils";
import { useState } from "react";
import { toast } from "sonner";
import { GatekeeperFunnel } from "./GatekeeperFunnel";

export const SystemStatus = () => {
  const [reconnecting, setReconnecting] = useState<string | null>(null);
  const tryReconnect = (id: string) => {
    setReconnecting(id);
    setTimeout(() => {
      setReconnecting(null);
      toast.success(`Reconnect attempt complete for ${id}`);
    }, 1500);
  };

  const services = [
    { name: "FastAPI Gateway", status: "Healthy", uptime: "99.98%" },
    { name: "AI Inference (ONNX)", status: "Healthy", uptime: "99.92%" },
    { name: "PostgreSQL", status: "Healthy", uptime: "99.99%" },
    { name: "Redis Cache", status: "Healthy", uptime: "99.97%" },
    { name: "MinIO / S3 Storage", status: "Healthy", uptime: "99.95%" },
    { name: "Socket.IO Push", status: "Degraded", uptime: "98.21%" },
  ];

  return (
    <div className="min-h-0 flex-1 space-y-4 overflow-y-auto bg-background p-4">
      <div>
        <h2 className="font-mono text-xs uppercase tracking-widest text-muted-foreground">
          System Status Monitor
        </h2>
        <p className="text-lg font-bold">Service Health & Stream Diagnostics</p>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        {services.map((s) => (
          <div key={s.name} className="rounded-sm border border-border bg-surface p-3 shadow-card">
            <div className="flex items-center justify-between">
              <span className="text-sm font-semibold">{s.name}</span>
              <span
                className={`inline-flex items-center gap-1.5 rounded-sm px-1.5 py-0.5 text-[10px] font-mono font-bold ${s.status === "Healthy" ? "bg-success/10 text-success" : "bg-warning/10 text-warning"}`}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${s.status === "Healthy" ? "bg-success" : "bg-warning"}`}
                />
                {s.status.toUpperCase()}
              </span>
            </div>
            <div className="mt-1 font-mono text-[11px] text-muted-foreground">Uptime · {s.uptime}</div>
          </div>
        ))}
      </div>

      <GatekeeperFunnel />

      <div className="overflow-hidden rounded-sm border border-border bg-surface shadow-card">
        <div className="border-b border-border px-3 py-2">
          <h3 className="text-sm font-bold">Camera stream health</h3>
        </div>
        <table className="w-full text-xs">
          <thead className="bg-surface-muted text-left font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
            <tr>
              <th className="px-3 py-2">Camera ID</th>
              <th className="px-3 py-2">Location</th>
              <th className="px-3 py-2">Status</th>
              <th className="px-3 py-2">FPS</th>
              <th className="px-3 py-2">Dropped</th>
              <th className="px-3 py-2">Last frame</th>
              <th className="px-3 py-2 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {cameras.map((c) => (
              <tr key={c.id} className={c.status === "offline" ? "bg-destructive/5" : ""}>
                <td className="px-3 py-2 font-mono font-semibold">{c.id}</td>
                <td className="px-3 py-2">
                  {c.name}
                  <div className="font-mono text-[10px] text-muted-foreground">{c.zone}</div>
                </td>
                <td className="px-3 py-2">
                  <StatusDot status={c.status} withLabel />
                </td>
                <td className="px-3 py-2 font-mono">{c.fps}</td>
                <td className="px-3 py-2 font-mono">{c.droppedPct.toFixed(1)}%</td>
                <td className="px-3 py-2 font-mono text-muted-foreground">
                  {c.status === "offline"
                    ? `Offline · ${formatRelative(c.lastFrameAt)}`
                    : formatRelative(c.lastFrameAt)}
                </td>
                <td className="px-3 py-2 text-right">
                  <Button
                    size="sm"
                    variant="outline"
                    className="h-7 gap-1 text-[11px]"
                    disabled={reconnecting === c.id}
                    onClick={() => tryReconnect(c.id)}
                  >
                    <RefreshCw className={`h-3 w-3 ${reconnecting === c.id ? "animate-spin" : ""}`} />
                    {reconnecting === c.id ? "Connecting..." : "Reconnect"}
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};
