import { ArrowLeft, Printer } from "lucide-react";
import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

import { PAGE } from "@/app/shell/screens";
import { pakistanDateTime } from "@/app/time";
import { Button, CLASS_LABEL, SeverityBadge, StateBlock, cx, sourceLabel } from "@/design-system";
import { useCamerasQuery } from "@/domains/cameras/api";
import { EvidenceView } from "@/domains/evidence/EvidenceView";
import { useAppSelector } from "@/store";

import { useIncidentQuery } from "./api";
import { IncidentReport } from "./IncidentReport";
import { NarrationTab } from "./NarrationTab";
import { IncidentSummary } from "./IncidentSummary";
import { ResponseLog } from "./ResponseLogTab";
import { TrailTab } from "./TrailTab";
import { LegalHoldPanel } from "./LegalHoldPanel";
import { UnmaskPanel } from "./UnmaskPanel";

/**
 * An incident's record (F5, scenes 1, 2 and 6; FR-M08-05, -06): the evidence,
 * the suspect's trail, the response log and the assistant's narration, and for
 * security command and administrators the unblurred original behind a stated
 * reason (FR-M05-05) and the printable report.
 *
 * Reached from the queue, the map and search, not from the navigation: it is
 * one incident's page.
 */

type Tab = "evidence" | "trail" | "log" | "narration";

/** The status, as the people working it say it (the command map's legend uses the same words). */
const STATUS_LABEL: Record<string, string> = {
  DETECTED: "Detected",
  PENDING_VERIFICATION: "Awaiting a decision",
  VERIFIED: "Verified",
  DISPATCHED: "Guard dispatched",
  ACKNOWLEDGED: "Guard on the way",
  ON_SCENE: "Guard on scene",
  RESOLVED: "Resolved",
  DISMISSED: "Dismissed",
};

const TABS: { id: Tab; label: string }[] = [
  { id: "evidence", label: "Evidence" },
  { id: "trail", label: "Suspect trail" },
  { id: "log", label: "Response log" },
  { id: "narration", label: "Narration" },
];

export default function IncidentPage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const role = useAppSelector((s) => s.auth.user?.role);
  const commandRole = role === "SECURITY_COMMAND" || role === "ADMIN";
  const incident = useIncidentQuery(id, { pollingInterval: 15_000 });
  const cameras = useCamerasQuery();
  const [tab, setTab] = useState<Tab>("evidence");
  const i = incident.data;

  if (!i) {
    return (
      <div className={cx(PAGE, "py-10")}>
        <StateBlock
          state={incident.isError ? "error" : "loading"}
          title={
            !incident.isError
              ? "Opening the incident"
              : (incident.error as { status?: number })?.status === 404
                ? "This incident could not be found"
                : "This incident could not be loaded. Try again in a moment."
          }
        />
      </div>
    );
  }
  const camera = (cameras.data ?? []).find((c) => c.camera_id === i.camera_id);
  const where = camera?.name ?? "an unknown camera";

  return (
    <>
      <div className="mx-auto w-full max-w-[1440px] px-8 py-6 font-ui print:hidden">
        <button
          type="button"
          onClick={() => navigate(-1)}
          className="inline-flex items-center gap-1 rounded-soft text-label text-ink-muted hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
        >
          <ArrowLeft aria-hidden className="size-4" /> Back
        </button>
        <header className="mt-3 flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <SeverityBadge priority={i.priority} />
              <span className="inline-flex h-6 items-center rounded-full bg-action/15 px-2.5 text-caption font-semibold text-ink ring-1 ring-inset ring-action/30">
                {STATUS_LABEL[i.status] ?? i.status}
              </span>
              {i.source !== "MODEL" && (
                <span className="inline-flex h-6 items-center rounded-full bg-panel px-2.5 text-caption text-ink-muted ring-1 ring-inset ring-line">
                  {sourceLabel(i)}
                </span>
              )}
            </div>
            <h1 className="mt-2 text-display">
              {CLASS_LABEL[i.crime_class]} at {where}
            </h1>
            <p className="mt-1 flex flex-wrap items-center gap-x-2 text-body text-ink-muted">
              <span>Detected {pakistanDateTime(new Date(i.detection_time))}</span>
              {i.source === "MODEL" && (
                <>
                  <span aria-hidden>·</span>
                  <span>{Math.round(i.confidence * 100)}% confidence</span>
                </>
              )}
              <span aria-hidden>·</span>
              <span className="font-data text-label">#{i.incident_id.slice(0, 8)}</span>
            </p>
          </div>
          {commandRole && (
            <Button icon={<Printer aria-hidden className="size-4" />} onClick={() => window.print()}>
              Print report
            </Button>
          )}
        </header>

        <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
          <div className="min-w-0">
            <div
              role="tablist"
              aria-label="The incident's record"
              className="inline-flex gap-1 rounded-soft bg-panel p-1 ring-1 ring-inset ring-line"
            >
              {TABS.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  role="tab"
                  id={`tab-${t.id}`}
                  aria-selected={tab === t.id}
                  aria-controls={`panel-${t.id}`}
                  onClick={() => setTab(t.id)}
                  className={cx(
                    "rounded-tight px-3.5 py-1.5 text-label transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus",
                    tab === t.id
                      ? "bg-raised font-semibold text-ink shadow-sm ring-1 ring-inset ring-line"
                      : "text-ink-muted hover:bg-raised/60 hover:text-ink",
                  )}
                >
                  {t.label}
                </button>
              ))}
            </div>

            <section role="tabpanel" id={`panel-${tab}`} aria-labelledby={`tab-${tab}`} className="mt-5">
              {tab === "evidence" && (
                <div className="space-y-6">
                  <EvidenceView
                    incidentId={i.incident_id}
                    priority={i.priority}
                    detectedAt={i.detection_time}
                  />
                  {commandRole && <UnmaskPanel incidentId={i.incident_id} />}
                  {role === "ADMIN" && <LegalHoldPanel incidentId={i.incident_id} />}
                </div>
              )}
              {tab === "trail" && <TrailTab incidentId={i.incident_id} cameras={cameras.data ?? []} />}
              {tab === "log" && <ResponseLog incident={i} />}
              {tab === "narration" && <NarrationTab incidentId={i.incident_id} />}
            </section>
          </div>

          <aside aria-label="Summary" className="lg:sticky lg:top-6 lg:self-start">
            <IncidentSummary incident={i} camera={camera} />
          </aside>
        </div>
      </div>
      {commandRole && <IncidentReport incident={i} camera={camera} />}
    </>
  );
}
