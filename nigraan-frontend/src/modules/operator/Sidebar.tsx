import { cn } from "@/lib/utils";
import { Activity, Bell, FileVideo, Footprints, LayoutGrid, LogOut, Settings, Shapes } from "lucide-react";
import { useAuth } from "@/contexts/AuthContext";
import { useNavigate } from "react-router-dom";
import { toast } from "sonner";

export type View = "grid" | "alerts" | "evidence" | "trail" | "zones" | "system" | "settings";

const items: { id: View; label: string; icon: React.ElementType }[] = [
  { id: "grid", label: "Camera Grid", icon: LayoutGrid },
  { id: "alerts", label: "Alert Queue", icon: Bell },
  { id: "evidence", label: "Evidence", icon: FileVideo },
  { id: "trail", label: "Person Trail", icon: Footprints },
  // FR-M07-09 puts the zone editor in the operator's hands, not an admin
  // panel: the person who watches the cameras is the one who knows which
  // corner of the car park needs arming after dark.
  { id: "zones", label: "Zones", icon: Shapes },
  { id: "system", label: "System Status", icon: Activity },
  { id: "settings", label: "Settings", icon: Settings },
];

export const Sidebar = ({
  active,
  onChange,
  pendingCount,
}: {
  active: View;
  onChange: (v: View) => void;
  pendingCount: number;
}) => {
  const { signOut } = useAuth();
  const nav = useNavigate();
  const handleSignOut = async () => {
    await signOut();
    toast.success("Signed out");
    nav("/login", { replace: true });
  };
  return (
    <aside className="hidden w-56 shrink-0 flex-col border-r border-border bg-surface lg:flex">
      <nav className="flex-1 px-3 py-4">
        <div className="mb-2 px-2 font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
          Operator Console
        </div>
        <ul className="space-y-0.5">
          {items.map((item) => {
            const isActive = active === item.id;
            const Icon = item.icon;
            const showCount = item.id === "alerts" && pendingCount > 0;
            return (
              <li key={item.id}>
                <button
                  onClick={() => onChange(item.id)}
                  className={cn(
                    "group flex w-full items-center gap-3 rounded-sm px-2.5 py-2 text-sm transition-colors",
                    isActive ? "bg-primary text-primary-foreground" : "text-foreground hover:bg-muted",
                  )}
                >
                  <Icon
                    className={cn(
                      "h-4 w-4",
                      isActive ? "text-accent" : "text-muted-foreground group-hover:text-foreground",
                    )}
                  />
                  <span className="flex-1 text-left font-medium">{item.label}</span>
                  {showCount && (
                    <span className="rounded-full bg-destructive px-1.5 text-[10px] font-bold text-destructive-foreground">
                      {pendingCount}
                    </span>
                  )}
                </button>
              </li>
            );
          })}
        </ul>
      </nav>
      <div className="border-t border-border p-3">
        <button
          onClick={handleSignOut}
          className="flex w-full items-center gap-3 rounded-sm px-2.5 py-2 text-sm text-muted-foreground hover:bg-muted hover:text-foreground"
        >
          <LogOut className="h-4 w-4" />
          Sign out
        </button>
        <p className="mt-3 px-2 font-mono text-[10px] text-muted-foreground/70">v1.0 · Build 2026.04</p>
      </div>
    </aside>
  );
};
