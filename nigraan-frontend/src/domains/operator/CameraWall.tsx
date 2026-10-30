import { ChevronLeft, ChevronRight, Minimize2 } from "lucide-react";
import { useState } from "react";

import { pakistanTime } from "@/app/time";
import { Button, CameraTile, cx } from "@/design-system";
import type { Camera, Incident } from "@/types";

import { GridFrame } from "./GridFrame";
import { LiveVideo } from "./LiveVideo";
import { useWatchCameras } from "./useWatchCameras";

/**
 * The camera wall (F3, scene 1; FR-M07-01): 2×2, 3×3 or 4×4, paged when the
 * estate has more cameras than tiles, and one camera full size. Each tile is
 * live video with its health; an open CRITICAL or HIGH incident outlines its
 * camera, so the operator sees *where* while the queue says *what*.
 */

export type Layout = 2 | 3 | 4;

interface Props {
  cameras: Camera[];
  /** Open incidents, for the outline on their cameras. */
  open: Incident[];
  layout: Layout;
  onLayout: (layout: Layout) => void;
  focused: string | null;
  onFocus: (cameraId: string | null) => void;
}

function alertFor(cameraId: string, open: Incident[]): "CRITICAL" | "HIGH" | null {
  const here = open.filter((i) => i.camera_id === cameraId);
  if (here.some((i) => i.priority === "CRITICAL")) return "CRITICAL";
  if (here.some((i) => i.priority === "HIGH")) return "HIGH";
  return null;
}

function heard(camera: Camera): string | undefined {
  return camera.last_heartbeat ? pakistanTime(new Date(camera.last_heartbeat)).slice(0, 5) : undefined;
}

export function CameraWall({ cameras, open, layout, onLayout, focused, onFocus }: Props) {
  const [page, setPage] = useState(0);
  const perPage = layout * layout;
  const pages = Math.max(1, Math.ceil(cameras.length / perPage));
  const current = Math.min(page, pages - 1);
  const shown = cameras.slice(current * perPage, current * perPage + perPage);
  const focus = cameras.find((c) => c.camera_id === focused) ?? null;
  // Frames for the tiles on screen; none while one camera is shown full size,
  // which plays its HLS stream instead.
  useWatchCameras(focus ? [] : shown.filter((c) => c.status !== "OFFLINE").map((c) => c.camera_id));

  if (focus) {
    return (
      <section aria-label={`${focus.name}, full size`} className="flex h-full min-h-0 flex-col gap-2 p-3">
        <div className="flex items-center justify-between">
          <h2 className="text-title">{focus.name}</h2>
          <Button size="sm" icon={<Minimize2 aria-hidden className="size-4" />} onClick={() => onFocus(null)}>
            Back to the wall <span className="ml-1 text-ink-muted">(Esc)</span>
          </Button>
        </div>
        <div className="min-h-0 flex-1">
          <div className="mx-auto h-full max-h-full" style={{ aspectRatio: "16 / 9", maxWidth: "100%" }}>
            <CameraTile
              name={focus.name}
              status={focus.status}
              alert={alertFor(focus.camera_id, open)}
              timestamp={heard(focus)}
            >
              <LiveVideo cameraId={focus.camera_id} name={focus.name} />
            </CameraTile>
          </div>
        </div>
      </section>
    );
  }

  return (
    <section aria-label="Cameras" className="flex h-full min-h-0 flex-col gap-2 p-3">
      <div className="flex items-center justify-between gap-3">
        <div role="radiogroup" aria-label="Grid size" className="flex gap-1">
          {([2, 3, 4] as const).map((n) => (
            <button
              key={n}
              type="button"
              role="radio"
              aria-checked={layout === n}
              onClick={() => {
                onLayout(n);
                setPage(0);
              }}
              className={cx(
                "h-7 rounded-tight px-2 font-data text-caption ring-1 ring-inset focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus",
                layout === n
                  ? "bg-ink text-canvas ring-ink"
                  : "text-ink-muted ring-line-strong hover:text-ink",
              )}
            >
              {n}×{n}
            </button>
          ))}
        </div>
        {pages > 1 && (
          <div className="flex items-center gap-1 text-label text-ink-muted">
            <Button
              size="sm"
              variant="quiet"
              aria-label="Previous cameras"
              icon={<ChevronLeft aria-hidden className="size-4" />}
              disabled={current === 0}
              onClick={() => setPage(current - 1)}
            />
            <span className="tabular-nums">
              {current + 1} of {pages}
            </span>
            <Button
              size="sm"
              variant="quiet"
              aria-label="Next cameras"
              icon={<ChevronRight aria-hidden className="size-4" />}
              disabled={current === pages - 1}
              onClick={() => setPage(current + 1)}
            />
          </div>
        )}
      </div>
      <ul
        className="grid min-h-0 flex-1 content-start gap-2 overflow-auto"
        style={{ gridTemplateColumns: `repeat(${layout}, minmax(0, 1fr))` }}
      >
        {shown.map((c) => (
          <li key={c.camera_id}>
            <button
              type="button"
              aria-label={`${c.name}: open full size`}
              onDoubleClick={() => onFocus(c.camera_id)}
              onClick={() => onFocus(c.camera_id)}
              className="block w-full rounded-soft text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
            >
              <CameraTile
                name={c.name}
                status={c.status}
                alert={alertFor(c.camera_id, open)}
                timestamp={heard(c)}
              >
                <GridFrame cameraId={c.camera_id} name={c.name} />
              </CameraTile>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
