import { ArrowRight } from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { PAGE, ROLE_LABEL } from "@/app/shell/screens";
import { pakistanTime } from "@/app/time";
import { cx } from "@/design-system";
import { useCamerasQuery } from "@/domains/cameras/api";
import { useSystemStatusQuery } from "@/domains/system/api";
import { useZonesQuery } from "@/domains/zones/api";
import type { Account, Role } from "@/types";

import { AdminNav } from "./AdminNav";
import { useAccountsQuery } from "./api";

/**
 * The administrator's home (F2; FR-M13-16): what needs them now, then the
 * estate in the order it is set up (accounts, cameras, zones, AI settings) and
 * run, each with how it stands and where it is changed. Every figure is read
 * live from the server; a screen not yet rebuilt says so rather than linking
 * somewhere half-finished.
 */

const ROLE_ORDER: Role[] = ["ADMIN", "OPERATOR", "SECURITY_COMMAND", "FIELD_GUARD", "SOCIETY_MANAGER"];

function plural(n: number, one: string, many = `${one}s`): string {
  return `${n} ${n === 1 ? one : many}`;
}

function byRole(accounts: Account[]): string {
  return ROLE_ORDER.map((r) => [r, accounts.filter((a) => a.role === r).length] as const)
    .filter(([, n]) => n > 0)
    .map(([r, n]) => `${n} ${ROLE_LABEL[r].toLowerCase()}`)
    .join(", ");
}

interface Attention {
  text: string;
  to?: string;
}

export default function AdminHome() {
  const accounts = useAccountsQuery();
  const cameras = useCamerasQuery();
  const zones = useZonesQuery();
  const status = useSystemStatusQuery();

  const active = (accounts.data ?? []).filter((a) => a.is_active);
  const locked = active.filter((a) => a.locked_by_admin).length;
  const paused = active.filter((a) => a.paused_until).length;
  const pending = active.filter((a) => a.must_change_password).length;
  const missingRoles = ROLE_ORDER.filter((r) => !active.some((a) => a.role === r));

  const cams = cameras.data ?? [];
  const healthy = cams.filter((c) => c.status === "HEALTHY").length;
  const degraded = cams.filter((c) => c.status === "DEGRADED").length;
  const offline = cams.filter((c) => c.status === "OFFLINE").length;
  const zoneRows = (zones.data ?? []).filter((z) => z.is_active);
  const guardZones = zoneRows.filter((z) => z.is_guard_zone).length;
  const uplink = status.data?.uplink;

  const attention: Attention[] = [];
  if (uplink?.state === "down")
    attention.push({
      text: `The internet link is down${uplink.since ? ` since ${pakistanTime(new Date(uplink.since)).slice(0, 5)}` : ""}. The estate runs on the local network.`,
    });
  if (offline) attention.push({ text: `${plural(offline, "camera")} offline.` });
  if (locked) attention.push({ text: `${plural(locked, "account")} locked.`, to: "/admin/accounts" });
  if (paused)
    attention.push({
      text: `${plural(paused, "account")} paused after wrong passwords.`,
      to: "/admin/accounts",
    });
  if (accounts.data && missingRoles.length)
    attention.push({
      text: `No active ${missingRoles.map((r) => ROLE_LABEL[r].toLowerCase()).join(", ")} account yet.`,
      to: "/admin/accounts",
    });

  const loading = "Reading…";

  return (
    <div className={cx(PAGE, "py-8 font-ui")}>
      <AdminNav />
      <header className="mt-6">
        <h1 className="text-headline">Overview</h1>
        <p className="mt-1 text-body text-ink-muted">
          What needs you now, and how each part of the estate stands.
        </p>
      </header>

      <section aria-labelledby="attention" className="mt-8">
        <h2 id="attention" className="text-caption uppercase tracking-[0.12em] text-ink-muted">
          Needs you
        </h2>
        {attention.length === 0 ? (
          <p className="mt-3 flex items-center gap-2 text-body">
            <span aria-hidden className="size-2 rounded-full bg-cam-healthy" />
            Nothing needs you right now.
          </p>
        ) : (
          <ul className="mt-3 space-y-2">
            {attention.map((a) => (
              <li key={a.text} className="flex items-center gap-2 text-body">
                <span aria-hidden className="size-2 shrink-0 rounded-full bg-sev-high" />
                <span>{a.text}</span>
                {a.to && (
                  <Link
                    to={a.to}
                    className="text-label text-ink-muted underline underline-offset-2 hover:text-ink"
                  >
                    Review
                  </Link>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>

      <Section id="set-up" title="Set up the estate">
        <Row
          step={1}
          name="Accounts"
          purpose="Who signs in, and as what."
          state={
            accounts.data
              ? `${plural(active.length, "active account")}: ${byRole(active)}.${pending ? ` ${plural(pending, "password change")} pending.` : ""}`
              : loading
          }
          to="/admin/accounts"
          action="Manage accounts"
        />
        <Row
          step={2}
          name="Cameras"
          purpose="Each camera's stream, place and health."
          to="/admin/cameras"
          action="Manage cameras"
          state={
            cameras.data
              ? cams.length
                ? `${plural(cams.length, "camera")}: ${healthy} healthy${degraded ? `, ${degraded} degraded` : ""}${offline ? `, ${offline} offline` : ""}.`
                : "No cameras yet."
              : loading
          }
        />
        <Row
          step={3}
          name="Zones"
          purpose="The areas watched, when, and at what priority."
          to="/admin/zones"
          action="Manage zones"
          state={
            zones.data
              ? zoneRows.length
                ? `${plural(zoneRows.length, "zone")}, ${guardZones === 0 ? "none of them a guard zone" : guardZones === 1 ? "1 of them a guard zone" : `${guardZones} of them guard zones`}.`
                : "No zones yet."
              : loading
          }
        />
        <Row
          step={4}
          name="AI settings"
          purpose="Detection thresholds, and whether reports may be written in the cloud."
          to="/admin/ai"
          action="Open AI settings"
        />
      </Section>

      <Section id="run" title="Run the estate">
        <Row
          name="System status"
          purpose="Services, the internet link and storage, in plain words."
          state={
            uplink
              ? uplink.state === "up"
                ? "Internet link up."
                : uplink.state === "down"
                  ? "Internet link down."
                  : "Internet link not yet checked."
              : loading
          }
          to="/admin/system"
          action="Open system"
        />
        <Row
          name="Audit log"
          purpose="Who did what, and when, with a CSV export."
          to="/admin/audit"
          action="Open audit log"
        />
        <Row
          name="Backups"
          purpose="The newest snapshot, and whether evidence is mirrored."
          to="/admin/system"
          action="See backups"
        />
      </Section>
    </div>
  );
}

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section aria-labelledby={id} className="mt-10">
      <h2 id={id} className="text-caption uppercase tracking-[0.12em] text-ink-muted">
        {title}
      </h2>
      <ul className="mt-3 divide-y divide-line rounded-soft ring-1 ring-inset ring-line">{children}</ul>
    </section>
  );
}

function Row({
  step,
  name,
  purpose,
  state,
  to,
  action,
}: {
  step?: number;
  name: string;
  purpose: string;
  state?: string;
  to?: string;
  action?: string;
}) {
  return (
    <li className="flex flex-wrap items-center gap-x-6 gap-y-2 px-4 py-4">
      {/* Unnumbered rows keep the space, so every column lines up. */}
      <span
        aria-hidden
        className={cx(
          "grid size-7 shrink-0 place-items-center rounded-full font-data text-label text-ink-muted",
          step !== undefined && "ring-1 ring-inset ring-line-strong",
        )}
      >
        {step}
      </span>
      <div className="min-w-[220px] flex-1">
        <h3 className="text-body font-medium">{name}</h3>
        <p className="text-label text-ink-muted">{purpose}</p>
      </div>
      <p className="min-w-[260px] flex-[1.4] text-label">{state ?? ""}</p>
      <div className="w-[180px] text-right">
        {to && action ? (
          <Link
            to={to}
            className="inline-flex items-center gap-1.5 text-label font-medium text-ink underline-offset-2 hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
          >
            {action}
            <ArrowRight aria-hidden className="size-4" />
          </Link>
        ) : (
          <span className="text-caption text-ink-muted">Screen not built yet</span>
        )}
      </div>
    </li>
  );
}
