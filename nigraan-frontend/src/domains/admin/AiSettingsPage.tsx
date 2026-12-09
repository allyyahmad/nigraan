import { useState, type FormEvent } from "react";

import { PAGE } from "@/app/shell/screens";
import { QueryState } from "@/app/states/QueryState";
import { pakistanTime } from "@/app/time";
import { Button, FIELD, cx } from "@/design-system";
import { refusal } from "@/store/refusal";
import type { AIConfig, AIConfigUpdate } from "@/types";

import { AdminNav } from "./AdminNav";
import { useAiConfigQuery, useUpdateAiConfigMutation } from "./api";

/**
 * AI settings (F2, scene 6; FR-M13-05, FR-M12-13).
 *
 * The thresholds that decide what is worth an alert, in words a society's
 * administrator can act on, each with what raising or lowering it does. Two
 * claims are kept apart because they are different: **saved** (the server has
 * it) and **applied** (the running pipeline says it now runs on it, which it
 * records after each reload). Settings whose component does not exist yet are
 * stored and marked as such, rather than looking like controls that do
 * something. Cloud generation for the assistant is off unless switched on, with
 * exactly what would be sent written beside the switch.
 */

type Key = Exclude<keyof AIConfigUpdate, "cloud_generation_enabled" | "low_light_enabled">;

interface Setting {
  key: Key;
  label: string;
  help: string;
  /** Shown as a percentage of 0 to 1, or as a plain number. */
  percent?: boolean;
  step: number;
  unit?: string;
}

const GROUPS: { title: string; intro: string; settings: Setting[] }[] = [
  {
    title: "What counts as movement",
    intro: "The first check on every frame: how much of the picture changed.",
    settings: [
      {
        key: "motion_min_ratio",
        label: "Least movement noticed",
        help: "Less change than this and the frame is still. Raise it to quiet a camera facing a tree; too high and a person far away is missed.",
        percent: true,
        step: 0.5,
      },
      {
        key: "motion_max_ratio",
        label: "Most movement trusted",
        help: "More change than this is the whole picture shifting (lights, rain on the lens), not a person.",
        percent: true,
        step: 1,
      },
    ],
  },
  {
    title: "Finding people",
    intro: "Whether there is a person in the moving part, and whether the movement looks like trouble.",
    settings: [
      {
        key: "person_conf_threshold",
        label: "Person confidence",
        help: "How sure the person finder must be. Kept low on purpose: a missed person is worse than a checked one.",
        percent: true,
        step: 1,
      },
      {
        key: "chaos_threshold",
        label: "Chaotic movement",
        help: "How disorderly movement must be before it is looked at for violence. A calm person in a zone still raises an intrusion.",
        percent: true,
        step: 0.5,
      },
    ],
  },
  {
    title: "Deciding to escalate",
    intro: "When the second-stage model takes a closer look.",
    settings: [
      {
        key: "tier1_confidence",
        label: "Screener score",
        help: "The first model's score that counts a moment as unusual.",
        percent: true,
        step: 1,
      },
      {
        key: "aggregator_k",
        label: "Unusual moments needed (K)",
        help: "How many unusual moments, of the last N, before escalating.",
        step: 1,
      },
      {
        key: "aggregator_n",
        label: "Moments looked at (N)",
        help: "How many recent moments are counted. K cannot be more than N.",
        step: 1,
      },
    ],
  },
  {
    title: "Weapons and people across cameras",
    intro: "Checks that run beside the main ones.",
    settings: [
      {
        key: "weapon_detector_stride",
        label: "Weapon check every",
        help: "Of the frames where a person is found, how many pass between weapon checks. Lower checks more often and costs more of the server; a weapon must be seen three times before it counts.",
        step: 1,
        unit: "frames",
      },
      {
        key: "reid_similarity_threshold",
        label: "Same-person likeness",
        help: "How alike two sightings must look to be offered as the same person. Appearance only, never a face.",
        percent: true,
        step: 1,
      },
      {
        key: "reid_embedding_interval_seconds",
        label: "Seconds between likeness samples",
        help: "More often follows people better and costs more of the server.",
        step: 0.5,
        unit: "seconds",
      },
    ],
  },
];

const shown = (s: Setting, value: number) => (s.percent ? Math.round(value * 1000) / 10 : value);
const stored = (s: Setting, value: number) => (s.percent ? value / 100 : value);

export default function AiSettingsPage() {
  const config = useAiConfigQuery(undefined, { pollingInterval: 3000 });
  return (
    <div className={cx(PAGE, "py-8 font-ui")}>
      <AdminNav />
      <header className="mt-6">
        <h1 className="text-headline">AI settings</h1>
        <p className="mt-1 text-body text-ink-muted">
          How the cameras decide what is worth an alert. A change reaches the running pipeline in seconds.
        </p>
      </header>
      <div className="mt-6">
        <QueryState
          query={config}
          loading="Loading the AI settings"
          empty={{ title: "No settings", body: "The server has no AI configuration to show." }}
        >
          {(data) => <Settings key={data.updated_at} config={data} />}
        </QueryState>
      </div>
    </div>
  );
}

function Applied({ config }: { config: AIConfig }) {
  const at = config.pipeline_applied_at ? pakistanTime(new Date(config.pipeline_applied_at)) : null;
  const [dot, text] = !config.pipeline_running
    ? ["bg-ink-muted", "The pipeline is not running. It applies these settings when it starts."]
    : config.pipeline_current
      ? ["bg-cam-healthy", `The running pipeline applied these settings at ${at}.`]
      : ["bg-sev-medium", "Saved. Waiting for the running pipeline to apply them."];
  return (
    <p
      role="status"
      className="flex items-center gap-2 rounded-soft bg-panel px-3 py-2 text-label ring-1 ring-inset ring-line"
    >
      <span aria-hidden className={cx("size-2 shrink-0 rounded-full", dot)} />
      {text}
    </p>
  );
}

function Settings({ config }: { config: AIConfig }) {
  const live = new Set(config.applied_today ?? []);
  const [values, setValues] = useState<Record<Key, string>>(
    () =>
      Object.fromEntries(
        GROUPS.flatMap((g) => g.settings).map((s) => [s.key, String(shown(s, config[s.key] as number))]),
      ) as Record<Key, string>,
  );
  const [cloud, setCloud] = useState(config.cloud_generation_enabled ?? false);
  const [lowLight, setLowLight] = useState(config.low_light_enabled);
  const [error, setError] = useState<string | null>(null);
  const [save, saving] = useUpdateAiConfigMutation();

  const changes: AIConfigUpdate = {};
  let invalid = false;
  for (const s of GROUPS.flatMap((g) => g.settings)) {
    const n = Number(values[s.key]);
    if (values[s.key].trim() === "" || Number.isNaN(n)) {
      invalid = true;
      continue;
    }
    const v = stored(s, n);
    if (Math.abs(v - (config[s.key] as number)) > 1e-9) (changes as Record<string, number>)[s.key] = v;
  }
  if (cloud !== config.cloud_generation_enabled) changes.cloud_generation_enabled = cloud;
  if (lowLight !== config.low_light_enabled) changes.low_light_enabled = lowLight;
  const dirty = Object.keys(changes).length > 0;

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await save(changes).unwrap();
    } catch (err) {
      setError(refusal(err, "The settings could not be saved. Try again."));
    }
  };

  return (
    <form onSubmit={onSubmit} className="space-y-8" noValidate>
      <Applied config={config} />

      {GROUPS.map((group) => (
        <section key={group.title} aria-labelledby={group.title} className="space-y-3">
          <div>
            <h2 id={group.title} className="text-title">
              {group.title}
            </h2>
            <p className="text-label text-ink-muted">{group.intro}</p>
          </div>
          <div className="divide-y divide-line rounded-soft ring-1 ring-inset ring-line">
            {group.settings.map((s) => {
              const isLive = live.has(s.key);
              return (
                <div key={s.key} className="flex flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
                  <div className="min-w-[240px] flex-1">
                    <label htmlFor={s.key} className="flex items-center gap-2 text-body font-medium">
                      {s.label}
                      <span
                        className={cx(
                          "rounded-tight px-1.5 py-0.5 text-caption font-normal ring-1 ring-inset",
                          // Not green: green on this console means a healthy camera.
                          isLive ? "text-action ring-action/50" : "text-ink-muted ring-line-strong",
                        )}
                      >
                        {isLive ? "Acts now" : "Stored for later"}
                      </span>
                    </label>
                    <p id={`${s.key}-help`} className="text-label text-ink-muted">
                      {s.help}
                      {!isLive && " Kept until the part of the pipeline that uses it is installed."}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <input
                      id={s.key}
                      inputMode="decimal"
                      aria-describedby={`${s.key}-help`}
                      value={values[s.key]}
                      onChange={(e) => setValues({ ...values, [s.key]: e.target.value })}
                      className={cx(FIELD, "w-[110px] text-right font-data")}
                    />
                    <span className="w-[72px] text-label text-ink-muted">
                      {s.percent ? "%" : (s.unit ?? "")}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      ))}

      <section aria-labelledby="night" className="space-y-3">
        <div>
          <h2 id="night" className="text-title">
            Night pictures
          </h2>
          <p className="text-label text-ink-muted">Brightening dark frames before looking for movement.</p>
        </div>
        <label className="flex items-start gap-3 rounded-soft p-4 text-body ring-1 ring-inset ring-line">
          <input
            type="checkbox"
            checked={lowLight}
            onChange={(e) => setLowLight(e.target.checked)}
            className="mt-1 size-4 accent-action"
          />
          <span>
            <span className="flex items-center gap-2 font-medium">
              Brighten dark frames
              <span className="rounded-tight px-1.5 py-0.5 text-caption font-normal text-ink-muted ring-1 ring-inset ring-line-strong">
                {(config.applied_today ?? []).includes("low_light_enabled") ? "Acts now" : "Stored for later"}
              </span>
            </span>
            <span className="block text-label text-ink-muted">
              Helps at night. Only frames darker than the threshold are brightened, so daytime pictures are
              untouched.
            </span>
          </span>
        </label>
      </section>

      <section aria-labelledby="assistant" className="space-y-3">
        <div>
          <h2 id="assistant" className="text-title">
            The assistant&apos;s writing
          </h2>
          <p className="text-label text-ink-muted">Where incident summaries are written.</p>
        </div>
        <div className="space-y-3 rounded-soft p-4 ring-1 ring-inset ring-line">
          <label className="flex items-start gap-3 text-body">
            <input
              type="checkbox"
              checked={cloud}
              onChange={(e) => setCloud(e.target.checked)}
              className="mt-1 size-4 accent-action"
            />
            <span>
              <span className="font-medium">Allow a cloud model to write summaries</span>
              <span className="block text-label text-ink-muted">Off unless you switch it on.</span>
            </span>
          </label>
          <p className="rounded-soft bg-panel px-3 py-2 text-label ring-1 ring-inset ring-line">
            <span className="font-medium">As it stands: </span>
            {config.generation_locality}
          </p>
        </div>
      </section>

      {error && (
        <p
          role="alert"
          className="rounded-soft bg-sev-high/10 px-3 py-2 text-label ring-1 ring-inset ring-sev-high/40"
        >
          {error}
        </p>
      )}
      <div className="sticky bottom-0 -mx-1 flex items-center justify-end gap-3 bg-canvas/95 px-1 py-3">
        {invalid && <span className="text-label text-sev-high">Every setting needs a number.</span>}
        {dirty && !invalid && <span className="text-label text-ink-muted">Unsaved changes</span>}
        <Button type="submit" variant="primary" disabled={!dirty || invalid || saving.isLoading}>
          {saving.isLoading ? "Saving…" : "Save settings"}
        </Button>
      </div>
    </form>
  );
}
