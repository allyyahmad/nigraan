import { useState } from "react";

import { pakistanDateTime, useNow } from "@/app/time";
import { Select, StateBlock } from "@/design-system";
import { useCamerasQuery } from "@/domains/cameras/api";

import { useCoverageGapsQuery } from "./api";

/**
 * Coverage (FR-M02-04b; F4, scene 5): when cameras were not watching, for any
 * window, with the answer first. The question is asked while reviewing an
 * incident ("was the next camera dark when this happened?"), so the page says
 * whether, for how long, and whether it still is, before the list.
 */

const WINDOWS = [
  { value: "1", label: "The last hour", hours: 1 },
  { value: "24", label: "The last 24 hours", hours: 24 },
  { value: "168", label: "The last 7 days", hours: 168 },
  { value: "720", label: "The last 30 days", hours: 720 },
];

const CAUSE: Record<string, string> = {
  OFFLINE: "Offline",
  DEGRADED: "Degraded",
  DISABLED: "Taken out of service",
};

function startOf(hoursAgo: number): string {
  const at = new Date(Date.now() - hoursAgo * 3_600_000);
  at.setSeconds(0, 0);
  return at.toISOString();
}

function duration(seconds: number): string {
  const s = Math.round(seconds);
  if (s < 60) return `${s} s`;
  if (s < 3600) return `${Math.round(s / 60)} min`;
  if (s < 86_400) return `${(s / 3600).toFixed(1)} h`;
  return `${(s / 86_400).toFixed(1)} days`;
}

export function CoverageSection() {
  // The window's start is fixed when it is chosen, to the minute, so a render
  // does not ask for a new one.
  const [range, setRange] = useState(() => ({ hours: "24", since: startOf(24) }));
  const [camera, setCamera] = useState("");
  const cameras = useCamerasQuery();
  const now = useNow();
  const since = range.since;
  const answer = useCoverageGapsQuery(
    { since, ...(camera ? { camera_id: camera } : {}) },
    { pollingInterval: 60_000 },
  );
  const names = new Map((cameras.data ?? []).map((c) => [c.camera_id, c.name]));
  const a = answer.data;

  return (
    <section aria-labelledby="coverage" className="mt-10">
      <h2 id="coverage" className="text-title">
        Coverage
      </h2>
      <p className="mt-1 text-body text-ink-muted">When cameras were not watching.</p>
      <div className="mt-4 flex flex-wrap gap-3">
        <label className="space-y-1 text-label">
          <span className="block font-medium">When</span>
          <Select
            value={range.hours}
            onChange={(e) => setRange({ hours: e.target.value, since: startOf(Number(e.target.value)) })}
          >
            {WINDOWS.map((w) => (
              <option key={w.value} value={w.value}>
                {w.label}
              </option>
            ))}
          </Select>
        </label>
        <label className="space-y-1 text-label">
          <span className="block font-medium">Camera</span>
          <Select value={camera} onChange={(e) => setCamera(e.target.value)}>
            <option value="">Every camera</option>
            {(cameras.data ?? []).map((c) => (
              <option key={c.camera_id} value={c.camera_id}>
                {c.name}
              </option>
            ))}
          </Select>
        </label>
      </div>

      {!a ? (
        <div className="mt-6">
          <StateBlock
            state={answer.isError ? "error" : "loading"}
            title={answer.isError ? "Coverage could not be read" : "Reading coverage"}
          />
        </div>
      ) : (
        <>
          <p role="status" className="mt-6 text-body">
            {a.blind
              ? `Not watching for ${duration(a.blind_seconds)} in this window, across ${a.gaps.length} ${a.gaps.length === 1 ? "gap" : "gaps"}${a.ongoing ? `; ${a.ongoing} still open now` : ""}.`
              : "Watching throughout this window."}
          </p>
          {a.gaps.length > 0 && (
            <table className="mt-4 w-full text-left text-label">
              <thead className="border-b border-line-strong text-caption uppercase tracking-[0.08em] text-ink-muted">
                <tr>
                  <th className="py-2 pr-4 font-medium">Camera</th>
                  <th className="py-2 pr-4 font-medium">From</th>
                  <th className="py-2 pr-4 font-medium">Until</th>
                  <th className="py-2 pr-4 text-right font-medium">How long</th>
                  <th className="py-2 pr-4 font-medium">Why</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {a.gaps.map((g) => (
                  <tr key={g.gap_id}>
                    <td className="py-2 pr-4">{names.get(g.camera_id) ?? "A removed camera"}</td>
                    <td className="py-2 pr-4 tabular-nums">{pakistanDateTime(new Date(g.gap_start))}</td>
                    <td className="py-2 pr-4 tabular-nums">
                      {g.gap_end ? (
                        pakistanDateTime(new Date(g.gap_end))
                      ) : (
                        <span className="font-medium text-sev-high">Still not watching</span>
                      )}
                    </td>
                    {/* A gap that opens and closes in the same minute read as
                        nothing at all, from 15:50 until 15:50. */}
                    <td className="py-2 pr-4 text-right tabular-nums">
                      {duration(
                        ((g.gap_end ? Date.parse(g.gap_end) : now.getTime()) - Date.parse(g.gap_start)) /
                          1000,
                      )}
                    </td>
                    <td className="py-2 pr-4">{CAUSE[g.cause] ?? g.cause}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
    </section>
  );
}
