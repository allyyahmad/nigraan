import { evidenceApi, useEvidenceQuery } from "./api";

/**
 * An incident's evidence (FR-M07-10, FR-M08-05): the blurred clip with
 * controls, or *keyframes only* when the clip missed its budget (FR-M05-07),
 * the stills, and whether faces are blurred. "Being prepared" until the
 * pipeline's post-roll has produced it. Shared by the decision panel and the
 * incident's record.
 */
export function EvidenceView({ incidentId }: { incidentId: string }) {
  // Poll only until the record exists. Every answer carries freshly signed URLs,
  // so polling on gave the <video> a new source every 4 s and it never played,
  // and the keyframes, keyed by URL, were rebuilt before they could load.
  const loaded = evidenceApi.endpoints.evidence.useQueryState(incidentId).data;
  const evidence = useEvidenceQuery(incidentId, { pollingInterval: loaded ? 0 : 4000 });
  const e = evidence.data;
  if (!e) {
    return (
      <div className="grid aspect-video place-items-center rounded-soft bg-video text-center text-label text-on-video/80">
        {evidence.isError
          ? "The clip is being prepared. It appears here when it is ready."
          : "Loading the evidence"}
      </div>
    );
  }
  const frames = e.keyframe_urls ?? [];
  return (
    <div className="space-y-2">
      {e.clip_url ? (
        <video
          controls
          muted
          playsInline
          src={e.clip_url}
          aria-label="The incident's clip"
          className="aspect-video w-full rounded-soft bg-video"
        />
      ) : (
        <div className="grid aspect-video place-items-center rounded-soft bg-video text-label text-on-video/80">
          No clip; keyframes only.
        </div>
      )}
      {frames.length > 0 && (
        <ul aria-label="Keyframes" className="grid grid-cols-3 gap-1.5">
          {frames.map((src, n) => (
            <li key={src}>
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
        {e.is_partial && " The clip is partial: the camera's buffer did not hold the whole event."}
      </p>
    </div>
  );
}
