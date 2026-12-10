import { Play, RotateCcw, Send } from "lucide-react";
import type { ReactNode } from "react";

import { PAGE } from "@/app/shell/screens";
import { Button, StateBlock, cx } from "@/design-system";
import { useDemoCommandMutation, useDemoState } from "@/domains/operator/demo";
import { bytes, percent } from "@/domains/system/format";

import { AdminNav } from "./AdminNav";
import { useAdminHealthQuery, useBackupsQuery, useEmailSetupQuery, useSendTestEmailMutation } from "./api";

/**
 * System (F2, scene 7; FR-M13-07, FR-M13-08, FR-M13-08a).
 *
 * Each service with its state in words (from the signal it gives off, never
 * from a Docker socket the API must not hold), the detection queue and the
 * machine, then the backups: the newest snapshot's age, whether one was
 * missed, and whether evidence is copied with the database, which a restore
 * without it would leave as broken links.
 *
 * Then email: whether it is set up, who it sends as, where its links point,
 * and a test sent to the administrator's own address, which is the quickest
 * way to see that a provider's settings are right.
 *
 * Restarts are not offered here (FR-M13-14, a SHOULD): restarting a container
 * from the browser needs the Docker socket, which is root on the host, and
 * Docker's restart policies already restart a failed service.
 */

const STATE: Record<string, { dot: string; word: string }> = {
  ok: { dot: "bg-cam-healthy", word: "Working" },
  down: { dot: "bg-sev-high", word: "Not working" },
  unknown: { dot: "bg-ink-muted", word: "Not known yet" },
};

export default function SystemPage() {
  const health = useAdminHealthQuery(undefined, { pollingInterval: 10_000 });
  const backups = useBackupsQuery(undefined, { pollingInterval: 60_000 });
  const h = health.data;
  const b = backups.data;

  return (
    <div className={cx(PAGE, "py-8 font-ui")}>
      <AdminNav />
      <header className="mt-6">
        <h1 className="text-headline">System</h1>
        <p className="mt-1 text-body text-ink-muted">
          The services behind Nigraan, the machine they run on, its backups and its email.
        </p>
      </header>

      <Section id="services" title="Services">
        {!h ? (
          <StateBlock
            state={health.isError ? "error" : "loading"}
            title={health.isError ? "Health could not be read" : "Checking the services"}
          />
        ) : (
          <ul className="divide-y divide-line rounded-soft ring-1 ring-inset ring-line">
            {h.services.map((s) => {
              const look = STATE[s.state] ?? STATE.unknown;
              return (
                <li key={s.name} className="flex flex-wrap items-center gap-x-6 gap-y-1 px-4 py-3">
                  <span className="w-[200px] text-body font-medium">{s.name}</span>
                  <span className="flex w-[140px] items-center gap-2 text-label">
                    <span aria-hidden className={cx("size-2 rounded-full", look.dot)} />
                    {look.word}
                  </span>
                  <span className="min-w-[200px] flex-1 text-label text-ink-muted">{s.detail}</span>
                </li>
              );
            })}
          </ul>
        )}
        <p className="text-caption text-ink-muted">
          Docker restarts a service that stops by itself. Restarting one from here is not offered, because it
          would give this server control of the whole machine.
        </p>
      </Section>

      {h && (
        <Section id="machine" title="The machine">
          <dl className="grid gap-px overflow-hidden rounded-soft bg-line ring-1 ring-inset ring-line sm:grid-cols-4">
            <Fact label="Detection queue">
              {h.queue_pending ?? 0} waiting
              {h.queue_length !== null ? ` of ${h.queue_length.toLocaleString("en-GB")} kept` : ""}
            </Fact>
            <Fact label="Streams">
              {h.streams_connected ?? 0} of {h.streams_total ?? 0} connected
            </Fact>
            <Fact label="Load">
              {h.load_1m !== null ? h.load_1m.toFixed(1) : "not known"}
              {h.cpu_count ? ` on ${h.cpu_count} processors` : ""}
            </Fact>
            <Fact label="Memory and disk">
              {percent(h.memory_used_fraction)} memory; {bytes(h.disk_free_bytes)} disk free
            </Fact>
          </dl>
        </Section>
      )}

      <Section id="backups" title="Backups">
        {!b ? (
          <StateBlock
            state={backups.isError ? "error" : "loading"}
            title={backups.isError ? "Backups could not be read" : "Reading the backups"}
          />
        ) : (
          <div className="space-y-3">
            <ul className="divide-y divide-line rounded-soft ring-1 ring-inset ring-line">
              <BackupRow tone={b.stale ? "attention" : "good"}>
                {b.newest
                  ? `The newest snapshot is from ${b.newest}, ${b.age_hours !== null ? `${Math.round(b.age_hours)} hours ago` : "age not known"}.${b.stale ? " One is overdue." : ""}`
                  : "There are no snapshots yet. The first runs tonight."}
              </BackupRow>
              <BackupRow tone={b.evidence_included ? "good" : "attention"}>
                {b.evidence_included
                  ? "Evidence clips are copied with each snapshot, so a restore keeps them."
                  : "Evidence clips are not copied, so a restore would keep incident records but not their clips."}
              </BackupRow>
              <BackupRow tone="neutral">
                {`${b.snapshots.length} snapshot${b.snapshots.length === 1 ? "" : "s"} kept: the last ${b.keep_daily} days and ${b.keep_weekly} weeks.`}
              </BackupRow>
            </ul>
            {b.snapshots.length > 0 && (
              <p className="font-data text-caption text-ink-muted">{b.snapshots.join("  ")}</p>
            )}
          </div>
        )}
      </Section>

      <EmailSection />
      <DemoSection />
    </div>
  );
}

/** Whether email is set up, where its links point, and a test to the administrator. */
function EmailSection() {
  const setup = useEmailSetupQuery();
  const [sendTest, test] = useSendTestEmailMutation();
  const e = setup.data;
  const local = e ? /\/\/(localhost|127\.0\.0\.1)(:|\/|$)/.test(e.link_base) : false;
  const result = test.data;

  return (
    <Section id="email" title="Email">
      {!e ? (
        <StateBlock
          state={setup.isError ? "error" : "loading"}
          title={setup.isError ? "The email setup could not be read" : "Reading the email setup"}
        />
      ) : (
        <div className="space-y-3">
          <ul className="divide-y divide-line rounded-soft ring-1 ring-inset ring-line">
            <BackupRow tone={e.configured ? "good" : "attention"}>
              {e.configured
                ? `Set up: sending as ${e.sender} through ${e.host}:${e.port}${e.security === "none" ? ", unencrypted" : ` with ${e.security.toUpperCase()}`}.`
                : "Not set up, so invitations, password resets by email and alert emails are off. Set the SMTP values in .env (deploy/README.md)."}
            </BackupRow>
            <BackupRow tone={local ? "attention" : "good"}>
              {local
                ? `Links in emails open ${e.link_base}, which works only on this machine. Set PUBLIC_URL for links that work anywhere.`
                : `Links in emails open ${e.link_base}.`}
            </BackupRow>
          </ul>
          {e.configured && (
            <div className="flex flex-wrap items-center gap-3">
              <Button
                icon={<Send aria-hidden className="size-4" />}
                disabled={test.isLoading}
                onClick={() => void sendTest()}
              >
                {test.isLoading ? "Sending…" : "Send a test email to me"}
              </Button>
              {result && (
                <p role="status" className="text-label">
                  {result.sent
                    ? `Sent to ${result.to}. Check that inbox, and its spam folder.`
                    : `Not sent: ${result.problem ?? "the mail server did not accept it."}`}
                </p>
              )}
              {test.isError && (
                <p role="alert" className="text-label">
                  The test could not be sent. Try again.
                </p>
              )}
            </div>
          )}
        </div>
      )}
    </Section>
  );
}

/** DEMO ONLY (local): Start / Reset the scripted demo. Shown only when the backend runs in DEMO_MODE. */
function DemoSection() {
  const demo = useDemoState();
  const [command, sent] = useDemoCommandMutation();
  if (!demo) return null;
  const where =
    demo.status === "running" && demo.loop_position !== null
      ? `Running: ${Math.floor(demo.loop_position)} s of ${demo.loop_seconds} s.`
      : demo.status === "finished"
        ? "Finished. The cameras keep playing; Start again for another run."
        : "Idle. Reset, then Start.";
  return (
    <Section id="demo" title="Scripted demo">
      <p className="text-label text-ink-muted">
        Fixed detections on the acted clips, marked scripted (never counted as model results). {where}
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <Button
          variant="primary"
          icon={<Play aria-hidden className="size-4" />}
          disabled={sent.isLoading}
          onClick={() => void command("start")}
        >
          Start demo
        </Button>
        <Button
          icon={<RotateCcw aria-hidden className="size-4" />}
          disabled={sent.isLoading}
          onClick={() => void command("reset")}
        >
          Reset demo
        </Button>
      </div>
    </Section>
  );
}

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section id={id} aria-labelledby={`${id}-title`} className="mt-8 space-y-3">
      <h2 id={`${id}-title`} className="text-title">
        {title}
      </h2>
      {children}
    </section>
  );
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="bg-canvas px-4 py-3">
      <dt className="text-caption uppercase tracking-[0.08em] text-ink-muted">{label}</dt>
      <dd className="mt-1 text-body">{children}</dd>
    </div>
  );
}

function BackupRow({ tone, children }: { tone: "good" | "attention" | "neutral"; children: ReactNode }) {
  const dot = tone === "good" ? "bg-cam-healthy" : tone === "attention" ? "bg-sev-high" : "bg-ink-muted";
  return (
    <li className="flex items-start gap-3 px-4 py-3 text-body">
      <span aria-hidden className={cx("mt-2 size-2 shrink-0 rounded-full", dot)} />
      {children}
    </li>
  );
}
