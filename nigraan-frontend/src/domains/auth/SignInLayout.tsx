import type { ReactNode } from "react";

import { ThemeToggle } from "@/app/theme/ThemeToggle";
import { pakistanDate, pakistanTime, useNow } from "@/app/time";
import { cx } from "@/design-system";
import { useServerPresence, type Presence } from "@/domains/system/useServerPresence";

/**
 * The frame around the screens a person sees before they are fully in: the
 * sign-in, and choosing a password (F2, scenes 1 and 2). The camera frame's
 * own dark material on the left, dark in both themes, carries the name in
 * Nastaliq, what the system is, and a plate of live facts: which system this
 * is and whether its server answers (both from the public discovery
 * document), and the time in Pakistan.
 */
export function SignInLayout({ children }: { children: ReactNode }) {
  const presence = useServerPresence();
  return <Layout presence={presence}>{children}</Layout>;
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
