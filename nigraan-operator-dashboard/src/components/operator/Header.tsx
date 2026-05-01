import logo from "@/assets/nigraan-logo.png";
import { Wifi, ShieldCheck } from "lucide-react";
import { useEffect, useState } from "react";
import { NotificationsMenu } from "./NotificationsMenu";
import { UserMenu } from "./UserMenu";
import type { View } from "./Sidebar";

interface HeaderProps {
  pendingCount: number;
  systemOnline?: boolean;
  onNavigate?: (v: View) => void;
}

export const Header = ({ pendingCount, systemOnline = true, onNavigate }: HeaderProps) => {
  const [now, setNow] = useState(new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);
  return (
    <header className="sticky top-0 z-40 border-b border-border bg-gradient-header text-primary-foreground shadow-elevated">
      <div className="flex h-14 items-center gap-4 px-4">
        <div className="flex items-center gap-3">
          <img src={logo} alt="NIGRAAN" width={32} height={32} className="h-8 w-8" />
          <div className="flex flex-col leading-tight">
            <span className="font-mono text-[11px] tracking-[0.2em] text-accent">GOVERNMENT OF PAKISTAN</span>
            <span className="text-base font-bold tracking-wider">NIGRAAN <span className="font-normal text-primary-foreground/70">· Surveillance Operations Centre</span></span>
          </div>
        </div>

        <div className="ml-6 hidden items-center gap-2 rounded-sm border border-primary-foreground/15 bg-primary-foreground/5 px-3 py-1.5 md:flex">
          <span className={`h-2 w-2 rounded-full ${systemOnline ? "bg-success animate-blink" : "bg-destructive"}`} />
          <span className="font-mono text-xs tracking-wider">
            {systemOnline ? "SYSTEM ONLINE" : "SYSTEM OFFLINE"}
          </span>
          <span className="ml-2 text-xs text-primary-foreground/60">·</span>
          <ShieldCheck className="h-3.5 w-3.5 text-accent" />
          <span className="font-mono text-xs">AI ANALYSIS ACTIVE</span>
        </div>

        <div className="ml-auto flex items-center gap-4">
          <div className="hidden items-center gap-2 sm:flex">
            <Wifi className="h-4 w-4 text-success" />
            <span className="font-mono text-xs text-primary-foreground/80">RTSP · 8 streams</span>
          </div>
          <div className="font-mono text-sm tabular-nums">
            {now.toLocaleTimeString("en-GB", { hour12: false })}
            <span className="ml-2 text-xs text-primary-foreground/60">{now.toLocaleDateString("en-GB")}</span>
          </div>
          <NotificationsMenu pendingCount={pendingCount} />
          <div className="border-l border-primary-foreground/15 pl-3">
            <UserMenu onNavigate={(v) => onNavigate?.(v)} />
          </div>
        </div>
      </div>
    </header>
  );
};