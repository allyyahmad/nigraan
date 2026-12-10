import { useState, type FormEvent } from "react";

import { Button, Dialog, FIELD, Field, cx } from "@/design-system";
import {
  useCreateCameraMutation,
  useTestConnectionMutation,
  useUpdateCameraMutation,
} from "@/domains/cameras/api";
import { refusal } from "@/store/refusal";
import type { Camera, CameraUpdate, ConnectionResult } from "@/types";

/**
 * A camera's details (F2, scene 4; B3, FR-M13-03). The stream address carries
 * the camera's user name and password, so it is typed once and never shown
 * again (FR-M02-05): editing leaves it blank, and typing a new one replaces
 * it. Test Connection asks the server for one frame from the address in the
 * form, or from the saved one, before anything is kept.
 */

interface Props {
  /** Absent for a new camera. */
  camera?: Camera;
  onClose: () => void;
  onSaved: (message: string) => void;
}

function number(value: string): number | null {
  const n = Number(value);
  return value.trim() === "" || Number.isNaN(n) ? null : n;
}

export function CameraDialog({ camera, onClose, onSaved }: Props) {
  const editing = camera !== undefined;
  const [name, setName] = useState(camera?.name ?? "");
  const [area, setArea] = useState(camera?.area ?? "");
  const [url, setUrl] = useState("");
  const [subUrl, setSubUrl] = useState("");
  const [removeSub, setRemoveSub] = useState(false);
  const [preferSub, setPreferSub] = useState(camera?.prefer_substream ?? false);
  const [lat, setLat] = useState(camera ? String(camera.gps_lat) : "");
  const [lng, setLng] = useState(camera ? String(camera.gps_lng) : "");
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<ConnectionResult | null>(null);
  const [create, creating] = useCreateCameraMutation();
  const [update, updating] = useUpdateCameraMutation();
  const [test, testing] = useTestConnectionMutation();

  const hasSub = subUrl.trim() !== "" || (!!camera?.has_substream && !removeSub);
  const latN = number(lat);
  const lngN = number(lng);
  const positionOk = latN !== null && lngN !== null && Math.abs(latN) <= 90 && Math.abs(lngN) <= 180;
  const ready = name.trim() !== "" && positionOk && (editing || url.trim() !== "");
  const busy = creating.isLoading || updating.isLoading;

  const runTest = async () => {
    setResult(null);
    const typed = (preferSub && subUrl.trim()) || url.trim();
    try {
      setResult(await test(typed ? { rtsp_url: typed } : { camera_id: camera!.camera_id }).unwrap());
    } catch (err) {
      setResult({ ok: false, message: refusal(err, "The test could not be run. Try again.") });
    }
  };

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      if (editing) {
        const changes: CameraUpdate = {
          name,
          area: area || null,
          gps_lat: latN!,
          gps_lng: lngN!,
          prefer_substream: preferSub && hasSub,
        };
        if (url.trim()) changes.rtsp_url = url.trim();
        if (subUrl.trim()) changes.rtsp_substream_url = subUrl.trim();
        else if (removeSub) changes.rtsp_substream_url = "";
        await update({ id: camera.camera_id, changes }).unwrap();
        onSaved(`${name}'s details are saved.`);
      } else {
        await create({
          name,
          area: area || null,
          rtsp_url: url.trim(),
          rtsp_substream_url: subUrl.trim() || null,
          gps_lat: latN!,
          gps_lng: lngN!,
          prefer_substream: preferSub && hasSub,
        }).unwrap();
        onSaved(`${name} is added. The pipeline starts watching it within a few seconds.`);
      }
      onClose();
    } catch (err) {
      setError(refusal(err, "The camera could not be saved. Try again."));
    }
  };

  return (
    <Dialog
      open
      onOpenChange={(open) => !open && onClose()}
      title={editing ? `Edit ${camera.name}` : "Add a camera"}
      description={
        editing
          ? "The saved stream address stays hidden."
          : "A camera on the estate network, by its stream address."
      }
    >
      <form onSubmit={onSubmit} className="space-y-4" noValidate>
        <div className="grid grid-cols-2 gap-3">
          <Field id="cam-name" label="Name" hint="As the guards call the place.">
            <input
              id="cam-name"
              autoComplete="off"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className={FIELD}
            />
          </Field>
          <Field id="cam-area" label="Area" hint="Optional, such as Main gate.">
            <input
              id="cam-area"
              autoComplete="off"
              value={area}
              onChange={(e) => setArea(e.target.value)}
              className={FIELD}
            />
          </Field>
        </div>

        <Field
          id="cam-url"
          label="Stream address"
          hint={
            editing
              ? "Saved and hidden. Type a new address only to replace it."
              : "rtsp://user:password@address:554/path. Shown only while you type it; never shown again."
          }
        >
          <input
            id="cam-url"
            autoComplete="off"
            spellCheck={false}
            placeholder={editing ? "Saved address hidden" : "rtsp://"}
            value={url}
            onChange={(e) => {
              setUrl(e.target.value);
              setResult(null);
            }}
            className={`${FIELD} font-data`}
          />
        </Field>

        <Field
          id="cam-sub"
          label="Sub-stream address"
          hint="Optional: the camera's lower-resolution stream, lighter on the server."
        >
          <input
            id="cam-sub"
            autoComplete="off"
            spellCheck={false}
            placeholder={camera?.has_substream && !removeSub ? "Saved address hidden" : "rtsp://"}
            value={subUrl}
            onChange={(e) => {
              setSubUrl(e.target.value);
              setResult(null);
            }}
            className={`${FIELD} font-data`}
          />
        </Field>
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-label">
          <label className={cx("flex items-center gap-2", !hasSub && "text-ink-muted")}>
            <input
              type="checkbox"
              checked={preferSub && hasSub}
              disabled={!hasSub}
              onChange={(e) => setPreferSub(e.target.checked)}
              className="size-4 accent-action"
            />
            Watch the sub-stream
          </label>
          {camera?.has_substream && (
            <label className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={removeSub}
                onChange={(e) => setRemoveSub(e.target.checked)}
                className="size-4 accent-action"
              />
              Remove the saved sub-stream
            </label>
          )}
        </div>

        <div className="grid grid-cols-2 gap-3">
          <Field id="cam-lat" label="Latitude" hint="From the map, such as 33.6844.">
            <input
              id="cam-lat"
              inputMode="decimal"
              value={lat}
              onChange={(e) => setLat(e.target.value)}
              className={`${FIELD} font-data`}
            />
          </Field>
          <Field id="cam-lng" label="Longitude" hint="Such as 73.0479.">
            <input
              id="cam-lng"
              inputMode="decimal"
              value={lng}
              onChange={(e) => setLng(e.target.value)}
              className={`${FIELD} font-data`}
            />
          </Field>
        </div>

        <ConnectionPanel
          result={result}
          testing={testing.isLoading}
          disabled={!editing && !url.trim()}
          onTest={() => void runTest()}
        />

        {error && (
          <p
            role="alert"
            className="rounded-soft bg-sev-high/10 px-3 py-2 text-label ring-1 ring-inset ring-sev-high/40"
          >
            {error}
          </p>
        )}
        <div className="flex justify-end gap-2 pt-1">
          <Button onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" disabled={busy || !ready}>
            {busy ? "Saving…" : editing ? "Save" : "Add camera"}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}

/** Test Connection and its answer: the frame and its size, or why not. */
export function ConnectionPanel({
  result,
  testing,
  disabled = false,
  onTest,
}: {
  result: ConnectionResult | null;
  testing: boolean;
  disabled?: boolean;
  onTest?: () => void;
}) {
  return (
    <div className="space-y-3 rounded-soft bg-panel p-3 ring-1 ring-inset ring-line">
      {onTest && (
        <div className="flex items-center justify-between gap-3">
          <p className="text-label text-ink-muted">
            Check the address before saving: one frame from the camera.
          </p>
          <Button
            size="sm"
            className="shrink-0 whitespace-nowrap"
            onClick={onTest}
            disabled={disabled || testing}
          >
            {testing ? "Testing…" : "Test connection"}
          </Button>
        </div>
      )}
      {testing && !onTest && <p className="text-label text-ink-muted">Connecting to the camera…</p>}
      {result && (
        <div role="status" className="space-y-2">
          <p className="flex items-center gap-2 text-label">
            <span
              aria-hidden
              className={cx("size-2 shrink-0 rounded-full", result.ok ? "bg-cam-healthy" : "bg-sev-high")}
            />
            {result.message}
          </p>
          {result.snapshot && (
            <img
              src={result.snapshot}
              alt="The frame the camera sent"
              className="max-h-[200px] w-auto max-w-full rounded-tight ring-1 ring-line"
            />
          )}
        </div>
      )}
    </div>
  );
}
