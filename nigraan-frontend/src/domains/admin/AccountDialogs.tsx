import { Check, Copy, RefreshCw } from "lucide-react";
import { useState, type FormEvent } from "react";

import { ROLE_LABEL } from "@/app/shell/screens";
import { Button, Dialog, FIELD, Field, Select } from "@/design-system";
import { PasswordRules } from "@/domains/auth/PasswordRules";
import { generatePassword, meetsRules } from "@/domains/auth/passwordCheck";
import type { Account, Language, Role } from "@/types";

import {
  refusal,
  useCreateAccountMutation,
  useSetAccountPasswordMutation,
  useUpdateAccountMutation,
  useNextBadgeQuery,
} from "./api";

/**
 * The administrator's account dialogs (F2, scene 2): a new account, its details,
 * and a new first password. A first password is handed over and replaced at the
 * person's first sign-in (FR-M01-19), so the dialog shows it once, after saving,
 * with a way to copy it.
 */

const ROLES: Role[] = ["OPERATOR", "SECURITY_COMMAND", "FIELD_GUARD", "SOCIETY_MANAGER", "ADMIN"];

/** What each role does, under the role picker. */
const ROLE_PURPOSE: Record<Role, string> = {
  OPERATOR: "Watches the cameras and answers alerts.",
  SECURITY_COMMAND: "Dispatches guards and reviews incidents; can unmask faces.",
  FIELD_GUARD: "Responds on the guard app; cannot sign in to this console.",
  SOCIETY_MANAGER: "Reviews analytics and reports.",
  ADMIN: "Runs the estate's accounts and settings.",
};

function FirstPassword({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <Field
      id="first-password"
      label="First password"
      hint={
        <div className="space-y-1.5">
          <PasswordRules password={value} />
          <p>
            A temporary password to hand over. They replace it with their own when they first sign in, so
            nobody else knows the password they use.
          </p>
        </div>
      }
    >
      <div className="flex gap-2">
        <input
          id="first-password"
          type="text"
          spellCheck={false}
          autoComplete="off"
          aria-describedby="first-password-hint"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className={`${FIELD} font-data`}
        />
        <Button
          onClick={() => onChange(generatePassword())}
          icon={<RefreshCw aria-hidden className="size-4" />}
        >
          Generate
        </Button>
      </div>
    </Field>
  );
}

/** After saving: the password to hand over, once, and for a new account its badge number. */
function HandOver({
  name,
  password,
  badge,
  onDone,
}: {
  name: string;
  password: string;
  badge?: string;
  onDone: () => void;
}) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="space-y-4">
      {badge && (
        <p className="text-body">
          {name}&apos;s badge number is <span className="font-data font-medium">{badge}</span>. It is their ID
          in Nigraan and never changes.
        </p>
      )}
      <p className="text-body">
        This is {name}&apos;s temporary password. Give it to them in person; when they first sign in, they
        replace it with one of their own.
      </p>
      <div className="flex items-center justify-between gap-3 rounded-soft bg-panel px-3 py-2.5 ring-1 ring-inset ring-line">
        <span className="font-data text-body-lg" aria-label="First password">
          {password}
        </span>
        <Button
          size="sm"
          icon={copied ? <Check aria-hidden className="size-4" /> : <Copy aria-hidden className="size-4" />}
          onClick={() => {
            void navigator.clipboard?.writeText(password).then(() => setCopied(true));
          }}
        >
          {copied ? "Copied" : "Copy"}
        </Button>
      </div>
      <div className="flex justify-end">
        <Button variant="primary" onClick={onDone}>
          Done
        </Button>
      </div>
    </div>
  );
}

function Refusal({ text }: { text: string | null }) {
  if (!text) return null;
  return (
    <p
      role="alert"
      className="rounded-soft bg-sev-high/10 px-3 py-2 text-label ring-1 ring-inset ring-sev-high/40"
    >
      {text}
    </p>
  );
}

interface FormProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Absent for a new account. */
  account?: Account;
  /** Whether this is the administrator's own account, whose role they cannot change. */
  isSelf?: boolean;
  onSaved: (message: string) => void;
}

/** A new account, or an existing one's name, role, badge and language. */
export function AccountFormDialog({ open, onOpenChange, account, isSelf = false, onSaved }: FormProps) {
  const editing = account !== undefined;
  const [fullName, setFullName] = useState(account?.full_name ?? "");
  const [email, setEmail] = useState(account?.email ?? "");
  const [role, setRole] = useState<Role>(account?.role ?? "OPERATOR");
  const [language, setLanguage] = useState<Language>(account?.language ?? "EN");
  const [password, setPassword] = useState(() => (editing ? "" : generatePassword()));
  const [error, setError] = useState<string | null>(null);
  const [created, setCreated] = useState<{ name: string; password: string; badge: string } | null>(null);
  const nextBadge = useNextBadgeQuery(undefined, { skip: editing });
  const [create, creating] = useCreateAccountMutation();
  const [update, updating] = useUpdateAccountMutation();
  const busy = creating.isLoading || updating.isLoading;
  const roleChanges = editing && role !== account.role;

  const close = () => {
    setCreated(null);
    onOpenChange(false);
  };

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      if (editing) {
        await update({
          id: account.user_id,
          changes: { full_name: fullName, role, language },
        }).unwrap();
        onSaved(
          roleChanges
            ? `${fullName} is now ${ROLE_LABEL[role].toLowerCase()}, and was signed out everywhere.`
            : `${fullName}'s details are saved.`,
        );
        close();
      } else {
        const made = await create({ email, full_name: fullName, role, language, password }).unwrap();
        onSaved(`Account created for ${fullName}, badge ${made.badge_number}.`);
        setCreated({ name: fullName, password, badge: made.badge_number });
      }
    } catch (err) {
      setError(refusal(err, "The account could not be saved. Try again."));
    }
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => (next ? onOpenChange(true) : close())}
      title={created ? "Account created" : editing ? `Edit ${account.full_name}` : "New account"}
      description={created ? undefined : editing ? account.email : "Someone who will sign in to Nigraan."}
    >
      {created ? (
        <HandOver name={created.name} password={created.password} badge={created.badge} onDone={close} />
      ) : (
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <Field id="full-name" label="Full name">
            <input
              id="full-name"
              autoComplete="off"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className={FIELD}
            />
          </Field>
          {!editing && (
            <Field id="email" label="Email" hint="They sign in with this address.">
              <input
                id="email"
                type="email"
                autoComplete="off"
                aria-describedby="email-hint"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className={FIELD}
              />
            </Field>
          )}
          <Field
            id="role"
            label="Role"
            hint={
              isSelf
                ? "You cannot change the role of your own account."
                : roleChanges
                  ? `${ROLE_PURPOSE[role]} Changing the role signs ${account.full_name} out everywhere.`
                  : ROLE_PURPOSE[role]
            }
          >
            <Select
              id="role"
              disabled={isSelf}
              aria-describedby="role-hint"
              value={role}
              onChange={(e) => setRole(e.target.value as Role)}
            >
              {ROLES.map((r) => (
                <option key={r} value={r}>
                  {ROLE_LABEL[r]}
                </option>
              ))}
            </Select>
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field
              id="badge"
              label="Badge number"
              hint={editing ? "Their ID in Nigraan; it never changes." : "Given when you save, in order."}
            >
              <input
                id="badge"
                readOnly
                aria-describedby="badge-hint"
                value={editing ? account.badge_number : (nextBadge.data ?? "")}
                placeholder={editing ? undefined : "Assigned on save"}
                className={`${FIELD} font-data text-ink-muted`}
              />
            </Field>
            <Field id="language" label="Language" hint="Used by the guard app.">
              <Select
                id="language"
                aria-describedby="language-hint"
                value={language}
                onChange={(e) => setLanguage(e.target.value as Language)}
              >
                <option value="EN">English</option>
                <option value="UR">Urdu</option>
              </Select>
            </Field>
          </div>
          {!editing && <FirstPassword value={password} onChange={setPassword} />}
          <Refusal text={error} />
          <div className="flex justify-end gap-2 pt-1">
            <Button onClick={close}>Cancel</Button>
            <Button
              type="submit"
              variant="primary"
              disabled={busy || !fullName.trim() || (!editing && (!email.trim() || !meetsRules(password)))}
            >
              {busy ? "Saving…" : editing ? "Save" : "Create account"}
            </Button>
          </div>
        </form>
      )}
    </Dialog>
  );
}

/** A new first password for someone who forgot theirs. */
export function PasswordDialog({
  account,
  onOpenChange,
  onSaved,
}: {
  account: Account | null;
  onOpenChange: (open: boolean) => void;
  onSaved: (message: string) => void;
}) {
  const [password, setPassword] = useState(generatePassword);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [save, saving] = useSetAccountPasswordMutation();
  if (!account) return null;

  const close = () => {
    setDone(false);
    setPassword(generatePassword());
    setError(null);
    onOpenChange(false);
  };

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await save({ id: account.user_id, password }).unwrap();
      onSaved(`${account.full_name} has a new first password and was signed out everywhere.`);
      setDone(true);
    } catch (err) {
      setError(refusal(err, "The password could not be set. Try again."));
    }
  };

  return (
    <Dialog
      open
      onOpenChange={(next) => !next && close()}
      title={done ? "New first password set" : `New password for ${account.full_name}`}
      description={
        done ? undefined : "Their sessions end now, and they choose their own password at their next sign-in."
      }
    >
      {done ? (
        <HandOver name={account.full_name} password={password} onDone={close} />
      ) : (
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <FirstPassword value={password} onChange={setPassword} />
          <Refusal text={error} />
          <div className="flex justify-end gap-2 pt-1">
            <Button onClick={close}>Cancel</Button>
            <Button type="submit" variant="primary" disabled={saving.isLoading || !meetsRules(password)}>
              {saving.isLoading ? "Saving…" : "Set password"}
            </Button>
          </div>
        </form>
      )}
    </Dialog>
  );
}
