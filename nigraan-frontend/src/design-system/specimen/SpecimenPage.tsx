/**
 * The F0 specimen (docs/FRONTEND_PLAN.md §6, 6.0a).
 *
 * Every component here is the real design-system primitive F1 onwards builds
 * with, rendered on the real API shapes — this page is how the design is
 * signed off by looking at it rather than by reading hex codes. Contrast
 * ratios are computed from tokens.css itself, per theme, not typed in.
 *
 * Development builds only: `App.tsx` registers `/design` behind
 * `import.meta.env.DEV`.
 */

import { Check, Moon, Siren, Sun, Volume2, X } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

import { Banner } from "../components/Banner";
import { Button } from "../components/Button";
import { CameraHealthBadge } from "../components/CameraHealthBadge";
import { CameraTile } from "../components/CameraTile";
import { CriticalAlertDialog } from "../components/CriticalAlertDialog";
import { IncidentRow } from "../components/IncidentRow";
import { AttentionCount } from "../components/AttentionCount";
import { Kbd } from "../components/Kbd";
import { SeverityBadge } from "../components/SeverityBadge";
import { StateBlock } from "../components/StateBlock";
import { contrast, toHex } from "../contrast";
import { cx } from "../cx";
import { CLASS_LABEL, INCIDENT_FLAGS } from "../incident-format";
import { PRIORITIES, SEVERITY } from "../severity";
import { playCue, type Cue } from "../sound";
import { themeTokens, type Theme } from "../tokens";
import { CAMERAS, INCIDENTS, NOW, ZONES } from "./fixtures";

const TOKENS = [
  { name: "canvas", role: "page background", surface: true },
  { name: "panel", role: "panels", surface: true },
  { name: "raised", role: "raised, hover", surface: true },
  { name: "line", role: "decorative dividers", surface: true },
  { name: "line-strong", role: "control borders (≥ 3:1)", min: 3 },
  { name: "ink", role: "body text", min: 4.5 },
  { name: "ink-muted", role: "secondary text", min: 4.5 },
  { name: "action", role: "the next step: main buttons, what is chosen", min: 4.5 },
  { name: "focus", role: "focus ring (the action hue)", min: 3 },
  { name: "sev-critical", role: "CRITICAL only", min: 4.5 },
  { name: "sev-high", role: "HIGH", min: 4.5 },
  { name: "sev-medium", role: "MEDIUM", min: 4.5 },
  { name: "sev-low", role: "LOW, kept quiet", min: 4.5 },
  { name: "cam-healthy", role: "camera health only", min: 4.5 },
  { name: "cam-degraded", role: "degraded camera", min: 4.5 },
  { name: "cam-offline", role: "offline camera, never red", min: 4.5 },
] as const;

const SURFACES = ["canvas", "panel", "raised"] as const;

const ROLES = [
  { role: "display", spec: "32 / 40 · 600", sample: "03:14" },
  { role: "headline", spec: "24 / 32 · 600", sample: "Shooting at Main gate entry" },
  { role: "title", spec: "20 / 28 · 600", sample: "Alert queue" },
  { role: "body-lg", spec: "16 / 24", sample: "Auto-verified and dispatched to the nearest guard on duty." },
  {
    role: "body",
    spec: "14 / 20",
    sample: "Intrusion on the north wall perimeter, confirmed by the classifier.",
  },
  { role: "label", spec: "13 / 18", sample: "Camera · Zone · Detected · Source" },
  { role: "caption", spec: "12 / 16", sample: "Last frame 03:14:29 PKT" },
] as const;

const ROLE_CLASS: Record<(typeof ROLES)[number]["role"], string> = {
  display: "text-display",
  headline: "text-headline",
  title: "text-title",
  "body-lg": "text-body-lg",
  body: "text-body",
  label: "text-label",
  caption: "text-caption",
};

/** Requirement IDs such as FR-M07-05 never break at their hyphens. */
function keepIds(text: string): ReactNode[] {
  return text.split(/((?:FR|NFR)-[A-Z0-9-]*[A-Z0-9])/).map((part, i) =>
    i % 2 ? (
      <span key={i} className="whitespace-nowrap">
        {part}
      </span>
    ) : (
      part
    ),
  );
}

function Section({
  id,
  title,
  why,
  children,
}: {
  id: string;
  title: string;
  why: string;
  children: ReactNode;
}) {
  return (
    <section id={id} aria-labelledby={`${id}-h`} className="scroll-mt-16 border-t border-line py-10">
      <div className="mb-6 max-w-3xl space-y-1">
        <h2 id={`${id}-h`} className="text-title text-ink">
          {title}
        </h2>
        <p className="text-pretty text-label text-ink-muted">{keepIds(why)}</p>
      </div>
      {children}
    </section>
  );
}

export default function SpecimenPage() {
  const [theme, setTheme] = useState<Theme>("dark");
  const [root, setRoot] = useState<HTMLDivElement | null>(null);
  // Read from tokens.css itself, with the same parser CI uses — the page and
  // the build cannot disagree about what the palette is.
  const values = useMemo(() => themeTokens(theme), [theme]);

  const [criticalOpen, setCriticalOpen] = useState(false);
  const [highVisible, setHighVisible] = useState(false);
  const [lastAction, setLastAction] = useState("No action yet.");
  const [noAudio, setNoAudio] = useState(false);

  const queue = useMemo(
    () =>
      [...INCIDENTS].sort(
        (a, b) =>
          SEVERITY[b.priority].rank - SEVERITY[a.priority].rank ||
          new Date(b.detection_time).getTime() - new Date(a.detection_time).getTime(),
      ),
    [],
  );
  const [selected, setSelected] = useState(0);
  const rowRefs = useRef<(HTMLDivElement | null)[]>([]);

  const sound = useCallback((c: Cue, loop = false) => {
    const stop = playCue(c, { loop });
    if (!stop) setNoAudio(true);
    return stop;
  }, []);

  // The CRITICAL siren runs until the dialog is acknowledged or recalled.
  const siren = useRef<(() => void) | null>(null);
  const silence = useCallback(() => {
    siren.current?.();
    siren.current = null;
  }, []);
  useEffect(() => silence, [silence]);

  const act = useCallback(
    (verb: "Verified" | "Dismissed") => {
      const i = queue[selected];
      setLastAction(
        `${verb} ${CLASS_LABEL[i.crime_class]} at ${CAMERAS[i.camera_id]}. Specimen only, nothing was sent.`,
      );
    },
    [queue, selected],
  );

  const onQueueKey = (e: KeyboardEvent<HTMLDivElement>) => {
    const move = e.key === "ArrowDown" || e.key === "j" ? 1 : e.key === "ArrowUp" || e.key === "k" ? -1 : 0;
    if (move) {
      e.preventDefault();
      const next = Math.min(queue.length - 1, Math.max(0, selected + move));
      setSelected(next);
      rowRefs.current[next]?.querySelector<HTMLElement>("[role=option]")?.focus();
    } else if (e.key === "v") act("Verified");
    else if (e.key === "d") act("Dismissed");
  };

  return (
    <div ref={setRoot} data-theme={theme} className="min-h-screen bg-canvas font-ui text-ink antialiased">
      <header className="sticky top-0 z-40 border-b border-line bg-canvas">
        <div className="mx-auto flex h-12 max-w-[1440px] items-center gap-6 px-6">
          <span className="text-label font-semibold tracking-[0.08em] text-ink">NIGRAAN</span>
          <span className="text-label text-ink-muted">Design system · specimen 0.1 · F0</span>
          <nav aria-label="Specimen sections" className="hidden items-center gap-4 lg:flex">
            {["colour", "type", "severity", "queue", "cameras", "alerts", "controls", "states"].map((s) => (
              <a
                key={s}
                href={`#${s}`}
                className="text-label capitalize text-ink-muted hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
              >
                {s}
              </a>
            ))}
          </nav>
          <div
            role="group"
            aria-label="Theme"
            className="ml-auto flex rounded-soft bg-panel p-0.5 ring-1 ring-inset ring-line"
          >
            {(["dark", "light"] as const).map((t) => (
              <button
                key={t}
                type="button"
                aria-pressed={theme === t}
                onClick={() => setTheme(t)}
                className={cx(
                  "inline-flex h-7 items-center gap-1.5 rounded-tight px-2.5 text-label capitalize",
                  "focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus",
                  theme === t
                    ? "bg-raised text-ink ring-1 ring-inset ring-line-strong"
                    : "text-ink-muted hover:text-ink",
                )}
              >
                {t === "dark" ? (
                  <Moon aria-hidden className="size-3.5" />
                ) : (
                  <Sun aria-hidden className="size-3.5" />
                )}
                {t}
              </button>
            ))}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[1440px] px-6 pb-24">
        <div className="max-w-3xl space-y-2 py-10">
          <h1 className="text-display text-ink">Nigraan design system</h1>
          <p className="text-pretty text-body-lg text-ink-muted">
            Colour, type, sound and components for every Nigraan screen, shown on real incident data. Contrast
            ratios are measured from the live stylesheet and update when you switch theme. Minimum viewport
            1280 × 720 <span className="whitespace-nowrap">(NFR-POR-2)</span>.
          </p>
        </div>

        <Section
          id="colour"
          title="Colour"
          why="Colour is information. The chrome is neutral; hue is reserved for severity, camera health and the next step, in steel blue. Red belongs to CRITICAL alone."
        >
          <div className="grid grid-cols-[repeat(auto-fill,minmax(220px,1fr))] gap-3">
            {TOKENS.map((t) => {
              const v = values[t.name];
              const ink = values.ink;
              const ratios = v
                ? "surface" in t
                  ? [{ on: "ink on it", r: ink ? contrast(ink, v) : 0, min: 4.5 }]
                  : SURFACES.map((s) => ({ on: s, r: values[s] ? contrast(v, values[s]) : 0, min: t.min }))
                : [];
              return (
                <div
                  key={t.name}
                  className="overflow-hidden rounded-soft bg-panel ring-1 ring-inset ring-line"
                >
                  <div
                    className="h-12 ring-1 ring-inset ring-line"
                    style={{ backgroundColor: v ? toHex(v) : undefined }}
                  />
                  <div className="space-y-1 p-3">
                    <div className="flex items-baseline justify-between gap-2">
                      <span className="text-label font-medium text-ink">{t.name}</span>
                      <span className="font-data text-caption text-ink-muted">
                        {v ? toHex(v) : "missing"}
                      </span>
                    </div>
                    <p className="text-caption text-ink-muted">{t.role}</p>
                    <ul className="space-y-0.5 pt-1">
                      {ratios.map(({ on, r, min }) => (
                        <li key={on} className="flex justify-between text-caption tabular-nums">
                          <span className="text-ink-muted">{on}</span>
                          <span className={r >= min ? "text-ink" : "text-sev-critical"}>
                            {r.toFixed(2)}:1 {r >= min ? "✓" : `✗ < ${min}`}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              );
            })}
          </div>
        </Section>

        <Section
          id="type"
          title="Type"
          why="Atkinson Hyperlegible Next for the interface, drawn by the Braille Institute so no two characters can be mistaken for each other. Its mono companion only for IDs and coordinates. Noto Nastaliq Urdu for prose, Noto Sans Arabic for short labels. All self-hosted."
        >
          <div className="grid gap-8 xl:grid-cols-[1.4fr_1fr]">
            <div className="divide-y divide-line rounded-soft bg-panel ring-1 ring-inset ring-line">
              {ROLES.map((r) => (
                <div key={r.role} className="grid grid-cols-[110px_110px_1fr] items-baseline gap-4 px-4 py-3">
                  <span className="text-caption text-ink-muted">{r.role}</span>
                  <span className="text-caption tabular-nums text-ink-muted">{r.spec}</span>
                  <span className={cx(ROLE_CLASS[r.role], "text-ink")}>{r.sample}</span>
                </div>
              ))}
            </div>

            <div className="space-y-4">
              <div className="rounded-soft bg-panel p-4 ring-1 ring-inset ring-line">
                <p className="mb-2 text-caption text-ink-muted">Characters an operator must never confuse</p>
                <p className="text-headline text-ink">Il1 O0 rn m 5S 8B</p>
                <p className="mt-1 text-body text-ink">cam-01 · cam-0l · Gate 10 · Gate IO</p>
              </div>
              <div className="rounded-soft bg-panel p-4 ring-1 ring-inset ring-line">
                <p className="mb-2 text-caption text-ink-muted">
                  Mono, for machine data only: IDs, coordinates, the video timestamp
                </p>
                <div className="grid grid-cols-2 gap-x-6 gap-y-0.5 font-data text-label text-ink">
                  <span>9f2c41d0-0001-4a1b</span>
                  <span>33.68440, 73.04790</span>
                  <span>cam-01</span>
                  <span>03:14:29</span>
                </div>
                <p className="mb-2 mt-4 text-caption text-ink-muted">
                  Everything else in the interface face, with tabular figures so times line up
                </p>
                <div className="w-24 space-y-0.5 text-right text-label font-medium tabular-nums text-ink">
                  <div>38s</div>
                  <div>3m 25s</div>
                  <div>12m 30s</div>
                  <div>1h 05m</div>
                </div>
              </div>
            </div>
          </div>

          <div className="mt-8 grid gap-4 xl:grid-cols-2">
            <div className="rounded-soft bg-panel p-5 ring-1 ring-inset ring-line" lang="ur">
              <p className="mb-3 text-caption text-ink-muted" lang="en">
                Urdu prose: Noto Nastaliq Urdu, right to left, line height 2.2
              </p>
              <p className="urdu-prose text-body-lg text-ink">
                رات کی رپورٹ: پچھلے آٹھ گھنٹوں میں تین واقعات درج ہوئے۔ مرکزی دروازے پر ایک واقعہ تصدیق کے بعد
                گارڈ کو بھیجا گیا۔ شمالی دیوار کا کیمرا بیس منٹ تک بند پڑا رہا۔
              </p>
              <p className="mt-3 text-caption text-ink-muted" lang="en">
                “Night report: three incidents in the last eight hours. One at the main gate was dispatched to
                a guard after verification. The north wall camera was down for twenty minutes.”
              </p>
            </div>
            <div className="space-y-3 rounded-soft bg-panel p-5 ring-1 ring-inset ring-line">
              <p className="text-caption text-ink-muted">
                Urdu labels: Noto Sans Arabic, where Nastaliq is too tall for the layout
              </p>
              <div className="flex flex-wrap gap-2" lang="ur" dir="rtl">
                <span className="urdu-ui rounded-soft bg-raised px-3 py-1.5 text-body text-ink ring-1 ring-inset ring-line-strong">
                  تصدیق کریں
                </span>
                <span className="urdu-ui rounded-soft bg-raised px-3 py-1.5 text-body text-ink ring-1 ring-inset ring-line-strong">
                  مسترد کریں
                </span>
                <span className="urdu-ui rounded-soft bg-raised px-3 py-1.5 text-body text-ink ring-1 ring-inset ring-line-strong">
                  ڈیوٹی پر
                </span>
              </div>
              <p className="text-caption text-ink-muted">Verify · Dismiss · On duty</p>
              <div className="flex items-center gap-4 border-t border-line pt-3">
                <span className="text-caption text-ink-muted">Urdu-specific letters, both faces:</span>
                <span className="urdu-prose text-headline text-ink" lang="ur">
                  ٹ ڈ ڑ ں ے
                </span>
                <span className="urdu-ui text-headline text-ink" lang="ur">
                  ٹ ڈ ڑ ں ے
                </span>
              </div>
            </div>
          </div>
        </Section>

        <Section
          id="severity"
          title="Severity and status"
          why="Each priority has its own shape, word and weight, so it reads correctly without colour (NFR-USA-6). Only CRITICAL is filled."
        >
          <div className="grid gap-6 lg:grid-cols-3">
            <div className="space-y-3 rounded-soft bg-panel p-4 ring-1 ring-inset ring-line">
              <p className="text-caption text-ink-muted">Priority badges, small and medium</p>
              <div className="flex flex-wrap gap-2">
                {PRIORITIES.map((p) => (
                  <SeverityBadge key={p} priority={p} />
                ))}
              </div>
              <div className="flex flex-wrap gap-2">
                {PRIORITIES.map((p) => (
                  <SeverityBadge key={p} priority={p} size="md" />
                ))}
              </div>
            </div>
            <div className="space-y-3 rounded-soft bg-panel p-4 ring-1 ring-inset ring-line">
              <p className="text-caption text-ink-muted">Camera health, never red</p>
              <div className="flex flex-wrap gap-4">
                <CameraHealthBadge status="HEALTHY" />
                <CameraHealthBadge status="DEGRADED" />
                <CameraHealthBadge status="OFFLINE" />
                <CameraHealthBadge status="HEALTHY" verifying />
              </div>
            </div>
            <div className="space-y-2 rounded-soft bg-panel p-4 ring-1 ring-inset ring-line">
              <p className="text-caption text-ink-muted">
                Incident flags. Each icon has a name, shown on hover and read by screen readers.
              </p>
              <ul className="grid grid-cols-1 gap-1.5 text-label text-ink">
                {INCIDENT_FLAGS.map(({ icon: Icon, label }) => (
                  <li key={label} className="flex items-center gap-2">
                    <Icon aria-hidden className="size-3.5 shrink-0 text-ink-muted" strokeWidth={2} />
                    {label}
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </Section>

        <Section
          id="queue"
          title="Alert queue"
          why="Sorted by priority, then newest first. Arrow keys or j and k move the selection; v verifies and d dismisses, one keystroke each (FR-M07-05)."
        >
          <div className="grid gap-6 xl:grid-cols-[minmax(0,560px)_1fr]">
            <div className="overflow-hidden rounded-soft bg-panel ring-1 ring-inset ring-line">
              <div className="flex items-center justify-between border-b border-line px-3 py-2">
                <span className="text-label font-medium text-ink">Alert queue</span>
                <span className="text-caption tabular-nums text-ink-muted">{queue.length} pending</span>
              </div>
              <div role="listbox" aria-label="Alert queue" onKeyDown={onQueueKey}>
                {queue.map((inc, i) => (
                  <div
                    key={inc.incident_id}
                    ref={(el) => {
                      rowRefs.current[i] = el;
                    }}
                  >
                    <IncidentRow
                      incident={inc}
                      cameraName={CAMERAS[inc.camera_id]}
                      zoneName={inc.zone_id ? ZONES[inc.zone_id] : null}
                      now={NOW}
                      selected={i === selected}
                      onSelect={() => setSelected(i)}
                    />
                  </div>
                ))}
              </div>
            </div>
            <div className="space-y-3">
              <div className="rounded-soft bg-panel p-4 ring-1 ring-inset ring-line">
                <p className="mb-3 text-caption text-ink-muted">
                  Selected incident. Verify and Dismiss carry equal weight.
                </p>
                <div className="flex gap-2">
                  <Button
                    icon={<Check aria-hidden className="size-4" />}
                    shortcut="V"
                    onClick={() => act("Verified")}
                  >
                    Verify
                  </Button>
                  <Button
                    icon={<X aria-hidden className="size-4" />}
                    shortcut="D"
                    onClick={() => act("Dismissed")}
                  >
                    Dismiss
                  </Button>
                </div>
                <p aria-live="polite" className="mt-3 text-caption text-ink-muted">
                  {lastAction}
                </p>
              </div>
            </div>
          </div>
        </Section>

        <Section
          id="cameras"
          title="Camera grid"
          why="Caption bars are solid, because a gradient lowers contrast under the camera name. An open CRITICAL or HIGH outlines the tile at 2px. The video area stays dark in both themes."
        >
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
            <CameraTile name="Main gate entry" status="HEALTHY" alert="CRITICAL" timestamp="03:14:29" />
            <CameraTile name="North wall west" status="HEALTHY" verifying timestamp="03:14:29" />
            <CameraTile name="Children's park" status="HEALTHY" alert="HIGH" timestamp="03:14:28" />
            <CameraTile
              name="Street 4 junction"
              status="DEGRADED"
              timestamp="03:14:27"
              detail="6.1 fps of 10 · since 03:02"
            />
            <CameraTile name="Rear service lane" status="OFFLINE" detail="No signal since 03:02" />
            <CameraTile name="Community hall" status="HEALTHY" timestamp="03:14:29" />
          </div>
          <p className="mt-3 text-caption text-ink-muted">
            The frame shows a placeholder here; F3 renders the live feed inside it.
          </p>
        </Section>

        <Section
          id="alerts"
          title="Alerts and sound"
          why="CRITICAL opens the only blocking dialog and sounds a siren until it is acknowledged; Escape does not close it. HIGH shows a banner with a two-tone chime. An alert left unattended for 60 seconds sounds a fast siren (FR-M06-04)."
        >
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="primary"
              icon={<Siren aria-hidden className="size-4" />}
              onClick={() => {
                silence();
                siren.current = sound("critical", true);
                setCriticalOpen(true);
              }}
            >
              Trigger CRITICAL
            </Button>
            <Button
              icon={<Volume2 aria-hidden className="size-4" />}
              onClick={() => {
                setHighVisible(true);
                sound("high");
              }}
            >
              Trigger HIGH
            </Button>
            <Button icon={<Volume2 aria-hidden className="size-4" />} onClick={() => sound("escalation")}>
              Play unattended alert
            </Button>
            {noAudio && (
              <span className="text-caption text-sev-high">
                This browser has no Web Audio; the cues cannot play here.
              </span>
            )}
          </div>
          <div className="mt-6 space-y-2">
            {highVisible && (
              <Banner
                kind="high-alert"
                title="High: Intrusion at North wall west"
                action={
                  <Button size="sm" onClick={() => setHighVisible(false)}>
                    Go to alert
                  </Button>
                }
              >
                North wall perimeter · confirmed by the classifier · 2m 20s ago
              </Banner>
            )}
            <Banner kind="partition" title="Internet link down. Running on the local network.">
              Detection, the console and on-site dispatch continue. Remote notifications are queued and will
              replay on reconnection.
            </Banner>
            <Banner kind="unassignable" title="No on-duty guard to dispatch for Robbery at Main gate exit">
              Verified 8 minutes ago. Assign a guard from the command map, or put someone on duty.
            </Banner>
            <Banner kind="notification-failed" title="Notifications failed for Robbery at Main gate exit">
              Push and SMS both failed after three attempts.
            </Banner>
            <Banner kind="unattended" title="Unattended for over a minute: Robbery at Main gate exit">
              Security command has been told as well.
            </Banner>
            <Banner kind="auto-assigned" title="Nobody dispatched Fighting at Community hall in 90 seconds">
              The nearest guard on duty was assigned automatically.
            </Banner>
          </div>
          <CriticalAlertDialog
            open={criticalOpen}
            container={root}
            title="Shooting at Main gate entry"
            summary="Auto-verified and dispatched to the nearest guard on duty. Review the clip, then acknowledge it, or recall the dispatch if it is wrong."
            facts={[
              { label: "Camera", value: "Main gate entry" },
              { label: "Detected", value: "03:13:52 PKT · 38s ago" },
              { label: "Source", value: "Model, 94% confidence, weapon detected" },
              { label: "Dispatched to", value: "Guard on duty, 140 m away" },
              { label: "Incident", value: "9f2c41d0", data: true },
            ]}
            onAcknowledge={() => {
              silence();
              setCriticalOpen(false);
              setLastAction("Acknowledged the CRITICAL (specimen only).");
            }}
            onRecall={() => {
              silence();
              setCriticalOpen(false);
              setLastAction("Recalled the dispatch (specimen only).");
            }}
            onOpenIncident={() => {
              silence();
              setCriticalOpen(false);
            }}
          />
        </Section>

        <Section
          id="controls"
          title="Controls"
          why="Three button weights. Primary is steel blue, the one colour for what to do next; the others carry none, because colour is reserved for meaning. Control borders clear 3:1."
        >
          <div className="grid gap-6 lg:grid-cols-2">
            <div className="space-y-3 rounded-soft bg-panel p-4 ring-1 ring-inset ring-line">
              <div className="flex flex-wrap items-center gap-2">
                <Button variant="primary">Primary</Button>
                <Button>Secondary</Button>
                <Button variant="quiet">Quiet</Button>
                <Button disabled>Disabled</Button>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <Button size="sm" variant="primary">
                  Primary
                </Button>
                <Button size="sm">Secondary</Button>
                <Button size="sm" variant="quiet">
                  Quiet
                </Button>
                <span className="text-caption text-ink-muted">
                  Shortcut hint <Kbd>Ctrl K</Kbd>
                </span>
                <span className="flex items-center gap-1.5 text-label text-ink-muted">
                  Accounts <AttentionCount count={2} />
                </span>
                <span className="flex items-center gap-1.5 text-label text-ink-muted">
                  System <AttentionCount />
                </span>
              </div>
            </div>
            <div className="space-y-2 rounded-soft bg-panel p-4 ring-1 ring-inset ring-line">
              <label htmlFor="spec-input" className="text-label text-ink">
                Search incidents
              </label>
              <input
                id="spec-input"
                placeholder="Incident ID, camera or class"
                className="h-9 w-full rounded-soft bg-canvas px-3 text-body text-ink placeholder:text-ink-muted ring-1 ring-inset ring-line-strong focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-focus"
              />
              <p className="text-caption text-ink-muted">Tab here to see the focus ring.</p>
            </div>
          </div>
        </Section>

        <Section
          id="states"
          title="Data states"
          why="Every data surface uses these five states, so an empty queue never looks like a failed one. An operator has to be able to tell a quiet night from a broken console."
        >
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3 xl:grid-cols-5">
            {(
              [
                ["empty", "No pending alerts", "The queue is clear. New alerts appear here within a second."],
                ["loading", "Loading incidents", "Fetching the last 24 hours."],
                ["error", "Could not load incidents", "The server did not answer. Retrying in 10 s."],
                ["stale", "Showing data from 03:09", "Live updates paused five minutes ago; reconnecting."],
                ["offline", "Console offline", "This screen cannot reach the edge server."],
              ] as const
            ).map(([state, title, body]) => (
              <div key={state} className="rounded-soft bg-panel ring-1 ring-inset ring-line">
                <StateBlock state={state} title={title}>
                  {body}
                </StateBlock>
              </div>
            ))}
          </div>
        </Section>

        <footer className="border-t border-line pt-6 text-caption text-ink-muted">
          Not used anywhere: gradients, glow, glass, blur, neon, pill shapes, drop-shadow cards, decorative
          motion, emoji, sparkle icons, stock illustration. Reasons in docs/DESIGN_SYSTEM.md.
        </footer>
      </main>
    </div>
  );
}
