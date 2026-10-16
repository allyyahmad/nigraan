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
    <div className="flex items-center gap-4 border-t border-border bg-card/60 px-4 py-2 text-xs text-foreground/85 backdrop-blur">
      <div className="flex items-center gap-2">
        <span className="relative flex h-1.5 w-1.5" aria-hidden>
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-destructive opacity-75" />
          <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-destructive" />
        </span>
        <span className="font-mono uppercase tracking-[0.18em] text-muted-foreground">live monitoring</span>
      </div>
      <div className="h-4 w-px bg-border" />
      <div className="font-mono text-muted-foreground">
        Cameras{" "}
        <span className="font-semibold tabular-nums text-foreground">
          {activeCameras}/{totalCameras}
        </span>
      </div>
      <div className="font-mono text-muted-foreground">
        Pending{" "}
        <span
          className={`font-semibold tabular-nums ${pendingCount > 0 ? "text-warning" : "text-foreground"}`}
        >
          {pendingCount}
        </span>
      </div>

      {pendingCount > 0 && (
        <div className="ml-2 flex items-center gap-1.5">
          <Button
            size="sm"
            variant="ghost"
            className="h-7 gap-1 text-muted-foreground hover:text-foreground"
            onClick={onDismiss}
          >
            <X className="h-3 w-3" /> Dismiss
          </Button>
          <Button
            size="sm"
            className="h-7 gap-1 bg-primary text-primary-foreground hover:bg-primary/90"
            onClick={onVerify}
          >
            <ShieldCheck className="h-3 w-3" /> Verify & Dispatch
          </Button>
        </div>
      )}

      <div className="ml-auto flex items-center gap-4 font-mono text-muted-foreground">
        <div className="text-right leading-tight">
          <div>
            {[profile?.badge, profile?.full_name ?? user?.email ?? "Operator"].filter(Boolean).join(" · ")}
          </div>
          <div className="text-[10px] uppercase tracking-[0.18em] text-muted-foreground/80">
            {profile?.role_title ?? "Operator"}
          </div>
        </div>
        <span className="tabular-nums text-foreground/85">
          {now.toLocaleTimeString("en-GB", { hour12: false })}
        </span>
      </div>
    </div>
  );
};
