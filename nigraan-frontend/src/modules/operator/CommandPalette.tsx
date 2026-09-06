import { useEffect } from "react";
import {
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  CommandSeparator,
} from "@/components/ui/command";
import {
  Activity,
  Bell,
  Camera,
  FileVideo,
  Footprints,
  LayoutGrid,
  LogOut,
  ShieldCheck,
  Sun,
  XCircle,
  Zap,
  Settings as SettingsIcon,
} from "lucide-react";
import type { IncidentView, CameraView as Cam } from "./view";
import type { View } from "./Sidebar";
import { crimeLabel } from "./utils";
import { useTheme } from "@/hooks/useTheme";

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  cameras: Cam[];
  alerts: IncidentView[];
  onNavigate: (v: View) => void;
  onFocusCamera: (cam: Cam) => void;
  onVerify: (a: IncidentView) => void;
  onDismiss: (a: IncidentView) => void;
  onSignOut: () => void;
  onSimulate?: () => void;
}

const VIEWS: { id: View; label: string; icon: React.ElementType; hint: string }[] = [
  { id: "grid", label: "Camera Grid", icon: LayoutGrid, hint: "Live feeds" },
  { id: "alerts", label: "IncidentView Queue", icon: Bell, hint: "Pending review" },
  { id: "evidence", label: "Evidence", icon: FileVideo, hint: "Clips · keyframes" },
  { id: "trail", label: "Person Trail", icon: Footprints, hint: "Re-ID polyline" },
  { id: "system", label: "System Status", icon: Activity, hint: "Streams · gatekeeper" },
  { id: "settings", label: "Settings", icon: SettingsIcon, hint: "Sound · popups" },
];

export const CommandPalette = ({
  open,
  onOpenChange,
  cameras,
  alerts,
  onNavigate,
  onFocusCamera,
  onVerify,
  onDismiss,
  onSignOut,
  onSimulate,
}: Props) => {
  const { toggle: toggleTheme, theme } = useTheme();
  const pending = alerts.filter((a) => a.status === "PENDING_VERIFICATION");

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.key === "k" || e.key === "K") && (e.metaKey || e.ctrlKey)) {
        e.preventDefault();
        onOpenChange(!open);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onOpenChange]);

  const run = (fn: () => void) => () => {
    onOpenChange(false);
    setTimeout(fn, 0);
  };

  return (
    <CommandDialog open={open} onOpenChange={onOpenChange}>
      <CommandInput placeholder="Type a command, camera ID, or alert reference…" />
      <CommandList>
        <CommandEmpty>No matches.</CommandEmpty>

        <CommandGroup heading="Navigate">
          {VIEWS.map(({ id, label, icon: Icon, hint }) => (
            <CommandItem key={id} onSelect={run(() => onNavigate(id))} value={`nav ${label} ${hint}`}>
              <Icon className="mr-2" />
              <span>{label}</span>
              <span className="ml-auto font-mono text-[10px] text-muted-foreground">{hint}</span>
            </CommandItem>
          ))}
        </CommandGroup>

        {pending.length > 0 && (
          <>
            <CommandSeparator />
            <CommandGroup heading={`Pending alerts · ${pending.length}`}>
              {pending.map((a) => (
                <CommandItem
                  key={`alert-${a.incident_id}`}
                  value={`alert ${a.incident_id} ${a.camera_id} ${a.cameraName} ${a.crime_class}`}
                  onSelect={run(() => {
                    onNavigate("evidence");
                    // EvidencePanel opens to first pending; consumer can wire deep-link later.
                  })}
                >
                  <Bell className="mr-2 text-destructive" />
                  <span className="font-mono">{a.incident_id}</span>
                  <span className="ml-2 truncate">
                    {crimeLabel(a.crime_class)} · {a.cameraName}
                  </span>
                  <span className="ml-auto font-mono text-[10px] text-muted-foreground">
                    {Math.round(a.confidence * 100)}%
                  </span>
                </CommandItem>
              ))}
              <CommandItem
                value="action verify top alert"
                onSelect={run(() => pending[0] && onVerify(pending[0]))}
              >
                <ShieldCheck className="mr-2 text-success" />
                Verify top alert
                <span className="ml-auto font-mono text-[10px] text-muted-foreground">
                  {pending[0].incident_id.slice(0, 8)}
                </span>
              </CommandItem>
              <CommandItem
                value="action dismiss top alert false positive"
                onSelect={run(() => pending[0] && onDismiss(pending[0]))}
              >
                <XCircle className="mr-2 text-warning" />
                Dismiss top alert
                <span className="ml-auto font-mono text-[10px] text-muted-foreground">
                  {pending[0].incident_id.slice(0, 8)}
                </span>
              </CommandItem>
            </CommandGroup>
          </>
        )}

        <CommandSeparator />
        <CommandGroup heading="Cameras">
          {cameras.map((c) => (
            <CommandItem
              key={`cam-${c.camera_id}`}
              value={`camera ${c.camera_id} ${c.name} ${c.zone_id ?? "No zone"}`}
              onSelect={run(() => {
                onNavigate("grid");
                onFocusCamera(c);
              })}
            >
              <Camera className={c.status === "OFFLINE" ? "mr-2 text-muted-foreground" : "mr-2"} />
              <span className="font-mono">{c.camera_id}</span>
              <span className="ml-2 truncate">{c.name}</span>
              <span className="ml-auto font-mono text-[10px] text-muted-foreground">
                {c.zone_id ?? "No zone"}
              </span>
            </CommandItem>
          ))}
        </CommandGroup>

        <CommandSeparator />
        <CommandGroup heading="Session">
          {onSimulate && (
            <CommandItem value="simulate inject mock incoming alert demo" onSelect={run(onSimulate)}>
              <Zap className="mr-2 text-warning" />
              Simulate incoming alert
              <span className="ml-auto font-mono text-[10px] text-muted-foreground">demo</span>
            </CommandItem>
          )}
          <CommandItem value="theme toggle dark light" onSelect={run(toggleTheme)}>
            <Sun className="mr-2" />
            Toggle theme
            <span className="ml-auto font-mono text-[10px] text-muted-foreground">{theme}</span>
          </CommandItem>
          <CommandItem value="sign out logout" onSelect={run(onSignOut)}>
            <LogOut className="mr-2" />
            Sign out
          </CommandItem>
        </CommandGroup>
      </CommandList>
    </CommandDialog>
  );
};
