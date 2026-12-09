import { ChevronLeft, ChevronRight, Minimize2 } from "lucide-react";
import { useEffect, useState } from "react";

import { pakistanTime } from "@/app/time";
import { Button, CLASS_LABEL, CameraTile, SEVERITY, cx } from "@/design-system";
import type { Camera, Incident } from "@/types";

import { GridFrame } from "./GridFrame";
import { LiveVideo } from "./LiveVideo";
import { useVerifyingCameras } from "./useVerifyingCameras";
import { useWatchCameras } from "./useWatchCameras";

/**
 * The camera wall (F3, scene 1; FR-M07-01): 2×2, 3×3 or 4×4, paged when the
 * estate has more cameras than tiles, and one camera full size. Each tile is
 * live video with its health; an open CRITICAL, HIGH or MEDIUM incident
 * outlines its camera and names itself over the frame ("Fighting · High"), so
 * the operator sees *where* and *what* at once, and a camera Tier-2 is still
 * classifying says "Verifying" (FR-M07-12).
 *
 * **MEDIUM is marked too.** Most real fights score 0.60-0.89 and are MEDIUM by
 * FR-M06-02; with only CRITICAL and HIGH outlined, a camera showing a fight
 * read as a quiet, healthy tile while its alert sat in the queue.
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

type TileAlert = { priority: "CRITICAL" | "HIGH" | "MEDIUM" | null; label: string };

/** How recent a detection must be for the tile to report it as happening. */
const NOW_WINDOW_MS = 60_000;

/** The same words as the queue and the panel, unclassified included. */
const tileClass = (i: Incident) => CLASS_LABEL[i.crime_class];

const urgent = (a: Incident, b: Incident | null) =>
  !b ||
  SEVERITY[a.priority].rank > SEVERITY[b.priority].rank ||
  (a.priority === b.priority && a.detection_time > b.detection_time);

/**
 * What the tile says about its camera **now**, and what it outlines.
 *
 * - The label is the most urgent detection of the last minute ("Fighting ·
 *   High"), or **Normal** when there was none: an operator watching normal
 *   footage is told so, and a fight that ended does not keep its tile shouting.
 * - The outline is still every open CRITICAL or HIGH incident, however old,
 *   because until someone decides it the operator still owes it a look; a
 *   MEDIUM outlines only while it is recent.
 */
function alertFor(cameraId: string, open: Incident[], now: number): TileAlert {
  let recent: Incident | null = null;
  let outstanding: Incident | null = null;
  for (const i of open) {
    if (i.camera_id !== cameraId || i.priority === "LOW") continue;
    const isRecent = now - new Date(i.detection_time).getTime() <= NOW_WINDOW_MS;
    if (isRecent && urgent(i, recent)) recent = i;
    if ((i.priority === "CRITICAL" || i.priority === "HIGH") && urgent(i, outstanding)) outstanding = i;
  }
  const outline = outstanding ?? recent;
  return {
    priority: (outline?.priority as TileAlert["priority"]) ?? null,
    label: recent ? `${tileClass(recent)} · ${SEVERITY[recent.priority].label}` : "Normal",
  };
}

/** "Normal" is a finding, so a camera whose footage is with the model does not say it. */
function tileLabel(label: string, checking: boolean): string {
  return checking && label === "Normal" ? "Checking…" : label;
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
  const columns = Math.min(layout, Math.max(1, Math.ceil(Math.sqrt(shown.length))));
  const verifying = useVerifyingCameras();
  // Ticks so a tile returns to "Normal" when its last detection ages out.
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 5_000);
    return () => clearInterval(timer);
  }, []);
  // Frames for the tiles on screen. A camera shown full size keeps its frames
  // too: its HLS stream takes seconds to start, and a HIGH alert cannot open on
  // a spinner.
  useWatchCameras(
    focus ? [focus.camera_id] : shown.filter((c) => c.status !== "OFFLINE").map((c) => c.camera_id),
  );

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
          {/* The picture is 16:9 and the name bar sits under it, so the picture gets
              the height less the bar: at full height the bar fell off the screen
              whenever an alert strip was showing above. */}
          <div
            className="mx-auto"
            style={{ aspectRatio: "16 / 9", maxWidth: "100%", height: "calc(100% - 2.25rem)" }}
          >
            <CameraTile
              name={focus.name}
              status={focus.status}
              verifying={verifying.has(focus.camera_id)}
              alert={alertFor(focus.camera_id, open, now).priority}
              alertLabel={tileLabel(
                alertFor(focus.camera_id, open, now).label,
                verifying.has(focus.camera_id),
              )}
              timestamp={heard(focus)}
            >
              <GridFrame cameraId={focus.camera_id} name={focus.name} />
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
        // A grid no wider than the cameras need: two cameras in a 3×3 grid sat
        // as two small tiles in an empty wall. The chosen size is the most per
        // row; fewer cameras get bigger tiles, centred in the wall.
        className="grid min-h-0 flex-1 content-center gap-2 overflow-auto"
        style={{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }}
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
                verifying={verifying.has(c.camera_id)}
                alert={alertFor(c.camera_id, open, now).priority}
                alertLabel={tileLabel(alertFor(c.camera_id, open, now).label, verifying.has(c.camera_id))}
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
