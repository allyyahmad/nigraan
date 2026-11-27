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
      <div className={cx(PAGE, "py-6 font-ui print:hidden")}>
        <button
          type="button"
          onClick={() => navigate(-1)}
          className="inline-flex items-center gap-1 text-label text-ink-muted hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
        >
          <ArrowLeft aria-hidden className="size-4" /> Back
        </button>
        <header className="mt-3 flex flex-wrap items-start justify-between gap-4">
          <div>
            <h1 className="text-headline">
              {CLASS_LABEL[i.crime_class]} at {where}
            </h1>
            <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-label text-ink-muted">
              <SeverityBadge priority={i.priority} />
              <span>{pakistanDateTime(new Date(i.detection_time))}</span>
              <span>{sourceLabel(i)}</span>
              <span>{i.status.replaceAll("_", " ").toLowerCase()}</span>
              <span className="font-data">{i.incident_id.slice(0, 8)}</span>
            </p>
          </div>
          {commandRole && (
            <Button icon={<Printer aria-hidden className="size-4" />} onClick={() => window.print()}>
              Print report
            </Button>
          )}
        </header>

        <div
          role="tablist"
          aria-label="The incident's record"
          className="mt-6 flex gap-1 border-b border-line"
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
                "-mb-px border-b-2 px-3 py-2 text-label focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus",
                tab === t.id
                  ? "border-ink font-medium text-ink"
                  : "border-transparent text-ink-muted hover:text-ink",
              )}
            >
              {t.label}
            </button>
          ))}
        </div>

        <section
          role="tabpanel"
          id={`panel-${tab}`}
          aria-labelledby={`tab-${tab}`}
          className="mt-5 max-w-3xl"
        >
          {tab === "evidence" && (
            <div className="space-y-6">
              <EvidenceView incidentId={i.incident_id} priority={i.priority} />
              {commandRole && <UnmaskPanel incidentId={i.incident_id} />}
              {role === "ADMIN" && <LegalHoldPanel incidentId={i.incident_id} />}
            </div>
          )}
          {tab === "trail" && <TrailTab incidentId={i.incident_id} cameras={cameras.data ?? []} />}
          {tab === "log" && <ResponseLog incident={i} />}
          {tab === "narration" && <NarrationTab incidentId={i.incident_id} />}
        </section>
      </div>
      {commandRole && <IncidentReport incident={i} camera={camera} />}
    </>
  );
}
