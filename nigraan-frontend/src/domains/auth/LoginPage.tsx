import { Eye, EyeOff, TriangleAlert } from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";

import { HOME_ROUTE_BY_ROLE } from "@/app/shell/screens";
import { ThemeToggle } from "@/app/theme/ThemeToggle";
import { pakistanDate, pakistanTime, useNow } from "@/app/time";
import { Button, cx } from "@/design-system";
import { useServerPresence, type Presence } from "@/domains/system/useServerPresence";
import { useAppSelector } from "@/store";
import { useSignInMutation, useSignOutMutation } from "./api";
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
 */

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
  const presence = useServerPresence();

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

  const form = (
    <>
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
    </>
  );

  return <Layout presence={presence}>{form}</Layout>;
}

/** The camera frame's panel beside the form. */
function Layout({ presence, children }: { presence: Presence; children: ReactNode }) {
  return (
    <div className="min-h-screen bg-canvas font-ui text-ink lg:grid lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
      <aside
        aria-label="This system"
        data-theme="dark"
        className="flex flex-col gap-10 bg-video px-8 py-8 text-ink lg:min-h-screen lg:justify-between lg:border-r lg:border-line lg:px-12 lg:py-12"
      >
        <p className="text-caption font-semibold uppercase tracking-[0.14em] text-ink-muted">
          Estate security console
        </p>
        <div className="text-center">
          <Wordmark className="mx-auto text-[56px] leading-[2.2] lg:text-[88px]" />
          <p className="text-display">Nigraan</p>
          <p className="mt-1 text-body-lg text-ink-muted">Urdu for one who keeps watch.</p>
          <p className="mx-auto mt-6 max-w-[42ch] text-body text-ink-muted">
            Cameras, alerts and guard dispatch for this estate, run from its own server on the local network.
          </p>
        </div>
        <Plate presence={presence} />
      </aside>

      <main className="relative flex min-h-screen items-center justify-center px-6 py-20 lg:px-16">
        {/* Out of the flow, so the form centres in the whole height of the page. */}
        <div className="absolute right-6 top-6">
          <ThemeToggle />
        </div>
        <div className="w-full max-w-[380px]">{children}</div>
      </main>
    </div>
  );
}

/**
 * The name as Urdu readers write it: Nastaliq, right to left. Nastaliq stacks
 * its letters high and drops them low, so it needs about twice a Latin line
 * height (`DESIGN_SYSTEM.md` §6) or it collides with what sits below it.
 */
function Wordmark({ className }: { className?: string }) {
  return (
    <span lang="ur" dir="rtl" className={cx("block w-fit font-urdu", className)}>
      نگران
    </span>
  );
}

/** Which system this is, whether its server answers, and the time, as a station's plate reads. */
function Plate({ presence }: { presence: Presence }) {
  const now = useNow();
  return (
    <div>
      <dl className="divide-y divide-line border-y border-line">
        <Row label="System">
          {presence.state === "reachable"
            ? presence.site
            : presence.state === "checking"
              ? "Checking"
              : "Unknown"}
        </Row>
        <Row label="Server">
          <ServerState presence={presence} />
        </Row>
        <Row label="Pakistan time">
          <time dateTime={now.toISOString()} className="font-data text-title tabular-nums">
            {pakistanTime(now)}
          </time>
          <span className="mt-0.5 block text-label text-ink-muted">{pakistanDate(now)}</span>
        </Row>
      </dl>
      {presence.state === "unreachable" && (
        <p className="mt-3 max-w-[46ch] text-label text-ink-muted">
          Signing in needs the server. Check this computer&apos;s network connection, or ask your
          administrator.
        </p>
      )}
    </div>
  );
}

function Row({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="grid grid-cols-[8.5rem_minmax(0,1fr)] items-baseline gap-4 py-3">
      <dt className="text-caption uppercase tracking-[0.12em] text-ink-muted">{label}</dt>
      <dd className="text-body">{children}</dd>
    </div>
  );
}

/** A word as well as a colour (NFR-USA-6), announced when it changes. */
function ServerState({ presence }: { presence: Presence }) {
  const [dot, word] = {
    checking: ["bg-ink-muted", "Checking"],
    reachable: ["bg-cam-healthy", "Reachable"],
    unreachable: ["bg-sev-medium", "Not reachable"],
  }[presence.state];
  return (
    <span role="status" className="inline-flex items-center gap-2">
      <span aria-hidden className={cx("size-2 rounded-full", dot)} />
      {word}
    </span>
  );
}
