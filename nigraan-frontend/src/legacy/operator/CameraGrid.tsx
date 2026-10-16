import { useState } from "react";
import type { CameraView as Camera, IncidentView as Alert } from "./view";
import { CameraTile } from "./CameraTile";
import { cn } from "@/lib/utils";
import { Grid2x2, Grid3x3, LayoutGrid, Square } from "lucide-react";
import { Button } from "@/components/ui/button";
import { FocusedCameraDialog } from "./FocusedCameraDialog";

type Layout = "2x2" | "3x3" | "4x4";

// All 8 cameras always render — layout only changes the column count.
const layoutClass: Record<Layout, string> = {
  "2x2": "grid-cols-1 sm:grid-cols-2",
  "3x3": "grid-cols-2 lg:grid-cols-3",
  "4x4": "grid-cols-2 md:grid-cols-3 xl:grid-cols-4",
};

interface GridProps {
  cameras: Camera[];
  alerts: Alert[];
  focused?: Camera | null;
  onFocusChange?: (cam: Camera | null) => void;
}

export const CameraGrid = ({ cameras, alerts, focused: focusedProp, onFocusChange }: GridProps) => {
  const [layout, setLayout] = useState<Layout>("4x4");
  const [focusedLocal, setFocusedLocal] = useState<Camera | null>(null);
  const focused = focusedProp !== undefined ? focusedProp : focusedLocal;
  const setFocused = (cam: Camera | null) => {
    if (onFocusChange) onFocusChange(cam);
    else setFocusedLocal(cam);
  };

  const cams = cameras;
  const alertByCamera = new Map(
    alerts.filter((a) => a.status === "PENDING_VERIFICATION").map((a) => [a.camera_id, a]),
  );

  return (
    <section className="flex min-h-0 flex-1 flex-col">
      <div className="flex items-center justify-between border-b border-border bg-surface px-4 py-2">
        <div>
          <h2 className="font-mono text-xs uppercase tracking-[0.2em] text-muted-foreground">
            Live Camera Grid
          </h2>
          <p className="text-sm font-semibold">
            {cams.filter((c) => c.status === "HEALTHY").length} active feeds · {cams.length} cameras
          </p>
        </div>
        <div className="flex items-center gap-1 rounded-sm border border-border bg-surface-muted p-1">
          {(["2x2", "3x3", "4x4"] as Layout[]).map((l) => (
            <Button
              key={l}
              size="sm"
              variant={layout === l ? "default" : "ghost"}
              onClick={() => setLayout(l)}
              className={cn(
                "h-7 gap-1.5 px-2 font-mono text-[11px]",
                layout === l && "bg-primary text-primary-foreground hover:bg-primary/90",
              )}
            >
              {l === "2x2" && <Grid2x2 className="h-3.5 w-3.5" />}
              {l === "3x3" && <Grid3x3 className="h-3.5 w-3.5" />}
              {l === "4x4" && <LayoutGrid className="h-3.5 w-3.5" />}
              {l}
            </Button>
          ))}
          <div className="mx-1 h-5 w-px bg-border" />
          <Button
            size="sm"
            variant="ghost"
            className="h-7 gap-1.5 px-2 font-mono text-[11px]"
            onClick={() => setFocused(cams[0])}
          >
            <Square className="h-3.5 w-3.5" />
            Single
          </Button>
        </div>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto bg-background p-3">
        <div className={cn("grid gap-3", layoutClass[layout])}>
          {cams.map((cam) => (
            <CameraTile
              key={cam.camera_id}
              camera={cam}
              alert={alertByCamera.get(cam.camera_id)}
              onFocus={setFocused}
            />
          ))}
        </div>
      </div>

      <FocusedCameraDialog
        camera={focused}
        alert={focused ? alertByCamera.get(focused.camera_id) : undefined}
        onClose={() => setFocused(null)}
      />
    </section>
  );
};
