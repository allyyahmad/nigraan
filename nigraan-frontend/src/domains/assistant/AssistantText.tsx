import { cx } from "@/design-system";
import type { components } from "@/types/api";

import { useUsageQuery } from "./api";

type Generation = components["schemas"]["GenerationInfo"];

const URDU = /[؀-ۿ]/;

const WRITER: Record<string, string> = {
  PlainNarrator: "Written from rules, on this server",
  UrduNarrator: "Written from rules, on this server",
  LocalModelNarrator: "Written by the on-device model, on this server",
};

/**
 * The assistant's words (FR-M12-03, -05, -09, -12): Urdu right to left in
 * Nastaliq, and under them who wrote it and where, since a model's prose reads
 * better than rules' and is easier to over-trust for it.
 */
export function AssistantText({ text, generation }: { text: string; generation?: Generation | null }) {
  const urdu = URDU.test(text);
  return (
    <figure className="space-y-2">
      <blockquote
        dir={urdu ? "rtl" : "ltr"}
        lang={urdu ? "ur" : "en"}
        className={cx(
          "whitespace-pre-line rounded-soft bg-panel px-4 py-3 ring-1 ring-inset ring-line",
          urdu ? "urdu-prose text-[17px]" : "text-body",
        )}
      >
        {text}
      </blockquote>
      {generation && (
        <figcaption className="text-caption text-ink-muted">
          {/* Not `generation.reason`: it names packages and file paths, which
              is for whoever runs the server, not for the person reading. */}
          {WRITER[generation.generated_by] ?? generation.generated_by}. {generation.limitation}
        </figcaption>
      )}
    </figure>
  );
}

/** FR-M12-08: how many of the hour's questions are left, before one is refused. */
export function UsageLine() {
  const usage = useUsageQuery(undefined, { pollingInterval: 60_000 });
  const u = usage.data;
  if (!u) return null;
  const left = Math.max(0, u.limit - u.used);
  return (
    <p className={cx("text-caption", left === 0 ? "text-sev-high" : "text-ink-muted")} aria-live="polite">
      {left} of {u.limit} questions left this hour
      {left === 0 && u.resets_in ? `; more in ${Math.ceil(u.resets_in / 60)} min` : ""}.
    </p>
  );
}
