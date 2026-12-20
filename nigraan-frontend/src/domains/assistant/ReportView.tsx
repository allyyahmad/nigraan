import { pakistanDateTime } from "@/app/time";
import { cx } from "@/design-system";

import type { Report } from "./api";

/**
 * A fixed report (the Reports tab), on screen or on paper. The same report is
 * drawn twice, as the analytics summary is: once for the screen in the
 * console's theme, and once, light and hidden until printed, for paper.
 */
export function ReportView({ report, paper = false }: { report: Report; paper?: boolean }) {
  const printed = pakistanDateTime(new Date(report.generated_at));
  return (
    <article
      aria-labelledby={paper ? undefined : "report-title"}
      data-theme={paper ? "light" : undefined}
      className={cx(paper ? "hidden bg-raised text-ink print:block" : "space-y-6")}
    >
      <header className={cx(paper && "border-b-2 border-ink pb-2")}>
        <h2
          id={paper ? undefined : "report-title"}
          className={cx(paper ? "text-[18pt] font-semibold" : "text-title")}
        >
          {report.title}
        </h2>
        <p className={cx(paper ? "text-[9pt]" : "text-label text-ink-muted")}>
          {report.period}. Made {printed}, from the estate&apos;s records.
        </p>
      </header>

      <p className={cx(paper ? "mt-4 text-[11pt]" : "max-w-3xl text-body")}>{report.summary}</p>

      <dl
        className={cx(
          "grid gap-3",
          paper ? "mt-4 grid-cols-3 text-[10pt]" : "grid-cols-2 sm:grid-cols-3 lg:grid-cols-6",
        )}
      >
        {report.figures.map((f) => (
          <div
            key={f.label}
            className={cx(
              paper
                ? "border border-line p-2"
                : "rounded-soft bg-panel px-3 py-2 ring-1 ring-inset ring-line",
            )}
          >
            <dt className={cx(paper ? "text-[8pt]" : "text-caption text-ink-muted")}>{f.label}</dt>
            <dd
              className={cx(
                // A number in the figures' type; words ("Waiting for a decision") as words.
                /^\d/.test(f.value)
                  ? cx("font-data tabular-nums", paper ? "text-[13pt] font-semibold" : "text-title")
                  : cx("font-semibold", paper ? "text-[11pt]" : "text-body"),
              )}
            >
              {f.value}
            </dd>
            {f.note && <dd className={cx(paper ? "text-[8pt]" : "text-caption text-ink-muted")}>{f.note}</dd>}
          </div>
        ))}
      </dl>

      {report.sections.map((s) => (
        <section key={s.title} className={cx(paper ? "mt-5 break-inside-avoid" : "space-y-2")}>
          <h3 className={cx(paper ? "text-[12pt] font-semibold" : "text-body font-semibold")}>{s.title}</h3>
          {s.rows.length === 0 ? (
            <p className={cx(paper ? "text-[10pt]" : "text-label text-ink-muted")}>{s.empty}</p>
          ) : (
            <div className={cx(!paper && "overflow-x-auto rounded-soft ring-1 ring-inset ring-line")}>
              <table className={cx("w-full text-left", paper ? "mt-1 text-[10pt]" : "text-label")}>
                <thead>
                  <tr className={cx(paper ? "border-b border-ink" : "bg-panel text-ink-muted")}>
                    {s.columns.map((c, n) => (
                      <th
                        key={c}
                        scope="col"
                        className={cx("px-3 py-1.5 font-medium", n > 0 && "whitespace-nowrap")}
                      >
                        {c}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {s.rows.map((row, r) => (
                    <tr key={r} className="border-t border-line">
                      {row.map((cell, n) => (
                        <td
                          key={n}
                          className={cx("px-3 py-1.5", /^[\d:]/.test(cell) && "font-data tabular-nums")}
                        >
                          {cell}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ))}
    </article>
  );
}
