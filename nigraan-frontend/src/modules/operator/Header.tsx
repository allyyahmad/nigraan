import { PanelLeft, PanelRight, Wifi } from "lucide-react";
import { motion } from "framer-motion";
import { useEffect, useState } from "react";
import { NotificationsMenu } from "./NotificationsMenu";
import { UserMenu } from "./UserMenu";
import type { View } from "./Sidebar";
import { ThemeToggle } from "@/components/ThemeToggle";
import { cn } from "@/lib/utils";
import type { LiveNotification } from "./NotificationsMenu";

interface HeaderProps {
  pendingCount: number;
  notifications: LiveNotification[];
  onMarkAllRead: () => void;
  onClearNotifications: () => void;
  systemOnline?: boolean;
  onNavigate?: (v: View) => void;
  sidebarOpen?: boolean;
  onToggleSidebar?: () => void;
  queueOpen?: boolean;
  onToggleQueue?: () => void;
  queueAvailable?: boolean;
}

/**
 * Animated brand mark — radar/aperture rings with a sweeping arc.
 * Same visual language as the landing page <BrandMark>, scoped to dashboard chrome.
 */
function BrandMark({ size = 24 }: { size?: number }) {
  return (
    <span className="relative inline-flex" style={{ width: size, height: size }}>
      <svg viewBox="0 0 32 32" className="h-full w-full">
        <defs>
          <linearGradient id="dash-mark-grad" x1="0" y1="0" x2="32" y2="32" gradientUnits="userSpaceOnUse">
            <stop offset="0" stopColor="#5B82F8" />
            <stop offset="1" stopColor="#A4BBFC" />
          </linearGradient>
        </defs>
        <circle
          cx="16"
          cy="16"
          r="14"
          stroke="url(#dash-mark-grad)"
          strokeWidth="1.2"
          fill="none"
          opacity="0.55"
        />
        <circle
          cx="16"
          cy="16"
          r="9"
          stroke="url(#dash-mark-grad)"
          strokeWidth="1.2"
          fill="none"
          opacity="0.85"
        />
        <circle cx="16" cy="16" r="3" fill="url(#dash-mark-grad)" />
      </svg>
      <motion.span
        aria-hidden
        className="absolute inset-0"
        style={{ originX: "50%", originY: "50%" }}
        animate={{ rotate: 360 }}
        transition={{ duration: 6, ease: "linear", repeat: Infinity }}
      >
        <svg viewBox="0 0 32 32" className="h-full w-full">
          <defs>
            <linearGradient id="dash-sweep" x1="16" y1="16" x2="32" y2="16" gradientUnits="userSpaceOnUse">
              <stop offset="0" stopColor="#5B82F8" stopOpacity="0.0" />
              <stop offset="1" stopColor="#5B82F8" stopOpacity="0.95" />
            </linearGradient>
          </defs>
          <path d="M16 16 L30 12 A14 14 0 0 1 30 20 Z" fill="url(#dash-sweep)" />
        </svg>
      </motion.span>
    </span>
  );
}

export const Header = ({
  pendingCount,
  notifications,
  onMarkAllRead,
  onClearNotifications,
  systemOnline = true,
  onNavigate,
  sidebarOpen = true,
  onToggleSidebar,
  queueOpen = true,
  onToggleQueue,
  queueAvailable = true,
}: HeaderProps) => {
  const [now, setNow] = useState(new Date());
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 1000);
    return () => clearInterval(t);
  }, []);

  return (
    <header className="sticky top-0 z-40 border-b border-border bg-card/80 backdrop-blur-xl">
      <div className="flex h-14 items-center gap-4 px-4">
        {onToggleSidebar && (
          <button
            type="button"
            onClick={onToggleSidebar}
            aria-label={sidebarOpen ? "Hide sidebar" : "Show sidebar"}
            title={sidebarOpen ? "Hide sidebar" : "Show sidebar"}
            className={cn(
              "hidden h-8 w-8 items-center justify-center rounded-md border border-border/60 bg-card transition-colors hover:bg-muted lg:inline-flex",
              !sidebarOpen && "text-muted-foreground",
            )}
          >
            <PanelLeft className="h-4 w-4" />
          </button>
        )}
        <div className="flex items-center gap-2.5">
          <BrandMark />
          <div className="flex items-baseline gap-2 leading-none">
            <span className="text-[15px] font-semibold tracking-tight text-foreground">Nigraan</span>
            <span className="text-[11px] font-medium text-muted-foreground">Operator Console</span>
          </div>
        </div>

        <div className="ml-6 hidden items-center gap-2 rounded-full border border-border bg-muted/40 px-3 py-1 md:flex">
          <span className={`relative flex h-1.5 w-1.5 ${systemOnline ? "" : "opacity-80"}`} aria-hidden>
            {systemOnline && (
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-success opacity-75" />
            )}
            <span
              className={`relative inline-flex h-1.5 w-1.5 rounded-full ${
                systemOnline ? "bg-success" : "bg-destructive"
              }`}
            />
          </span>
          <span className="font-mono text-[11px] uppercase tracking-[0.18em] text-muted-foreground">
            {systemOnline ? "system online" : "system offline"}
          </span>
        </div>

        <div className="ml-auto flex items-center gap-4">
          <div className="hidden items-center gap-1.5 rounded-md border border-border/60 bg-muted/30 px-2 py-1 sm:flex">
            <Wifi className="h-3.5 w-3.5 text-success" />
            <span className="font-mono text-[11px] text-muted-foreground">RTSP · 8 streams</span>
          </div>
          <div className="hidden font-mono text-[12px] tabular-nums text-muted-foreground md:block">
            {now.toLocaleTimeString("en-GB", { hour12: false })}
            <span className="ml-2 text-[10px] text-muted-foreground/60">
              {now.toLocaleDateString("en-GB")}
            </span>
          </div>
          <ThemeToggle variant="pill" />
          <NotificationsMenu
            pendingCount={pendingCount}
            items={notifications}
            onMarkAllRead={onMarkAllRead}
            onClear={onClearNotifications}
          />
          <div className="border-l border-border pl-3">
            <UserMenu onNavigate={(v) => onNavigate?.(v)} />
          </div>
          {queueAvailable && onToggleQueue && (
            <button
              type="button"
              onClick={onToggleQueue}
              aria-label={queueOpen ? "Hide alert queue" : "Show alert queue"}
              title={queueOpen ? "Hide alert queue" : "Show alert queue"}
              className={cn(
                "hidden h-8 w-8 items-center justify-center rounded-md border border-border/60 bg-card transition-colors hover:bg-muted lg:inline-flex",
                !queueOpen && "text-muted-foreground",
              )}
            >
              <PanelRight className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>
    </header>
  );
};
