import { TriangleAlert } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { Button, FIELD, Field } from "@/design-system";
import { refusal } from "@/store/refusal";
import type { Session } from "@/types";
import { useSubmitCodeMutation } from "./api";
import { afterSignIn, type SignInState } from "./afterSignIn";
import { SignInLayout } from "./SignInLayout";

/**
 * The second factor (F2, scene 3; FR-M01-12). After the password, an
 * administrator or security command types the six-digit code their
 * authenticator app shows, or one of their recovery codes if the phone is
 * lost. The half-finished sign-in lives in a short-lived cookie; when it has
 * run out, the page says so and leads back to the password.
 */
export default function SecondFactorPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const name = (location.state as SignInState | null)?.name;
  const [recovery, setRecovery] = useState(false);
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [expired, setExpired] = useState(false);
  const [usedRecovery, setUsedRecovery] = useState<Session | null>(null);
  const [submit, submitting] = useSubmitCodeMutation();

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const session = await submit({ code: code.trim() }).unwrap();
      if (session.recovery_codes_left !== null && session.recovery_codes_left !== undefined) {
        setUsedRecovery(session);
        return;
      }
      navigate(afterSignIn(session.user, location), { replace: true });
    } catch (err) {
      const text = refusal(err, "The code could not be checked. Try again.");
      if (text === "Sign in again") setExpired(true);
      else setError(text);
      setCode("");
    }
  };

  if (usedRecovery) {
    const left = usedRecovery.recovery_codes_left ?? 0;
    return (
      <SignInLayout>
        <h1 className="text-headline">Signed in with a recovery code</h1>
        <p className="mt-3 text-body">
          That code cannot be used again. You have{" "}
          <strong>
            {left} recovery {left === 1 ? "code" : "codes"}
          </strong>{" "}
          left.
        </p>
        <p className="mt-2 text-body text-ink-muted">
          If your phone is lost, ask an administrator to reset your authenticator, and you will set up a new
          one at your next sign-in.
        </p>
        <Button
          variant="primary"
          className="mt-8 w-full"
          onClick={() => navigate(afterSignIn(usedRecovery.user, location), { replace: true })}
        >
          Continue
        </Button>
      </SignInLayout>
    );
  }

  return (
    <SignInLayout>
      <h1 className="text-headline">{recovery ? "Use a recovery code" : "Enter your code"}</h1>
      <p className="mt-1 text-body text-ink-muted">
        {name ? `${name}, open` : "Open"}{" "}
        {recovery
          ? "the list of recovery codes you saved when you set up your authenticator, and type one."
          : "your authenticator app and type the six-digit code it shows for Nigraan."}
      </p>

      {expired ? (
        <div
          role="alert"
          className="mt-8 rounded-soft bg-panel px-3 py-3 text-body ring-1 ring-inset ring-line"
        >
          Sign-in took too long, so it has been cancelled.{" "}
          <Link to="/login" className="font-medium underline underline-offset-2">
            Sign in again
          </Link>
        </div>
      ) : (
        <form onSubmit={onSubmit} className="mt-8 space-y-4" noValidate>
          <Field id="code" label={recovery ? "Recovery code" : "Six-digit code"}>
            <input
              id="code"
              autoFocus
              autoComplete={recovery ? "off" : "one-time-code"}
              inputMode={recovery ? "text" : "numeric"}
              spellCheck={false}
              maxLength={recovery ? 12 : 6}
              placeholder={recovery ? "xxxxx-xxxxx" : "123456"}
              value={code}
              onChange={(e) => setCode(recovery ? e.target.value : e.target.value.replace(/\D/g, ""))}
              className={`${FIELD} font-data text-body-lg tracking-[0.2em]`}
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
            disabled={submitting.isLoading || (recovery ? code.trim().length < 10 : code.length !== 6)}
          >
            {submitting.isLoading ? "Checking…" : "Continue"}
          </Button>
        </form>
      )}

      <div className="mt-6 flex flex-wrap justify-between gap-3 text-caption text-ink-muted">
        {!expired && (
          <button
            type="button"
            onClick={() => {
              setRecovery((r) => !r);
              setCode("");
              setError(null);
            }}
            className="font-medium text-ink underline underline-offset-2 hover:text-ink-muted focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
          >
            {recovery ? "Use the authenticator app instead" : "Lost your phone? Use a recovery code"}
          </button>
        )}
        <Link to="/login" className="underline underline-offset-2 hover:text-ink">
          Back to sign in
        </Link>
      </div>
    </SignInLayout>
  );
}
