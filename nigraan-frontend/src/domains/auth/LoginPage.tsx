import { Eye, EyeOff, TriangleAlert } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";

import { ThemeToggle } from "@/app/theme/ThemeToggle";
import { Button } from "@/design-system";
import { HOME_ROUTE_BY_ROLE } from "@/app/shell/screens";
import { useAppSelector } from "@/store";
import { useSignInMutation, useSignOutMutation } from "./api";
import { signInError } from "./signInError";

/**
 * Sign-in, on the design system (F1). The first screen every user sees.
 *
 * What it replaced: an animated radar logo, floating glass pills, a
 * perspective floor, "Welcome back." in a display serif, a "Talk to sales"
 * link, two links to `#`, and demo credentials that matched no account. A
 * security console's sign-in has one job; this page does that job and says
 * plainly why it failed when it does.
 */

const DEV_PASSWORD = "nigraan-dev-1234";
/** The seeded estate's accounts (`app/seed.py`), development builds only. */
const DEV_ACCOUNTS = [
  ["operator@nigraan.example", "Operator"],
  ["command@nigraan.example", "Security command"],
  ["admin@nigraan.example", "Administrator"],
  ["manager@nigraan.example", "Society manager"],
] as const;

const FIELD =
  "h-10 w-full rounded-soft bg-panel px-3 text-body text-ink placeholder:text-ink-muted ring-1 ring-inset ring-line-strong focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-focus";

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
      const { user: profile } = await signIn({ email, password }).unwrap();
      if (profile.role === "FIELD_GUARD") {
        await signOut().catch(() => undefined);
        setError("Field guards sign in on the Nigraan mobile app, not the web console.");
        return;
      }
      const intended = (location.state as { from?: { pathname?: string } } | null)?.from?.pathname;
      navigate(intended && intended !== "/login" ? intended : HOME_ROUTE_BY_ROLE[profile.role], {
        replace: true,
      });
    } catch (err) {
      setError(signInError(err));
    }
  };

  return (
    <div className="flex min-h-screen flex-col bg-canvas font-ui text-ink">
      <header className="flex h-14 items-center justify-between px-6">
        <span className="text-label font-semibold tracking-[0.08em]">NIGRAAN</span>
        <ThemeToggle />
      </header>

      <main className="flex flex-1 justify-center px-6 pt-[12vh]">
        <div className="w-full max-w-[360px]">
          <h1 className="text-headline">Sign in</h1>
          <p className="mt-1 text-body text-ink-muted">Use the account your administrator set up for you.</p>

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

          {import.meta.env.DEV && (
            <section aria-label="Development accounts" className="mt-10 border-t border-line pt-4">
              <p className="text-caption text-ink-muted">Development accounts, password {DEV_PASSWORD}</p>
              <ul className="mt-2 space-y-1">
                {DEV_ACCOUNTS.map(([address, role]) => (
                  <li key={address}>
                    <button
                      type="button"
                      onClick={() => {
                        setEmail(address);
                        setPassword(DEV_PASSWORD);
                      }}
                      className="flex w-full justify-between rounded-soft px-2 py-1 text-left text-label hover:bg-raised focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
                    >
                      <span>{role}</span>
                      <span className="font-data text-caption text-ink-muted">{address}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      </main>
    </div>
  );
}
