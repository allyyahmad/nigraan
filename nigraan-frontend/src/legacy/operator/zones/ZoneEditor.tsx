import { useMemo, useState } from "react";
import { AlertTriangle, RefreshCw, Save, Shield, Trash2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { useCamerasQuery, useCameraSnapshotQuery } from "@/domains/cameras/api";
import {
  useCreateZoneMutation,
  useDeleteZoneMutation,
  useUpdateZoneMutation,
  useZonesQuery,
} from "@/domains/zones/api";
import { PRIORITY_ORDER, type Priority, type Zone, type ZoneSchedule } from "@/types";
import { PolygonCanvas } from "./PolygonCanvas";
import { ScheduleFields } from "./ScheduleFields";
import { polygonProblem, scheduleProblem, type Point } from "@/domains/zones/validate";

/**
 * Operator zone editor — FR-M07-09, task 3.6.
 *
 * The last piece of Phase 3, and the one the demo turns on: draw a polygon on a
 * camera still, set its hours, priority and guard-zone flag, save, and a
 * running pipeline picks it up inside five seconds with no restart.
 *
 * **Saving requires a camera, and that is not a form nicety.** A polygon is
 * stored in normalised coordinates of one camera's frame; a zone with no
 * `camera_id` is never evaluated by the rule engine — it is not tested against
 * every camera, it is skipped. Allowing a save without one would produce a zone
 * that looks correct in this editor, appears in the list, and silently never
 * fires. The pipeline logs a count of these; nobody reads that log.
 *
 * **Every save arms a real rule on a real camera.** Intrusion is deterministic
 * (BDR-003), so there is no confidence score to filter a bad zone's alerts —
 * a wrong polygon is a steady stream of false intrusions until somebody edits
 * it (risk M03-R6). Hence the pre-flight checks and the explicit disarm state
 * rather than a delete.
 */

const BLANK: Draft = {
  name: "",
  polygon: [],
  active_schedule: [{ days: [0, 1, 2, 3, 4, 5, 6], start_time: "22:00", end_time: "06:00" }],
  default_priority: "MEDIUM",
  is_guard_zone: false,
};

interface Draft {
  name: string;
  polygon: Point[];
  active_schedule: ZoneSchedule[];
  default_priority: Priority;
  is_guard_zone: boolean;
}

export const ZoneEditor = ({ className }: { className?: string }) => {
  const { data: cameras = [] } = useCamerasQuery();
  // Inactive zones included: a soft-deleted zone is disarmed, not gone, and the
  // editor is the only place it can be armed again.
  const { data: zones = [] } = useZonesQuery({ include_inactive: true });

  // **Derived, not stored with an effect.** Defaulting in a `useEffect` means
  // a render with no camera followed by a second render with one — a cascading
  // render the linter rejects, and a flash of the "pick a camera" state on
  // every mount. `?? cameras[0]` picks the default up the moment the query
  // resolves, with no extra render at all.
  const [chosen, setChosen] = useState<string | null>(null);
  const cameraId = chosen ?? cameras[0]?.camera_id ?? null;

  const [editing, setEditing] = useState<string | null>(null);
  const [draft, setDraft] = useState<Draft>(BLANK);

  const [create, createState] = useCreateZoneMutation();
  const [update, updateState] = useUpdateZoneMutation();
  const [remove] = useDeleteZoneMutation();

  const {
    data: snapshot,
    isFetching: snapshotLoading,
    isError: snapshotError,
    refetch: refetchSnapshot,
  } = useCameraSnapshotQuery(cameraId ?? "", { skip: !cameraId });

  const onThisCamera = useMemo(() => zones.filter((z) => z.camera_id === cameraId), [zones, cameraId]);

  const others = useMemo(
    () =>
      onThisCamera
        .filter((z) => z.zone_id !== editing && z.is_active)
        .map((z) => ({ zone_id: z.zone_id, name: z.name, polygon: z.polygon as Point[] })),
    [onThisCamera, editing],
  );

  const startNew = () => {
    setEditing(null);
    setDraft(BLANK);
  };

  const startEdit = (zone: Zone) => {
    setEditing(zone.zone_id);
    setDraft({
      name: zone.name,
      polygon: zone.polygon as Point[],
      active_schedule: zone.active_schedule ?? [],
      default_priority: zone.default_priority,
      is_guard_zone: zone.is_guard_zone,
    });
  };

  // Every reason a save would fail, checked before the request rather than
  // after a 422 the operator has to interpret.
  const problem = !cameraId
    ? "Pick a camera. A polygon describes a region of one camera's frame, and a zone without one never fires."
    : draft.name.trim().length === 0
      ? "Give the zone a name."
      : (polygonProblem(draft.polygon) ?? scheduleProblem(draft.active_schedule));

  const saving = createState.isLoading || updateState.isLoading;

  const save = async () => {
    if (problem || !cameraId) return;
    const body = {
      name: draft.name.trim(),
      camera_id: cameraId,
      polygon: draft.polygon,
      active_schedule: draft.active_schedule,
      default_priority: draft.default_priority,
      is_guard_zone: draft.is_guard_zone,
    };
    if (editing) {
      await update({ zone_id: editing, patch: body }).unwrap();
    } else {
      const created = await create(body).unwrap();
      setEditing(created.zone_id);
    }
  };

  return (
    <div className={cn("rounded-sm border border-border bg-surface p-4 shadow-card", className)}>
      <div className="mb-3 flex items-end justify-between gap-3">
        <div>
          <h3 className="text-sm font-bold">Zone editor · restricted areas</h3>
          <p className="text-xs text-muted-foreground">
            Draw a polygon and set its hours. A saved zone reaches the pipeline within five seconds, with no
            restart and no model in the path.
          </p>
        </div>
        <select
          value={cameraId ?? ""}
          onChange={(e) => {
            setChosen(e.target.value);
            startNew();
          }}
          className="rounded-sm border border-border bg-surface px-2 py-1 text-xs"
          aria-label="Camera"
        >
          {cameras.map((camera) => (
            <option key={camera.camera_id} value={camera.camera_id}>
              {camera.name}
              {camera.status !== "HEALTHY" ? ` · ${camera.status}` : ""}
            </option>
          ))}
        </select>
      </div>

      <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
        <div className="space-y-2">
          <PolygonCanvas
            imageUrl={snapshot ?? null}
            points={draft.polygon}
            onChange={(polygon) => setDraft((d) => ({ ...d, polygon }))}
            others={others}
          />
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => refetchSnapshot()}
              disabled={!cameraId || snapshotLoading}
              className="inline-flex items-center gap-1 rounded-sm border border-border px-2 py-1 text-[11px] hover:bg-surface-muted disabled:opacity-50"
            >
              <RefreshCw className={cn("h-3 w-3", snapshotLoading && "animate-spin")} /> New frame
            </button>
            <button
              type="button"
              onClick={() => setDraft((d) => ({ ...d, polygon: [] }))}
              disabled={draft.polygon.length === 0}
              className="rounded-sm border border-border px-2 py-1 text-[11px] hover:bg-surface-muted disabled:opacity-50"
            >
              Clear shape
            </button>
            {snapshotError && (
              <span className="text-[11px] text-warning">
                No frame available. The pipeline may not be running.
              </span>
            )}
          </div>
        </div>

        <div className="space-y-3">
          <div>
            <label htmlFor="zone-name" className="text-xs font-semibold">
              Name
            </label>
            <input
              id="zone-name"
              value={draft.name}
              onChange={(e) => setDraft((d) => ({ ...d, name: e.target.value }))}
              placeholder="North wall perimeter"
              className="mt-1 w-full rounded-sm border border-border bg-surface px-2 py-1 text-xs"
            />
          </div>

          <div>
            <label htmlFor="zone-priority" className="text-xs font-semibold">
              Priority when it fires
            </label>
            <select
              id="zone-priority"
              value={draft.default_priority}
              onChange={(e) => setDraft((d) => ({ ...d, default_priority: e.target.value as Priority }))}
              className="mt-1 w-full rounded-sm border border-border bg-surface px-2 py-1 text-xs"
            >
              {PRIORITY_ORDER.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
            {draft.default_priority === "LOW" && (
              <p className="mt-1 text-[11px] text-muted-foreground">
                LOW is logged silently and reaches nobody's screen (FR-M06-02a). Use it for zones you want a
                record of, not an alert.
              </p>
            )}
          </div>

          <ScheduleFields
            schedule={draft.active_schedule}
            onChange={(active_schedule) => setDraft((d) => ({ ...d, active_schedule }))}
          />

          <label className="flex cursor-pointer items-start gap-2 rounded-sm border border-border bg-surface-muted p-2">
            <input
              type="checkbox"
              checked={draft.is_guard_zone}
              onChange={(e) => setDraft((d) => ({ ...d, is_guard_zone: e.target.checked }))}
              className="mt-0.5"
            />
            <span className="text-[11px]">
              <span className="inline-flex items-center gap-1 font-semibold">
                <Shield className="h-3 w-3" /> Guard zone
              </span>
              <br />
              <span className="text-muted-foreground">
                A guard's own weapon is suppressed here during their shift, by zone and shift only (BDR-007).
                Suppression never uses appearance matching.
              </span>
            </span>
          </label>

          {problem && (
            <p className="flex items-start gap-1.5 rounded-sm border border-warning/50 bg-warning/5 px-2 py-1.5 text-[11px] text-warning">
              <AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />
              {problem}
            </p>
          )}

          <div className="flex gap-2">
            <button
              type="button"
              onClick={save}
              disabled={problem !== null || saving}
              className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-sm bg-primary px-3 py-1.5 text-xs font-semibold text-primary-foreground disabled:opacity-50"
            >
              <Save className="h-3.5 w-3.5" />
              {saving ? "Saving…" : editing ? "Save changes" : "Create zone"}
            </button>
            {editing && (
              <button
                type="button"
                onClick={startNew}
                className="rounded-sm border border-border px-3 py-1.5 text-xs hover:bg-surface-muted"
              >
                New
              </button>
            )}
          </div>
        </div>
      </div>

      <div className="mt-4 border-t border-border pt-3">
        <h4 className="mb-2 text-xs font-semibold">
          Zones on this camera{" "}
          <span className="font-normal text-muted-foreground">({onThisCamera.length})</span>
        </h4>
        {onThisCamera.length === 0 ? (
          <p className="text-[11px] text-muted-foreground">
            None yet. Draw one above; nothing on this camera raises an Intrusion until you do.
          </p>
        ) : (
          <ul className="space-y-1">
            {onThisCamera.map((zone) => (
              <li
                key={zone.zone_id}
                className={cn(
                  "flex items-center gap-2 rounded-sm border px-2 py-1.5 text-[11px]",
                  editing === zone.zone_id ? "border-primary bg-primary/5" : "border-border",
                  !zone.is_active && "opacity-60",
                )}
              >
                <button
                  type="button"
                  onClick={() => startEdit(zone)}
                  className="flex-1 text-left font-semibold hover:underline"
                >
                  {zone.name}
                  {zone.is_guard_zone && <Shield className="ml-1 inline h-3 w-3" />}
                </button>
                <span className="font-mono text-[10px] text-muted-foreground">
                  {zone.default_priority} · {zone.polygon.length} pts ·{" "}
                  {zone.active_schedule?.length
                    ? `${zone.active_schedule.length} window${zone.active_schedule.length > 1 ? "s" : ""}`
                    : "never active"}
                </span>
                {zone.is_active ? (
                  <button
                    type="button"
                    onClick={() => remove(zone.zone_id)}
                    className="rounded-sm border border-border p-1 text-muted-foreground hover:text-destructive"
                    aria-label={`Disarm ${zone.name}`}
                    title="Disarm: the zone stops firing, but incidents keep their reference"
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => update({ zone_id: zone.zone_id, patch: { is_active: true } })}
                    className="rounded-sm border border-border px-1.5 py-0.5 text-[10px] hover:bg-surface-muted"
                  >
                    Re-arm
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
};
