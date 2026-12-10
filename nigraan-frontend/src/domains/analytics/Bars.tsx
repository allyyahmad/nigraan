import { cx } from "@/design-system";

/**
 * A row of bars with its labels and the values read out, for the trends and
 * the AI's record. Plain elements on the tokens rather than a chart library:
 * a dozen bars do not need one, and a screen reader reads the list.
 */
export function Bars({
  label,
  items,
  peak,
  flagged,
  format = (n) => n.toLocaleString("en-GB"),
  showValues = false,
  height = "h-40",
}: {
  label: string;
  items: { key: string; label: string; value: number }[];
  peak?: string | null;
  /** Keys drawn in HIGH's hue, with a word, such as a day over the dismissal flag. */
  flagged?: Set<string>;
  format?: (n: number) => string;
  /** The value above each bar, for a short row where every number matters. */
  showValues?: boolean;
  height?: string;
}) {
  const most = Math.max(1, ...items.map((i) => i.value));
  return (
    <figure>
      <figcaption className="mb-3 text-label font-medium">{label}</figcaption>
      <ul aria-label={label} className={cx("flex items-end gap-[3px]", height)}>
        {items.map((i) => (
          <li
            key={i.key}
            className="group relative flex h-full flex-1 flex-col justify-end"
            title={`${i.label}: ${format(i.value)}`}
          >
            <span className="sr-only">
              {i.label}: {format(i.value)}
              {flagged?.has(i.key) ? ", flagged" : ""}
              {peak === i.key ? ", the peak" : ""}
            </span>
            {showValues && (
              <span aria-hidden className="mb-1 text-center text-caption tabular-nums text-ink-muted">
                {i.value ? format(i.value) : ""}
              </span>
            )}
            <span
              aria-hidden
              className={cx(
                "block w-full rounded-t-[3px] transition-colors",
                flagged?.has(i.key)
                  ? "bg-sev-high"
                  : peak === i.key
                    ? "bg-action"
                    : "bg-action/40 group-hover:bg-action/70",
              )}
              style={{ height: `${Math.max(i.value ? 3 : 0, (i.value / most) * 100)}%` }}
            />
          </li>
        ))}
      </ul>
      <div aria-hidden className="mt-1 flex gap-[3px] text-[10px] text-ink-muted">
        {items.map((i, n) => (
          <span key={i.key} className="flex-1 truncate text-center">
            {items.length > 12 && n % 3 !== 0 ? "" : i.label}
          </span>
        ))}
      </div>
    </figure>
  );
}
