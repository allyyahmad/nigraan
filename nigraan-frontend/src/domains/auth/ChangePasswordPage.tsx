import { TriangleAlert } from "lucide-react";
import { useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";

import { HOME_ROUTE_BY_ROLE } from "@/app/shell/screens";
import { Button, FIELD, Field } from "@/design-system";
import { useAppSelector } from "@/store";

import { useChangePasswordMutation, useSignOutMutation } from "./api";
import { PasswordRules } from "./PasswordRules";
import { meetsRules } from "./passwordCheck";
import { SignInLayout } from "./SignInLayout";

/**
 * Choosing a password (F2, scene 2; FR-M01-19, FR-M01-18).
 *
 * Where a person lands after signing in with a password an administrator set:
 * the administrator knows it, so the person replaces it before anything else
 * opens, and the server refuses the rest until they have. The server checks the
 * rules again and ends every other session the person had; this page then has
 * a fresh one and goes to the person's home.
 */

function detail(err: unknown): string {
  const data = (err as { data?: { detail?: unknown } } | undefined)?.data;
  if (typeof data?.detail === "string") return data.detail;
  return "The password could not be changed. Try again.";
}

export default function ChangePasswordPage() {
  const user = useAppSelector((s) => s.auth.user);
  const navigate = useNavigate();
  const [change, { isLoading }] = useChangePasswordMutation();
  const [signOut] = useSignOutMutation();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [mismatch, setMismatch] = useState(false);

  const required = user?.must_change_password ?? false;

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    if (next !== again) {
      setMismatch(true);
      return;
    }
    setMismatch(false);
    try {
      const session = await change({ current_password: current, new_password: next }).unwrap();
      navigate(HOME_ROUTE_BY_ROLE[session.user.role], { replace: true });
    } catch (err) {
      setError(detail(err));
    }
  };

  return (
    <SignInLayout>
      <h1 className="text-headline">Choose your password</h1>
      <p className="mt-1 text-body text-ink-muted">
        {required
          ? "An administrator set the password you signed in with. Choose your own to continue; it ends any other session you have."
          : "Choosing a new password ends any other session you have."}
      </p>

      <form onSubmit={onSubmit} className="mt-8 space-y-4" noValidate>
        <Field id="current" label={required ? "Password you were given" : "Current password"}>
          <input
            id="current"
            type="password"
            autoComplete="current-password"
            required
            value={current}
            onChange={(e) => setCurrent(e.target.value)}
            className={FIELD}
          />
        </Field>

        <Field id="next" label="New password" hint={<PasswordRules password={next} />}>
          <input
            id="next"
            type="password"
            autoComplete="new-password"
            required
            aria-describedby="next-hint"
            value={next}
            onChange={(e) => setNext(e.target.value)}
            className={FIELD}
          />
        </Field>

        <Field
          id="again"
          label="New password again"
          error={mismatch ? "The two new passwords are different." : null}
        >
          <input
            id="again"
            type="password"
            autoComplete="new-password"
            required
            value={again}
            onChange={(e) => setAgain(e.target.value)}
            className={FIELD}
          />
        </Field>

        {error && (
          <div
            role="alert"
            className="flex gap-2 rounded-soft bg-sev-high/10 px-3 py-2 text-label ring-1 ring-inset ring-sev-high/40"
          >
            <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0 text-sev-high" />
            <span>{error}</span>
          </div>
        )}

        <Button
          type="submit"
          variant="primary"
          className="w-full"
          disabled={isLoading || !current || !meetsRules(next) || !again}
        >
          {isLoading ? "Saving…" : "Save password"}
        </Button>
      </form>

      <p className="mt-6 text-caption text-ink-muted">
        Not {user?.full_name ?? "you"}?{" "}
        <button
          type="button"
          onClick={() => void signOut()}
          className="font-medium text-ink underline underline-offset-2 hover:text-ink-muted focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
        >
          Sign out
        </button>
      </p>
    </SignInLayout>
  );
}
