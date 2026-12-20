import { ArrowRight, Radio, Users } from "lucide-react";
import { useState } from "react";

import { pakistanTime, useNow } from "@/app/time";
import { Button, StateBlock, cx } from "@/design-system";
import { refusal } from "@/store/refusal";
import type { Camera } from "@/types";

import {
  useLookoutQuery,
  useShareLookoutMutation,
  useStopLookoutMutation,
  useTrailCandidatesQuery,
  useTrailQuery,
  useTrailSuggestedQuery,
  type SuggestedSubject,
  type TrailStop,
} from "./api";
import { useDemoState } from "@/domains/operator/demo";

import { TrailMap } from "./TrailMap";

function clock(ts: string): string {
  return pakistanTime(new Date(ts)).slice(0, 8);
}

function duration(from: string, to: string): string {
  const seconds = Math.max(0, Math.round((new Date(to).getTime() - new Date(from).getTime()) / 1000));
  if (seconds < 60) return `${seconds}s`;
  const minutes = Math.floor(seconds / 60);
  return seconds % 60 ? `${minutes}m ${seconds % 60}s` : `${minutes}m`;
}

/** The cameras in visiting order, with repeats in a row collapsed. */
function route(stops: TrailStop[]): TrailStop[] {
  return stops.filter((stop, n) => n === 0 || stops[n - 1].camera_id !== stop.camera_id);
}

/**
 * How often the chosen person's trail, and the suggestions' previews, are
 * refreshed. The server keeps each route a minute, so asking more often only
 * returns the same answer.
 */
const TRAIL_REFRESH_MS = 60_000;

function ago(ts: string, now: number): string {
  const seconds = Math.max(0, Math.round((now - new Date(ts).getTime()) / 1000));
  if (seconds < 5) return "just now";
  if (seconds < 90) return `${seconds}s ago`;
  return `${Math.round(seconds / 60)} min ago`;
}

/** A suggested person's route in one line, from the server's preview. */
function preview(route: SuggestedSubject["route"], name: (id: string) => string, now: number): string | null {
  if (!route) return null;
  if (!route.moved || !route.last_camera_id || !route.last_seen) return "Only on this camera so far";
  return `Seen on ${route.cameras} cameras, last ${name(route.last_camera_id)} ${ago(route.last_seen, now)}`;
}

/**
 * Following a person of interest across cameras (F5, scene 1; FR-M04-04, -04a, -06).
 *
 * **The system suggests, the operator chooses (FR-M04-04a).** The people in
 * contact with others at the alert are shown first, each with where their route
 * has got to, which the server works out as soon as the tab opens; one click opens
 * the full route. Nothing is followed on the system's own say: the model cannot
 * tell an attacker from the person being attacked, and a trail of the wrong person
 * reads as confidently as the right one. Where exactly one person was in frame, they
 * are pre-selected, as the requirement allows. D68: a move to another camera is
 * claimed only on strong, repeated matches, and the tab says what it left out.
 */
export function TrailTab({ incidentId, cameras }: { incidentId: string; cameras: Camera[] }) {
  const candidates = useTrailCandidatesQuery(incidentId);
  const suggested = useTrailSuggestedQuery(incidentId, { pollingInterval: TRAIL_REFRESH_MS });
  // Several people can be followed at once: a robbery by two, a fight between a group.
  const [chosen, setChosen] = useState<string[]>([]);
  const lookout = useLookoutQuery(incidentId, { pollingInterval: TRAIL_REFRESH_MS });
  const [share, sharing] = useShareLookoutMutation();
  const [stop, stopping] = useStopLookoutMutation();
  const now = useNow().getTime();
  const suggestedList = suggested.data ?? [];
  const rank = new Map(suggestedList.map((s) => [s.sighting_id, s]));
  // The system's suggestions first, in its order; then everyone else in frame.
  const people = [...suggestedList, ...(candidates.data ?? []).filter((c) => !rank.has(c.sighting_id))];
  // The operator's picks; or, with exactly one person in frame, that person.
  const subjects = chosen.length ? chosen : people.length === 1 ? [people[0].sighting_id] : [];
  const name = (id: string) => cameras.find((c) => c.camera_id === id)?.name ?? "A removed camera";
  const toggle = (id: string) =>
    setChosen((now) => (now.includes(id) ? now.filter((x) => x !== id) : [...now, id]));
  const shared = lookout.data?.shared ? lookout.data.subject_sighting_ids : [];
  const sameAsShared = shared.length === subjects.length && subjects.every((s) => shared.includes(s));

  if (candidates.isLoading || suggested.isLoading)
    return <StateBlock state="loading" title="Looking for who was in frame" />;
  if (people.length === 0) {
    return (
      <p className="rounded-soft bg-panel px-4 py-3 text-body text-ink-muted ring-1 ring-inset ring-line">
        Nobody was recorded around this incident, so there is no one to follow. People are recorded where the
        person detector finds them, about once every two seconds.
      </p>
    );
  }

  return (
    <div className="space-y-6">
      <fieldset>
        <legend className="text-body font-semibold">1. Choose who to follow</legend>
        <p className="text-label text-ink-muted">
          {people.length === 1
            ? "Only one person was in frame, so they are selected."
            : suggestedList.length > 0
              ? "Suggested first: the people who were in contact with others when this alert was raised. They are persons of interest, not a finding of guilt, and the system cannot tell who started it. Choose one person or several."
              : "Nobody stood out from the others. Choose one person or several to follow."}
        </p>
        <div
          role="group"
          aria-label="Who to follow"
          className="mt-2 grid grid-cols-[repeat(auto-fill,minmax(6.5rem,1fr))] gap-2"
        >
          {people.map((p, n) => {
            const pick = rank.get(p.sighting_id);
            const route = pick ? preview(pick.route, name, now) : null;
            const on = subjects.includes(p.sighting_id);
            return (
              <button
                key={p.sighting_id}
                type="button"
                role="checkbox"
                aria-checked={on}
                onClick={() => toggle(p.sighting_id)}
                title={pick?.reason}
                className={cx(
                  "relative overflow-hidden rounded-soft text-left text-caption ring-inset transition-shadow focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus",
                  on
                    ? "ring-2 ring-action"
                    : pick
                      ? "ring-1 ring-action/50 hover:ring-2"
                      : "ring-1 ring-line hover:ring-line-strong",
                )}
              >
                {on && (
                  <span className="absolute right-1 top-1 rounded-tight bg-action px-1.5 text-caption font-semibold text-on-action">
                    {subjects.indexOf(p.sighting_id) + 1}
                  </span>
                )}
                {p.snapshot_url ? (
                  <img
                    src={p.snapshot_url}
                    alt={`Person ${n + 1}`}
                    // The whole person, head to feet: a standing person is ~1:2.5, and `object-cover` in a 3:4 box
                    // cut off the head and legs, leaving a torso nobody could recognise (seen with the acted footage).
                    className="aspect-[1/2] w-full bg-video object-contain"
                  />
                ) : (
                  <span className="grid aspect-[3/4] place-items-center bg-video text-on-video/80">
                    Person {n + 1}
                  </span>
                )}
                <span className="block space-y-0.5 px-2 py-1">
                  <span className={cx("block font-medium", pick && "text-action")}>
                    {pick ? `Suggested ${pick.rank}` : `Person ${n + 1}`}
                  </span>
                  <span className="block font-data tabular-nums text-ink-muted">{clock(p.ts)}</span>
                  {route && <span className="block text-ink-muted">{route}</span>}
                </span>
              </button>
            );
          })}
        </div>
      </fieldset>

      {subjects.length === 0 ? (
        <p className="rounded-soft bg-panel px-4 py-3 text-label text-ink-muted ring-1 ring-inset ring-line">
          Choose a person above to see where they went. You can choose more than one.
        </p>
      ) : (
        <div
          role="region"
          aria-label="Share with guards"
          className="flex flex-wrap items-center gap-3 rounded-soft bg-panel px-4 py-3 ring-1 ring-inset ring-line"
        >
          <Users aria-hidden className="size-5 shrink-0 text-ink-muted" />
          <p className="min-w-0 flex-1 text-label">
            {lookout.data?.shared ? (
              <>
                <span className="font-medium">
                  Shared with every guard on duty: {shared.length} person{shared.length === 1 ? "" : "s"}
                </span>
                <span className="text-ink-muted">
                  {" "}
                  · by {lookout.data.shared_by} at{" "}
                  {lookout.data.shared_at ? clock(lookout.data.shared_at) : ""}. Their app shows each picture
                  (face blurred) and where the person was last seen, until this incident is closed.
                </span>
              </>
            ) : (
              <span className="text-ink-muted">
                Guards near where they went may see them first. Share the{" "}
                {subjects.length === 1 ? "person" : `${subjects.length} people`} chosen with every guard on
                duty: picture with the face blurred, and where they were last seen.
              </span>
            )}
          </p>
          {(!lookout.data?.shared || !sameAsShared) && (
            <Button
              size="sm"
              variant="primary"
              icon={<Radio aria-hidden className="size-4" />}
              disabled={sharing.isLoading}
              onClick={() => void share({ id: incidentId, subjects })}
            >
              {lookout.data?.shared ? "Update what guards see" : "Share with all guards"}
            </Button>
          )}
          {lookout.data?.shared && (
            <Button
              size="sm"
              variant="quiet"
              disabled={stopping.isLoading}
              onClick={() => void stop(incidentId)}
            >
              Stop sharing
            </Button>
          )}
          {(sharing.isError || stopping.isError) && (
            // A refusal said, not swallowed: a closed incident, or a person not on this camera.
            <p role="alert" className="basis-full text-label text-sev-high">
              {sharing.isError
                ? refusal(sharing.error, "The guards could not be sent these people. Try again.")
                : refusal(stopping.error, "Sharing could not be stopped. Try again.")}
            </p>
          )}
        </div>
      )}

      {subjects.map((subject, n) => (
        <SubjectTrail
          key={subject}
          incidentId={incidentId}
          subject={subject}
          label={subjects.length > 1 ? `Person ${n + 1} of ${subjects.length}` : null}
          name={name}
          now={now}
          cameras={cameras}
        />
      ))}
    </div>
  );
}

/** Where one chosen person went: the route, the stops, and the possible sightings elsewhere. */
function SubjectTrail({
  incidentId,
  subject,
  label,
  name,
  now,
  cameras,
}: {
  incidentId: string;
  subject: string;
  label: string | null;
  name: (id: string) => string;
  now: number;
  cameras: Camera[];
}) {
  // DEMO ONLY: the scripted trail is cheap to read, so it follows the suspect every 5 s, not every minute.
  const demo = useDemoState();
  const trail = useTrailQuery({ incidentId, subject }, { pollingInterval: demo ? 5_000 : TRAIL_REFRESH_MS });
  if (!trail.data) return <StateBlock state="loading" title="Working out where they went" />;

  const stops = trail.data.stops ?? [];
  const visited = route(stops);
  const moved = visited.length > 1;
  // The latest stop by time, and whether it is on a different camera from the alert's.
  const last = stops.length
    ? stops.reduce((a, b) => (new Date(b.last_seen) > new Date(a.last_seen) ? b : a))
    : null;
  const subjectStop = stops.find((s) => s.has_subject);
  const movedOn = !!last && !!subjectStop && last.camera_id !== subjectStop.camera_id;
  const headingId = `trail-${subject}`;
  const possibleId = `possible-${subject}`;

  return (
    <section aria-labelledby={headingId} className="space-y-4 border-t border-line pt-4">
      <h3 id={headingId} className="text-body font-semibold">
        2. Where they went{label ? ` · ${label}` : ""}
      </h3>
      {last && (
        <div
          role="status"
          className={cx(
            "rounded-soft px-4 py-3 ring-2 ring-inset",
            movedOn ? "bg-panel ring-focus" : "bg-panel ring-line",
          )}
        >
          <p className="text-label text-ink-muted">Last known location</p>
          <p className="text-body font-semibold">
            {name(last.camera_id)}
            <span className="font-data font-normal tabular-nums text-ink-muted">
              {" "}
              · {clock(last.last_seen)} · {ago(last.last_seen, now)}
            </span>
          </p>
          <p className="text-label text-ink-muted">
            {movedOn
              ? "Moved to another camera since the alert. This updates by itself."
              : "Still on the camera that raised the alert. This updates by itself."}
          </p>
        </div>
      )}

      <div className="rounded-soft bg-panel px-4 py-3 ring-1 ring-inset ring-line">
        <p className="text-body font-medium">
          {moved
            ? `Moved through ${visited.length} cameras`
            : `Only seen on ${name(visited[0]?.camera_id ?? "")}: no confirmed move to another camera`}
        </p>
        <ol aria-label="Route" className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 text-label">
          {visited.map((stop, n) => (
            <li key={`${stop.camera_id}-${stop.first_seen}`} className="flex items-center gap-2">
              {n > 0 && <ArrowRight aria-hidden className="size-4 text-ink-muted" />}
              <span className="font-medium">{name(stop.camera_id)}</span>
              <span className="font-data tabular-nums text-ink-muted">{clock(stop.first_seen)}</span>
            </li>
          ))}
        </ol>
      </div>

      <TrailMap stops={visited} cameras={cameras} />

      <ol aria-label="Stops on the route" className="space-y-2">
        {stops.map((stop, n) => (
          <li key={`${stop.camera_id}-${stop.first_seen}`}>
            {subjectStop && !stop.has_subject && (n === 0 || stops[n - 1].has_subject) && (
              <p className="pb-1 text-caption font-semibold uppercase tracking-[0.08em] text-ink-muted">
                {new Date(stop.first_seen) < new Date(subjectStop.first_seen)
                  ? "Where they came from"
                  : "Where they went"}
              </p>
            )}
            {n > 0 && (
              <p className="py-1 pl-3 text-caption text-ink-muted">
                {duration(stops[n - 1].last_seen, stop.first_seen)} with no sighting
                {stops[n - 1].camera_id !== stop.camera_id && `, then ${name(stop.camera_id)}`}
              </p>
            )}
            <div
              className={cx(
                "flex gap-3 rounded-soft p-2 ring-1 ring-inset",
                stop.has_subject ? "ring-focus" : "ring-line",
              )}
            >
              {stop.snapshot_url ? (
                <img
                  src={stop.snapshot_url}
                  alt={`The match on ${name(stop.camera_id)}`}
                  className="aspect-[1/2] w-16 shrink-0 rounded-tight bg-video object-contain"
                />
              ) : (
                <span aria-hidden className="aspect-[3/4] w-16 shrink-0 rounded-tight bg-video" />
              )}
              <div className="min-w-0 text-label">
                <p className="font-medium">
                  {name(stop.camera_id)}
                  {stop.has_subject && <span className="text-ink-muted"> · the person being followed</span>}
                </p>
                <p className="font-data tabular-nums">
                  {clock(stop.first_seen)}
                  {stop.last_seen !== stop.first_seen &&
                    ` to ${clock(stop.last_seen)} (${duration(stop.first_seen, stop.last_seen)})`}
                </p>
                <p className="text-ink-muted">
                  Seen {stop.sightings} time{stop.sightings === 1 ? "" : "s"}
                  {stop.best_score != null && `, best match ${stop.best_score.toFixed(2)}`}
                </p>
              </div>
            </div>
          </li>
        ))}
      </ol>

      <section aria-labelledby={possibleId} className="space-y-2">
        <h3 id={possibleId} className="text-body font-semibold">
          3. Possibly seen on other cameras
        </h3>
        <p className="text-label text-ink-muted">
          Not confirmed. These look like the person being followed, and passed a second check by a stronger
          model. Compare the pictures yourself before acting on them.
        </p>
        {trail.data.possible.length === 0 ? (
          <p className="rounded-soft bg-panel px-3 py-2 text-label ring-1 ring-inset ring-line">
            No likely look-alikes on other cameras
            {trail.data.possible_ruled_out > 0 &&
              ` (${trail.data.possible_ruled_out} weaker one${trail.data.possible_ruled_out === 1 ? " was" : "s were"} ruled out by the second check)`}
            .
          </p>
        ) : (
          <ul aria-label="Possible sightings" className="grid gap-2 sm:grid-cols-2">
            {trail.data.possible.map((p) => (
              <li
                key={`${p.camera_id}-${p.first_seen}`}
                className="flex gap-3 rounded-soft p-2 ring-1 ring-inset ring-line"
              >
                {p.snapshot_url ? (
                  <img
                    src={p.snapshot_url}
                    alt={`A possible match on ${name(p.camera_id)}`}
                    className="aspect-[1/2] w-16 shrink-0 rounded-tight bg-video object-contain"
                  />
                ) : (
                  <span aria-hidden className="aspect-[3/4] w-16 shrink-0 rounded-tight bg-video" />
                )}
                <div className="min-w-0 text-label">
                  <p className="font-medium">{name(p.camera_id)}</p>
                  <p className="font-data tabular-nums">
                    {clock(p.first_seen)}
                    {p.last_seen !== p.first_seen && ` to ${clock(p.last_seen)}`}
                  </p>
                  <p className="text-ink-muted">
                    {p.check_score != null
                      ? `Second check ${p.check_score.toFixed(2)}, first ${p.quick_score.toFixed(2)}`
                      : `Match ${p.quick_score.toFixed(2)}, not re-checked`}
                  </p>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {trail.data.weak_links_hidden > 0 && (
        <p className="text-label text-ink-muted">
          {trail.data.weak_links_hidden} weaker look-alike match
          {trail.data.weak_links_hidden === 1 ? " was" : "es were"} left out: too weak to say this person was
          there.
        </p>
      )}

      <details className="rounded-soft bg-panel px-4 py-3 text-label ring-1 ring-inset ring-line">
        <summary className="cursor-pointer font-medium">How this works, and how far to trust it</summary>
        <ul className="mt-2 list-disc space-y-1 pl-4 text-ink-muted">
          <li>
            About every two seconds, each person a camera sees is turned into an appearance fingerprint from
            their clothing and build. Heads are removed first, and faces are never used.
          </li>
          <li>
            The fingerprint of the person being followed is compared with everyone seen on every camera over
            the last {trail.data.window_minutes} minutes.
          </li>
          <li>
            A stop on the route, on this camera or another, must score at least{" "}
            {trail.data.cross_camera_threshold.toFixed(2)} more than once within half a minute. A move to
            another camera also cannot overlap the time they were still on this one.
          </li>
          <li>
            This matches appearance, not identity: two people dressed alike can match, and a person can be
            missed. Check each stop&apos;s picture yourself before relying on it.
          </li>
          <li>A gap means no camera recognised them then. It does not mean they stood still.</li>
          <li>
            &quot;Possibly seen&quot; lists look-alikes on other cameras that the live model could not
            confirm. Each is re-checked by a stronger model that is too slow to run on every person, and shown
            only if it scores at least {trail.data.verify_threshold.toFixed(2)}. On the test footage this kept
            1 of 93 look-alikes on cameras that share no footage.
          </li>
        </ul>
      </details>
    </section>
  );
}
