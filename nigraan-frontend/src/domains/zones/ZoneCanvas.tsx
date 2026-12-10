import { useCallback, useRef, useState } from "react";

import { cx } from "@/design-system";

import { distance, type Point } from "./validate";

/**
 * Drawing a zone over a camera's current frame (F2, scene 5; FR-M07-09).
 *
 * Rebuilt from the legacy editor's canvas, whose geometry was right and is
 * kept: **coordinates are normalised and the SVG does the conversion**
 * (`viewBox="0 0 1 1"`), so a polygon means the same part of the scene on the
 * main stream and the sub-stream, and `preserveAspectRatio="none"` keeps the
 * shape on the scene at every width. The shape is SVG; the handles are HTML,
 * pixel-sized by construction, with real cursors and hit targets.
 *
 * Click to add a point, drag one to move it, double-click one to remove it.
 * Two clicks closer than `MIN_SEPARATION` count as one, so a shaky trackpad
 * cannot make the duplicate vertex the API refuses.
 */

interface Props {
  /** The frame to draw on; `null` shows why there is none. */
  imageUrl: string | null;
  cameraName: string;
  points: Point[];
  onChange?: (points: Point[]) => void;
  /** The camera's other zones, dimmed, for context. */
  others?: { zone_id: string; name: string; polygon: Point[] }[];
  className?: string;
}

const MIN_SEPARATION = 0.008;
const clamp = (v: number) => Math.min(1, Math.max(0, v));
const svgPoints = (points: Point[]) => points.map(([x, y]) => `${x},${y}`).join(" ");

export function ZoneCanvas({ imageUrl, cameraName, points, onChange, others = [], className }: Props) {
  const frame = useRef<HTMLDivElement | null>(null);
  const [dragging, setDragging] = useState<number | null>(null);
  const editable = onChange !== undefined;

  const toPoint = useCallback((event: React.PointerEvent): Point => {
    const rect = frame.current!.getBoundingClientRect();
    // Clamped, not refused: a drag off the frame pins the point to the edge.
    return [clamp((event.clientX - rect.left) / rect.width), clamp((event.clientY - rect.top) / rect.height)];
  }, []);

  const add = (event: React.PointerEvent) => {
    if (!editable || dragging !== null) return;
    const next = toPoint(event);
    const last = points[points.length - 1];
    if (last && distance(last, next) < MIN_SEPARATION) return;
    onChange([...points, next]);
  };

  const move = (event: React.PointerEvent) => {
    if (!editable || dragging === null) return;
    const next = [...points];
    next[dragging] = toPoint(event);
    onChange(next);
  };

  const closed = points.length >= 3;

  return (
    <div className={cx("space-y-1.5", className)}>
      <div
        ref={frame}
        role={editable ? "application" : "img"}
        aria-label={
          editable
            ? `Drawing area over ${cameraName}'s frame. ${points.length} points.`
            : `${cameraName}'s frame with its zones`
        }
        className={cx(
          "relative select-none overflow-hidden rounded-soft bg-video ring-1 ring-line",
          editable && "cursor-crosshair",
        )}
        onPointerDown={add}
        onPointerMove={move}
        onPointerUp={() => setDragging(null)}
        onPointerLeave={() => setDragging(null)}
      >
        {imageUrl ? (
          <img src={imageUrl} alt="" className="block w-full" draggable={false} />
        ) : (
          <div className="flex aspect-video items-center justify-center px-8 text-center text-label text-on-video/80">
            No recent frame from this camera. It may be offline, or the pipeline may not be running, and a
            zone drawn here would be aimed at nothing.
          </div>
        )}

        <svg
          viewBox="0 0 1 1"
          preserveAspectRatio="none"
          className="pointer-events-none absolute inset-0 h-full w-full"
        >
          {others.map((zone) => (
            <polygon
              key={zone.zone_id}
              points={svgPoints(zone.polygon)}
              // Steel blue, solid: a faint white dash vanished on a bright road.
              className="fill-action/15 stroke-action"
              strokeWidth={2}
              vectorEffect="non-scaling-stroke"
            />
          ))}
          {points.length > 1 &&
            (closed ? (
              <polygon
                points={svgPoints(points)}
                className="fill-focus/25 stroke-focus"
                strokeWidth={2.5}
                vectorEffect="non-scaling-stroke"
              />
            ) : (
              <polyline
                points={svgPoints(points)}
                className="fill-none stroke-focus"
                strokeWidth={2.5}
                strokeDasharray="6 4"
                vectorEffect="non-scaling-stroke"
              />
            ))}
        </svg>

        {editable &&
          points.map(([x, y], i) => (
            <button
              key={i}
              type="button"
              aria-label={`Point ${i + 1} of ${points.length}. Double-click to remove it.`}
              className={cx(
                "absolute size-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-focus bg-on-video",
                dragging === i ? "cursor-grabbing" : "cursor-grab",
                // Where the ring closes: worth telling apart when counting points.
                i === 0 && "ring-2 ring-focus/50",
              )}
              style={{ left: `${x * 100}%`, top: `${y * 100}%` }}
              onPointerDown={(e) => {
                e.stopPropagation();
                setDragging(i);
              }}
              onDoubleClick={(e) => {
                e.stopPropagation();
                onChange(points.filter((_, at) => at !== i));
              }}
            />
          ))}
      </div>
      {editable && (
        <p className="text-caption text-ink-muted">
          Click to add a point, drag a point to move it, double-click a point to remove it.
          {points.length > 0 && points.length < 3 && ` ${3 - points.length} more needed.`}
        </p>
      )}
    </div>
  );
}
