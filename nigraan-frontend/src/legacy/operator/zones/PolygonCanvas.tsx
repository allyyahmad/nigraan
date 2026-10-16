import { useCallback, useRef, useState } from "react";
import { cn } from "@/lib/utils";
import { distance, type Point } from "@/domains/zones/validate";

/**
 * Draw and edit a polygon over a camera still — FR-M07-09.
 *
 * **Coordinates are normalised, and the SVG does the conversion.** The
 * `viewBox="0 0 1 1"` means a point in user space *is* a normalised
 * coordinate, so there is no pixel arithmetic to get wrong and no dependence on
 * the rendered size — which matters because the panel is responsive and because
 * FR-M02-03 lets ingestion switch to a sub-stream at a different resolution.
 * A polygon stored in pixels would silently describe a different region of the
 * scene the moment it did.
 *
 * `preserveAspectRatio="none"` so the overlay stretches exactly as the `<img>`
 * does. Anything else and the drawn shape drifts from the scene under it at
 * some viewport widths — invisible until an alert fires in the wrong place.
 *
 * **The shape is SVG; the vertex handles are HTML.** In a unit viewBox an
 * `r` large enough to grab would be a sixth of the frame, and scaling it back
 * means reintroducing exactly the pixel arithmetic the viewBox removed.
 * Percentage-positioned divs are pixel-sized by construction and get real
 * cursors and hit targets for free.
 *
 * The four rules the API enforces live in `./validate` and are mirrored there
 * so a mistake is a disabled button rather than a 422.
 */

interface Props {
  /** The still to draw on. `null` renders the "no frame" state. */
  imageUrl: string | null;
  points: Point[];
  onChange: (points: Point[]) => void;
  /** Other zones on this camera, drawn dimmed for context. */
  others?: { zone_id: string; name: string; polygon: Point[] }[];
  readOnly?: boolean;
  className?: string;
}

/** Two vertices closer than this count as one click, so a double-click or a
 *  shaky trackpad cannot produce the duplicate the API rejects (rule 3). */
const MIN_SEPARATION = 0.008;

export const PolygonCanvas = ({
  imageUrl,
  points,
  onChange,
  others = [],
  readOnly = false,
  className,
}: Props) => {
  const frameRef = useRef<HTMLDivElement | null>(null);
  const [dragging, setDragging] = useState<number | null>(null);

  /** Pointer position in normalised coordinates, clamped into the frame. */
  const toPoint = useCallback((event: React.PointerEvent): Point => {
    const rect = frameRef.current!.getBoundingClientRect();
    // Clamped rather than rejected: a drag leaving the frame should pin the
    // vertex to the edge, which is what the operator meant, instead of
    // producing a coordinate the API refuses on save.
    return [clamp((event.clientX - rect.left) / rect.width), clamp((event.clientY - rect.top) / rect.height)];
  }, []);

  const addPoint = (event: React.PointerEvent) => {
    if (readOnly || dragging !== null) return;
    const next = toPoint(event);
    const last = points[points.length - 1];
    if (last && distance(last, next) < MIN_SEPARATION) return;
    onChange([...points, next]);
  };

  const movePoint = (event: React.PointerEvent) => {
    if (dragging === null) return;
    const next = [...points];
    next[dragging] = toPoint(event);
    onChange(next);
  };

  const closed = points.length >= 3;
  const path = points.map(([x, y]) => `${x},${y}`).join(" ");

  return (
    <div
      ref={frameRef}
      className={cn(
        "relative select-none overflow-hidden rounded-sm border border-border bg-video",
        !readOnly && "cursor-crosshair",
        className,
      )}
      onPointerDown={addPoint}
      onPointerMove={movePoint}
      onPointerUp={() => setDragging(null)}
      onPointerLeave={() => setDragging(null)}
    >
      {imageUrl ? (
        <img src={imageUrl} alt="" className="block w-full" draggable={false} />
      ) : (
        <div className="flex aspect-video items-center justify-center px-6 text-center text-xs text-muted-foreground">
          No recent frame from this camera. It may be offline, or the pipeline may not be running. Either way,
          a zone drawn here would be aimed at nothing.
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
            points={zone.polygon.map(([x, y]) => `${x},${y}`).join(" ")}
            className="fill-muted-foreground/10 stroke-muted-foreground/50"
            strokeWidth={1}
            strokeDasharray="4 3"
            vectorEffect="non-scaling-stroke"
          />
        ))}

        {points.length > 1 &&
          (closed ? (
            <polygon
              points={path}
              className="fill-primary/20 stroke-primary"
              strokeWidth={2}
              vectorEffect="non-scaling-stroke"
            />
          ) : (
            <polyline
              points={path}
              className="fill-none stroke-primary"
              strokeWidth={2}
              strokeDasharray="5 4"
              vectorEffect="non-scaling-stroke"
            />
          ))}
      </svg>

      {points.map(([x, y], i) => (
        <button
          key={i}
          type="button"
          aria-label={`Point ${i + 1} of ${points.length}. Double-click to remove.`}
          className={cn(
            "absolute h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-primary bg-surface",
            readOnly ? "cursor-default" : dragging === i ? "cursor-grabbing" : "cursor-grab",
            // The first vertex is worth distinguishing: it is where the ring
            // closes, and an operator counting points needs a reference.
            i === 0 && "ring-2 ring-primary/40",
          )}
          style={{ left: `${x * 100}%`, top: `${y * 100}%` }}
          onPointerDown={(e) => {
            if (readOnly) return;
            e.stopPropagation();
            setDragging(i);
          }}
          onDoubleClick={(e) => {
            e.stopPropagation();
            if (!readOnly) onChange(points.filter((_, at) => at !== i));
          }}
        />
      ))}

      {!readOnly && (
        <p className="pointer-events-none absolute inset-x-0 bottom-0 bg-video/60 px-2 py-1 font-mono text-[10px] text-on-video/80">
          click to add · drag to move · double-click a point to remove
          {points.length > 0 && points.length < 3 && ` · ${3 - points.length} more needed`}
        </p>
      )}
    </div>
  );
};

const clamp = (v: number) => Math.min(1, Math.max(0, v));
