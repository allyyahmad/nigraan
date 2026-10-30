import * as Menu from "@radix-ui/react-dropdown-menu";
import { MoreHorizontal, Plus, VideoOff } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { PAGE } from "@/app/shell/screens";
import { useNow } from "@/app/time";
import { Button, CameraHealthBadge, ConfirmDialog, Dialog, Select, cx } from "@/design-system";
import {
  useCameraSnapshotQuery,
  useCamerasQuery,
  useRetireCameraMutation,
  useTestConnectionMutation,
  useUpdateCameraMutation,
} from "@/domains/cameras/api";
import { QueryState } from "@/app/states/QueryState";
import { refusal } from "@/store/refusal";
import type { Camera, ConnectionResult } from "@/types";

import { AdminNav } from "./AdminNav";
import { CameraDialog, ConnectionPanel } from "./CameraDialog";

/**
 * Cameras (F2, scene 4; B3, FR-M13-03).
 *
 * Every camera with what it sees now (the pipeline's latest frame), its
 * health, when it was last heard from, which stream is watched and where it
 * is. The administrator adds a camera with Test Connection, edits one, tests a
 * saved one, and takes one out of service; a change reaches the running
 * pipeline in seconds without a restart. A camera out of service is kept,
 * because its incidents and evidence still name it.
 */

type Filter = "service" | "retired" | "all";

function ago(iso: string | null | undefined, now: Date): string {
  if (!iso) return "Never";
  const s = Math.max(0, Math.round((now.getTime() - new Date(iso).getTime()) / 1000));
  if (s < 60) return `${s} s ago`;
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86_400) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86_400)} days ago`;
}

export default function CamerasPage() {
  const all = useCamerasQuery({ include_inactive: true }, { pollingInterval: 15_000 });
  const [filter, setFilter] = useState<Filter>("service");
  const [notice, setNotice] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<Camera | null>(null);
  const [testingCamera, setTestingCamera] = useState<Camera | null>(null);
  const [retiring, setRetiring] = useState<Camera | null>(null);
  const [retireError, setRetireError] = useState<string | null>(null);
  const [retire, retiringState] = useRetireCameraMutation();
  const [update] = useUpdateCameraMutation();
  const now = useNow();

  const counts = useMemo(() => {
    const rows = all.data ?? [];
    return {
      service: rows.filter((c) => c.is_active).length,
      retired: rows.filter((c) => !c.is_active).length,
      all: rows.length,
    };
  }, [all.data]);
  const shown = (all.data ?? []).filter((c) =>
    filter === "all" ? true : filter === "service" ? c.is_active : !c.is_active,
  );

  const returnToService = async (camera: Camera) => {
    try {
      await update({ id: camera.camera_id, changes: { is_active: true } }).unwrap();
      setNotice(`${camera.name} is back in service. The pipeline starts watching it within a few seconds.`);
    } catch (err) {
      setNotice(refusal(err, "That change could not be made. Try again."));
    }
  };

  return (
    <div className={cx(PAGE, "py-8 font-ui")}>
      <AdminNav />
      <header className="mt-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-headline">Cameras</h1>
          <p className="mt-1 text-body text-ink-muted">
            What each camera sees now, and whether it is healthy.
          </p>
        </div>
        <Button
          variant="primary"
          icon={<Plus aria-hidden className="size-4" />}
          onClick={() => setAdding(true)}
        >
          Add camera
        </Button>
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
        <label htmlFor="camera-filter" className="sr-only">
          Show
        </label>
        <Select
          id="camera-filter"
          value={filter}
          onChange={(e) => setFilter(e.target.value as Filter)}
          className="w-[240px]"
        >
          <option value="service">In service ({counts.service})</option>
          <option value="retired">Out of service ({counts.retired})</option>
          <option value="all">All cameras ({counts.all})</option>
        </Select>
      </div>

      <div className="mt-4">
        <QueryState
          query={all}
          loading="Loading cameras"
          empty={{ title: "No cameras yet", body: "Add the first one with Add camera." }}
          isEmpty={(rows) => rows.length === 0}
        >
          {() =>
            shown.length === 0 ? (
              <p className="py-10 text-center text-body text-ink-muted">No camera matches.</p>
            ) : (
              <div className="overflow-x-auto rounded-soft ring-1 ring-inset ring-line">
                <table className="w-full min-w-[820px] text-left">
                  <caption className="sr-only">Cameras</caption>
                  <thead className="border-b border-line-strong bg-panel text-caption uppercase tracking-[0.08em] text-ink-muted">
                    <tr>
                      <th scope="col" className="px-4 py-2.5 font-medium">
                        Camera
                      </th>
                      <th scope="col" className="px-4 py-2.5 font-medium">
                        Status
                      </th>
                      <th scope="col" className="px-4 py-2.5 font-medium">
                        Last heard
                      </th>
                      <th scope="col" className="px-4 py-2.5 font-medium">
                        Stream
                      </th>
                      <th scope="col" className="px-4 py-2.5 font-medium">
                        Position
                      </th>
                      <th scope="col" className="px-4 py-2.5">
                        <span className="sr-only">Actions</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {shown.map((c) => (
                      <CameraRow
                        key={c.camera_id}
                        camera={c}
                        lastHeard={ago(c.last_heartbeat, now)}
                        menu={
                          <RowMenu
                            camera={c}
                            onEdit={() => setEditing(c)}
                            onTest={() => setTestingCamera(c)}
                            onRetire={() => setRetiring(c)}
                            onReturn={() => void returnToService(c)}
                          />
                        }
                      />
                    ))}
                  </tbody>
                </table>
              </div>
            )
          }
        </QueryState>
      </div>

      {adding && <CameraDialog onClose={() => setAdding(false)} onSaved={setNotice} />}
      {editing && (
        <CameraDialog
          key={editing.camera_id}
          camera={editing}
          onClose={() => setEditing(null)}
          onSaved={setNotice}
        />
      )}
      {testingCamera && <TestDialog camera={testingCamera} onClose={() => setTestingCamera(null)} />}
      {retiring && (
        <ConfirmDialog
          open
          onOpenChange={(open) => {
            if (!open) {
              setRetiring(null);
              setRetireError(null);
            }
          }}
          title={`Take ${retiring.name} out of service?`}
          body={`The pipeline stops watching it within a few seconds, and its zones go quiet. Its incidents and evidence are kept, and it can be returned to service.`}
          confirm="Take out of service"
          onConfirm={() =>
            void retire(retiring.camera_id)
              .unwrap()
              .then(() => {
                setNotice(`${retiring.name} is out of service.`);
                setRetiring(null);
              })
              .catch((err) => setRetireError(refusal(err, "That change could not be made. Try again.")))
          }
          busy={retiringState.isLoading}
          error={retireError}
        />
      )}
    </div>
  );
}

function CameraRow({ camera: c, lastHeard, menu }: { camera: Camera; lastHeard: string; menu: ReactNode }) {
  return (
    <tr className={cx("align-middle", !c.is_active && "text-ink-muted")}>
      <td className="px-4 py-3">
        <div className="flex items-center gap-3">
          <Thumbnail camera={c} />
          <div>
            <div className="text-body font-medium">{c.name}</div>
            <div className="text-caption text-ink-muted">{c.area ?? "No area"}</div>
          </div>
        </div>
      </td>
      <td className="px-4 py-3">
        {c.is_active ? (
          <CameraHealthBadge status={c.status} className="text-label" />
        ) : (
          <span className="inline-flex items-center gap-2 text-label text-ink-muted">
            <span aria-hidden className="size-2 rounded-full bg-ink-muted" />
            Out of service
          </span>
        )}
      </td>
      <td className="px-4 py-3 text-label tabular-nums">{c.is_active ? lastHeard : "Not watched"}</td>
      <td className="px-4 py-3 text-label">
        {c.prefer_substream && c.has_substream ? "Sub-stream" : "Main stream"}
      </td>
      <td className="px-4 py-3 font-data text-caption text-ink-muted">
        {c.gps_lat.toFixed(4)}, {c.gps_lng.toFixed(4)}
      </td>
      <td className="w-14 px-4 py-3 text-right">{menu}</td>
    </tr>
  );
}

/** What the camera sees now: the pipeline's latest frame, or a plain "no picture". */
function Thumbnail({ camera }: { camera: Camera }) {
  const frame = useCameraSnapshotQuery(camera.camera_id, {
    skip: !camera.is_active,
    pollingInterval: 15_000,
  });
  return (
    <div className="grid h-[54px] w-24 shrink-0 place-items-center overflow-hidden rounded-tight bg-video ring-1 ring-line">
      {frame.data ? (
        <img src={frame.data} alt={`What ${camera.name} sees now`} className="h-full w-full object-cover" />
      ) : (
        <span className="flex flex-col items-center gap-0.5 text-[11px] text-on-video/70">
          <VideoOff aria-hidden className="size-3.5" />
          No picture
        </span>
      )}
    </div>
  );
}

function RowMenu({
  camera,
  onEdit,
  onTest,
  onRetire,
  onReturn,
}: {
  camera: Camera;
  onEdit: () => void;
  onTest: () => void;
  onRetire: () => void;
  onReturn: () => void;
}) {
  const item =
    "cursor-default select-none rounded-tight px-2 py-1.5 text-label outline-none data-[disabled]:opacity-50 data-[highlighted]:bg-line/60";
  return (
    <Menu.Root>
      <Menu.Trigger asChild>
        <Button
          variant="quiet"
          aria-label={`Manage ${camera.name}`}
          title="Manage"
          className="w-9 justify-center px-0 data-[state=open]:bg-raised data-[state=open]:text-ink"
          icon={<MoreHorizontal aria-hidden className="size-5" />}
        />
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Content
          align="end"
          sideOffset={4}
          className="z-40 min-w-[200px] rounded-soft bg-raised p-1 font-ui text-ink ring-1 ring-line-strong"
        >
          <Menu.Item className={item} onSelect={onEdit}>
            Edit details
          </Menu.Item>
          <Menu.Item className={item} onSelect={onTest}>
            Test connection
          </Menu.Item>
          <Menu.Separator className="my-1 h-px bg-line" />
          {camera.is_active ? (
            <Menu.Item className={item} onSelect={onRetire}>
              Take out of service
            </Menu.Item>
          ) : (
            <Menu.Item className={item} onSelect={onReturn}>
              Return to service
            </Menu.Item>
          )}
        </Menu.Content>
      </Menu.Portal>
    </Menu.Root>
  );
}

/** Test Connection on a saved camera, from its row. */
function TestDialog({ camera, onClose }: { camera: Camera; onClose: () => void }) {
  const [test, testing] = useTestConnectionMutation();
  const [result, setResult] = useState<ConnectionResult | null>(null);
  const asked = useRef(false);
  useEffect(() => {
    // Once: a second connection would only load the camera twice.
    if (asked.current) return;
    asked.current = true;
    void test({ camera_id: camera.camera_id })
      .unwrap()
      .then(setResult)
      .catch((err) => setResult({ ok: false, message: refusal(err, "The test could not be run.") }));
  }, [test, camera.camera_id]);
  return (
    <Dialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={`Test ${camera.name}`}
      description="One frame from its saved stream address."
    >
      <ConnectionPanel result={result} testing={testing.isLoading || !result} />
      <div className="mt-4 flex justify-end">
        <Button onClick={onClose}>Close</Button>
      </div>
    </Dialog>
  );
}
