import { Printer } from "lucide-react";
import { useState } from "react";
import { MapContainer } from "react-leaflet";

import { PAGE } from "@/app/shell/screens";
import { pakistanDateTime } from "@/app/time";
import { Button, CLASS_LABEL, Select, StateBlock, cx } from "@/design-system";
import { useBriefingQuery } from "@/domains/assistant/api";
import { AssistantText } from "@/domains/assistant/AssistantText";
import { Basemap } from "@/domains/command/EstateMap";
import { useAppSelector } from "@/store";

import { usePatrolQuery, useTrendsQuery, useHeatmapQuery, type Patrol, type Trends } from "./api";
import { Bars } from "./Bars";
import { HeatCircles } from "./HeatCircles";
import { ModelReviewTab } from "./ModelReviewTab";

/**
 * The review (F6; M09, M10): for the society manager, security command and the
 * administrator. *The estate*: the shift briefing, where verified incidents
 * happen (the heatmap), when (trends with their peaks), where and when to
 * patrol (counts and recency, no risk score), and a printable summary. *The
 * AI*: what the estate records about how detection is doing, and plainly
 * what it cannot report until the trained models are evaluated.
 */

const WINDOWS = [7, 30, 90] as const;
const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const CLASSES = ["Fighting", "Assault", "Robbery", "Shooting", "Intrusion"] as const;

function hourRange(h: number, span = 1): string {
  const two = (n: number) => String(n % 24).padStart(2, "0");
  return `${two(h)}:00 to ${two(h + span)}:00`;
}

function ago(iso: string): string {
  const hours = (Date.now() - Date.parse(iso)) / 3_600_000;
  if (hours < 1) return "within the hour";
  if (hours < 48) return `${Math.round(hours)} h ago`;
  return `${Math.round(hours / 24)} days ago`;
}

export default function AnalyticsPage() {
  const [tab, setTab] = useState<"estate" | "ai">("estate");
  const [days, setDays] = useState<number>(30);
  const [crimeClass, setCrimeClass] = useState("");

  return (
    <div className={cx(PAGE, "py-8 font-ui")}>
      <div className="print:hidden">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-headline">Review</h1>
            <p className="mt-1 text-body text-ink-muted">Looking back over weeks, and how the AI is doing.</p>
          </div>
          <label className="space-y-1 text-label">
            <span className="block font-medium">Over</span>
            <Select value={String(days)} onChange={(e) => setDays(Number(e.target.value))}>
              {WINDOWS.map((d) => (
                <option key={d} value={d}>
                  The last {d} days
                </option>
              ))}
            </Select>
          </label>
        </header>
        <div role="tablist" aria-label="Review" className="mt-6 flex gap-1 border-b border-line">
          {(
            [
              ["estate", "The estate"],
              ["ai", "The AI"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={tab === id}
              onClick={() => setTab(id)}
              className={cx(
                "-mb-px border-b-2 px-3 py-2 text-label focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus",
                tab === id
                  ? "border-ink font-medium text-ink"
                  : "border-transparent text-ink-muted hover:text-ink",
              )}
            >
              {label}
            </button>
          ))}
        </div>
        <div role="tabpanel" className="mt-6">
          {tab === "estate" ? (
            <EstateTab days={days} crimeClass={crimeClass} onCrimeClass={setCrimeClass} />
          ) : (
            <ModelReviewTab days={days} />
          )}
        </div>
      </div>
      <PrintSummary days={days} />
    </div>
  );
}

function EstateTab({
  days,
  crimeClass,
  onCrimeClass,
}: {
  days: number;
  crimeClass: string;
  onCrimeClass: (c: string) => void;
}) {
  const role = useAppSelector((s) => s.auth.user?.role);
  const briefing = useBriefingQuery(undefined, { skip: role === undefined });
  const heat = useHeatmapQuery({ days, ...(crimeClass ? { crime_class: crimeClass } : {}) });
  const trends = useTrendsQuery({ days });
  const patrol = usePatrolQuery({ days });
  // `currentData`, not `data`: `data` keeps the previous window's answer while
  // the new one loads, and a summary headed "90 days" printed 30 days' counts.
  const points = heat.currentData?.points ?? [];
  const centre: [number, number] = points.length
    ? [
        points.reduce((n, p) => n + p.lat, 0) / points.length,
        points.reduce((n, p) => n + p.lng, 0) / points.length,
      ]
    : [33.6844, 73.0479];

  return (
    <div className="space-y-10">
      <section aria-labelledby="briefing">
        <h2 id="briefing" className="text-title">
          Start of shift
        </h2>
        {briefing.data ? (
          <div className="mt-2">
            <AssistantText text={briefing.data.briefing} generation={briefing.data.generation} />
          </div>
        ) : (
          <StateBlock state={briefing.isError ? "error" : "loading"} title="Reading the briefing" />
        )}
      </section>

      <section aria-labelledby="heatmap">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 id="heatmap" className="text-title">
              Where
            </h2>
            <p className="text-label text-ink-muted">
              {(heat.currentData?.total ?? 0).toLocaleString("en-GB")} verified incidents; larger circles,
              more of them.
            </p>
          </div>
          <label className="space-y-1 text-label">
            <span className="block font-medium">Class</span>
            <Select value={crimeClass} onChange={(e) => onCrimeClass(e.target.value)}>
              <option value="">Every class</option>
              {CLASSES.map((c) => (
                <option key={c} value={c}>
                  {CLASS_LABEL[c]}
                </option>
              ))}
            </Select>
          </label>
        </div>
        <div
          role="region"
          aria-label="Heatmap"
          className="mt-3 h-80 overflow-hidden rounded-soft ring-1 ring-line"
        >
          <MapContainer
            center={centre}
            zoom={16}
            maxZoom={19}
            minZoom={13}
            className="h-full w-full bg-panel"
          >
            <Basemap />
            <HeatCircles points={points} />
          </MapContainer>
        </div>
      </section>

      <TrendsSection trends={trends.currentData} />
      <PatrolSection patrol={patrol.currentData} />

      <Button icon={<Printer aria-hidden className="size-4" />} onClick={() => window.print()}>
        Print summary
      </Button>
    </div>
  );
}

function TrendsSection({ trends: t }: { trends?: Trends }) {
  if (!t) return <StateBlock state="loading" title="Counting" />;
  return (
    <section aria-labelledby="trends" className="space-y-6">
      <div>
        <h2 id="trends" className="text-title">
          When
        </h2>
        <p className="text-label text-ink-muted">
          {t.peak_hour !== null && t.peak_hour !== undefined
            ? `Busiest hour: ${hourRange(t.peak_hour)}. Busiest day: ${WEEKDAYS[t.peak_weekday ?? 0]}.`
            : "No verified incidents in this window."}
        </p>
      </div>
      <Bars
        label="By hour of day"
        peak={t.peak_hour !== null && t.peak_hour !== undefined ? String(t.peak_hour) : null}
        items={t.by_hour.map((v, h) => ({ key: String(h), label: String(h).padStart(2, "0"), value: v }))}
      />
      <div className="grid gap-8 sm:grid-cols-2">
        <Bars
          label="By day of the week"
          peak={t.peak_weekday !== null && t.peak_weekday !== undefined ? String(t.peak_weekday) : null}
          items={t.by_weekday.map((v, d) => ({ key: String(d), label: WEEKDAYS[d], value: v }))}
        />
        <Bars
          label="By month, the last year"
          items={t.by_month.map(([m, v]) => ({ key: m, label: m.slice(2), value: v }))}
        />
      </div>
    </section>
  );
}

function PatrolSection({ patrol: p }: { patrol?: Patrol }) {
  if (!p) return null;
  return (
    <section aria-labelledby="patrol">
      <h2 id="patrol" className="text-title">
        Patrol planning
      </h2>
      <p className="text-label text-ink-muted">From counts and how recently, with no risk score.</p>
      <div className="mt-3 grid gap-6 sm:grid-cols-2">
        <div>
          <h3 className="text-label font-medium">Busiest three hours</h3>
          <ol className="mt-1 divide-y divide-line text-label">
            {p.hours.map((h) => (
              <li key={h.start_hour} className="flex justify-between py-1.5">
                <span>{hourRange(h.start_hour, 3)}</span>
                <span className="font-data tabular-nums">{h.count}</span>
              </li>
            ))}
          </ol>
        </div>
        <div>
          <h3 className="text-label font-medium">Busiest places</h3>
          <ol className="mt-1 divide-y divide-line text-label">
            {p.places.map((place) => (
              <li key={`${place.kind}-${place.name}`} className="flex justify-between gap-3 py-1.5">
                <span>
                  {place.name} <span className="text-ink-muted">({place.kind})</span>
                </span>
                <span className="text-ink-muted">
                  <span className="font-data tabular-nums text-ink">{place.count}</span>, last{" "}
                  {ago(place.last_seen)}
                </span>
              </li>
            ))}
          </ol>
        </div>
      </div>
    </section>
  );
}

/** The summary on paper (FR-M09-04), through the same print the incident report uses. */
function PrintSummary({ days }: { days: number }) {
  const heat = useHeatmapQuery({ days });
  const trends = useTrendsQuery({ days });
  const patrol = usePatrolQuery({ days });
  const t = trends.currentData;
  return (
    <article data-theme="light" className="hidden bg-raised text-ink print:block">
      <header className="flex items-baseline justify-between border-b-2 border-ink pb-2">
        <h1 className="text-[20pt] font-semibold">Estate summary</h1>
        <p className="text-[9pt]">
          The last {days} days, printed {pakistanDateTime(new Date())}
        </p>
      </header>
      <h2 className="mt-5 text-[12pt] font-semibold">Where</h2>
      <table className="mt-1 w-full text-[10pt]">
        <tbody>
          {(heat.currentData?.points ?? []).map((p) => (
            <tr key={p.camera_id} className="border-b border-line">
              <td className="py-0.5">{p.name}</td>
              <td className="py-0.5 text-right font-data">{p.count}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {t && (
        <>
          <h2 className="mt-5 text-[12pt] font-semibold">When</h2>
          <p className="text-[10pt]">
            {t.total.toLocaleString("en-GB")} verified incidents.
            {t.peak_hour !== null && t.peak_hour !== undefined
              ? ` Busiest hour ${hourRange(t.peak_hour)}; busiest day ${WEEKDAYS[t.peak_weekday ?? 0]}.`
              : ""}
          </p>
        </>
      )}
      {patrol.currentData && (
        <>
          <h2 className="mt-5 text-[12pt] font-semibold">Patrol planning</h2>
          <p className="text-[10pt]">
            Busiest three hours:{" "}
            {patrol.currentData.hours.map((h) => hourRange(h.start_hour, 3)).join("; ") || "none"}.
          </p>
          <p className="text-[10pt]">
            Busiest places:{" "}
            {patrol.currentData.places.map((p) => `${p.name} (${p.count})`).join(", ") || "none"}.
          </p>
        </>
      )}
    </article>
  );
}
