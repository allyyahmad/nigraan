import { Button } from "@/components/ui/button";
import { ShieldCheck, X } from "lucide-react";
import { useEffect, useState } from "react";
import { useAuth } from "@/contexts/AuthContext";

interface Props {
  activeCameras: number;
  totalCameras: number;
  pendingCount: number;
  onVerify?: () => void;
  onDismiss?: () => void;
}

export const StatusBar = ({ activeCameras, totalCameras, pendingCount, onVerify, onDismiss }: Props) => {
  const [now, setNow] = useState(new Date());
  const { user, profile } = useAuth();
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);

  return (
    <div className="flex items-center gap-4 border-t border-border bg-primary px-4 py-2 text-xs text-primary-foreground">
      <div className="flex items-center gap-2">
        <span className="h-2 w-2 animate-blink rounded-full bg-destructive" />
        <span className="font-mono font-semibold tracking-wider">LIVE MONITORING</span>
      </div>
      <div className="h-4 w-px bg-primary-foreground/20" />
      <div className="font-mono">
        Active cameras: <span className="font-semibold">{activeCameras}/{totalCameras}</span>
      </div>
      <div className="font-mono">
        Pending alerts: <span className={`font-semibold ${pendingCount > 0 ? "text-accent" : ""}`}>{pendingCount}</span>
      </div>

      {pendingCount > 0 && (
        <div className="flex items-center gap-2">
          <Button size="sm" variant="ghost" className="h-7 gap-1 text-primary-foreground hover:bg-primary-foreground/10" onClick={onDismiss}>
            <X className="h-3 w-3" /> Dismiss
          </Button>
          <Button size="sm" className="h-7 gap-1 bg-success text-success-foreground hover:bg-success/90" onClick={onVerify}>
            <ShieldCheck className="h-3 w-3" /> Verify & Report
          </Button>
        </div>
      )}

      <div className="ml-auto flex items-center gap-4 font-mono">
        <span>{(profile?.badge ?? "—")} · {profile?.full_name ?? user?.email ?? "Operator"}</span>
        <span className="tabular-nums">{now.toLocaleTimeString("en-GB", { hour12: false })}</span>
      </div>
    </div>
  );
};