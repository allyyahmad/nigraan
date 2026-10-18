import type { ReactNode } from "react";

import { PAGE } from "@/app/shell/screens";
import { pakistanTime } from "@/app/time";
import { StateBlock, cx } from "@/design-system";

import { useSystemStatusQuery } from "./api";
import { CoverageSection } from "./CoverageSection";
import { bytes, percent } from "./format";

/**
 * The status page (F2, scene 7; FR-M13-09, FR-M10-09b), for every role with a
 * console: whether the system is working, in plain words, so a society manager
 * need not hold ADMIN to find out. Cameras watched, detection running, the
 * internet link, the disk and the training export's size, each as a sentence
 * with a dot that says whether it needs anyone. Refreshed every 15 seconds.
 * Below, coverage: when cameras were not watching, for any window.
 */

type Tone = "good" | "attention" | "neutral";

const DOT: Record<Tone, string> = {
  good: "bg-cam-healthy",
  attention: "bg-sev-high",
  neutral: "bg-ink-muted",
};

export default function StatusPage() {
  const status = useSystemStatusQuery(undefined, { pollingInterval: 15_000 });
  const s = status.data;

  return (
    <div className={cx(PAGE, "py-8 font-ui")}>
      <header>
        <h1 className="text-headline">System status</h1>
        <p className="mt-1 text-body text-ink-muted">Whether Nigraan is watching the estate right now.</p>
      </header>

      {!s ? (
        <div className="mt-10">
          <StateBlock
            state={status.isError ? "error" : "loading"}
            title={status.isError ? "The status could not be read" : "Reading the status"}
          />
        </div>
      ) : (
        <ul className="mt-8 divide-y divide-line rounded-soft ring-1 ring-inset ring-line">
          {s.cameras && (
            <Row title="Cameras" tone={s.cameras.watching === s.cameras.total ? "good" : "attention"}>
              {s.cameras.total === 0
                ? "No cameras are set up yet."
                : `${s.cameras.watching} of ${s.cameras.total} cameras are being watched.${
                    s.cameras.total - s.cameras.watching > 0
                      ? ` ${s.cameras.total - s.cameras.watching} ${s.cameras.total - s.cameras.watching === 1 ? "is" : "are"} offline.`
                      : ""
                  }`}
            </Row>
          )}
          {s.detection && (
            <Row title="Detection" tone={s.detection.running ? "good" : "attention"}>
              {s.detection.running
                ? `Running. Last heard from at ${pakistanTime(new Date(s.detection.checked_at!)).slice(0, 5)}.`
                : "Stopped. Nothing is being looked at until it starts again. Tell an administrator."}
            </Row>
          )}
          <Row
            title="Internet link"
            tone={s.uplink.state === "up" ? "good" : s.uplink.state === "down" ? "attention" : "neutral"}
          >
            {s.uplink.state === "up"
              ? "Connected."
              : s.uplink.state === "down"
                ? `Down${s.uplink.since ? ` since ${pakistanTime(new Date(s.uplink.since)).slice(0, 5)}` : ""}. Cameras, alerts and guards keep working on the estate's own network; messages sent outside wait until it returns.`
                : "Not checked yet."}
          </Row>
          {s.storage && (
            <Row
              title="Storage"
              tone={s.storage.free_bytes / s.storage.total_bytes < 0.1 ? "attention" : "good"}
            >
              {`${percent(1 - s.storage.free_bytes / s.storage.total_bytes)} of the disk is used; ${bytes(s.storage.free_bytes)} free.`}
              {s.storage.export_bytes !== null &&
                ` The training export takes ${bytes(s.storage.export_bytes)}, and is trimmed after 180 days.`}
            </Row>
          )}
        </ul>
      )}
      <CoverageSection />
    </div>
  );
}

function Row({ title, tone, children }: { title: string; tone: Tone; children: ReactNode }) {
  return (
    <li className="flex items-start gap-4 px-5 py-4">
      <span aria-hidden className={cx("mt-2 size-2.5 shrink-0 rounded-full", DOT[tone])} />
      <div>
        <h2 className="text-body font-semibold">{title}</h2>
        <p className="text-body text-ink-muted">{children}</p>
      </div>
    </li>
  );
}
