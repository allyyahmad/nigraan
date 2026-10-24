import { motion, useReducedMotion } from "framer-motion";
import {
  ArrowRight,
  CircleCheck,
  Clock,
  KeyRound,
  LoaderCircle,
  ShieldCheck,
  Smartphone,
  TriangleAlert,
} from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { useDocumentTitle } from "@/app/useDocumentTitle";
import { Button, FIELD, cx } from "@/design-system";
import { refusal } from "@/store/refusal";
import type { Session } from "@/types";
import { useSubmitCodeMutation } from "./api";
import { afterSignIn, type SignInState } from "./afterSignIn";
import { CODE_LENGTH, CodeBoxes } from "./CodeBoxes";
import { ProblemLine } from "./ProblemLine";
import { SignInLayout } from "./SignInLayout";

/**
 * The second factor (F2, scene 3; FR-M01-12). After the password, an
 * administrator or security command types the six-digit code their
 * authenticator app shows, or one of their recovery codes if the phone is
 * lost. The half-finished sign-in lives in a short-lived cookie; when it has
 * run out, the page says so and leads back to the password.
 *
 * The code goes into six boxes and is checked the moment the sixth digit is
 * in, typed or pasted. A refused code empties the boxes and puts the cursor
 * back; near the end the page says how many tries are left before codes
 * pause (the server counts, and says so from two left). The person signing in
 * is named at the top with a way back if it is not them. A recovery code is
 * shown as it was printed, five characters, a dash, five, whatever was typed.
 */

/** Recovery codes as printed: lower case, `abcde-fghjk`. */
function asRecoveryCode(typed: string): string {
  const chars = typed
    .toLowerCase()
    .replace(/[^a-z0-9]/g, "")
    .slice(0, 10);
  return chars.length > 5 ? `${chars.slice(0, 5)}-${chars.slice(5)}` : chars;
}

function initials(name: string): string {
  const parts = name.trim().split(/\s+/);
  return ((parts[0]?.[0] ?? "") + (parts.length > 1 ? (parts.at(-1)?.[0] ?? "") : "")).toUpperCase();
}

/** How many tries are left, said only near the end. */
function triesLeftLine(left: number | undefined): string | undefined {
  if (left === undefined) return undefined;
  if (left === 0) return "No tries left. Codes are paused for 10 minutes.";
  return `${left} ${left === 1 ? "try" : "tries"} left, then codes pause for 10 minutes.`;
}

export default function SecondFactorPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const name = (location.state as SignInState | null)?.name;
  const [recovery, setRecovery] = useState(false);
  const [code, setCode] = useState("");
  const [error, setError] = useState<{ message: string; triesLeft?: number } | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [expired, setExpired] = useState(false);
  const [usedRecovery, setUsedRecovery] = useState<Session | null>(null);
  const [submit, submitting] = useSubmitCodeMutation();
  const input = useRef<HTMLInputElement>(null);

  useDocumentTitle(usedRecovery ? "Signed in" : recovery ? "Recovery code" : "Authenticator code");

  const check = async (value: string) => {
    if (submitting.isLoading) return;
    setError(null);
    try {
      const session = await submit({ code: value.trim() }).unwrap();
      if (session.recovery_codes_left !== null && session.recovery_codes_left !== undefined) {
        setUsedRecovery(session);
        return;
      }
      navigate(afterSignIn(session.user, location), { replace: true });
    } catch (err) {
      const text = refusal(err, "The code could not be checked. Try again.");
      if (text === "Sign in again") {
        setExpired(true);
        return;
      }
      setError({ message: text, triesLeft: (err as { triesLeft?: number }).triesLeft });
      setAttempt((n) => n + 1);
      setCode("");
      // Back into the box for the next code; after the render that enables it.
      requestAnimationFrame(() => input.current?.focus());
    }
  };

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    void check(code);
  };

  const complete = recovery ? code.replace("-", "").length === 10 : code.length === CODE_LENGTH;

  if (usedRecovery) {
    return (
      <UsedRecoveryCode
        session={usedRecovery}
        onContinue={(s) => navigate(afterSignIn(s.user, location), { replace: true })}
      />
    );
  }

  return (
    <SignInLayout footer={<BackToSignIn />}>
      <p className="flex items-center gap-1.5 text-caption font-semibold uppercase tracking-[0.12em] text-ink-muted">
        <ShieldCheck aria-hidden className="size-3.5" strokeWidth={2} />
        Step 2 of 2 · {recovery ? "Recovery code" : "Authenticator"}
      </p>
      <h1 className="mt-2 text-headline">{recovery ? "Use a recovery code" : "Enter your code"}</h1>

      {name && (
        <div className="mt-3 inline-flex max-w-full items-center gap-2 rounded-full bg-panel py-1 pl-1 pr-3 ring-1 ring-inset ring-line">
          <span
            aria-hidden
            className="grid size-6 shrink-0 place-items-center rounded-full bg-ink text-caption font-semibold text-canvas"
          >
            {initials(name)}
          </span>
          <span className="truncate text-label font-medium">{name}</span>
          <span aria-hidden className="text-ink-muted">
            ·
          </span>
          <Link
            to="/login"
            className="shrink-0 text-label text-ink-muted underline underline-offset-2 hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
          >
            Not you?
          </Link>
        </div>
      )}

      <p className="mt-3 text-body text-ink-muted">
        {recovery
          ? "Type one of the recovery codes you saved when you set up your authenticator. Each works once."
          : "Open your authenticator app and type the six-digit code it shows for Nigraan."}
      </p>

      {expired ? (
        <div className="mt-6 space-y-4">
          <ProblemLine attempt={attempt} icon={Clock}>
            Sign-in took too long, so it was cancelled.
          </ProblemLine>
          <Button
            variant="primary"
            className="h-11 w-full"
            onClick={() => navigate("/login", { replace: true })}
          >
            Sign in again
            <ArrowRight aria-hidden className="size-4" />
          </Button>
        </div>
      ) : (
        <form onSubmit={onSubmit} className="mt-6 space-y-4" noValidate>
          <div className="space-y-1.5">
            <label htmlFor="code" className="block text-label font-medium">
              {recovery ? "Recovery code" : "Six-digit code"}
            </label>
            {recovery ? (
              <input
                ref={input}
                id="code"
                autoFocus
                autoComplete="off"
                autoCapitalize="none"
                spellCheck={false}
                maxLength={11}
                placeholder="abcde-fghjk"
                value={code}
                onChange={(e) => setCode(asRecoveryCode(e.target.value))}
                aria-invalid={error ? true : undefined}
                aria-describedby={error ? "code-problem" : undefined}
                className={cx(
                  FIELD,
                  "h-11 font-data text-body-lg tracking-[0.14em] ring-[1.5px] transition-colors placeholder:text-ink-muted/60 focus:bg-canvas",
                  error && "ring-sev-high",
                )}
              />
            ) : (
              <CodeBoxes
                ref={input}
                id="code"
                autoFocus
                value={code}
                invalid={Boolean(error)}
                describedBy={error ? "code-problem" : undefined}
                onChange={(digits) => {
                  setCode(digits);
                  if (error) setError(null);
                  // Checked the moment the sixth digit is in, typed or pasted.
                  if (digits.length === CODE_LENGTH) void check(digits);
                }}
              />
            )}
          </div>

          {error && (
            <ProblemLine id="code-problem" attempt={attempt} detail={triesLeftLine(error.triesLeft)}>
              {error.message}
            </ProblemLine>
          )}

          <Button
            type="submit"
            variant="primary"
            className="group/submit h-11 w-full"
            disabled={submitting.isLoading || !complete}
          >
            {submitting.isLoading ? (
              <>
                <LoaderCircle aria-hidden className="size-4 animate-spin [animation-duration:1.2s]" />
                Verifying
              </>
            ) : (
              <>
                Verify
                <ArrowRight
                  aria-hidden
                  className="size-4 transition-transform duration-150 group-hover/submit:translate-x-0.5"
                />
              </>
            )}
          </Button>

          <button
            type="button"
            onClick={() => {
              setRecovery((r) => !r);
              setCode("");
              setError(null);
            }}
            className="inline-flex items-center gap-2 rounded-tight text-label text-ink-muted hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
          >
            {recovery ? (
              <>
                <Smartphone aria-hidden className="size-4" />
                Use the authenticator app instead
              </>
            ) : (
              <>
                <KeyRound aria-hidden className="size-4" />
                Lost your phone? Use a recovery code
              </>
            )}
          </button>
        </form>
      )}
    </SignInLayout>
  );
}

function BackToSignIn() {
  return (
    <Link
      to="/login"
      className="underline underline-offset-2 hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
    >
      Back to sign in
    </Link>
  );
}

/** After a recovery code: how many are left, and what to do when few are. */
function UsedRecoveryCode({ session, onContinue }: { session: Session; onContinue: (s: Session) => void }) {
  const still = useReducedMotion();
  const left = session.recovery_codes_left ?? 0;
  const low = left <= 3;
  return (
    <SignInLayout>
      <span className="grid size-10 place-items-center rounded-full bg-ink/10">
        <CircleCheck aria-hidden className="size-5 text-ink" strokeWidth={2} />
      </span>
      <h1 className="mt-4 text-headline">Signed in with a recovery code</h1>
      <p className="mt-1 text-body text-ink-muted">That code cannot be used again.</p>

      <motion.div
        initial={still ? false : { opacity: 0, y: 4 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.2, ease: "easeOut", delay: 0.05 }}
        className="mt-6 flex items-baseline gap-3 rounded-soft bg-panel px-4 py-3 ring-1 ring-inset ring-line"
      >
        <span className="font-data text-display tabular-nums">{left}</span>
        <span className="text-body">recovery {left === 1 ? "code" : "codes"} left</span>
      </motion.div>

      {low && (
        <div className="mt-4 flex items-start gap-2.5 rounded-soft bg-sev-high/10 px-3 py-2.5 ring-[1.5px] ring-inset ring-sev-high/50">
          <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0 text-sev-high" />
          <p className="text-label text-ink">
            <span className="font-medium">Running low.</span> Ask an administrator to reset your
            authenticator; you will set up a new one, with a fresh set of codes, at your next sign-in.
          </p>
        </div>
      )}
      {!low && (
        <p className="mt-4 text-label text-ink-muted">
          If your phone is lost, ask an administrator to reset your authenticator, and you will set up a new
          one at your next sign-in.
        </p>
      )}

      <Button variant="primary" className="group/submit mt-6 h-11 w-full" onClick={() => onContinue(session)}>
        Continue
        <ArrowRight
          aria-hidden
          className="size-4 transition-transform duration-150 group-hover/submit:translate-x-0.5"
        />
      </Button>
    </SignInLayout>
  );
}
