import { FileText, Printer } from "lucide-react";
import { useState } from "react";

import { pakistanIsoDate, pakistanTime } from "@/app/time";
import { Button, cx, Field, FIELD, incidentName, Select, StateBlock } from "@/design-system";
import { useCamerasQuery } from "@/domains/cameras/api";
import { useIncidentsQuery } from "@/domains/incidents/api";
import { refusal } from "@/store/refusal";

import {
  useLazyCameraReportQuery,
  useLazyDayReportQuery,
  useLazyIncidentReportQuery,
  type Report,
} from "./api";
import { ReportView } from "./ReportView";

type Kind = "day" | "camera" | "incident";

const KINDS: { kind: Kind; label: string; about: string }[] = [
  { kind: "day", label: "A day", about: "Everything raised on one day, how it was decided and answered." },
  { kind: "camera", label: "A camera", about: "One camera over up to a month: what it raised, and when." },
  { kind: "incident", label: "An incident", about: "One incident from start to finish, step by step." },
];

const DAY_MS = 86_400_000;

/**
 * Reports (M12): chosen from a list with their filters, so they always answer.
 * The question box matches words to fixed templates and can miss; a report
 * cannot. Worked out on this server from the record, no model involved.
 */
export function ReportsPanel({ onReport }: { onReport: (report: Report | null) => void }) {
  const today = pakistanIsoDate(new Date());
  const [kind, setKind] = useState<Kind>("day");
  const [day, setDay] = useState(today);
  const [cameraId, setCameraId] = useState("");
  const [start, setStart] = useState(() => pakistanIsoDate(new Date(new Date().getTime() - 6 * DAY_MS)));
  const [end, setEnd] = useState(today);
  const [incidentCamera, setIncidentCamera] = useState("");
  const [incidentId, setIncidentId] = useState("");

  const cameras = useCamerasQuery();
  const recent = useIncidentsQuery(
    { order: "recent", page_size: 50, ...(incidentCamera ? { camera_id: incidentCamera } : {}) },
    { skip: kind !== "incident" },
  );
  const [dayReport, dayState] = useLazyDayReportQuery();
  const [cameraReport, cameraState] = useLazyCameraReportQuery();
  const [incidentReport, incidentState] = useLazyIncidentReportQuery();
  const state = { day: dayState, camera: cameraState, incident: incidentState }[kind];
  const report = state.isUninitialized ? null : (state.currentData ?? null);

  const cameraList = [...(cameras.data ?? [])].sort((a, b) => a.name.localeCompare(b.name));
  const chosenCamera = cameraId || cameraList[0]?.camera_id || "";
  const cameraName = new Map(cameraList.map((c) => [c.camera_id, c.name]));
  const ready =
    kind === "day" ? !!day : kind === "camera" ? !!chosenCamera && !!start && !!end : !!incidentId;

  const make = async () => {
    const result =
      kind === "day"
        ? await dayReport(day)
        : kind === "camera"
          ? await cameraReport({ camera_id: chosenCamera, start, end })
          : await incidentReport(incidentId);
    onReport(result.data ?? null);
  };

  return (
    <div className="space-y-6">
      <div role="radiogroup" aria-label="Which report" className="grid gap-2 sm:grid-cols-3">
        {KINDS.map((k) => (
          <button
            key={k.kind}
            type="button"
            role="radio"
            aria-checked={kind === k.kind}
            onClick={() => {
              setKind(k.kind);
              onReport(null);
            }}
            className={cx(
              "rounded-soft px-4 py-3 text-left ring-inset transition-colors focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus",
              kind === k.kind
                ? "bg-action/10 ring-2 ring-action"
                : "bg-panel ring-1 ring-line hover:ring-line-strong",
            )}
          >
            <span className={cx("block text-body font-semibold", kind === k.kind && "text-action")}>
              {k.label}
            </span>
            <span className="block text-label text-ink-muted">{k.about}</span>
          </button>
        ))}
      </div>

      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          void make();
        }}
      >
        {kind === "day" && (
          <Field id="report-day" label="Day" className="w-48">
            <input
              id="report-day"
              type="date"
              value={day}
              max={today}
              onChange={(e) => setDay(e.target.value)}
              className={FIELD}
            />
          </Field>
        )}
        {kind === "camera" && (
          <>
            <Field id="report-camera" label="Camera" className="w-64">
              <Select id="report-camera" value={chosenCamera} onChange={(e) => setCameraId(e.target.value)}>
                {cameraList.map((c) => (
                  <option key={c.camera_id} value={c.camera_id}>
                    {c.name}
                  </option>
                ))}
              </Select>
            </Field>
            <Field id="report-start" label="From" className="w-44">
              <input
                id="report-start"
                type="date"
                value={start}
                max={end}
                onChange={(e) => setStart(e.target.value)}
                className={FIELD}
              />
            </Field>
            <Field id="report-end" label="To" className="w-44">
              <input
                id="report-end"
                type="date"
                value={end}
                min={start}
                max={today}
                onChange={(e) => setEnd(e.target.value)}
                className={FIELD}
              />
            </Field>
          </>
        )}
        {kind === "incident" && (
          <>
            <Field id="report-incident-camera" label="Camera" className="w-56">
              <Select
                id="report-incident-camera"
                value={incidentCamera}
                onChange={(e) => {
                  setIncidentCamera(e.target.value);
                  setIncidentId("");
                }}
              >
                <option value="">Any camera</option>
                {cameraList.map((c) => (
                  <option key={c.camera_id} value={c.camera_id}>
                    {c.name}
                  </option>
                ))}
              </Select>
            </Field>
            <Field id="report-incident" label="Incident" className="min-w-0 flex-1 sm:min-w-[22rem]">
              <Select id="report-incident" value={incidentId} onChange={(e) => setIncidentId(e.target.value)}>
                <option value="">
                  {recent.isFetching ? "Loading the latest incidents" : "Choose one of the latest 50"}
                </option>
                {(recent.data?.items ?? []).map((i) => (
                  <option key={i.incident_id} value={i.incident_id}>
                    {new Date(i.detection_time).toLocaleDateString("en-GB", {
                      timeZone: "Asia/Karachi",
                      day: "numeric",
                      month: "short",
                    })}{" "}
                    {pakistanTime(new Date(i.detection_time)).slice(0, 5)} · {incidentName(i)} ·{" "}
                    {cameraName.get(i.camera_id) ?? "A removed camera"}
                  </option>
                ))}
              </Select>
            </Field>
          </>
        )}
        <Button
          type="submit"
          variant="primary"
          icon={<FileText aria-hidden className="size-4" />}
          disabled={!ready || state.isFetching}
        >
          Make the report
        </Button>
        {report && (
          <Button
            type="button"
            icon={<Printer aria-hidden className="size-4" />}
            onClick={() => window.print()}
          >
            Print or save as PDF
          </Button>
        )}
      </form>

      {state.isFetching ? (
        <StateBlock state="loading" title="Working out the report" />
      ) : state.isError ? (
        <p role="alert" className="text-label text-sev-high">
          {refusal(state.error, "The report could not be made. Try again.")}
        </p>
      ) : report ? (
        <ReportView report={report} />
      ) : null}
    </div>
  );
}
