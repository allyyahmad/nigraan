import { Sunrise } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { PAGE } from "@/app/shell/screens";
import { Button, cx } from "@/design-system";
import { useSystemStatusQuery } from "@/domains/system/api";
import { refusal } from "@/store/refusal";

import { useAskMutation, useBriefingQuery, useCapabilitiesQuery, type Answer, type Report } from "./api";
import { AssistantText, UsageLine } from "./AssistantText";
import { ReportsPanel } from "./ReportsPanel";
import { ReportView } from "./ReportView";

/**
 * The assistant (F5, scene 5; M12): questions about the estate's incidents,
 * answered from fixed, read-only templates as tables, never as a guess, with
 * the incidents cited (FR-M12-10); what it can answer when it cannot
 * (FR-M12-01); the shift briefing; how many of the hour's 30 questions are
 * left (FR-M12-08); the reader's language (B15). With the internet down it
 * carries on: every answer is worked out on this server (FR-M12-05).
 */

const URDU = /[؀-ۿ]/;

interface Turn {
  question: string;
  answer?: Answer;
  error?: string;
}

const LABEL: Record<string, string> = {
  incident_id: "Incident",
  crime_class: "Class",
  camera: "Camera",
  camera_name: "Camera",
  status: "Status",
  priority: "Priority",
  count: "Count",
  hour: "Hour",
  detection_time: "When",
};

function Cell({ column, value }: { column: string; value: unknown }) {
  if (column === "incident_id" && typeof value === "string") {
    return (
      <Link to={`/incidents/${value}`} className="font-data underline underline-offset-2 hover:text-ink">
        {value.slice(0, 8)}
      </Link>
    );
  }
  if (typeof value === "number")
    return <span className="font-semibold tabular-nums">{value.toLocaleString("en-GB")}</span>;
  return <>{value === null || value === undefined ? "" : String(value)}</>;
}

function AnswerView({ answer }: { answer: Answer }) {
  const urdu = URDU.test(answer.explanation);
  const columns = answer.columns ?? [];
  const rows = answer.rows ?? [];
  return (
    <div className="space-y-3">
      <p
        dir={urdu ? "rtl" : "ltr"}
        lang={urdu ? "ur" : "en"}
        className={cx("text-label text-ink-muted", urdu && "urdu-prose")}
      >
        {answer.explanation}
      </p>
      {columns.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-label">
            <thead className="border-b border-line-strong text-caption uppercase tracking-[0.08em] text-ink-muted">
              <tr>
                {columns.map((c) => (
                  <th key={c} className="py-2 pr-4 font-medium">
                    {LABEL[c] ?? c.replaceAll("_", " ")}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {rows.map((row, n) => (
                <tr key={n}>
                  {columns.map((c) => (
                    <td key={c} className="py-1.5 pr-4">
                      <Cell column={c} value={(row as Record<string, unknown>)[c]} />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          {answer.row_count === 0 && <p className="py-2 text-label text-ink-muted">Nothing matched.</p>}
        </div>
      )}
      {answer.capabilities && (
        <ul className="list-disc space-y-1 pl-5 text-label">
          {answer.capabilities.map((c) => (
            <li key={String(c.template_id)}>{String(c.description)}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function AssistantPage() {
  const [ask, asking] = useAskMutation();
  const capabilities = useCapabilitiesQuery();
  const status = useSystemStatusQuery();
  const [question, setQuestion] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const [wantBriefing, setWantBriefing] = useState(false);
  // Reports first: chosen from a list, they always answer; a typed question can miss.
  const [tab, setTab] = useState<"reports" | "ask">("reports");
  const [report, setReport] = useState<Report | null>(null);
  const briefing = useBriefingQuery(undefined, { skip: !wantBriefing });

  const examples = (capabilities.data?.capabilities ?? [])
    .flatMap((c) => (Array.isArray(c.examples) ? (c.examples as string[]) : []))
    .slice(0, 6);

  const submit = async (text: string) => {
    const q = text.trim();
    if (!q) return;
    setQuestion("");
    try {
      const answer = await ask(q).unwrap();
      setTurns((t) => [{ question: q, answer }, ...t]);
    } catch (err) {
      setTurns((t) => [{ question: q, error: refusal(err, "No answer came back.") }, ...t]);
    }
  };

  return (
    <>
      <div className={cx(PAGE, "py-8 font-ui print:hidden")}>
        <header>
          <h1 className="text-headline">Assistant</h1>
          <p className="mt-1 text-body text-ink-muted">
            Reports and questions about the estate&apos;s incidents, worked out from its own records on this
            server.
          </p>
        </header>

        <div role="tablist" aria-label="Assistant" className="mt-6 flex gap-1 border-b border-line">
          {(
            [
              ["reports", "Reports"],
              ["ask", "Ask a question"],
            ] as const
          ).map(([id, label]) => (
            <button
              key={id}
              type="button"
              role="tab"
              id={`tab-${id}`}
              aria-selected={tab === id}
              aria-controls={`panel-${id}`}
              onClick={() => setTab(id)}
              className={cx(
                "-mb-px border-b-2 px-4 py-2 text-body transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus",
                tab === id
                  ? "border-action font-semibold text-ink"
                  : "border-transparent text-ink-muted hover:text-ink",
              )}
            >
              {label}
            </button>
          ))}
        </div>

        {tab === "reports" && (
          <div role="tabpanel" id="panel-reports" aria-labelledby="tab-reports" className="mt-6">
            <ReportsPanel onReport={setReport} />
          </div>
        )}

        {tab === "ask" && (
          <div role="tabpanel" id="panel-ask" aria-labelledby="tab-ask">
            {status.data?.uplink.state === "down" && (
              <p
                role="status"
                className="mt-4 rounded-soft bg-panel px-4 py-2 text-label ring-1 ring-inset ring-line"
              >
                The internet link is down. Nothing changes here: every answer is worked out on this server.
              </p>
            )}

            <form
              className="mt-6 flex gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                void submit(question);
              }}
            >
              <label className="sr-only" htmlFor="question">
                Your question
              </label>
              <input
                id="question"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                maxLength={500}
                placeholder="How many incidents last week?"
                className="min-w-0 flex-1 rounded-soft bg-raised px-3 py-2 text-body ring-1 ring-inset ring-line-strong focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
              />
              <Button variant="primary" type="submit" disabled={!question.trim() || asking.isLoading}>
                Ask
              </Button>
            </form>
            <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
              <UsageLine />
              <Button
                size="sm"
                icon={<Sunrise aria-hidden className="size-4" />}
                onClick={() => setWantBriefing(true)}
              >
                The shift briefing
              </Button>
            </div>

            {turns.length === 0 && examples.length > 0 && (
              <div className="mt-6">
                <p className="text-label text-ink-muted">For example:</p>
                <ul className="mt-2 flex flex-wrap gap-2">
                  {examples.map((e) => (
                    <li key={e}>
                      <button
                        type="button"
                        onClick={() => void submit(e)}
                        className="rounded-full px-3 py-1 text-label ring-1 ring-inset ring-line-strong hover:bg-line/40 focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
                      >
                        {e}
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {wantBriefing && briefing.data && (
              <section aria-labelledby="briefing" className="mt-8">
                <h2 id="briefing" className="text-title">
                  The shift briefing
                </h2>
                <p className="text-caption text-ink-muted">
                  {briefing.data.scheduled
                    ? "The one written at the shift's change, the same for everyone."
                    : "Worked out just now for you."}
                </p>
                <div className="mt-2">
                  <AssistantText text={briefing.data.briefing} generation={briefing.data.generation} />
                </div>
              </section>
            )}

            <ol aria-label="Answers" className="mt-8 space-y-8">
              {turns.map((t, n) => (
                <li key={turns.length - n} className="space-y-2">
                  <p className="text-body font-medium">{t.question}</p>
                  {t.answer && <AnswerView answer={t.answer} />}
                  {t.error && (
                    <p role="alert" className="text-label text-sev-high">
                      {t.error}
                    </p>
                  )}
                </li>
              ))}
            </ol>
          </div>
        )}
      </div>
      {tab === "reports" && report && <ReportView report={report} paper />}
    </>
  );
}
