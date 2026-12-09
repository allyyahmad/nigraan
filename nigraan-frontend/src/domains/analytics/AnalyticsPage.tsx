import { ArrowDownRight, ArrowUpRight, Minus, Printer } from "lucide-react";
import { useState, type ReactNode } from "react";
import { MapContainer } from "react-leaflet";

import { pakistanDateTime } from "@/app/time";
import { Button, CLASS_LABEL, Select, StateBlock, cx } from "@/design-system";
import { useBriefingQuery } from "@/domains/assistant/api";
import { AssistantText } from "@/domains/assistant/AssistantText";
import { Basemap } from "@/domains/command/EstateMap";
import { humanDuration } from "@/domains/incidents/responseLog";
import { useAppSelector } from "@/store";

import {
  usePatrolQuery,
  useSummaryQuery,
  useTrendsQuery,
  useHeatmapQuery,
  type Patrol,
  type Summary,
  type Trends,
} from "./api";
import { Bars } from "./Bars";
import { HeatCircles } from "./HeatCircles";
import { ModelReviewTab } from "./ModelReviewTab";

/**
 * Analytics (F6; M09, M10): for the society manager, security command and the
 * administrator. *The estate*: the headline figures against the window before,
 * how fast the estate answered, what kinds of incident and when, where (the
 * heatmap and the busiest places, counts and recency with no risk score), the
 * shift briefing and a printable summary. *The AI*: what the estate records
 * about how detection is doing, and plainly what it cannot report until the
 * trained models are evaluated.
 */

const WINDOWS = [7, 30, 90] as const;
const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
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

function percent(value: number | null | undefined): string {
  return value === null || value === undefined ? "None yet" : `${Math.round(value * 100)}%`;
}

function duration(seconds: number | null | undefined): string {
  return seconds === null || seconds === undefined ? "None yet" : humanDuration(seconds);
}

function className(value: string): string {
  return (CLASS_LABEL as Record<string, string>)[value] ?? value;
}

export default function AnalyticsPage() {
  const [tab, setTab] = useState<"estate" | "ai">("estate");
  const [days, setDays] = useState<number>(30);
  const [crimeClass, setCrimeClass] = useState("");

  return (
    <div className="mx-auto w-full max-w-[1440px] px-8 py-6 font-ui">
      <div className="print:hidden">
        <header className="flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-headline">Analytics</h1>
            <p className="mt-1 text-body text-ink-muted">
              How much happened, how fast the estate answered, and how the AI is doing.
            </p>
          </div>
          <div className="flex items-end gap-3">
            <div
              role="tablist"
              aria-label="Analytics"
              className="inline-flex gap-1 rounded-soft bg-panel p-1 ring-1 ring-inset ring-line"
            >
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
                    "rounded-tight px-3.5 py-1.5 text-label transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus",
                    tab === id
                      ? "bg-raised font-semibold text-ink shadow-sm ring-1 ring-inset ring-line"
                      : "text-ink-muted hover:bg-raised/60 hover:text-ink",
                  )}
                >
                  {label}
                </button>
              ))}
            </div>
            <label className="text-label">
              <span className="sr-only">Over</span>
              <Select value={String(days)} onChange={(e) => setDays(Number(e.target.value))}>
                {WINDOWS.map((d) => (
                  <option key={d} value={d}>
                    The last {d} days
                  </option>
                ))}
              </Select>
            </label>
            {tab === "estate" && (
              <Button icon={<Printer aria-hidden className="size-4" />} onClick={() => window.print()}>
                Print summary
              </Button>
            )}
          </div>
        </header>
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
  const summary = useSummaryQuery({ days });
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
  const s = summary.currentData;

  return (
    <div className="space-y-6">
      {s ? (
        <Figures summary={s} />
      ) : (
        <StateBlock state={summary.isError ? "error" : "loading"} title="Counting" />
      )}

      {s && (
        <div className="grid gap-6 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
          <ResponseCard summary={s} />
          <ClassCard summary={s} />
        </div>
      )}

      <TrendsSection trends={trends.currentData} />

      <Card
        id="heatmap"
        title="Where"
        note={`${(heat.currentData?.total ?? 0).toLocaleString("en-GB")} verified incidents; larger circles, more of them.`}
        action={
          <label className="text-label">
            <span className="sr-only">Class</span>
            <Select value={crimeClass} onChange={(e) => onCrimeClass(e.target.value)}>
              <option value="">Every class</option>
              {CLASSES.map((c) => (
                <option key={c} value={c}>
                  {CLASS_LABEL[c]}
                </option>
              ))}
            </Select>
          </label>
        }
      >
        <div className="grid gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
          <div
            role="region"
            aria-label="Heatmap"
            className="h-96 overflow-hidden rounded-soft ring-1 ring-line"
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
          <PatrolLists patrol={patrol.currentData} />
        </div>
      </Card>

      <Card id="briefing" title="Start of shift" note="What happened overnight, for the shift handover.">
        {briefing.data ? (
          <AssistantText text={briefing.data.briefing} generation={briefing.data.generation} />
        ) : (
          <StateBlock state={briefing.isError ? "error" : "loading"} title="Reading the briefing" />
        )}
      </Card>
    </div>
  );
}

function Card({
  id,
  title,
  note,
  action,
  children,
}: {
  id: string;
  title: string;
  note?: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section aria-labelledby={id} className="rounded-soft bg-panel p-5 ring-1 ring-inset ring-line">
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id={id} className="text-title">
            {title}
          </h2>
          {note && <p className="mt-0.5 text-label text-ink-muted">{note}</p>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}

/** The headline figures, each against the window before it. */
function Figures({ summary }: { summary: Summary }) {
  const { current: c, previous: p, days } = summary;
  const tiles: {
    label: string;
    value: string;
    now: number | null | undefined;
    before: number | null | undefined;
    lowerIsBetter?: boolean;
    detail: string;
  }[] = [
    {
      label: "Incidents raised",
      value: c.raised.toLocaleString("en-GB"),
      now: c.raised,
      before: p.raised,
      detail: `${c.verified.toLocaleString("en-GB")} verified, ${c.dismissed.toLocaleString("en-GB")} dismissed`,
    },
    {
      label: "Median response",
      value: duration(c.response_seconds),
      now: c.response_seconds,
      before: p.response_seconds,
      lowerIsBetter: true,
      detail: "Detection to a guard on scene",
    },
    {
      label: "Median decision",
      value: duration(c.decision_seconds),
      now: c.decision_seconds,
      before: p.decision_seconds,
      lowerIsBetter: true,
      detail: "Detection to verified or dismissed",
    },
    {
      label: "Dismissed",
      value: percent(c.dismissal_rate),
      now: c.dismissal_rate,
      before: p.dismissal_rate,
      lowerIsBetter: true,
      detail: "Of the alerts an operator decided",
    },
    {
      label: "Real when checked",
      value: percent(c.real_share),
      now: c.real_share,
      before: p.real_share,
      detail: "Of the incidents a guard went to",
    },
  ];
  return (
    <section aria-label="Headline figures" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
      {tiles.map((t) => (
        <div key={t.label} className="rounded-soft bg-panel p-4 ring-1 ring-inset ring-line">
          <p className="text-label text-ink-muted">{t.label}</p>
          <p className="mt-1 text-display tabular-nums">{t.value}</p>
          <Change now={t.now} before={t.before} lowerIsBetter={t.lowerIsBetter} days={days} />
          <p className="mt-2 border-t border-line pt-2 text-caption text-ink-muted">{t.detail}</p>
        </div>
      ))}
    </section>
  );
}

/**
 * Up or down against the window before, in words as well as an arrow. Better
 * is in the action colour and worse in neutral ink: red and amber mean
 * severity on this console, and a slower week is not an incident.
 */
function Change({
  now,
  before,
  lowerIsBetter,
  days,
}: {
  now: number | null | undefined;
  before: number | null | undefined;
  lowerIsBetter?: boolean;
  days: number;
}) {
  if (now === null || now === undefined || before === null || before === undefined || before === 0) {
    return <p className="mt-1 text-caption text-ink-muted">No earlier {days} days to compare</p>;
  }
  const change = (now - before) / before;
  const flat = Math.abs(change) < 0.01;
  const better = lowerIsBetter ? change < 0 : change > 0;
  const Icon = flat ? Minus : change > 0 ? ArrowUpRight : ArrowDownRight;
  return (
    <p
      className={cx(
        "mt-1 flex items-center gap-1 text-caption",
        !flat && better ? "text-action" : "text-ink-muted",
      )}
    >
      <Icon aria-hidden className="size-3.5" />
      {flat
        ? "Same as"
        : `${Math.round(Math.abs(change) * 100)}% ${change > 0 ? "more than" : "less than"}`}{" "}
      the {days} days before
    </p>
  );
}

/** Where the minutes go, phase by phase, and the weekly median from detection to a guard on scene. */
function ResponseCard({ summary }: { summary: Summary }) {
  const c = summary.current;
  const phases = [
    { label: "Deciding", detail: "Detection to verified", seconds: c.decision_seconds },
    { label: "Dispatching", detail: "Verified to a guard sent", seconds: c.dispatch_seconds },
    { label: "Arriving", detail: "Guard sent to on scene", seconds: c.arrival_seconds },
  ];
  const known = phases.filter((p) => p.seconds !== null && p.seconds !== undefined);
  const sum = known.reduce((n, p) => n + (p.seconds ?? 0), 0);
  const weeks = summary.weekly.filter((w) => w.response_seconds !== null && w.response_seconds !== undefined);
  return (
    <Card id="response" title="Response times" note="Medians, from the record of every incident.">
      {sum > 0 && (
        <div aria-hidden className="flex h-3 overflow-hidden rounded-full bg-canvas">
          {phases.map((p, n) => (
            <span
              key={p.label}
              className={cx(n === 0 ? "bg-action" : n === 1 ? "bg-action/60" : "bg-action/30")}
              style={{ width: `${((p.seconds ?? 0) / sum) * 100}%` }}
            />
          ))}
        </div>
      )}
      <dl className="mt-4 grid grid-cols-3 gap-3">
        {phases.map((p, n) => (
          <div key={p.label}>
            <dt className="flex items-center gap-2 text-label">
              <span
                aria-hidden
                className={cx(
                  "size-2.5 rounded-full",
                  n === 0 ? "bg-action" : n === 1 ? "bg-action/60" : "bg-action/30",
                )}
              />
              {p.label}
            </dt>
            <dd className="mt-0.5 text-title tabular-nums">{duration(p.seconds)}</dd>
            <dd className="text-caption text-ink-muted">{p.detail}</dd>
          </div>
        ))}
      </dl>
      {weeks.length > 1 && (
        <div className="mt-6">
          <Bars
            label="Median response by week, detection to a guard on scene"
            height="h-32"
            showValues
            format={(v) => humanDuration(v)}
            items={weeks.map((w) => ({
              key: w.week,
              label: `${Number(w.week.slice(8))} ${MONTHS[Number(w.week.slice(5, 7)) - 1]}`,
              value: w.response_seconds ?? 0,
            }))}
          />
        </div>
      )}
    </Card>
  );
}

/** What kinds of incident, raised against verified. */
function ClassCard({ summary }: { summary: Summary }) {
  const rows = summary.by_class;
  const most = Math.max(1, ...rows.map((r) => r.raised));
  return (
    <Card id="classes" title="What kind" note="Raised by the cameras, and how many an operator verified.">
      {rows.length === 0 ? (
        <p className="text-label text-ink-muted">Nothing was raised in this window.</p>
      ) : (
        <ul className="space-y-3">
          {rows.map((r) => (
            <li key={r.crime_class}>
              <div className="flex items-baseline justify-between text-label">
                <span className="font-medium">{className(r.crime_class)}</span>
                <span className="tabular-nums text-ink-muted">
                  <span className="text-ink">{r.verified.toLocaleString("en-GB")}</span> verified of{" "}
                  {r.raised.toLocaleString("en-GB")}
                </span>
              </div>
              <div aria-hidden className="mt-1 h-2 overflow-hidden rounded-full bg-canvas">
                <div
                  className="relative h-full rounded-full bg-action/30"
                  style={{ width: `${(r.raised / most) * 100}%` }}
                >
                  <div
                    className="h-full rounded-full bg-action"
                    style={{ width: `${r.raised ? (r.verified / r.raised) * 100 : 0}%` }}
                  />
                </div>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function TrendsSection({ trends: t }: { trends?: Trends }) {
  if (!t) return <StateBlock state="loading" title="Counting" />;
  return (
    <Card
      id="trends"
      title="When"
      note={
        t.peak_hour !== null && t.peak_hour !== undefined
          ? `Verified incidents. Busiest hour ${hourRange(t.peak_hour)}; busiest day ${WEEKDAYS[t.peak_weekday ?? 0]}.`
          : "No verified incidents in this window."
      }
    >
      <div className="grid gap-8 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_minmax(0,1fr)]">
        <Bars
          label="By hour of day"
          peak={t.peak_hour !== null && t.peak_hour !== undefined ? String(t.peak_hour) : null}
          items={t.by_hour.map((v, h) => ({ key: String(h), label: String(h).padStart(2, "0"), value: v }))}
        />
        <Bars
          label="By day of the week"
          showValues
          peak={t.peak_weekday !== null && t.peak_weekday !== undefined ? String(t.peak_weekday) : null}
          items={t.by_weekday.map((v, d) => ({ key: String(d), label: WEEKDAYS[d], value: v }))}
        />
        <Bars
          label="By month, the last year"
          showValues
          items={t.by_month.map(([m, v]) => ({ key: m, label: MONTHS[Number(m.slice(5)) - 1], value: v }))}
        />
      </div>
    </Card>
  );
}

function PatrolLists({ patrol: p }: { patrol?: Patrol }) {
  if (!p) return <StateBlock state="loading" title="Counting" />;
  return (
    <div className="space-y-5">
      <div>
        <h3 className="text-label font-medium">Busiest places</h3>
        <p className="text-caption text-ink-muted">Counts and how recently, with no risk score.</p>
        <ol className="mt-2 divide-y divide-line text-label">
          {p.places.map((place, n) => (
            <li key={`${place.kind}-${place.name}`} className="flex items-center justify-between gap-3 py-2">
              <span className="flex items-center gap-2">
                <span className="grid size-5 place-items-center rounded-full bg-action/15 text-caption font-semibold text-action">
                  {n + 1}
                </span>
                {place.name} <span className="text-ink-muted">({place.kind})</span>
              </span>
              <span className="text-ink-muted">
                <span className="font-semibold tabular-nums text-ink">{place.count}</span>, last{" "}
                {ago(place.last_seen)}
              </span>
            </li>
          ))}
        </ol>
      </div>
      <div>
        <h3 className="text-label font-medium">Busiest three hours</h3>
        <ol className="mt-2 divide-y divide-line text-label">
          {p.hours.map((h) => (
            <li key={h.start_hour} className="flex justify-between py-2">
              <span>{hourRange(h.start_hour, 3)}</span>
              <span className="font-semibold tabular-nums">{h.count}</span>
            </li>
          ))}
        </ol>
      </div>
    </div>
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
