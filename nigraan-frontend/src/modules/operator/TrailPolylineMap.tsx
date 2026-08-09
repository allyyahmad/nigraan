import { motion } from "framer-motion";
import { cameras, type TrailSighting } from "@/data/mock";

interface Props {
  sightings: TrailSighting[];
  className?: string;
}

const VIEW_W = 800;
const VIEW_H = 450;

/**
 * Hand-crafted SVG site map showing fixed camera positions and the
 * suspect's reconstructed path as a directed polyline. Path is drawn
 * once on mount; no continuous animation.
 */
export const TrailPolylineMap = ({ sightings, className }: Props) => {
  const camById = new Map(cameras.map((c) => [c.id, c]));
  const points = sightings
    .map((s) => camById.get(s.cameraId))
    .filter((c): c is NonNullable<typeof c> => !!c && c.mapX != null && c.mapY != null)
    .map((c) => ({ x: c.mapX!, y: c.mapY!, id: c.id }));
  const polyline = points.map((p) => `${p.x},${p.y}`).join(" ");

  return (
    <div className={className}>
      <svg
        viewBox={`0 0 ${VIEW_W} ${VIEW_H}`}
        className="block h-auto w-full rounded-sm border border-border bg-surface"
        role="img"
        aria-label="Site map with suspect trail polyline"
      >
        <defs>
          <pattern id="trailGrid" width="40" height="40" patternUnits="userSpaceOnUse">
            <path d="M 40 0 L 0 0 0 40" fill="none" stroke="hsl(var(--border))" strokeWidth="0.5" />
          </pattern>
          <marker
            id="trailArrow"
            viewBox="0 0 10 10"
            refX="8"
            refY="5"
            markerWidth="6"
            markerHeight="6"
            orient="auto-start-reverse"
          >
            <path d="M 0 0 L 10 5 L 0 10 z" fill="hsl(var(--primary))" />
          </marker>
        </defs>

        {/* base */}
        <rect width={VIEW_W} height={VIEW_H} fill="url(#trailGrid)" />

        {/* roads (hand-drawn rough lines) */}
        <path
          d="M 0 230 Q 200 220 400 240 T 800 230"
          fill="none"
          stroke="hsl(var(--muted))"
          strokeWidth="14"
          strokeLinecap="round"
          opacity="0.7"
        />
        <path
          d="M 380 0 Q 390 200 380 450"
          fill="none"
          stroke="hsl(var(--muted))"
          strokeWidth="10"
          strokeLinecap="round"
          opacity="0.6"
        />

        {/* building blocks */}
        <g fill="hsl(var(--surface-muted))" stroke="hsl(var(--border))" strokeWidth="1">
          <rect x="40" y="40" width="180" height="120" rx="2" />
          <rect x="430" y="40" width="280" height="120" rx="2" />
          <rect x="40" y="290" width="220" height="130" rx="2" />
          <rect x="430" y="280" width="280" height="140" rx="2" />
        </g>
        <g fill="hsl(var(--muted-foreground))" fontSize="9" fontFamily="monospace" opacity="0.5">
          <text x="60" y="58">
            Block A · Parking
          </text>
          <text x="450" y="58">
            Block B · Commercial
          </text>
          <text x="60" y="308">
            Block C · Mall Entry
          </text>
          <text x="450" y="298">
            Block D · Residential
          </text>
        </g>

        {/* all cameras (background dots) */}
        {cameras.map((c) =>
          c.mapX != null && c.mapY != null ? (
            <g key={c.id}>
              <circle
                cx={c.mapX}
                cy={c.mapY}
                r="4"
                fill="hsl(var(--surface))"
                stroke="hsl(var(--border))"
                strokeWidth="1.5"
              />
              <text
                x={c.mapX + 8}
                y={c.mapY + 3}
                fontFamily="monospace"
                fontSize="8"
                fill="hsl(var(--muted-foreground))"
              >
                {c.id}
              </text>
            </g>
          ) : null,
        )}

        {/* trail polyline (animated draw, one-shot) */}
        {points.length >= 2 && (
          <motion.polyline
            points={polyline}
            fill="none"
            stroke="hsl(var(--primary))"
            strokeWidth="2.5"
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeDasharray="6 5"
            markerEnd="url(#trailArrow)"
            initial={{ pathLength: 0, opacity: 0 }}
            animate={{ pathLength: 1, opacity: 1 }}
            transition={{ duration: 1.2, ease: "easeInOut" }}
          />
        )}

        {/* sighting nodes (numbered) */}
        {points.map((p, i) => (
          <motion.g
            key={`${p.id}-${i}`}
            initial={{ scale: 0, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            transition={{ delay: 0.3 + i * 0.18 }}
          >
            <circle
              cx={p.x}
              cy={p.y}
              r="11"
              fill="hsl(var(--primary))"
              stroke="hsl(var(--background))"
              strokeWidth="2"
            />
            <text
              x={p.x}
              y={p.y + 3.5}
              textAnchor="middle"
              fontFamily="monospace"
              fontSize="10"
              fontWeight="700"
              fill="hsl(var(--primary-foreground))"
            >
              {i + 1}
            </text>
          </motion.g>
        ))}

        {/* legend */}
        <g
          transform={`translate(20 ${VIEW_H - 30})`}
          fontFamily="monospace"
          fontSize="9"
          fill="hsl(var(--muted-foreground))"
        >
          <rect
            x="-6"
            y="-12"
            width="220"
            height="24"
            fill="hsl(var(--surface))"
            stroke="hsl(var(--border))"
            rx="2"
          />
          <circle
            cx="6"
            cy="0"
            r="4"
            fill="hsl(var(--surface))"
            stroke="hsl(var(--border))"
            strokeWidth="1.5"
          />
          <text x="16" y="3">
            Camera
          </text>
          <circle cx="80" cy="0" r="5" fill="hsl(var(--primary))" />
          <text x="90" y="3">
            Sighting
          </text>
          <line
            x1="150"
            y1="0"
            x2="180"
            y2="0"
            stroke="hsl(var(--primary))"
            strokeWidth="2"
            strokeDasharray="4 3"
          />
          <text x="186" y="3">
            Path
          </text>
        </g>
      </svg>
    </div>
  );
};
