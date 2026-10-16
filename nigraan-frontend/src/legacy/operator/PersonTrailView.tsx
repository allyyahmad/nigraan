import { Route } from "lucide-react";

/**
 * Person trail — **not available yet, and saying so.**
 *
 * The trail is M04's Re-ID output: `persons`, `person_sightings` and
 * `incidents.person_id`, none of which exist (drift item **D24**). The model
 * and the tables land together at plan task **5.10**.
 *
 * This used to render a fixture — `PERSON-0047` with four sightings across four
 * cameras, complete with timestamps and gap minutes. It was convincing, and in
 * a demo it would have been indistinguishable from a working Re-ID pipeline.
 * An empty state that names what is missing is worth more than a plausible one
 * that invents it.
 */
export const PersonTrailView = () => (
  <div className="flex h-full flex-col items-center justify-center gap-3 px-6 text-center">
    <div className="flex h-12 w-12 items-center justify-center rounded-full bg-muted text-muted-foreground">
      <Route className="h-6 w-6" />
    </div>
    <div>
      <p className="text-sm font-semibold">Person trail unavailable</p>
      <p className="mt-1 max-w-[38ch] text-xs text-muted-foreground">
        Cross-camera tracking needs the Re-ID model and the <code>persons</code> tables, which arrive in Phase
        5. No trail data exists to show.
      </p>
    </div>
  </div>
);
