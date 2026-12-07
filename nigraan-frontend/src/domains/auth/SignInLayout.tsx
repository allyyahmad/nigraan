import { motion, useReducedMotion } from "framer-motion";
import { BellRing, ScanEye, WifiOff } from "lucide-react";
import type { ReactNode } from "react";

import { ThemeToggle } from "@/app/theme/ThemeToggle";
import { pakistanDate, pakistanTime, useNow } from "@/app/time";
import { cx } from "@/design-system";
import { useServerPresence, type Presence } from "@/domains/system/useServerPresence";

/**
 * The frame around the screens a person sees before they are fully in: the
 * sign-in, and choosing a password (F2, scenes 1 and 2). The camera frame's
 * own dark material on the left, dark in both themes, carries the name in
 * Nastaliq inside a camera's viewfinder marks, what the system does, and a
 * plate of live facts: which system this is and whether its server answers
 * (both from the public discovery document), and the time in Pakistan. The
 * viewfinder reads LIVE only while the server answers.
 *
 * The form sits on a card, with an optional footer of its own, so it reads as
 * one object rather than fields floating on the page.
 *
 * Below the `lg` width (a tablet, or a browser snapped to half the screen) the
 * panel folds to one row of the same facts with the form straight under it;
 * at full height it pushed the form a screen down. The form starts at a fixed
 * height rather than centring, so an error appearing grows it downwards
 * instead of shifting every field up under the pointer.
 *
 * One entrance when the page opens (the card rises into place, the viewfinder
 * closes in), and none for anyone who has asked for less motion.
 *
 * Setting up the authenticator takes a `wide` card that starts higher: its QR
 * code sits beside the key, and the whole setup stays on the first screen at
 * 1280×720. What sits `above` the card (the setup's progress) spans its width.
 */
export function SignInLayout({
  children,
  footer,
  wide,
  above,
}: {
  children: ReactNode;
  /** Under the form; given the server's presence when it depends on it. */
  footer?: ReactNode | ((presence: Presence) => ReactNode);
  wide?: boolean;
  above?: ReactNode;
}) {
  const presence = useServerPresence();
  return (
    <Layout
      presence={presence}
      footer={typeof footer === "function" ? footer(presence) : footer}
      wide={wide}
      above={above}
    >
      {children}
    </Layout>
  );
}

const FACTS = [
  { icon: ScanEye, label: "Real-time detection" },
  { icon: BellRing, label: "Alerts in seconds" },
  { icon: WifiOff, label: "No internet needed" },
] as const;

function Layout({
  presence,
  footer,
  wide,
  above,
  children,
}: {
  presence: Presence;
  footer?: ReactNode;
  wide?: boolean;
  above?: ReactNode;
  children: ReactNode;
}) {
  const still = useReducedMotion();
  return (
    <div className="min-h-screen bg-canvas font-ui text-ink lg:grid lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
      <aside
        aria-label="This system"
        data-theme="dark"
        className="flex flex-col gap-2 border-b border-line bg-video px-6 py-4 text-ink lg:min-h-screen lg:justify-between lg:gap-6 lg:border-b-0 lg:border-r lg:px-12 lg:py-12"
      >
        <Strip presence={presence} />
        <p className="hidden text-caption font-semibold uppercase tracking-[0.14em] text-ink-muted lg:block">
          Estate security console
        </p>
        <div className="hidden text-center lg:block">
          <Viewfinder presence={presence}>
            {/* A size down on short screens, so the plate stays on the first screen at 1280×720. */}
            <Wordmark className="mx-auto text-[64px] leading-[2.2] [@media(min-height:860px)]:text-[88px]" />
            <p className="text-display">Nigraan</p>
            <p className="mt-1 text-body-lg text-ink-muted">Urdu for one who keeps watch.</p>
          </Viewfinder>
          <p className="mx-auto mt-6 max-w-[42ch] text-body text-ink-muted">
            Cameras, alerts and guard dispatch for this estate, run from its own server on the local network.
          </p>
          <ul className="mx-auto mt-5 flex flex-wrap justify-center gap-x-5 gap-y-2 text-caption text-ink-muted">
            {FACTS.map(({ icon: Icon, label }) => (
              <li key={label} className="inline-flex items-center gap-1.5">
                <Icon aria-hidden className="size-4 text-ink" strokeWidth={1.75} />
                {label}
              </li>
            ))}
          </ul>
        </div>
        <div>
          <Plate presence={presence} />
          {presence.state === "unreachable" && (
            // Wide screens only: folded to one row, the panel already says "Not
            // reachable", and the explanation sits by the form instead (below).
            <p className="mt-3 hidden max-w-[46ch] text-label text-ink-muted lg:block">
              <UnreachableHint />
            </p>
          )}
        </div>
      </aside>

      <main
        className={cx(
          "relative flex justify-center px-4 pb-12 pt-20 sm:px-6 lg:min-h-screen lg:items-start lg:px-16",
          wide
            ? "lg:pb-10 lg:pt-[max(3.5rem,calc(50vh-20rem))]"
            : "lg:pb-16 lg:pt-[max(5rem,calc(50vh-13rem))]",
        )}
      >
        {/* Out of the flow, so it never moves the form. */}
        <div className="absolute right-4 top-5 sm:right-6 sm:top-6">
          <ThemeToggle variant="pill" />
        </div>
        <motion.div
          initial={still ? false : { opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.2, ease: "easeOut" }}
          className={cx("w-full", wide ? "max-w-[460px]" : "max-w-[420px]")}
        >
          {presence.state === "unreachable" && (
            // Narrow screens: here rather than in the panel, so the panel stays one
            // row and the form stays on the first screen whatever the server's state.
            <p className="mb-4 text-label text-ink-muted lg:hidden">
              <UnreachableHint />
            </p>
          )}
          {above && <div className="mb-4">{above}</div>}
          <div className="overflow-hidden rounded-soft bg-raised shadow-[0_1px_2px_rgb(0_0_0/0.05),0_12px_32px_-12px_rgb(0_0_0/0.18)] ring-[1.5px] ring-line-strong/50">
            <div className="p-6 sm:p-8">{children}</div>
            {footer && (
              <div className="border-t border-line px-6 py-4 text-label text-ink-muted sm:px-8">{footer}</div>
            )}
          </div>
        </motion.div>
      </main>
    </div>
  );
}

/**
 * A camera's viewfinder around the name: four corner marks, and LIVE while the
 * server answers. The dot is camera-health green, the console's colour for a
 * working feed; never red, which belongs to CRITICAL.
 */
function Viewfinder({ presence, children }: { presence: Presence; children: ReactNode }) {
  const still = useReducedMotion();
  const corners = [
    "left-0 top-0 border-l border-t",
    "right-0 top-0 border-r border-t",
    "bottom-0 left-0 border-b border-l",
    "bottom-0 right-0 border-b border-r",
  ];
  const [dot, word] = {
    checking: ["ring-1 ring-inset ring-ink-muted", "Checking"],
    reachable: ["bg-cam-healthy", "Live"],
    unreachable: ["ring-1 ring-inset ring-ink-muted", "Offline"],
  }[presence.state];
  return (
    <div className="relative mx-auto max-w-[23rem] px-10 pb-5 pt-8">
      {corners.map((place) => (
        <motion.span
          key={place}
          aria-hidden
          initial={still ? false : { opacity: 0, scale: 1.15 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ duration: 0.3, ease: "easeOut", delay: 0.05 }}
          className={cx("absolute size-6 border-ink-muted/70", place)}
        />
      ))}
      <span
        aria-hidden
        className="absolute left-4 top-3 inline-flex items-center gap-1.5 font-data text-caption uppercase tracking-[0.12em] text-ink-muted"
      >
        <span className={cx("size-1.5 rounded-full", dot)} />
        {word}
      </span>
      {children}
    </div>
  );
}

/** The panel folded to one row, below `lg`: the name, the server, the time. */
function Strip({ presence }: { presence: Presence }) {
  const now = useNow();
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-1 lg:hidden">
      <div className="flex items-center gap-3">
        <Wordmark className="text-[30px] leading-[1.9]" />
        <span className="text-title">Nigraan</span>
      </div>
      <div className="flex items-center gap-5 text-label">
        <ServerState presence={presence} />
        <span className="font-data tabular-nums">
          {pakistanTime(now)} <span className="text-ink-muted">PKT</span>
        </span>
      </div>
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

/** What to do when the server does not answer; one wording, shown beside the panel or the form. */
function UnreachableHint() {
  return (
    <>
      Signing in needs the server. Check this computer&apos;s network connection, or ask your administrator.
    </>
  );
}

/** Which system this is, whether its server answers, and the time, as a station's plate reads. */
function Plate({ presence }: { presence: Presence }) {
  const now = useNow();
  return (
    <div className="hidden lg:block">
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
