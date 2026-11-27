import * as Menu from "@radix-ui/react-dropdown-menu";
import { MoreHorizontal, Search, UserPlus } from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";

import { PAGE, ROLE_LABEL } from "@/app/shell/screens";
import { QueryState } from "@/app/states/QueryState";
import { pakistanDateTime, pakistanTime } from "@/app/time";
import { Button, ConfirmDialog, FIELD, MultiSelect, cx } from "@/design-system";
import { useAppSelector } from "@/store";
import type { Account, Role } from "@/types";

import { AccountFormDialog, PasswordDialog } from "./AccountDialogs";
import { AdminNav } from "./AdminNav";
import {
  refusal,
  useAccountActionMutation,
  useAccountsQuery,
  useEmailSetupQuery,
  useSendInvitationMutation,
  type AccountAction,
} from "./api";

/**
 * Accounts (F2, scene 2; B2, FR-M13-02).
 *
 * Who can sign in, and as what. The administrator creates accounts with a
 * first password the person replaces (FR-M01-19), edits them, sets a new first
 * password, locks and unlocks, and deactivates and reactivates; accounts are
 * never deleted, so the audit log always names a person. Locking, deactivating,
 * a new password and a role change each sign the person out everywhere
 * (FR-M01-13), and the screen says so before and after. The administrator's own
 * account cannot be locked, deactivated, demoted or reset from here.
 */

const ROLES: Role[] = ["ADMIN", "OPERATOR", "SECURITY_COMMAND", "FIELD_GUARD", "SOCIETY_MANAGER"];

/**
 * The states an account can be in, in the order they matter. More than one can
 * hold (a locked account can also owe a password change); "active" is none.
 */
type State =
  | "deactivated"
  | "locked"
  | "paused"
  | "invited"
  | "inviteExpired"
  | "pending"
  | "noAuthenticator"
  | "active";

function statesOf(a: Account): State[] {
  const states: State[] = [];
  if (!a.is_active) states.push("deactivated");
  if (a.locked_by_admin) states.push("locked");
  if (a.paused_until) states.push("paused");
  if (a.invitation === "pending" && a.is_active) states.push("invited");
  if (a.invitation === "expired" && a.is_active) states.push("inviteExpired");
  if (a.must_change_password && a.is_active) states.push("pending");
  if (a.is_active && SECOND_FACTOR_ROLES.has(a.role) && !a.totp_enabled) states.push("noAuthenticator");
  return states.length ? states : ["active"];
}

/** Each state in words, for the filter and, `paused` aside, the board. */
const STATE_WORDS: Record<State, string> = {
  active: "Active",
  invited: "Invited, not yet accepted",
  inviteExpired: "Invitation expired",
  pending: "Password change pending",
  noAuthenticator: "Authenticator set up at next sign-in",
  paused: "Paused",
  locked: "Locked",
  deactivated: "Deactivated",
};

/**
 * The status filter, several states at once. Deactivated accounts stay for the
 * audit log's sake (never deleted), so an estate with staff turnover gathers
 * them; the default ticks every state but that one. A deactivated account
 * shows only when *Deactivated* is ticked, whatever else it owed.
 */
const STATUS_ORDER: State[] = [
  "active",
  "invited",
  "inviteExpired",
  "pending",
  "noAuthenticator",
  "locked",
  "paused",
  "deactivated",
];
const CURRENT: State[] = STATUS_ORDER.filter((s) => s !== "deactivated");

function hasStatus(a: Account, wanted: readonly State[]): boolean {
  if (wanted.length === 0) return true;
  const states = statesOf(a);
  if (states.includes("deactivated")) return wanted.includes("deactivated");
  return states.some((s) => wanted.includes(s));
}

function same<T>(a: readonly T[], b: readonly T[]): boolean {
  return a.length === b.length && a.every((v) => b.includes(v));
}

function statusSummary(wanted: readonly State[]): string {
  if (same(wanted, CURRENT)) return "Current accounts";
  if (wanted.length === 0 || wanted.length === STATUS_ORDER.length) return "All accounts";
  if (wanted.length <= 2)
    return STATUS_ORDER.filter((s) => wanted.includes(s))
      .map((s) => STATE_WORDS[s])
      .join(", ");
  return `${wanted.length} statuses`;
}

function roleSummary(wanted: readonly Role[]): string {
  if (wanted.length === 0 || wanted.length === ROLES.length) return "All roles";
  if (wanted.length <= 2)
    return ROLES.filter((r) => wanted.includes(r))
      .map((r) => ROLE_LABEL[r])
      .join(", ");
  return `${wanted.length} roles`;
}

type Confirming = { account: Account; action: Extract<AccountAction, "lock" | "deactivate" | "totp/reset"> };

/** The roles that must give an authenticator code (FR-M01-12). */
const SECOND_FACTOR_ROLES: ReadonlySet<Role> = new Set(["ADMIN", "SECURITY_COMMAND"]);

const CONFIRM_TEXT = {
  lock: {
    title: (a: Account) => `Lock ${a.full_name}'s account?`,
    body: (a: Account) =>
      `${a.full_name} is signed out everywhere now and cannot sign in until an administrator unlocks the account.`,
    confirm: "Lock account",
    done: (a: Account) => `${a.full_name}'s account is locked, and they were signed out everywhere.`,
  },
  deactivate: {
    title: (a: Account) => `Deactivate ${a.full_name}'s account?`,
    body: (a: Account) =>
      `${a.full_name} is signed out everywhere and can no longer sign in. Their history stays, and the account can be reactivated.`,
    confirm: "Deactivate",
    done: (a: Account) => `${a.full_name}'s account is deactivated.`,
  },
  "totp/reset": {
    title: (a: Account) => `Reset ${a.full_name}'s authenticator?`,
    body: (a: Account) =>
      `For a lost or replaced phone. ${a.full_name} is signed out everywhere and sets up a new authenticator at their next sign-in.`,
    confirm: "Reset authenticator",
    done: (a: Account) =>
      `${a.full_name}'s authenticator is reset; they set up a new one at their next sign-in.`,
  },
};

export default function AccountsPage() {
  const accounts = useAccountsQuery();
  const myId = useAppSelector((s) => s.auth.user?.user_id);
  const [find, setFind] = useState("");
  const [roleFilter, setRoleFilter] = useState<Role[]>([]);
  const [statusFilter, setStatusFilter] = useState<State[]>(CURRENT);
  const [notice, setNotice] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<Account | null>(null);
  const [resetting, setResetting] = useState<Account | null>(null);
  const [confirming, setConfirming] = useState<Confirming | null>(null);
  const [confirmError, setConfirmError] = useState<string | null>(null);
  const [act, acting] = useAccountActionMutation();
  const [invite, inviting] = useSendInvitationMutation();
  const emailReady = useEmailSetupQuery().data?.configured === true;

  const shown = useMemo(() => {
    const needle = find.trim().toLowerCase();
    return (accounts.data ?? []).filter(
      (a) =>
        hasStatus(a, statusFilter) &&
        (roleFilter.length === 0 || roleFilter.includes(a.role)) &&
        (!needle ||
          a.full_name.toLowerCase().includes(needle) ||
          a.email.includes(needle) ||
          a.badge_number.toLowerCase().includes(needle)),
    );
  }, [accounts.data, find, roleFilter, statusFilter]);

  // A role nobody holds is not a count on the tab (FR-M13-16); it is said here.
  const all = accounts.data;
  const missingRoles = all ? ROLES.filter((r) => !all.some((a) => a.is_active && a.role === r)) : [];

  const run = async (account: Account, action: AccountAction, message: string) => {
    try {
      await act({ id: account.user_id, action }).unwrap();
      setNotice(message);
      return true;
    } catch (err) {
      setNotice(refusal(err, "That change could not be made. Try again."));
      return false;
    }
  };

  const inviteAgain = async (account: Account) => {
    try {
      const answer = await invite(account.user_id).unwrap();
      setNotice(
        answer.sent
          ? `A new invitation is on its way to ${account.email}. The earlier link no longer works.`
          : `The invitation to ${account.email} could not be sent: ${answer.problem ?? "the mail server did not accept it."}`,
      );
    } catch (err) {
      setNotice(refusal(err, "The invitation could not be sent. Try again."));
    }
  };

  const confirmNow = async () => {
    if (!confirming) return;
    const { account, action } = confirming;
    setConfirmError(null);
    try {
      await act({ id: account.user_id, action }).unwrap();
      setNotice(CONFIRM_TEXT[action].done(account));
      setConfirming(null);
    } catch (err) {
      setConfirmError(refusal(err, "That change could not be made. Try again."));
    }
  };

  return (
    <div className={cx(PAGE, "py-8 font-ui")}>
      <AdminNav />
      <header className="mt-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-headline">Accounts</h1>
          <p className="mt-1 text-body text-ink-muted">
            Who can sign in to Nigraan, and what each person can do.
          </p>
        </div>
        <Button
          variant="primary"
          icon={<UserPlus aria-hidden className="size-4" />}
          onClick={() => setCreating(true)}
        >
          New account
        </Button>
      </header>

      {missingRoles.length > 0 && (
        <p className="mt-5 flex items-center gap-2 text-body">
          <span aria-hidden className="size-2 shrink-0 rounded-full bg-sev-high" />
          No active {missingRoles.map((r) => ROLE_LABEL[r].toLowerCase()).join(", ")} account yet.
        </p>
      )}

      {notice && (
        <p
          role="status"
          className="mt-5 rounded-soft bg-panel px-3 py-2 text-label ring-1 ring-inset ring-line"
        >
          {notice}
        </p>
      )}

      <div className="mt-6 flex flex-wrap gap-3">
        <div className="relative w-full max-w-[320px]">
          <label htmlFor="find" className="sr-only">
            Find an account
          </label>
          <Search
            aria-hidden
            className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-ink-muted"
          />
          <input
            id="find"
            type="search"
            placeholder="Name, email or badge"
            value={find}
            onChange={(e) => setFind(e.target.value)}
            className={cx(FIELD, "pl-9")}
          />
        </div>
        <MultiSelect
          label="Role"
          options={ROLES.map((r) => ({
            value: r,
            label: ROLE_LABEL[r],
            count: (accounts.data ?? []).filter((a) => a.role === r && hasStatus(a, statusFilter)).length,
          }))}
          selected={roleFilter}
          onChange={setRoleFilter}
          summary={roleSummary(roleFilter)}
          className="w-[270px]"
        />
        <MultiSelect
          label="Status"
          options={STATUS_ORDER.map((st) => ({
            value: st,
            label: STATE_WORDS[st],
            count: (accounts.data ?? []).filter(
              (a) => hasStatus(a, [st]) && (roleFilter.length === 0 || roleFilter.includes(a.role)),
            ).length,
          }))}
          selected={statusFilter}
          onChange={setStatusFilter}
          summary={statusSummary(statusFilter)}
          reset={CURRENT}
          className="w-[260px]"
        />
      </div>

      <div className="mt-4">
        <QueryState
          query={accounts}
          loading="Loading accounts"
          empty={{ title: "No accounts", body: "Create the first one with New account." }}
          isEmpty={(rows) => rows.length === 0}
        >
          {() =>
            shown.length === 0 ? (
              <p className="py-10 text-center text-body text-ink-muted">No account matches.</p>
            ) : (
              <div className="overflow-x-auto rounded-soft ring-1 ring-inset ring-line">
                <table className="w-full min-w-[760px] text-left">
                  <caption className="sr-only">Accounts</caption>
                  <thead className="border-b border-line-strong bg-panel text-caption uppercase tracking-[0.08em] text-ink-muted">
                    <tr>
                      <th scope="col" className="px-4 py-2.5 font-medium">
                        Person
                      </th>
                      <th scope="col" className="px-4 py-2.5 font-medium">
                        Role
                      </th>
                      <th scope="col" className="px-4 py-2.5 font-medium">
                        Status
                      </th>
                      <th scope="col" className="px-4 py-2.5 font-medium">
                        Last sign-in
                      </th>
                      <th scope="col" className="px-4 py-2.5">
                        <span className="sr-only">Actions</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {shown.map((a) => (
                      <AccountRow
                        key={a.user_id}
                        account={a}
                        isSelf={a.user_id === myId}
                        busy={acting.isLoading || inviting.isLoading}
                        canInvite={emailReady && !a.last_login && a.is_active && !a.locked_by_admin}
                        onInvite={() => void inviteAgain(a)}
                        onEdit={() => setEditing(a)}
                        onReset={() => setResetting(a)}
                        onLock={() => setConfirming({ account: a, action: "lock" })}
                        onDeactivate={() => setConfirming({ account: a, action: "deactivate" })}
                        onResetAuthenticator={() => setConfirming({ account: a, action: "totp/reset" })}
                        onUnlock={() => run(a, "unlock", `${a.full_name}'s account is unlocked.`)}
                        onReactivate={() => run(a, "reactivate", `${a.full_name}'s account is active again.`)}
                      />
                    ))}
                  </tbody>
                </table>
              </div>
            )
          }
        </QueryState>
      </div>

      {creating && <AccountFormDialog key="new" open onOpenChange={setCreating} onSaved={setNotice} />}
      {editing && (
        <AccountFormDialog
          key={editing.user_id}
          open
          account={editing}
          isSelf={editing.user_id === myId}
          onOpenChange={(open) => !open && setEditing(null)}
          onSaved={setNotice}
        />
      )}
      <PasswordDialog
        key={resetting?.user_id ?? "none"}
        account={resetting}
        onOpenChange={(open) => !open && setResetting(null)}
        onSaved={setNotice}
      />
      {confirming && (
        <ConfirmDialog
          open
          onOpenChange={(open) => {
            if (!open) {
              setConfirming(null);
              setConfirmError(null);
            }
          }}
          title={CONFIRM_TEXT[confirming.action].title(confirming.account)}
          body={CONFIRM_TEXT[confirming.action].body(confirming.account)}
          confirm={CONFIRM_TEXT[confirming.action].confirm}
          onConfirm={() => void confirmNow()}
          busy={acting.isLoading}
          error={confirmError}
        />
      )}
    </div>
  );
}

interface RowProps {
  account: Account;
  isSelf: boolean;
  busy: boolean;
  /** Never signed in, active and not locked, with email set up: an invitation can go (again). */
  canInvite: boolean;
  onInvite: () => void;
  onEdit: () => void;
  onReset: () => void;
  onLock: () => void;
  onUnlock: () => void;
  onDeactivate: () => void;
  onReactivate: () => void;
  onResetAuthenticator: () => void;
}

function AccountRow({ account: a, isSelf, busy, canInvite, ...on }: RowProps) {
  return (
    <tr className={cx("align-middle", !a.is_active && "text-ink-muted")}>
      <td className="px-4 py-3">
        <div className="text-body font-medium">
          {a.full_name}
          {isSelf && <span className="ml-2 text-caption font-normal text-ink-muted">(you)</span>}
        </div>
        <div className="font-data text-caption text-ink-muted">{a.email}</div>
        <div className="font-data text-caption text-ink-muted">{a.badge_number}</div>
      </td>
      <td className="px-4 py-3 text-body">{ROLE_LABEL[a.role]}</td>
      <td className="px-4 py-3">
        <Status account={a} />
      </td>
      <td className="px-4 py-3 text-label tabular-nums">
        {a.last_login ? (
          pakistanDateTime(new Date(a.last_login))
        ) : (
          <span className="text-ink-muted">Never</span>
        )}
      </td>
      <td className="w-14 px-4 py-3 text-right">
        <Menu.Root>
          <Menu.Trigger asChild>
            <Button
              variant="quiet"
              disabled={busy}
              aria-label={`Manage ${a.full_name}`}
              title="Manage"
              className="w-9 justify-center px-0 data-[state=open]:bg-raised data-[state=open]:text-ink"
              icon={<MoreHorizontal aria-hidden className="size-5" />}
            />
          </Menu.Trigger>
          <Menu.Portal>
            <Menu.Content
              align="end"
              sideOffset={4}
              className="z-40 min-w-[200px] rounded-soft bg-raised p-1 font-ui text-ink ring-1 ring-line-strong"
            >
              <Item onSelect={on.onEdit}>Edit details</Item>
              {canInvite && !isSelf && (
                <Item onSelect={on.onInvite}>
                  {a.invitation ? "Send invitation again" : "Email an invitation"}
                </Item>
              )}
              <Item onSelect={on.onReset} disabled={isSelf}>
                Set a new password
              </Item>
              <Item onSelect={on.onResetAuthenticator} disabled={isSelf || !a.totp_enabled}>
                Reset authenticator
              </Item>
              <Menu.Separator className="my-1 h-px bg-line" />
              {a.locked_by_admin || a.paused_until ? (
                <Item onSelect={on.onUnlock}>Unlock</Item>
              ) : (
                <Item onSelect={on.onLock} disabled={isSelf || !a.is_active}>
                  Lock
                </Item>
              )}
              {a.is_active ? (
                <Item onSelect={on.onDeactivate} disabled={isSelf}>
                  Deactivate
                </Item>
              ) : (
                <Item onSelect={on.onReactivate}>Reactivate</Item>
              )}
              {isSelf && (
                <p className="px-2 pb-1 pt-1.5 text-caption text-ink-muted">
                  Your own account can only be edited.
                </p>
              )}
            </Menu.Content>
          </Menu.Portal>
        </Menu.Root>
      </td>
    </tr>
  );
}

function Item({
  children,
  onSelect,
  disabled,
}: {
  children: ReactNode;
  onSelect: () => void;
  disabled?: boolean;
}) {
  return (
    <Menu.Item
      disabled={disabled}
      onSelect={onSelect}
      className="cursor-default select-none rounded-tight px-2 py-1.5 text-label outline-none data-[disabled]:opacity-50 data-[highlighted]:bg-line/60"
    >
      {children}
    </Menu.Item>
  );
}

const STATE_LOOK: Record<State, { dot: string; text?: string }> = {
  active: { dot: "bg-cam-healthy" },
  invited: { dot: "bg-sev-medium" },
  inviteExpired: { dot: "bg-sev-high" },
  pending: { dot: "bg-sev-medium" },
  noAuthenticator: { dot: "bg-sev-medium" },
  paused: { dot: "bg-sev-high" },
  locked: { dot: "bg-sev-critical", text: "font-medium text-sev-critical" },
  deactivated: { dot: "bg-ink-muted", text: "text-ink-muted" },
};

/** Each state as a word beside a dot, never a colour alone (NFR-USA-6). */
function Status({ account: a }: { account: Account }) {
  const words: Record<State, string> = {
    ...STATE_WORDS,
    paused: a.paused_until ? `Paused until ${pakistanTime(new Date(a.paused_until)).slice(0, 5)}` : "Paused",
  };
  return (
    <ul className="space-y-1">
      {statesOf(a).map((state) => (
        <li key={state} className={cx("flex items-center gap-2 text-label", STATE_LOOK[state].text)}>
          <span aria-hidden className={cx("size-2 shrink-0 rounded-full", STATE_LOOK[state].dot)} />
          {words[state]}
        </li>
      ))}
    </ul>
  );
}
