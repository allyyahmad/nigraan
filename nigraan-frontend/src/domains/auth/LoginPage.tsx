import { Clock, Eye, EyeOff, TriangleAlert } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";

import { HOME_ROUTE_BY_ROLE } from "@/app/shell/screens";
import { Button, FIELD } from "@/design-system";
import { useAppSelector } from "@/store";
import { isSecondFactorStep, useSignInMutation, useSignOutMutation } from "./api";
import { SIGN_IN_AUTHENTICATOR, SIGN_IN_CODE, afterSignIn, type SignInState } from "./afterSignIn";
import { SignInLayout } from "./SignInLayout";
import { signInError } from "./signInError";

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
 */

const ENDED_NOTICE = {
  idle: "You were signed out after 15 minutes without activity. Sign in again to carry on.",
  limit: "Your session reached its 12-hour limit. Sign in again to carry on.",
} as const;

export default function LoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [signIn, { isLoading }] = useSignInMutation();
  const [signOut] = useSignOutMutation();
  const navigate = useNavigate();
  const location = useLocation();
  const status = useAppSelector((s) => s.auth.status);
  const user = useAppSelector((s) => s.auth.user);
  const ended = useAppSelector((s) => s.auth.ended);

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
        setError("Field guards sign in on the Nigraan mobile app, not the web console.");
        return;
      }
      navigate(afterSignIn(answer.user, location), { replace: true });
    } catch (err) {
      setError(signInError(err));
    }
  };

  const form = (
    <>
      <h1 className="text-headline">Sign in</h1>
      <p className="mt-1 text-body text-ink-muted">Use the account your administrator set up for you.</p>

      {ended && !error && (
        <p
          role="status"
          className="mt-6 flex gap-2 rounded-soft bg-panel px-3 py-2 text-label ring-1 ring-inset ring-line"
        >
          <Clock aria-hidden className="mt-0.5 size-4 shrink-0 text-ink-muted" />
          <span>{ENDED_NOTICE[ended]}</span>
        </p>
      )}

      <form onSubmit={onSubmit} className="mt-8 space-y-4">
        <div className="space-y-1.5">
          <label htmlFor="email" className="block text-label font-medium">
            Email
          </label>
          <input
            id="email"
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className={FIELD}
          />
        </div>

        <div className="space-y-1.5">
          <label htmlFor="password" className="block text-label font-medium">
            Password
          </label>
          <div className="relative">
            <input
              id="password"
              type={showPassword ? "text" : "password"}
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className={`${FIELD} pr-10`}
            />
            <button
              type="button"
              onClick={() => setShowPassword((s) => !s)}
              aria-label={showPassword ? "Hide password" : "Show password"}
              aria-pressed={showPassword}
              className="absolute inset-y-0 right-0 flex w-10 items-center justify-center rounded-soft text-ink-muted hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
            >
              {showPassword ? (
                <EyeOff aria-hidden className="size-4" />
              ) : (
                <Eye aria-hidden className="size-4" />
              )}
            </button>
          </div>
        </div>

        {error && (
          <div
            role="alert"
            className="flex gap-2 rounded-soft bg-sev-high/10 px-3 py-2 text-label ring-1 ring-inset ring-sev-high/40"
          >
            <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0 text-sev-high" />
            <span>{error}</span>
          </div>
        )}

        <Button type="submit" variant="primary" className="w-full" disabled={isLoading}>
          {isLoading ? "Signing in…" : "Sign in"}
        </Button>
      </form>

      <p className="mt-6 text-caption text-ink-muted">
        Forgotten your password? An administrator can reset it.
      </p>
    </>
  );

  return <SignInLayout>{form}</SignInLayout>;
}
