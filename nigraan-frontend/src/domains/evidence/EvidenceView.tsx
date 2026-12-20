import { useRef, useState } from "react";

import { pakistanDate, useNow } from "@/app/time";

import { useDemoState } from "@/domains/operator/demo";

import { evidenceApi, useEvidenceQuery } from "./api";

const mmss = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

/** How long to keep asking for the clip after the panel opens. Past this, what is there is what there is. */
const WAIT_FOR_CLIP_MS = 3 * 60 * 1000;
const POLL_MS = 5000;

/**
 * An incident's evidence (FR-M07-10, FR-M08-05): the blurred clip with controls,
 * the three stills, and whether faces are blurred. Shared by the decision panel and
 * the incident's record.
 *
 * **It arrives in two parts.** The stills are cut at once (seconds), the clip after
 * the post-roll and an encode (about a minute). So the panel shows the stills as
 * soon as they exist and keeps asking until the clip does, then stops: every answer
 * carries freshly signed URLs, and polling a clip that is already playing would give
 * the `<video>` a new source every few seconds so it never played.
 *
 * **Every state says why.** "Nothing yet" on its own looks like a broken page, so a
 * missing clip, an empty record and a record that was kept all read differently.
 */
/** After this long, an incident with no evidence record has none coming. */
const EVIDENCE_EXPECTED_WITHIN_MS = 10 * 60_000;

export function EvidenceView({
  incidentId,
  priority,
  detectedAt,
}: {
  incidentId: string;
  priority?: string;
  /** When it was detected: an old incident with no record is told apart from a new one. */
  detectedAt?: string;
}) {
  const [openedAt] = useState(() => new Date().getTime());
  // DEMO ONLY: where the crime starts in a scripted incident's full video.
  const onset = useDemoState()?.markers[incidentId];
  const player = useRef<HTMLVideoElement | null>(null);
  const [length, setLength] = useState<number | null>(null);
  const now = useNow().getTime();
  // Read what is already cached to decide how often to ask, since the interval is an
  // option of the very query that fills it.
  const loaded = evidenceApi.endpoints.evidence.useQueryState(incidentId).data;
  // Keep asking while there is no clip, and while the clip is only the instant preview.
  const stillWaiting =
    (!loaded?.clip_url || loaded.clip_is_preview) && now - openedAt < WAIT_FOR_CLIP_MS && priority !== "LOW";
  const evidence = useEvidenceQuery(incidentId, { pollingInterval: stillWaiting ? POLL_MS : 0 });
  const e = evidence.data;

  // **The video keeps one source until the full clip is ready.** Every answer carries
  // freshly signed URLs, so using the latest one would restart the preview every poll.
  // The source changes once: from the preview to the full clip.
  const [clip, setClip] = useState<{ id: string; url: string; preview: boolean } | null>(null);
  if (e?.clip_url && (clip?.id !== incidentId || (clip.preview && !e.clip_is_preview))) {
    setClip({ id: incidentId, url: e.clip_url, preview: !!e.clip_is_preview });
  }
  const shown = clip?.id === incidentId ? clip : null;

  if (!e) {
    return (
      <div className="grid aspect-video place-items-center rounded-soft bg-video px-4 text-center text-label text-on-video/80">
        {evidence.isError
          ? detectedAt && now - new Date(detectedAt).getTime() > EVIDENCE_EXPECTED_WITHIN_MS
            ? "No footage is stored for this incident."
            : priority === "LOW"
              ? "No clip is recorded for a low-priority alert. Verify it and the system saves what the camera still holds."
              : "Preparing the evidence. The first pictures appear within seconds of the alert and the clip about a minute after."
          : "Loading the evidence"}
      </div>
    );
  }

  const frames = e.keyframe_urls ?? [];
  const nothing = !e.clip_url && frames.length === 0;
  return (
    <div className="space-y-2">
      {shown ? (
        <>
          <video
            ref={player}
            controls
            muted
            playsInline
            src={shown.url}
            aria-label="The incident's clip"
            onLoadedMetadata={(event) => setLength(event.currentTarget.duration || null)}
            className="aspect-video w-full rounded-soft bg-video"
          />
          {onset !== undefined && (
            <div className="space-y-1" aria-label="Timeline of the full video">
              <div className="relative h-2 rounded-full bg-line">
                {length && (
                  <span
                    aria-hidden
                    className="absolute inset-y-0 right-0 rounded-r-full bg-sev-critical/35"
                    style={{ left: `${(onset / length) * 100}%` }}
                  />
                )}
                {length && (
                  <span
                    aria-hidden
                    className="absolute -top-1 h-4 w-1 rounded-full bg-sev-critical"
                    style={{ left: `calc(${(onset / length) * 100}% - 2px)` }}
                  />
                )}
              </div>
              <div className="flex items-center justify-between text-caption">
                <span className="text-ink-muted">
                  Full video{length ? ` · ${mmss(length)}` : ""} · the crime starts at{" "}
                  <span className="font-semibold text-ink">{mmss(onset)}</span>
                </span>
                <button
                  type="button"
                  className="rounded-tight px-1.5 py-0.5 font-medium text-action underline-offset-2 hover:underline"
                  onClick={() => {
                    if (player.current) {
                      player.current.currentTime = Math.max(0, onset - 1);
                      void player.current.play();
                    }
                  }}
                >
                  Jump to {mmss(onset)}
                </button>
              </div>
            </div>
          )}
        </>
      ) : (
        <div className="grid aspect-video place-items-center rounded-soft bg-video px-4 text-center text-label text-on-video/80">
          {nothing
            ? "No footage was captured for this incident. The camera's buffer held nothing at the time, which usually means the system had only just started or restarted."
            : stillWaiting
              ? "The clip is being cut and appears here in about a minute. The first pictures are below."
              : "No clip was produced for this incident; the pictures below are what was saved."}
        </div>
      )}
      {frames.length > 0 && (
        <ul aria-label="Keyframes" className="grid grid-cols-3 gap-1.5">
          {frames.map((src, n) => (
            <li key={n}>
              <img
                src={src}
                alt={`Keyframe ${n + 1}`}
                className="aspect-video w-full rounded-tight object-cover"
              />
            </li>
          ))}
        </ul>
      )}
      <p className="text-caption text-ink-muted">
        {e.is_blurred ? "Faces are blurred." : "Faces are not blurred."}
        {shown?.preview &&
          (stillWaiting
            ? " Preview: the seconds around the alert. The full clip replaces it in about a minute."
            : " Preview: the seconds around the alert. The full clip has not arrived; reopen the incident to check again.")}
        {e.is_partial &&
          e.clip_url &&
          !e.clip_is_preview &&
          " The clip is partial: the camera's buffer did not hold the whole event."}
        {e.held
          ? " On legal hold: none of this incident's footage is deleted until the hold is released."
          : e.preserved &&
            (e.case_expires_at
              ? ` Kept in the case file until ${pakistanDate(new Date(e.case_expires_at))}.`
              : " Kept in the case file.")}
      </p>
    </div>
  );
}
