import { ArrowBigUp, ArrowRight, Clock, Eye, EyeOff, LoaderCircle, LockKeyhole, Mail } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";

import { HOME_ROUTE_BY_ROLE } from "@/app/shell/screens";
import { useDocumentTitle } from "@/app/useDocumentTitle";
import { Button, FIELD, cx } from "@/design-system";
import { useAppSelector } from "@/store";
import { isSecondFactorStep, useSignInMutation, useSignOutMutation } from "./api";
import {
  FORGOT_PASSWORD,
  SIGN_IN_AUTHENTICATOR,
  SIGN_IN_CODE,
  afterSignIn,
  type SignInState,
} from "./afterSignIn";
import { ProblemLine } from "./ProblemLine";
import { SignInLayout } from "./SignInLayout";
import { FIELD_GUARD_PROBLEM, signInError, type SignInProblem } from "./signInError";

/**
 * Sign-in, the first screen anyone sees (F2, scene 1).
 *
 * F1 rebuilt it as a bare form, and on review it read as too plain. The page
 * before that had the opposite fault: glowing gradients, a radar sweep and
 * floating cards of alerts that never happened. This one gets its presence
 * from what is true. The panel on the left is the camera frame's own dark
 * material, dark in both themes, and carries the name in Nastaliq, what the
 * system is, and a plate of live facts: which system this is and whether its
 * server answers (both from the public discovery document), and the time in
 * Pakistan. Someone at a guard-room PC learns before typing anything whether
 * signing in can work.
 *
 * Chosen on review over a quieter one-column layout, with the name centred in
 * the panel and the form centred in the page. The development accounts that
 * used to sit under the form are gone: the seed prints them (`make seed`), and
 * the demo script lists them.
 *
 * An administrator or security command goes on to give an authenticator code
 * (F2, scene 3; FR-M01-12). A person whose session the server ended is told
 * why: fifteen idle minutes for a desk role, or the twelve-hour limit.
 *
 * Small things for a shared guard-room PC: the cursor starts in Email; Caps
 * Lock is named while the password box has it; and a refused password is
 * emptied with the cursor put back, the email kept. Keeping the email gives
 * nothing away: the server answers an unknown email and a wrong password
 * with the same words in the same time (O-29), so the page cannot tell them
 * apart either, and does the same thing for both.
 *
 * Forgotten passwords: where the server sends email, the footer links to the
 * page that emails a reset link (`/forgot-password`), carrying the address
 * already typed; elsewhere it says an administrator can reset it, as before.
 * A person coming back from choosing a password finds their address filled in.
 *
 * A refusal is one short line that slides in again on each attempt, so a
 * second wrong password visibly answers; a refused email or password marks
 * both boxes until either is typed in again. Fields and card carry 1.5 px
 * borders: at 1 px they all but vanished on the dark graphite.
 */

const ENDED_NOTICE = {
  idle: "You were signed out after 15 minutes without activity. Sign in again to carry on.",
  limit: "Your session reached its 12-hour limit. Sign in again to carry on.",
} as const;

/** The console's field, a size up for the one form everyone fills, with room for an icon. */
const SIGN_IN_FIELD = cx(FIELD, "h-11 pl-10 ring-[1.5px] transition-colors focus:bg-canvas");

/** The footer's link to the reset page, or the administrator, by what the server offers. */
function forgotten(emailReset: boolean, email: string) {
  if (!emailReset) return "Forgotten your password? An administrator can reset it.";
  return (
    <Link
      to={FORGOT_PASSWORD}
      state={{ email }}
      className="font-medium text-ink underline underline-offset-2 hover:text-ink-muted focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
    >
      Forgotten your password?
    </Link>
  );
}

export default function LoginPage() {
  const location = useLocation();
  const [email, setEmail] = useState(() => (location.state as { email?: string } | null)?.email ?? "");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [capsLock, setCapsLock] = useState(false);
  const [error, setError] = useState<SignInProblem | null>(null);
  // Counts refusals, so the same message slides in again on the next one.
  const [attempt, setAttempt] = useState(0);
  const emailRef = useRef<HTMLInputElement>(null);
  const passwordRef = useRef<HTMLInputElement>(null);

  const [signIn, { isLoading }] = useSignInMutation();
  const [signOut] = useSignOutMutation();
  const navigate = useNavigate();
  const status = useAppSelector((s) => s.auth.status);
  const user = useAppSelector((s) => s.auth.user);
  const ended = useAppSelector((s) => s.auth.ended);

  useDocumentTitle("Sign in");
  // A ref rather than `autoFocus`: the redirect below returns before the form
  // exists, and focus is only taken once, when the page first opens.
  useEffect(() => (email ? passwordRef : emailRef).current?.focus(), []); // eslint-disable-line react-hooks/exhaustive-deps

  // Already signed in with a web console role: go there. A field guard is the
  // exception; their home is the mobile app, and redirecting them here again
  // would loop.
  if (status === "signedIn" && user && user.role !== "FIELD_GUARD") {
    return <Navigate to={HOME_ROUTE_BY_ROLE[user.role]} replace />;
  }

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      // The tokens arrive as HttpOnly cookies the page never sees; the body
      // carries the user (NFR-SEC-4). The role that gates every request is
      // read from the database on each one, so this copy is for routing only.
      const answer = await signIn({ email, password }).unwrap();
      if (isSecondFactorStep(answer)) {
        const state: SignInState = {
          name: answer.full_name,
          from: (location.state as SignInState | null)?.from,
        };
        navigate(answer.step === "code" ? SIGN_IN_CODE : SIGN_IN_AUTHENTICATOR, { state });
        return;
      }
      if (answer.user.role === "FIELD_GUARD") {
        await signOut().catch(() => undefined);
        setError(FIELD_GUARD_PROBLEM);
        setAttempt((n) => n + 1);
        return;
      }
      navigate(afterSignIn(answer.user, location), { replace: true });
    } catch (err) {
      const problem = signInError(err);
      setError(problem);
      setAttempt((n) => n + 1);
      if (problem.credentials) {
        setPassword("");
        passwordRef.current?.focus();
      }
    }
  };

  // The key's own report of Caps Lock, read on every key in the box, so it
  // follows the light on the keyboard rather than guessing from letters.
  const readCapsLock = (e: KeyboardEvent<HTMLInputElement>) => setCapsLock(e.getModifierState("CapsLock"));

  // A refused email or password marks both boxes until either is typed in again.
  const refused = error?.credentials === true;
  const edited = () => {
    if (refused) setError(null);
  };
  const describedBy = (...ids: (string | false)[]) => ids.filter(Boolean).join(" ") || undefined;

  return (
    <SignInLayout
      footer={(presence) => forgotten(presence.state === "reachable" && presence.emailReset, email)}
    >
      <h1 className="text-headline">Sign in</h1>
      <p className="mt-1 text-body text-ink-muted">Use the account your administrator set up for you.</p>

      {ended && !error && (
        <p
          role="status"
          className="mt-6 flex gap-2 rounded-soft bg-canvas px-3 py-2 text-label ring-1 ring-inset ring-line"
        >
          <Clock aria-hidden className="mt-0.5 size-4 shrink-0 text-ink-muted" />
          <span>{ENDED_NOTICE[ended]}</span>
        </p>
      )}

      <form onSubmit={onSubmit} className="mt-7 space-y-4">
        <div className="space-y-1.5">
          <label htmlFor="email" className="block text-label font-medium">
            Email
          </label>
          <div className="relative">
            <Mail
              aria-hidden
              className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-ink-muted"
            />
            <input
              ref={emailRef}
              id="email"
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={(e) => {
                setEmail(e.target.value);
                edited();
              }}
              aria-invalid={refused || undefined}
              aria-describedby={describedBy(refused && "sign-in-problem")}
              className={cx(SIGN_IN_FIELD, refused && "ring-sev-high")}
            />
          </div>
        </div>

        <div className="space-y-1.5">
          <label htmlFor="password" className="block text-label font-medium">
            Password
          </label>
          <div className="relative">
            <LockKeyhole
              aria-hidden
              className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-ink-muted"
            />
            <input
              ref={passwordRef}
              id="password"
              type={showPassword ? "text" : "password"}
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => {
                setPassword(e.target.value);
                edited();
              }}
              onKeyDown={readCapsLock}
              onKeyUp={readCapsLock}
              onBlur={() => setCapsLock(false)}
              aria-invalid={refused || undefined}
              aria-describedby={describedBy(capsLock && "caps-lock", refused && "sign-in-problem")}
              className={cx(SIGN_IN_FIELD, "pr-11", refused && "ring-sev-high")}
            />
            <button
              type="button"
              onClick={() => setShowPassword((s) => !s)}
              aria-label={showPassword ? "Hide password" : "Show password"}
              aria-pressed={showPassword}
              className="absolute inset-y-0 right-0 flex w-11 items-center justify-center rounded-soft text-ink-muted hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
            >
              {showPassword ? (
                <EyeOff aria-hidden className="size-4" />
              ) : (
                <Eye aria-hidden className="size-4" />
              )}
            </button>
          </div>
          {capsLock && (
            <p id="caps-lock" className="flex items-center gap-1.5 text-label font-medium text-ink">
              <ArrowBigUp aria-hidden className="size-4 shrink-0" />
              Caps Lock is on
            </p>
          )}
        </div>

        {error && (
          <ProblemLine id="sign-in-problem" attempt={attempt}>
            {error.message}
          </ProblemLine>
        )}

        <Button type="submit" variant="primary" className="group/submit h-11 w-full" disabled={isLoading}>
          {isLoading ? (
            <>
              <LoaderCircle aria-hidden className="size-4 animate-spin [animation-duration:1.2s]" />
              Signing in
            </>
          ) : (
            <>
              Sign in
              <ArrowRight
                aria-hidden
                className="size-4 transition-transform duration-150 group-hover/submit:translate-x-0.5"
              />
            </>
          )}
        </Button>
      </form>
    </SignInLayout>
  );
}
