import { personTrail } from "@/data/mock";
import { AlertTriangle, Clock, Footprints, MapPin, Play } from "lucide-react";
import { formatTime } from "./utils";
import { TrailPolylineMap } from "./TrailPolylineMap";

export const PersonTrailView = () => {
  const { sightings, personId } = personTrail;
  const totalCameras = new Set(sightings.map((s) => s.cameraId)).size;
  const blindSpots = sightings.filter((s) => (s.gapMinutes ?? 0) >= 2).length;
  const start = new Date(sightings[0].timestamp).getTime();
  const end = new Date(sightings[sightings.length - 1].timestamp).getTime();
  const totalMin = Math.max(1, Math.round((end - start) / 60000));

  return (
    <div className="min-h-0 flex-1 overflow-y-auto bg-background p-4">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-sm border border-border bg-surface p-4 shadow-card">
        <div>
          <div className="font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
            AI-Assigned Re-ID
          </div>
          <div className="text-xl font-bold tracking-wide">{personId}</div>
          <p className="mt-1 max-w-md text-xs text-muted-foreground">
            Appearance-based tracking ID — not a biometric identification. Sightings reconstructed from
            cross-camera Re-ID.
          </p>
        </div>
        <div className="grid grid-cols-3 gap-3 text-center">
          <Stat icon={MapPin} label="Cameras tracked" value={`${totalCameras}`} />
          <Stat icon={Clock} label="Total duration" value={`${totalMin} min`} />
          <Stat
            icon={AlertTriangle}
            label="Blind-spot gaps"
            value={`${blindSpots}`}
            accent={blindSpots > 0}
          />
        </div>
      </div>

      <div className="mb-4">
        <h3 className="mb-2 font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
          Site map · reconstructed path
        </h3>
        <TrailPolylineMap sightings={sightings} />
      </div>

      <ol className="relative space-y-3 border-l-2 border-dashed border-border pl-6">
        {sightings.map((s, i) => (
          <li key={i} className="relative">
            <span className="absolute -left-[31px] top-3 flex h-5 w-5 items-center justify-center rounded-full border-2 border-primary bg-surface">
              <Footprints className="h-2.5 w-2.5 text-primary" />
            </span>

            {s.gapMinutes && s.gapMinutes >= 2 && (
              <div className="mb-2 inline-flex items-center gap-1.5 rounded-sm border border-warning/40 bg-warning/10 px-2 py-1 text-[10px] font-mono text-warning-foreground">
                <AlertTriangle className="h-3 w-3 text-warning" />
                Blind-spot gap · {s.gapMinutes.toFixed(1)} min
              </div>
            )}

            <div className="flex gap-3 rounded-sm border border-border bg-surface p-3 shadow-card">
              <div className="relative h-20 w-32 shrink-0 overflow-hidden rounded-sm bg-black">
                <img src={s.thumbnail} alt={s.cameraName} className="h-full w-full object-cover" />
                <div className="absolute left-1/4 top-1/4 h-1/2 w-1/2 border border-info" />
                <button className="absolute inset-0 flex items-center justify-center bg-black/0 text-white opacity-0 transition-all hover:bg-black/40 hover:opacity-100">
                  <Play className="h-6 w-6" />
                </button>
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2">
                  <span className="font-mono text-sm font-bold">{s.cameraId}</span>
                  <span className="text-sm text-muted-foreground">· {s.cameraName}</span>
                </div>
                <div className="mt-0.5 font-mono text-xs text-muted-foreground tabular-nums">
                  {formatTime(s.timestamp)}
                </div>
                <p className="mt-2 text-xs text-muted-foreground">
                  Click thumbnail to play this camera at the sighting timestamp.
                </p>
              </div>
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
};

const Stat = ({
  icon: Icon,
  label,
  value,
  accent,
}: {
  icon: React.ElementType;
  label: string;
  value: string;
  accent?: boolean;
}) => (
  <div className="rounded-sm border border-border bg-surface-muted px-3 py-2">
    <div className="flex items-center justify-center gap-1.5 font-mono text-[10px] uppercase tracking-widest text-muted-foreground">
      <Icon className="h-3 w-3" /> {label}
    </div>
    <div className={`text-lg font-bold ${accent ? "text-warning" : ""}`}>{value}</div>
  </div>
);
