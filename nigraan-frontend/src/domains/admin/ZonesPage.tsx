import { Plus, RefreshCw, ShieldCheck } from "lucide-react";
import { useMemo, useState, type FormEvent } from "react";

import { PAGE } from "@/app/shell/screens";
import { QueryState } from "@/app/states/QueryState";
import {
  Button,
  CameraHealthBadge,
  ConfirmDialog,
  FIELD,
  Field,
  PRIORITIES,
  SEVERITY,
  Select,
  SeverityBadge,
  cx,
} from "@/design-system";
import { useCameraSnapshotQuery, useCamerasQuery } from "@/domains/cameras/api";
import {
  useCreateZoneMutation,
  useDeleteZoneMutation,
  useUpdateZoneMutation,
  useZonesQuery,
} from "@/domains/zones/api";
import { scheduleSummary } from "@/domains/zones/schedule";
import { ScheduleEditor } from "@/domains/zones/ScheduleEditor";
import { polygonProblem, scheduleProblem, type Point } from "@/domains/zones/validate";
import { ZoneCanvas } from "@/domains/zones/ZoneCanvas";
import { refusal } from "@/store/refusal";
import type { Camera, Priority, Zone, ZoneSchedule } from "@/types";

import { AdminNav } from "./AdminNav";

/**
 * Zones (F2, scene 5; FR-M07-09, FR-M03-08).
 *
 * A zone is where, and when, a person counts as an intrusion: a polygon drawn
 * over one camera's current frame, armed for set hours, with the priority its
 * alerts start at and whether it is a guard zone. Pick a camera, see its zones
 * over what it sees now, and draw, edit or remove one; the running pipeline
 * loads the change within seconds (the zones topic on `config:pipeline`).
 * Removing keeps the row, since incidents it raised still name it.
 *
 * This is the zone editor's first session in a real browser (D38); the legacy
 * console's editor had only unit tests.
 */

interface Draft {
  zone_id?: string;
  name: string;
  points: Point[];
  schedule: ZoneSchedule[];
  priority: Priority;
  guard: boolean;
}

const fresh = (): Draft => ({
  name: "",
  points: [],
  schedule: [{ days: [0, 1, 2, 3, 4, 5, 6], start_time: "22:00", end_time: "06:00" }],
  priority: "MEDIUM",
  guard: false,
});

export default function ZonesPage() {
  const cameras = useCamerasQuery();
  const zones = useZonesQuery();
  const [cameraId, setCameraId] = useState<string | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [removing, setRemoving] = useState<Zone | null>(null);
  const [removeError, setRemoveError] = useState<string | null>(null);
  const [remove, removingState] = useDeleteZoneMutation();

  const counts = useMemo(() => {
    const n = new Map<string, number>();
    for (const z of zones.data ?? [])
      if (z.is_active && z.camera_id) n.set(z.camera_id, (n.get(z.camera_id) ?? 0) + 1);
    return n;
  }, [zones.data]);

  const camera = (cameras.data ?? []).find((c) => c.camera_id === cameraId) ?? cameras.data?.[0] ?? null;
  const cameraZones = (zones.data ?? []).filter((z) => z.is_active && z.camera_id === camera?.camera_id);

  return (
    <div className={cx(PAGE, "py-8 font-ui")}>
      <AdminNav />
      <header className="mt-6">
        <h1 className="text-headline">Zones</h1>
        <p className="mt-1 text-body text-ink-muted">
          Where, and when, a person in a camera&apos;s view counts as an intrusion.
        </p>
      </header>

      {notice && (
        <p
          role="status"
          className="mt-5 rounded-soft bg-panel px-3 py-2 text-label ring-1 ring-inset ring-line"
        >
          {notice}
        </p>
      )}

      <div className="mt-6">
        <QueryState
          query={cameras}
          loading="Loading cameras"
          empty={{
            title: "No cameras yet",
            body: "Zones are drawn over a camera's view. Add a camera first.",
          }}
          isEmpty={(rows) => rows.length === 0}
        >
          {(rows) => (
            <div className="grid gap-6 lg:grid-cols-[260px_minmax(0,1fr)]">
              <nav aria-label="Cameras" className="space-y-1">
                {rows.map((c) => (
                  <button
                    key={c.camera_id}
                    type="button"
                    aria-current={c.camera_id === camera?.camera_id ? "true" : undefined}
                    disabled={draft !== null}
                    onClick={() => setCameraId(c.camera_id)}
                    className={cx(
                      "flex w-full items-center justify-between gap-3 rounded-soft px-3 py-2 text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus disabled:opacity-60",
                      c.camera_id === camera?.camera_id
                        ? "bg-raised ring-1 ring-inset ring-line-strong"
                        : "hover:bg-raised/60",
                    )}
                  >
                    <span className="min-w-0">
                      <span className="block truncate text-label font-medium">{c.name}</span>
                      <CameraHealthBadge status={c.status} />
                    </span>
                    <span className="shrink-0 text-caption text-ink-muted tabular-nums">
                      {counts.get(c.camera_id) ?? 0} {counts.get(c.camera_id) === 1 ? "zone" : "zones"}
                    </span>
                  </button>
                ))}
              </nav>

              {camera && (
                <CameraZones
                  key={camera.camera_id}
                  camera={camera}
                  zones={cameraZones}
                  draft={draft}
                  setDraft={setDraft}
                  onSaved={setNotice}
                  onRemove={setRemoving}
                />
              )}
            </div>
          )}
        </QueryState>
      </div>

      {removing && (
        <ConfirmDialog
          open
          onOpenChange={(open) => {
            if (!open) {
              setRemoving(null);
              setRemoveError(null);
            }
          }}
          title={`Remove ${removing.name}?`}
          body="The pipeline stops checking it within a few seconds. Incidents it raised keep its name."
          confirm="Remove zone"
          onConfirm={() =>
            void remove(removing.zone_id)
              .unwrap()
              .then(() => {
                setNotice(`${removing.name} is removed.`);
                setRemoving(null);
              })
              .catch((err) => setRemoveError(refusal(err, "The zone could not be removed. Try again.")))
          }
          busy={removingState.isLoading}
          error={removeError}
        />
      )}
    </div>
  );
}

function CameraZones({
  camera,
  zones,
  draft,
  setDraft,
  onSaved,
  onRemove,
}: {
  camera: Camera;
  zones: Zone[];
  draft: Draft | null;
  setDraft: (d: Draft | null) => void;
  onSaved: (message: string) => void;
  onRemove: (zone: Zone) => void;
}) {
  const frame = useCameraSnapshotQuery(camera.camera_id);
  const others = zones
    .filter((z) => z.zone_id !== draft?.zone_id)
    .map((z) => ({ zone_id: z.zone_id, name: z.name, polygon: z.polygon as Point[] }));

  return (
    <section aria-label={`${camera.name}'s zones`} className="min-w-0 space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-title">{camera.name}</h2>
        <div className="flex gap-2">
          <Button
            size="sm"
            icon={<RefreshCw aria-hidden className="size-3.5" />}
            onClick={() => void frame.refetch()}
            disabled={frame.isFetching}
          >
            New frame
          </Button>
          {!draft && (
            <Button
              size="sm"
              variant="primary"
              icon={<Plus aria-hidden className="size-3.5" />}
              onClick={() => setDraft(fresh())}
            >
              New zone
            </Button>
          )}
        </div>
      </div>

      <ZoneCanvas
        imageUrl={frame.data ?? null}
        cameraName={camera.name}
        points={draft?.points ?? []}
        onChange={draft ? (points) => setDraft({ ...draft, points }) : undefined}
        others={others}
      />

      {draft ? (
        <ZoneForm camera={camera} draft={draft} setDraft={setDraft} onSaved={onSaved} />
      ) : zones.length === 0 ? (
        <p className="rounded-soft bg-panel px-4 py-6 text-center text-body text-ink-muted ring-1 ring-inset ring-line">
          No zones on this camera. A person anywhere in its view raises nothing by place alone.
        </p>
      ) : (
        <ul className="divide-y divide-line rounded-soft ring-1 ring-inset ring-line">
          {zones.map((z) => (
            <li key={z.zone_id} className="flex flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3">
              <div className="min-w-[200px] flex-1">
                <p className="flex items-center gap-2 text-body font-medium">
                  {z.name}
                  {z.is_guard_zone && (
                    <span className="inline-flex items-center gap-1 text-caption font-normal text-ink-muted">
                      <ShieldCheck aria-hidden className="size-3.5" />
                      Guard zone
                    </span>
                  )}
                </p>
                <p className="text-label text-ink-muted">{scheduleSummary(z.active_schedule ?? [])}</p>
              </div>
              <SeverityBadge priority={z.default_priority} />
              <div className="flex gap-1">
                <Button
                  size="sm"
                  onClick={() =>
                    setDraft({
                      zone_id: z.zone_id,
                      name: z.name,
                      points: z.polygon as Point[],
                      schedule: z.active_schedule ?? [],
                      priority: z.default_priority,
                      guard: z.is_guard_zone,
                    })
                  }
                >
                  Edit
                </Button>
                <Button size="sm" variant="quiet" onClick={() => onRemove(z)}>
                  Remove
                </Button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function ZoneForm({
  camera,
  draft,
  setDraft,
  onSaved,
}: {
  camera: Camera;
  draft: Draft;
  setDraft: (d: Draft | null) => void;
  onSaved: (message: string) => void;
}) {
  const [error, setError] = useState<string | null>(null);
  const [create, creating] = useCreateZoneMutation();
  const [update, updating] = useUpdateZoneMutation();
  const shapeProblem = polygonProblem(draft.points);
  const hoursProblem = scheduleProblem(draft.schedule);
  const problem = !draft.name.trim() ? "Give the zone a name." : (shapeProblem ?? hoursProblem);
  const busy = creating.isLoading || updating.isLoading;

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (problem) return;
    setError(null);
    const body = {
      name: draft.name.trim(),
      polygon: draft.points,
      active_schedule: draft.schedule,
      default_priority: draft.priority,
      is_guard_zone: draft.guard,
    };
    try {
      if (draft.zone_id) await update({ zone_id: draft.zone_id, patch: body }).unwrap();
      else await create({ ...body, camera_id: camera.camera_id }).unwrap();
      onSaved(`${body.name} is saved. The pipeline checks it within a few seconds.`);
      setDraft(null);
    } catch (err) {
      setError(refusal(err, "The zone could not be saved. Try again."));
    }
  };

  return (
    <form
      onSubmit={onSubmit}
      className="space-y-4 rounded-soft bg-panel p-4 ring-1 ring-inset ring-line"
      noValidate
    >
      <h3 className="text-label font-semibold">{draft.zone_id ? `Editing ${draft.name}` : "New zone"}</h3>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field id="zone-name" label="Name" hint="As the guards call the place.">
          <input
            id="zone-name"
            autoComplete="off"
            value={draft.name}
            onChange={(e) => setDraft({ ...draft, name: e.target.value })}
            className={FIELD}
          />
        </Field>
        <Field id="zone-priority" label="Priority" hint="Where its alerts start; evidence can raise it.">
          <Select
            id="zone-priority"
            value={draft.priority}
            onChange={(e) => setDraft({ ...draft, priority: e.target.value as Priority })}
          >
            {PRIORITIES.map((p) => (
              <option key={p} value={p}>
                {SEVERITY[p].label}
              </option>
            ))}
          </Select>
        </Field>
      </div>
      <label className="flex items-start gap-2 text-label">
        <input
          type="checkbox"
          checked={draft.guard}
          onChange={(e) => setDraft({ ...draft, guard: e.target.checked })}
          className="mt-0.5 size-4 accent-action"
        />
        <span>
          Guard zone
          <span className="block text-caption text-ink-muted">
            A guard&apos;s own weapon here does not raise an alert&apos;s priority during a guard shift.
          </span>
        </span>
      </label>
      <ScheduleEditor schedule={draft.schedule} onChange={(schedule) => setDraft({ ...draft, schedule })} />

      {(error ?? (draft.points.length > 0 ? problem : null)) && (
        <p
          role="alert"
          className="rounded-soft bg-sev-high/10 px-3 py-2 text-label ring-1 ring-inset ring-sev-high/40"
        >
          {error ?? problem}
        </p>
      )}
      <div className="flex justify-end gap-2">
        <Button onClick={() => setDraft(null)}>Cancel</Button>
        <Button type="submit" variant="primary" disabled={busy || problem !== null}>
          {busy ? "Saving…" : "Save zone"}
        </Button>
      </div>
    </form>
  );
}
