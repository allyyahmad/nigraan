import { pakistanDateTime } from "@/app/time";
import { CLASS_LABEL, StateBlock } from "@/design-system";
import { useCamerasQuery } from "@/domains/cameras/api";
import { useMissedReportsQuery } from "@/domains/missed/api";
import { useAppSelector } from "@/store";

import { useExportsQuery, useGatekeeperFunnelQuery, useModelReviewQuery } from "./api";
import { Bars } from "./Bars";

/**
 * How the AI is doing (F6, scenes 3 and 4; M10): first what cannot be shown
 * yet and why, with the rule every accuracy figure will be held to (FR-M10-05);
 * then what the estate does record: the gatekeeper funnel live (FR-M10-03),
 * the false-alarm rate from shadow mode against NFR-ACC-5's two a shift
 * (FR-M10-06), the alert rate per zone (FR-M10-12), the dismissal rate by day
 * flagged above 30 % (FR-M10-11), and for administrators the active-learning
 * exports (FR-M10-09).
 */

const STAGE: Record<string, string> = {
  FRAME_SKIP: "Frame skip",
  MOTION: "Motion",
  PERSON: "A person",
  CHAOS: "Chaotic movement",
  TIER1: "Tier-1",
  TIER2: "Tier-2",
};

const pct = (n: number) => `${(n * 100).toFixed(n < 0.01 ? 2 : 1)}%`;

export function ModelReviewTab({ days }: { days: number }) {
  const role = useAppSelector((s) => s.auth.user?.role);
  const review = useModelReviewQuery({ days });
  const funnel = useGatekeeperFunnelQuery({ hours: 24 }, { pollingInterval: 60_000 });
  const exports = useExportsQuery(undefined, { skip: role !== "ADMIN" });
  // Operators, command and administrators file and read them; a manager does not.
  const readsMissed = role === "SECURITY_COMMAND" || role === "ADMIN";
  const missed = useMissedReportsQuery({ limit: 10 }, { skip: !readsMissed });
  const cameras = useCamerasQuery(undefined, { skip: !readsMissed });
  const r = review.currentData;

  if (!r) return <StateBlock state={review.isError ? "error" : "loading"} title="Reading the record" />;
  const flagged = new Set(r.dismissals.filter((d) => d.flagged).map((d) => d.day));

  return (
    <div className="space-y-10">
      <section aria-labelledby="evaluation" className="rounded-soft bg-panel p-4 ring-1 ring-inset ring-line">
        <h2 id="evaluation" className="text-title">
          Accuracy
        </h2>
        <p className="mt-1 text-body">{r.evaluation}</p>
        <p className="mt-3 text-label text-ink-muted">
          Every accuracy figure will be held to this rule: <span className="text-ink">{r.event_rule}</span>
        </p>
      </section>

      <section aria-labelledby="funnel">
        <h2 id="funnel" className="text-title">
          The gatekeeper, the last 24 hours
        </h2>
        {funnel.data ? (
          <>
            <p className="text-label text-ink-muted">
              {funnel.data.frames_in.toLocaleString("en-GB")} frames in;{" "}
              {pct(funnel.data.reaching_tier1_ratio)} reached the classifier.
            </p>
            <ol aria-label="Each stage" className="mt-3 space-y-1.5">
              {funnel.data.stages.map((s) => (
                <li key={s.stage} className="grid grid-cols-[10rem_1fr_4rem] items-center gap-3 text-label">
                  <span>{STAGE[s.stage] ?? s.stage}</span>
                  <span className="h-2 rounded-full bg-line">
                    <span
                      className="block h-2 rounded-full bg-ink"
                      style={{ width: `${Math.max(1, s.pass_rate * 100)}%` }}
                    />
                  </span>
                  <span className="text-right font-data tabular-nums">{pct(s.pass_rate)}</span>
                </li>
              ))}
            </ol>
          </>
        ) : (
          <StateBlock state={funnel.isError ? "error" : "loading"} title="Reading the funnel" />
        )}
      </section>

      <section aria-labelledby="shadow">
        <h2 id="shadow" className="text-title">
          False alarms in shadow mode
        </h2>
        <p className="text-body">
          {r.shadow.per_camera_shift === null || r.shadow.per_camera_shift === undefined
            ? `Shadow mode has not run in the last ${days} days, so there is no false-alarm rate to report. It is switched on in AI settings.`
            : `${r.shadow.per_camera_shift} alerts per camera per 8-hour shift on normal footage (${r.shadow.alerts} over ${r.shadow.camera_hours} camera-hours), against a target of at most ${r.shadow.target_per_shift}.`}
        </p>
      </section>

      <section aria-labelledby="zones">
        <h2 id="zones" className="text-title">
          Alerts per zone
        </h2>
        {r.zones.length === 0 ? (
          <p className="text-body text-ink-muted">No zone raised an alert in this window.</p>
        ) : (
          <table className="mt-2 w-full text-left text-label">
            <thead className="border-b border-line-strong text-caption uppercase tracking-[0.08em] text-ink-muted">
              <tr>
                <th className="py-2 font-medium">Zone</th>
                <th className="py-2 text-right font-medium">Alerts</th>
                <th className="py-2 text-right font-medium">A day</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {r.zones.map((z) => (
                <tr key={z.zone}>
                  <td className="py-1.5">{z.zone}</td>
                  <td className="py-1.5 text-right font-data tabular-nums">{z.alerts}</td>
                  <td className="py-1.5 text-right font-data tabular-nums">{z.per_day}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <section aria-labelledby="dismissals">
        <h2 id="dismissals" className="text-title">
          Dismissals by day
        </h2>
        <p className="text-label text-ink-muted">
          The share of alerts operators dismissed: a stand-in for false positives. Days above 30% are marked.
        </p>
        <div className="mt-3">
          <Bars
            label="Dismissal rate by day"
            flagged={flagged}
            format={(n) => `${Math.round(n * 100)}%`}
            items={r.dismissals.map((d) => ({ key: d.day, label: d.day.slice(5), value: d.rate }))}
          />
        </div>
      </section>

      {readsMissed && missed.data && (
        <section aria-labelledby="missed">
          <h2 id="missed" className="text-title">
            Missed events reported
          </h2>
          <p className="text-label text-ink-muted">
            {missed.data.total.toLocaleString("en-GB")} reports of something the AI did not alert on, each a
            training example.
          </p>
          {(missed.data.items ?? []).length > 0 && (
            <ul className="mt-2 divide-y divide-line text-label">
              {(missed.data.items ?? []).map((m) => (
                <li key={m.missed_id} className="flex flex-wrap justify-between gap-2 py-1.5">
                  <span>
                    {CLASS_LABEL[m.crime_class]} at{" "}
                    {(cameras.data ?? []).find((c) => c.camera_id === m.camera_id)?.name ??
                      "a removed camera"}
                  </span>
                  <span className="text-ink-muted">
                    {pakistanDateTime(new Date(m.event_ts))} · {m.clip_url ? "clip kept" : "no clip"} ·{" "}
                    {m.exported ? "exported" : "not exported yet"}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      {role === "ADMIN" && (
        <section aria-labelledby="exports">
          <h2 id="exports" className="text-title">
            Active-learning exports
          </h2>
          {exports.data ? (
            <p className="text-body">
              {exports.data.exports.length === 0
                ? "No export has been written yet."
                : `${exports.data.exports.length} exports, the newest ${exports.data.newest}; ${exports.data.total_mb} MB, kept ${exports.data.keep_days} days. Sources: ${exports.data.sources.join(", ")}.`}
            </p>
          ) : (
            <StateBlock state={exports.isError ? "error" : "loading"} title="Reading the exports" />
          )}
        </section>
      )}
    </div>
  );
}
