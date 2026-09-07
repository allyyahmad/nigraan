import { MapPinned } from "lucide-react";

/**
 * The trail overlay on the site map — **not available yet**.
 *
 * Same reason as `PersonTrailView`: this drew a polyline between fixture
 * sightings, and a polyline is a strong visual claim. Drawing one from invented
 * coordinates would assert that the system tracked a person across four cameras
 * when no Re-ID model exists (D24, task 5.10).
 *
 * The site map itself is real and lives in `SiteMap` — it is projected from the
 * cameras' actual `gps_lat`/`gps_lng`.
 */
export const TrailPolylineMap = () => (
  <div className="flex h-full min-h-[220px] flex-col items-center justify-center gap-2 rounded-sm border border-dashed border-border bg-surface-muted px-6 text-center">
    <MapPinned className="h-5 w-5 text-muted-foreground" />
    <p className="text-xs font-semibold">No trail to plot</p>
    <p className="max-w-[40ch] text-[11px] text-muted-foreground">
      Cross-camera Re-ID lands in Phase 5. Camera positions on the site map are real; the trail between them
      is not yet computed.
    </p>
  </div>
);
