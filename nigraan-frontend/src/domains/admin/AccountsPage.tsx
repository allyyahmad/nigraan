import * as Menu from "@radix-ui/react-dropdown-menu";
import { Ban, ChevronDown, Clock, KeyRound, Lock, Search, UserPlus } from "lucide-react";
import { useMemo, useState, type ReactNode } from "react";

import { ROLE_LABEL } from "@/app/shell/screens";
import { QueryState } from "@/app/states/QueryState";
import { pakistanDateTime, pakistanTime } from "@/app/time";
import { Button, ConfirmDialog, FIELD, cx } from "@/design-system";
import { useAppSelector } from "@/store";
import type { Account, Role } from "@/types";

import { AccountFormDialog, PasswordDialog } from "./AccountDialogs";
import { refusal, useAccountActionMutation, useAccountsQuery, type AccountAction } from "./api";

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

type Confirming = { account: Account; action: Extract<AccountAction, "lock" | "deactivate"> };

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
};

export default function AccountsPage() {
  const accounts = useAccountsQuery();
  const myId = useAppSelector((s) => s.auth.user?.user_id);
  const [find, setFind] = useState("");
  const [roleFilter, setRoleFilter] = useState<Role | "ALL">("ALL");
  // Deactivated accounts stay for the audit log's sake (never deleted), so an
  // estate with staff turnover gathers them; they are out of the way by default.
  const [showDeactivated, setShowDeactivated] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [editing, setEditing] = useState<Account | null>(null);
  const [resetting, setResetting] = useState<Account | null>(null);
  const [confirming, setConfirming] = useState<Confirming | null>(null);
  const [confirmError, setConfirmError] = useState<string | null>(null);
  const [act, acting] = useAccountActionMutation();

  const shown = useMemo(() => {
    const needle = find.trim().toLowerCase();
    return (accounts.data ?? []).filter(
      (a) =>
        (showDeactivated || a.is_active) &&
        (roleFilter === "ALL" || a.role === roleFilter) &&
        (!needle ||
          a.full_name.toLowerCase().includes(needle) ||
          a.email.includes(needle) ||
          (a.badge_number ?? "").toLowerCase().includes(needle)),
    );
  }, [accounts.data, find, roleFilter, showDeactivated]);
  const deactivated = (accounts.data ?? []).filter((a) => !a.is_active).length;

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
    <div className="mx-auto max-w-[1120px] px-6 py-8 font-ui">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-caption uppercase tracking-[0.12em] text-ink-muted">Administration</p>
          <h1 className="mt-1 text-headline">Accounts</h1>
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
        <label htmlFor="role-filter" className="sr-only">
          Role
        </label>
        <select
          id="role-filter"
          value={roleFilter}
          onChange={(e) => setRoleFilter(e.target.value as Role | "ALL")}
          className={cx(FIELD, "w-auto min-w-[180px]")}
        >
          <option value="ALL">All roles</option>
          {ROLES.map((r) => (
            <option key={r} value={r}>
              {ROLE_LABEL[r]}
            </option>
          ))}
        </select>
        {deactivated > 0 && (
          <label className="flex items-center gap-2 text-label text-ink-muted">
            <input
              type="checkbox"
              checked={showDeactivated}
              onChange={(e) => setShowDeactivated(e.target.checked)}
              className="size-4 accent-ink"
            />
            Show deactivated ({deactivated})
          </label>
        )}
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
                  <thead className="border-b border-line bg-panel text-caption uppercase tracking-[0.08em] text-ink-muted">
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
                        busy={acting.isLoading}
                        onEdit={() => setEditing(a)}
                        onReset={() => setResetting(a)}
                        onLock={() => setConfirming({ account: a, action: "lock" })}
                        onDeactivate={() => setConfirming({ account: a, action: "deactivate" })}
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
  onEdit: () => void;
  onReset: () => void;
  onLock: () => void;
  onUnlock: () => void;
  onDeactivate: () => void;
  onReactivate: () => void;
}

function AccountRow({ account: a, isSelf, busy, ...on }: RowProps) {
  return (
    <tr className={cx("align-top", !a.is_active && "text-ink-muted")}>
      <td className="px-4 py-3">
        <div className="text-body font-medium">
          {a.full_name}
          {isSelf && <span className="ml-2 text-caption font-normal text-ink-muted">(you)</span>}
        </div>
        <div className="font-data text-caption text-ink-muted">{a.email}</div>
        {a.badge_number && <div className="text-caption text-ink-muted">Badge {a.badge_number}</div>}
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
      <td className="px-4 py-3 text-right">
        <Menu.Root>
          <Menu.Trigger asChild>
            <Button
              size="sm"
              disabled={busy}
              aria-label={`Manage ${a.full_name}`}
              icon={<ChevronDown aria-hidden className="size-4" />}
            >
              Manage
            </Button>
          </Menu.Trigger>
          <Menu.Portal>
            <Menu.Content
              align="end"
              sideOffset={4}
              className="z-40 min-w-[200px] rounded-soft bg-raised p-1 font-ui text-ink ring-1 ring-line-strong"
            >
              <Item onSelect={on.onEdit}>Edit details</Item>
              <Item onSelect={on.onReset} disabled={isSelf}>
                Set a new password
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

/** Each state as a word with an icon, never a colour alone (NFR-USA-6). */
function Status({ account: a }: { account: Account }) {
  const tags: ReactNode[] = [];
  if (!a.is_active)
    tags.push(
      <Tag key="off" icon={<Ban aria-hidden className="size-3.5" />}>
        Deactivated
      </Tag>,
    );
  if (a.locked_by_admin)
    tags.push(
      <Tag key="lock" icon={<Lock aria-hidden className="size-3.5" />}>
        Locked
      </Tag>,
    );
  if (a.paused_until)
    tags.push(
      <Tag key="pause" icon={<Clock aria-hidden className="size-3.5" />}>
        Paused until {pakistanTime(new Date(a.paused_until)).slice(0, 5)}
      </Tag>,
    );
  if (a.must_change_password && a.is_active)
    tags.push(
      <Tag key="pw" icon={<KeyRound aria-hidden className="size-3.5" />}>
        Password change pending
      </Tag>,
    );
  if (tags.length === 0)
    return (
      <span className="inline-flex items-center gap-1.5 text-label">
        <span aria-hidden className="size-2 rounded-full bg-cam-healthy" />
        Active
      </span>
    );
  return <div className="flex flex-wrap gap-1.5">{tags}</div>;
}

function Tag({ icon, children }: { icon: ReactNode; children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-1 rounded-tight px-1.5 py-0.5 text-caption ring-1 ring-inset ring-line-strong">
      {icon}
      {children}
    </span>
  );
}
