import { useEffect, useMemo, useRef, useState, useCallback } from "react";
import { Header } from "@/modules/operator/Header";
import { Sidebar, type View } from "@/modules/operator/Sidebar";
import { CameraGrid } from "@/modules/operator/CameraGrid";
import { AlertQueue } from "@/modules/operator/AlertQueue";
import { AlertsOverview } from "@/modules/operator/AlertsOverview";
import { StatusBar } from "@/modules/operator/StatusBar";
import { AlertPopup } from "@/modules/operator/AlertPopup";
import { EvidencePanel } from "@/modules/operator/EvidencePanel";
import { PersonTrailView } from "@/modules/operator/PersonTrailView";
import { SystemStatus } from "@/modules/operator/SystemStatus";
import { ZoneEditor } from "@/modules/operator/zones/ZoneEditor";
import { Settings } from "@/modules/operator/Settings";
import { OfflineBanner } from "@/modules/operator/OfflineBanner";
import { DismissalRateBanner } from "@/modules/operator/DismissalRateBanner";
import { DismissReasonSheet, type DismissReason } from "@/modules/operator/DismissReasonSheet";

import { toast } from "sonner";
import { usePreferences } from "@/contexts/PreferencesContext";
import { useAlertSound } from "@/hooks/useAlertSound";
import { CommandPalette } from "@/modules/operator/CommandPalette";
import { useAuth } from "@/contexts/AuthContext";
import { useNavigate } from "react-router-dom";
import { useLiveIncidents } from "@/hooks/useLiveIncidents";
import { useCamerasQuery } from "@/store/api/camerasApi";
import { useIncidentsQuery, useTransitionMutation } from "@/store/api/incidentsApi";
import { toCameraViews, toViews } from "@/modules/operator/view";
import type { CameraView as Camera, IncidentView as Alert } from "@/modules/operator/view";
import type { LiveNotification } from "@/modules/operator/NotificationsMenu";

/**
 * Operator Surveillance Dashboard (M07).
 *
 * **Reads the API, not a fixture.** Incidents and cameras come from RTK Query;
 * the socket invalidates the cache so the queue updates without a refresh. There
 * is no local `alerts` array any more — a second copy of the queue is a second
 * thing to drift.
 *
 * **Verify has no undo, because the state machine has no edge for one.** The
 * previous version flipped local state and offered a five-second undo that
 * reverted it; against a real server `VERIFIED → PENDING_VERIFICATION` is not
 * one of the twelve legal transitions and the request would come back 409. What
 * *is* reversible is a dismissal — `DISMISSED → PENDING_VERIFICATION` within
 * 24 hours (FR-M06-13) — so the undo lives there, where it works.
 */
export default function OperatorPage() {
  const { sound, popup } = usePreferences();
  const playAlert = useAlertSound();
  const playedFor = useRef<Set<string>>(new Set());
  const { signOut } = useAuth();
  const navigate = useNavigate();

  const [view, setView] = useState<View>("grid");
  const [popupAlert, setPopupAlert] = useState<Alert | null>(null);
  const [evidenceAlert, setEvidenceAlert] = useState<Alert | null>(null);
  const [dismissAlert, setDismissAlert] = useState<Alert | null>(null);
  const [online, setOnline] = useState(true);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [focusedCamera, setFocusedCamera] = useState<Camera | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [queueOpen, setQueueOpen] = useState(true);

  const [notifications, setNotifications] = useState<LiveNotification[]>([]);

  const { data: page } = useIncidentsQuery({ page_size: 100 });
  const { data: cameraRows } = useCamerasQuery();
  const [transition] = useTransitionMutation();

  const cameras = useMemo(() => toCameraViews(cameraRows, page?.items), [cameraRows, page?.items]);
  const alerts = useMemo(() => toViews(page?.items, cameraRows), [page?.items, cameraRows]);

  // The socket invalidates the cache; this callback only drives the toast and
  // the session notification list.
  const handleIncoming = useCallback((payload: { incident_id: string; crime_class: string }) => {
    setNotifications((prev) =>
      [
        {
          id: payload.incident_id,
          title: payload.crime_class,
          body: "New detection",
          at: new Date().toISOString(),
          read: false,
        },
        ...prev,
      ].slice(0, 50),
    );
  }, []);

  const { connected } = useLiveIncidents({ onIncident: handleIncoming });

  const pending = useMemo(() => alerts.filter((a) => a.status === "PENDING_VERIFICATION"), [alerts]);
  const activeCameras = cameras.filter((c) => c.status === "HEALTHY").length;

  // Auto-show popup on a fresh HIGH alert (FR-M07-03)
  useEffect(() => {
    const high = pending.find((a) => a.priority === "HIGH");
    if (!high) return;
    if (sound && !playedFor.current.has(high.incident_id)) {
      playedFor.current.add(high.incident_id);
      playAlert();
    }
    if (popup && !popupAlert && !dismissAlert && view === "grid") {
      const t = setTimeout(() => setPopupAlert(high), 600);
      return () => clearTimeout(t);
    }
  }, [pending, popupAlert, dismissAlert, view, sound, popup, playAlert]);

  /* Transitions — every one through the single endpoint (FR-M06-05) ────── */

  /**
   * One id per logical action, reused if the request is retried (FR-M06-06).
   * A flaky control-room link double-submitting a verify would otherwise apply
   * the transition twice; with the key, the replay returns the original result.
   */
  const actionId = () => crypto.randomUUID();

  const handleVerify = async (a: Alert) => {
    if (popupAlert?.incident_id === a.incident_id) setPopupAlert(null);
    try {
      await transition({
        id: a.incident_id,
        body: { to: "VERIFIED", client_action_id: actionId() },
      }).unwrap();
      toast.success(`Verified · ${a.crime_class}`);
    } catch {
      // The server refused. Nothing was flipped locally, so there is nothing to
      // roll back — which is the advantage of not guessing the outcome first.
      toast.error("Could not verify", {
        description: "The server refused the transition. The queue is unchanged.",
      });
    }
  };

  /**
   * FR-M06-02b. Recall an auto-dispatched incident: `DISPATCHED → VERIFIED`,
   * the one edge BDR-008 makes reversible in a single action.
   */
  const handleRecall = async (a: Alert) => {
    try {
      await transition({
        id: a.incident_id,
        body: {
          to: "VERIFIED",
          client_action_id: actionId(),
          notes: "Recalled by operator before review",
        },
      }).unwrap();
      toast.success("Dispatch recalled");
    } catch {
      toast.error("Could not recall this dispatch");
    }
  };

  /* Dismiss → bounded reason sheet ──────────────────────────────────────── */
  const handleDismissOpen = (a: Alert) => {
    setDismissAlert(a);
    if (popupAlert?.incident_id === a.incident_id) setPopupAlert(null);
  };

  const handleDismissSubmit = async (reason: DismissReason, note?: string) => {
    if (!dismissAlert) return;
    const target = dismissAlert;
    setDismissAlert(null);

    try {
      await transition({
        id: target.incident_id,
        body: {
          to: "DISMISSED",
          reason: reason as never,
          notes: note,
          client_action_id: actionId(),
        },
      }).unwrap();

      // **The undo that actually exists.** `DISMISSED → PENDING_VERIFICATION`
      // is a legal edge within 24 hours (FR-M06-13), so this button posts a real
      // transition rather than reverting a local guess.
      toast.info("Logged for retraining", {
        description: `Reason: ${reasonLabel(reason)}.`,
        duration: 6000,
        action: {
          label: "Undo",
          onClick: async () => {
            try {
              await transition({
                id: target.incident_id,
                body: {
                  to: "PENDING_VERIFICATION",
                  notes: "Dismissal reversed by operator",
                  client_action_id: actionId(),
                },
              }).unwrap();
              toast.success("Dismissal reversed");
            } catch {
              toast.error("Could not reopen — the 24-hour window may have closed");
            }
          },
        },
      });
    } catch {
      toast.error("Could not dismiss this incident");
    }
  };

  const handleViewEvidence = (a: Alert) => {
    setEvidenceAlert(a);
    setView("evidence");
  };

  return (
    <div className="flex h-screen flex-col bg-background">
      <Header
        pendingCount={pending.length}
        notifications={notifications}
        onMarkAllRead={() => setNotifications((n) => n.map((x) => ({ ...x, read: true })))}
        onClearNotifications={() => setNotifications([])}
        systemOnline={connected}
        onNavigate={(v) => setView(v)}
        sidebarOpen={sidebarOpen}
        onToggleSidebar={() => setSidebarOpen((o) => !o)}
        queueOpen={queueOpen}
        onToggleQueue={() => setQueueOpen((o) => !o)}
        queueAvailable={view === "grid" || view === "evidence" || view === "alerts"}
      />
      <OfflineBanner online={online} queuedCount={3} onToggle={() => setOnline((o) => !o)} />
      <DismissalRateBanner alerts={alerts} onReview={() => setView("alerts")} />
      <div className="flex min-h-0 flex-1 overflow-hidden">
        {sidebarOpen && (
          <Sidebar
            active={view}
            onChange={(v) => {
              setView(v);
              if (v !== "evidence") setEvidenceAlert(null);
            }}
            pendingCount={pending.length}
          />
        )}

        <main className="flex min-w-0 flex-1 overflow-hidden">
          <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
            {view === "grid" && (
              <CameraGrid
                cameras={cameras}
                alerts={alerts}
                focused={focusedCamera}
                onFocusChange={setFocusedCamera}
              />
            )}
            {view === "alerts" && <AlertsOverview incidents={alerts} cameras={cameras} />}
            {view === "evidence" && (
              <EvidencePanel alert={evidenceAlert ?? pending[0] ?? null} onBack={() => setView("grid")} />
            )}
            {view === "trail" && <PersonTrailView />}
            {view === "zones" && <ZoneEditor />}
            {view === "system" && <SystemStatus cameras={cameras} />}
            {view === "settings" && <Settings />}

            <StatusBar
              activeCameras={activeCameras}
              totalCameras={cameras.length}
              pendingCount={pending.length}
              onVerify={() => pending[0] && handleVerify(pending[0])}
              onDismiss={() => pending[0] && handleDismissOpen(pending[0])}
            />
          </div>

          {(view === "grid" || view === "evidence" || view === "alerts") && queueOpen && (
            <AlertQueue
              incidents={alerts}
              onRecall={handleRecall}
              onVerify={handleVerify}
              onDismiss={handleDismissOpen}
              onView={handleViewEvidence}
            />
          )}
        </main>
      </div>

      <AlertPopup
        alert={popupAlert}
        onClose={() => setPopupAlert(null)}
        onVerify={() => popupAlert && handleVerify(popupAlert)}
        onDismiss={() => popupAlert && handleDismissOpen(popupAlert)}
      />

      {/* Keyed on the incident so the sheet remounts with clean state for each
          one, rather than clearing itself in an effect after the first paint. */}
      <DismissReasonSheet
        key={dismissAlert?.incident_id ?? "none"}
        alert={dismissAlert}
        onCancel={() => setDismissAlert(null)}
        onSubmit={handleDismissSubmit}
      />

      <CommandPalette
        open={paletteOpen}
        onOpenChange={setPaletteOpen}
        cameras={cameras}
        alerts={alerts}
        onNavigate={(v) => {
          setView(v);
          if (v !== "evidence") setEvidenceAlert(null);
        }}
        onFocusCamera={(cam) => {
          setView("grid");
          setFocusedCamera(cam);
        }}
        onVerify={handleVerify}
        onDismiss={handleDismissOpen}
        onSignOut={async () => {
          await signOut();
          toast.success("Signed out");
          navigate("/login", { replace: true });
        }}
      />
    </div>
  );
}

function reasonLabel(r: DismissReason): string {
  switch (r) {
    case "friends_playful":
      return "Friends / playful";
    case "camera_artefact":
      return "Camera artefact";
    case "animal_or_vehicle":
      return "Animal or vehicle";
    case "low_video_quality":
      return "Low video quality";
    case "other":
      return "Other";
  }
}
