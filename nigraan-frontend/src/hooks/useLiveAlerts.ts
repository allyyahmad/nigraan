import { useCallback, useEffect, useState } from "react";
import { connectSocket, disconnectSocket, getSocket } from "@/lib/socket";
import { useAppSelector } from "@/store";
import type { Alert, AlertPriority, CrimeType } from "@/data/mock";
import { cameras } from "@/data/mock";

type IncidentEvent = Partial<Alert> & { id: string; cameraId: string; crimeType: CrimeType };

interface Options {
  onIncident: (a: Alert) => void;
  onIncidentUpdate?: (id: string, patch: Partial<Alert>) => void;
}

const PRIORITY_FLOOR: Record<CrimeType, AlertPriority> = {
  Shooting: "CRITICAL",
  Robbery: "HIGH",
  Fighting: "HIGH",
  Assault: "MEDIUM",
  // Zone events default to HIGH, configurable per zone (FR-M06-02). Intrusion
  // is rule-raised, so there is no low-confidence variant to discount for.
  Intrusion: "HIGH",
  // Tier-2 was unavailable, so we know something anomalous happened but not
  // what. MEDIUM routes it to an operator to review the footage (FR-M03-17) —
  // the one case where a human is unambiguously better than the system.
  UNCLASSIFIED: "MEDIUM",
  // A camera going dark is a fault or tampering. MEDIUM by default; the
  // backend raises HIGH when the camera covers a currently-active zone
  // (FR-M02-04a), which this client floor does not override.
  CAMERA_OFFLINE: "MEDIUM",
};

/**
 * Subscribes to M06's Socket.IO event channel:
 *   - `incident:detected` → newly published alert (panel-show + toast).
 *   - `incident:updated`  → state-machine transition.
 *   - `connectivity:status` → drives offline banner.
 *
 * Returns connection state + a `simulate()` helper that injects a synthetic
 * incident through the same code path — used for demos without the backend.
 */
export function useLiveAlerts({ onIncident, onIncidentUpdate }: Options) {
  const accessToken = useAppSelector((s) => s.auth.accessToken);
  const [connected, setConnected] = useState(false);

  useEffect(() => {
    const s = getSocket();
    connectSocket(accessToken ?? null);

    const onConnect = () => setConnected(true);
    const onDisconnect = () => setConnected(false);
    const onConnectivity = (data: { online: boolean }) => setConnected(data.online);

    const handleIncident = (evt: IncidentEvent) => {
      const cam = cameras.find((c) => c.id === evt.cameraId);
      const alert: Alert = {
        id: evt.id,
        cameraId: evt.cameraId,
        cameraName: evt.cameraName ?? cam?.name ?? "Unknown",
        zone: evt.zone ?? cam?.zone ?? "—",
        crimeType: evt.crimeType,
        confidence: evt.confidence ?? 0.78,
        priority: evt.priority ?? PRIORITY_FLOOR[evt.crimeType] ?? "MEDIUM",
        status: "PENDING_VERIFICATION",
        createdAt: evt.createdAt ?? new Date().toISOString(),
        thumbnail: evt.thumbnail ?? cam?.thumbnail ?? "",
      };
      onIncident(alert);
    };

    const handleUpdate = (evt: { id: string } & Partial<Alert>) => {
      onIncidentUpdate?.(evt.id, evt);
    };

    s.on("connect", onConnect);
    s.on("disconnect", onDisconnect);
    s.on("connectivity:status", onConnectivity);
    s.on("incident:detected", handleIncident);
    s.on("incident:updated", handleUpdate);

    return () => {
      s.off("connect", onConnect);
      s.off("disconnect", onDisconnect);
      s.off("connectivity:status", onConnectivity);
      s.off("incident:detected", handleIncident);
      s.off("incident:updated", handleUpdate);
      disconnectSocket();
    };
  }, [accessToken, onIncident, onIncidentUpdate]);

  /** Inject a synthetic incident locally (no server round-trip). One-shot. */
  const simulate = useCallback(() => {
    const onlineCams = cameras.filter((c) => c.status !== "offline");
    const cam = onlineCams[Math.floor(Math.random() * onlineCams.length)];
    const types: CrimeType[] = ["Fighting", "Assault", "Robbery", "Shooting", "Intrusion"];
    const crimeType = types[Math.floor(Math.random() * types.length)];
    const synthetic: Alert = {
      id: `INC-2026-${Math.floor(10000 + Math.random() * 89999)}`,
      cameraId: cam.id,
      cameraName: cam.name,
      zone: cam.zone,
      crimeType,
      confidence: 0.7 + Math.random() * 0.28,
      priority: PRIORITY_FLOOR[crimeType],
      status: "PENDING_VERIFICATION",
      createdAt: new Date().toISOString(),
      thumbnail: cam.thumbnail,
    };
    onIncident(synthetic);
  }, [onIncident]);

  return { connected, simulate };
}
