import { ChevronLeft, ChevronRight, Minimize2, Siren } from "lucide-react";
import { useEffect, useLayoutEffect, useRef, useState } from "react";

import { pakistanTime } from "@/app/time";
import { Button, incidentName, CameraTile, SEVERITY, StateBlock, cx } from "@/design-system";
import type { Camera, Incident } from "@/types";

import { useDemoState } from "./demo";
import { GridFrame } from "./GridFrame";
import { SoundToggle } from "./SoundToggle";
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
  /** The camera list has not arrived yet: say so rather than show an empty wall. */
  loading?: boolean;
}

type TileAlert = {
  priority: "CRITICAL" | "HIGH" | "MEDIUM" | null;
  label: string;
  /** The label's own priority: `null` when it says "Normal", however outlined. */
  tone: "CRITICAL" | "HIGH" | "MEDIUM" | null;
};

/** How recent a detection must be for the tile to report it as happening. */
const NOW_WINDOW_MS = 60_000;

/** The same words as the queue and the panel, unclassified included. */
const tileClass = (i: Incident) => incidentName(i);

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
    tone: (recent?.priority as TileAlert["tone"]) ?? null,
  };
}

/** "Normal" is a finding, so a camera whose footage is with the model does not say it. */
function tileLabel(label: string, checking: boolean): string {
  return checking && label === "Normal" ? "Checking…" : label;
}

/** The caption bar under each frame: `py-1.5`, a 20 px line and its border. */
const CAPTION_PX = 34;
const GAP_PX = 8;

/**
 * The columns that make the tiles largest in the space the wall has.
 *
 * A fixed N across left a third of the wall empty: six cameras at 3 across
 * filled two short rows on a 1600x900 screen. Up to `max` across, this picks
 * whichever count gives the widest 16:9 tile that still fits the height, so
 * the same six fill the wall at 2 across, each a quarter larger. Before the
 * wall has been measured it is `null`, and the grid falls back to `max`.
 */
function useFit(count: number, max: number) {
  const ref = useRef<HTMLDivElement | null>(null);
  const [size, setSize] = useState<{ w: number; h: number } | null>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      setSize((s) => (s && s.w === width && s.h === height ? s : { w: width, h: height }));
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, []);
  let fit: { cols: number; width: number } | null = null;
  if (size && size.w > 0 && size.h > 0 && count > 0) {
    const options = [];
    for (let cols = 1; cols <= Math.min(max, count); cols++) {
      const rows = Math.ceil(count / cols);
      const byWidth = (size.w - (cols - 1) * GAP_PX) / cols;
      const byHeight = (((size.h - (rows - 1) * GAP_PX) / rows - CAPTION_PX) * 16) / 9;
      options.push({ cols, width: Math.floor(Math.min(byWidth, byHeight)) });
    }
    // The most columns whose tiles are within 12 % of the largest possible:
    // at 1920x1080 two across were 11 % wider than three but left a broad
    // empty margin either side; at 1600x900 they were 26 % wider, worth it.
    const best = Math.max(...options.map((o) => o.width));
    fit = options.filter((o) => o.width * 1.12 >= best).at(-1) ?? null;
    // Too small to fit anything sensibly: let the grid scroll instead.
    if (fit && fit.width < 160) fit = null;
  }
  return { ref, fit };
}

function heard(camera: Camera): string | undefined {
  return camera.last_heartbeat ? pakistanTime(new Date(camera.last_heartbeat)).slice(0, 5) : undefined;
}

export function CameraWall({ cameras, open, layout, onLayout, focused, onFocus, loading = false }: Props) {
  const [page, setPage] = useState(0);
  const perPage = layout * layout;
  const pages = Math.max(1, Math.ceil(cameras.length / perPage));
  const current = Math.min(page, pages - 1);
  const shown = cameras.slice(current * perPage, current * perPage + perPage);
  const focus = cameras.find((c) => c.camera_id === focused) ?? null;
  const verifying = useVerifyingCameras();
  // DEMO ONLY: while a scripted crime is on screen its tile is red and named (FIGHTING / ROBBERY).
  const demo = useDemoState();
  const crimeOn = (cameraId: string) => demo?.tiles.find((t) => t.camera_id === cameraId) ?? null;
  const tileProps = (cameraId: string) => {
    const crime = crimeOn(cameraId);
    const a = alertFor(cameraId, open, now);
    return crime
      ? {
          alert: "CRITICAL" as const,
          alertTone: "CRITICAL" as const,
          alertLabel: crime.label,
          alertIcon: <Siren aria-hidden className="size-3.5" />,
        }
      : { alert: a.priority, alertTone: a.tone, alertLabel: tileLabel(a.label, verifying.has(cameraId)) };
  };
  const { ref: wall, fit } = useFit(shown.length, layout);
  const offline = cameras.filter((c) => c.status === "OFFLINE").length;
  const degraded = cameras.filter((c) => c.status === "DEGRADED").length;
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
          <div className="mx-auto h-full max-h-full" style={{ aspectRatio: "16 / 9", maxWidth: "100%" }}>
            <CameraTile
              name={focus.name}
              status={focus.status}
              verifying={verifying.has(focus.camera_id)}
              {...tileProps(focus.camera_id)}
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
    <section aria-label="Cameras" className="flex h-full min-h-0 flex-col gap-3 p-3">
      <div className="flex items-center justify-between gap-3">
        <p className="flex items-baseline gap-2">
          <span className="text-title">Cameras</span>
          <span className="text-label text-ink-muted">
            {loading && cameras.length === 0 ? "Loading" : `${cameras.length} on the wall`}
            {offline > 0 && ` · ${offline} offline`}
            {degraded > 0 && ` · ${degraded} degraded`}
            {cameras.length > 0 && offline === 0 && degraded === 0 && " · all healthy"}
          </span>
        </p>
        <div className="flex items-center gap-3">
          {/* Sound on/off always in reach above the cameras (the bottom one scrolls out of mind). */}
          <SoundToggle prominent />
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
          <div
            role="radiogroup"
            aria-label="Grid size"
            className="inline-flex gap-1 rounded-soft bg-panel p-1 ring-1 ring-inset ring-line"
          >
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
                title={`Up to ${n * n} cameras at once (G)`}
                className={cx(
                  "h-7 rounded-tight px-2.5 font-data text-caption transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus",
                  layout === n
                    ? "bg-raised font-semibold text-ink shadow-sm ring-1 ring-inset ring-line"
                    : "text-ink-muted hover:bg-raised/60 hover:text-ink",
                )}
              >
                {n}×{n}
              </button>
            ))}
          </div>
        </div>
      </div>
      <div ref={wall} className="min-h-0 flex-1">
        {loading && cameras.length === 0 && <StateBlock state="loading" title="Loading the cameras" />}
        <ul
          className={cx(
            "grid h-full gap-2 overflow-auto",
            fit ? "content-start justify-center" : "content-start",
          )}
          style={{
            gridTemplateColumns: fit
              ? `repeat(${fit.cols}, ${fit.width}px)`
              : `repeat(${layout}, minmax(0, 1fr))`,
          }}
        >
          {shown.map((c) => (
            <li key={c.camera_id}>
              <button
                type="button"
                aria-label={`${c.name}: open full size`}
                onDoubleClick={() => onFocus(c.camera_id)}
                onClick={() => onFocus(c.camera_id)}
                className="block w-full rounded-soft text-left transition-shadow hover:shadow-[0_0_0_2px_rgb(var(--n-action)/0.55)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
              >
                <CameraTile
                  name={c.name}
                  status={c.status}
                  verifying={verifying.has(c.camera_id)}
                  {...tileProps(c.camera_id)}
                  timestamp={heard(c)}
                >
                  <GridFrame cameraId={c.camera_id} name={c.name} />
                </CameraTile>
              </button>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
