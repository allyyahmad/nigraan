import { Download } from "lucide-react";
import { useState } from "react";

import { PAGE } from "@/app/shell/screens";
import { QueryState } from "@/app/states/QueryState";
import { pakistanDateTime } from "@/app/time";
import { Button, FIELD, Field, Select, cx } from "@/design-system";
import type { AuditEntry } from "@/types";

import { AdminNav } from "./AdminNav";
import { useAccountsQuery, useAuditActionsQuery, useAuditLogsQuery, type AuditFilter } from "./api";

/**
 * The audit log (F2, scene 7; B4, FR-M13-06): who did what, and when, newest
 * first, filtered by dates, action and person, a page at a time, and as CSV
 * for a committee or an investigation. Downloading is itself recorded.
 */

const PAGE_SIZE = 50;

/** Dates in the form are days in Pakistan; the API takes instants. */
function startOfDay(date: string): string {
  return new Date(`${date}T00:00:00+05:00`).toISOString();
}

function query(filter: AuditFilter): string {
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(filter)) if (v !== undefined && v !== "") params.set(k, String(v));
  return params.toString();
}

export default function AuditLogPage() {
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [action, setAction] = useState("");
  const [actor, setActor] = useState("");
  const [offset, setOffset] = useState(0);
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState<string | null>(null);

  const filter: AuditFilter = {
    since: from ? startOfDay(from) : undefined,
    // Through the end of the day picked.
    until: to ? new Date(new Date(startOfDay(to)).getTime() + 86_400_000).toISOString() : undefined,
    action: action || undefined,
    actor: actor || undefined,
  };
  const logs = useAuditLogsQuery({ ...filter, limit: PAGE_SIZE, offset });
  const actions = useAuditActionsQuery();
  const accounts = useAccountsQuery();

  const download = async () => {
    setDownloading(true);
    setDownloadError(null);
    try {
      const response = await fetch(`/api/v1/admin/audit-logs/export?${query(filter)}`, {
        credentials: "include",
      });
      if (!response.ok) throw new Error(String(response.status));
      const url = URL.createObjectURL(await response.blob());
      const a = document.createElement("a");
      a.href = url;
      a.download = "nigraan-audit-log.csv";
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      setDownloadError("The download did not work. Try again.");
    } finally {
      setDownloading(false);
    }
  };

  const reset = (apply: () => void) => {
    apply();
    setOffset(0);
  };

  return (
    <div className={cx(PAGE, "py-8 font-ui")}>
      <AdminNav />
      <header className="mt-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-headline">Audit log</h1>
          <p className="mt-1 text-body text-ink-muted">
            Who did what, and when. Every sign-in and every change is here.
          </p>
        </div>
        <Button
          icon={<Download aria-hidden className="size-4" />}
          onClick={() => void download()}
          disabled={downloading}
        >
          {downloading ? "Preparing…" : "Download CSV"}
        </Button>
      </header>
      {downloadError && (
        <p role="alert" className="mt-4 text-label text-sev-high">
          {downloadError}
        </p>
      )}

      <div className="mt-6 grid gap-3 sm:grid-cols-4">
        <Field id="audit-from" label="From">
          <input
            id="audit-from"
            type="date"
            value={from}
            onChange={(e) => reset(() => setFrom(e.target.value))}
            className={FIELD}
          />
        </Field>
        <Field id="audit-to" label="To">
          <input
            id="audit-to"
            type="date"
            value={to}
            onChange={(e) => reset(() => setTo(e.target.value))}
            className={FIELD}
          />
        </Field>
        <Field id="audit-action" label="Action">
          <Select id="audit-action" value={action} onChange={(e) => reset(() => setAction(e.target.value))}>
            <option value="">Any action</option>
            {(actions.data ?? []).map((a) => (
              <option key={a} value={a}>
                {actionWords(a)}
              </option>
            ))}
          </Select>
        </Field>
        <Field id="audit-actor" label="Person">
          <Select id="audit-actor" value={actor} onChange={(e) => reset(() => setActor(e.target.value))}>
            <option value="">Anyone</option>
            {(accounts.data ?? []).map((a) => (
              <option key={a.user_id} value={a.user_id}>
                {a.full_name} ({a.badge_number})
              </option>
            ))}
          </Select>
        </Field>
      </div>

      <div className="mt-4">
        <QueryState
          query={logs}
          loading="Reading the audit log"
          empty={{ title: "Nothing recorded", body: "No entry matches these filters." }}
          isEmpty={(page) => page.items.length === 0}
        >
          {(page) => (
            <>
              <div className="overflow-x-auto rounded-soft ring-1 ring-inset ring-line">
                <table className="w-full min-w-[860px] text-left">
                  <caption className="sr-only">Audit log</caption>
                  <thead className="border-b border-line-strong bg-panel text-caption uppercase tracking-[0.08em] text-ink-muted">
                    <tr>
                      <th scope="col" className="px-4 py-2.5 font-medium">
                        When
                      </th>
                      <th scope="col" className="px-4 py-2.5 font-medium">
                        Action
                      </th>
                      <th scope="col" className="px-4 py-2.5 font-medium">
                        Person
                      </th>
                      <th scope="col" className="px-4 py-2.5 font-medium">
                        Address
                      </th>
                      <th scope="col" className="px-4 py-2.5 font-medium">
                        Details
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {page.items.map((e) => (
                      <Entry key={e.log_id} entry={e} />
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="mt-3 flex items-center justify-between text-label text-ink-muted">
                <span>
                  {offset + 1} to {offset + page.items.length} of {page.total.toLocaleString("en-GB")}
                </span>
                <div className="flex gap-2">
                  <Button
                    size="sm"
                    disabled={offset === 0}
                    onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
                  >
                    Newer
                  </Button>
                  <Button
                    size="sm"
                    disabled={offset + PAGE_SIZE >= page.total}
                    onClick={() => setOffset(offset + PAGE_SIZE)}
                  >
                    Older
                  </Button>
                </div>
              </div>
            </>
          )}
        </QueryState>
      </div>
    </div>
  );
}

/** The actions in words. Anything not listed is spelled out from its code. */
const ACTION_WORDS: Record<string, string> = {
  LOGIN: "Signed in",
  LOGIN_FAILED: "Sign-in refused",
  LOGIN_LOCKED: "Account locked after failed sign-ins",
  LOGOUT: "Signed out",
  SIGN_IN_SECOND_FACTOR: "Second sign-in step passed",
  TOTP_ENROLLED: "Authenticator set up",
  TOTP_FAILED: "Authenticator code refused",
  TOTP_RECOVERY_CODE_USED: "Recovery code used",
  TOTP_RESET_VIA_CONSOLE: "Authenticator reset by an administrator",
  TOKEN_REFRESHED: "Session renewed",
  REFRESH_TOKEN_REUSE: "Old session token reused (session ended)",
  SESSION_ENDED: "Session ended",
  SESSION_REVOKED: "Session revoked",
  PASSWORD_CHANGED: "Password changed",
  PASSWORD_CHANGE_REFUSED: "Password change refused",
  PASSWORD_LINK_REFUSED: "Password link refused",
  PASSWORD_RESET_REQUESTED: "Password reset requested",
  PASSWORD_RESET_BY_EMAIL: "Password reset by email",
  PASSWORD_RESET_VIA_CONSOLE: "Password reset by an administrator",
  ACCOUNT_UNLOCKED_VIA_CONSOLE: "Account unlocked by an administrator",
  INVITATION_ACCEPTED: "Invitation accepted",
  PERMISSION_DENIED: "Refused: not allowed for this role",
  CSRF_REJECTED: "Refused: request from another site",
  INCIDENT_CREATED: "Incident raised",
  INCIDENT_TRANSITION: "Incident moved on",
  INCIDENT_TRANSITION_DENIED: "Incident change refused",
  INCIDENT_TRANSITION_REPLAYED: "Incident change repeated (ignored)",
  EVIDENCE_PRESERVED: "Evidence preserved",
  EVIDENCE_CASE_RELEASED: "Evidence released",
  AUDIT_LOG_EXPORTED: "Audit log downloaded",
  EMAIL_TEST_SENT: "Test email sent",
  AUTHORISED_GUARD: "Guard authorised",
  DEMO_RESET: "Estate reset for a demonstration",
  LOOKOUT_SHARED: "Suspects shared with the guards on duty",
  LOOKOUT_STOPPED: "Stopped sharing suspects with the guards",
};

function actionWords(code: string): string {
  if (ACTION_WORDS[code]) return ACTION_WORDS[code];
  const words = code.toLowerCase().replaceAll("_", " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** `{"step":"code","client":"web"}` as "step: code · client: web". */
function detailWords(details: Record<string, unknown> | null | undefined): string {
  if (!details) return "";
  return Object.entries(details)
    .map(([key, value]) => {
      const shown =
        value === null || value === undefined
          ? "none"
          : typeof value === "object"
            ? JSON.stringify(value)
            : String(value);
      return `${key.replaceAll("_", " ")}: ${shown}`;
    })
    .join(" · ");
}

function Entry({ entry: e }: { entry: AuditEntry }) {
  const raw = e.details ? JSON.stringify(e.details) : "";
  const details = detailWords(e.details as Record<string, unknown> | null);
  return (
    <tr className="align-top">
      <td className="whitespace-nowrap px-4 py-2.5 text-label tabular-nums">
        {pakistanDateTime(new Date(e.ts))}
      </td>
      <td className="px-4 py-2.5 text-label" title={e.action}>
        {actionWords(e.action)}
      </td>
      <td className="px-4 py-2.5 text-label">
        {e.actor_name ?? <span className="text-ink-muted">System</span>}
      </td>
      <td className="px-4 py-2.5 font-data text-caption text-ink-muted">{e.ip_address ?? ""}</td>
      <td className="max-w-[420px] px-4 py-2.5 text-caption text-ink-muted">
        <span className="line-clamp-2 break-words" title={raw}>
          {details}
        </span>
      </td>
    </tr>
  );
}
