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
import { Settings } from "@/modules/operator/Settings";
import { OfflineBanner } from "@/modules/operator/OfflineBanner";
import { DismissalRateBanner } from "@/modules/operator/DismissalRateBanner";
import {
  DismissReasonSheet,
  type DismissReason,
} from "@/modules/operator/DismissReasonSheet";
import { initialAlerts, cameras, type Alert, type Camera } from "@/data/mock";
import { toast } from "sonner";
import { usePreferences } from "@/contexts/PreferencesContext";
import { useAlertSound } from "@/hooks/useAlertSound";
import { CommandPalette } from "@/modules/operator/CommandPalette";
import { useAuth } from "@/contexts/AuthContext";
import { useNavigate } from "react-router-dom";
import { useLiveAlerts } from "@/hooks/useLiveAlerts";

/**
 * Operator Surveillance Dashboard (M07).
 *
 * Verify flow: single click → optimistic VERIFIED state + 5-second undo
 * toast. After 5s the dispatch finalises (real backend will commit the
 * notification fan-out at this point — currently a mock log).
 *
 * Dismiss flow: bounded reason sheet (FR-M07-06). No silent dismissals —
 * every false positive is labelled for the active-learning loop.
 *
 * Connectivity: mock-driven `online` state until M06's Socket.IO
 * `connectivity:status` event ships in milestone-2.
 */
export default function OperatorPage() {
  const { sound, popup } = usePreferences();
  const playAlert = useAlertSound();
  const playedFor = useRef<Set<string>>(new Set());
  const { signOut } = useAuth();
  const navigate = useNavigate();

  const [view, setView] = useState<View>("grid");
  const [alerts, setAlerts] = useState<Alert[]>(initialAlerts);
  const [popupAlert, setPopupAlert] = useState<Alert | null>(null);
  const [evidenceAlert, setEvidenceAlert] = useState<Alert | null>(null);
  const [dismissAlert, setDismissAlert] = useState<Alert | null>(null);
  const [online, setOnline] = useState(true);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [focusedCamera, setFocusedCamera] = useState<Camera | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [queueOpen, setQueueOpen] = useState(true);

  // Pending undo timers, keyed by alert id, so we can cancel on undo.
  const pendingDispatch = useRef<Map<string, number>>(new Map());

  // M06 Socket.IO consumption — prepend new incidents into local state.
  const handleIncoming = useCallback((a: Alert) => {
    setAlerts((prev) => (prev.some((x) => x.id === a.id) ? prev : [a, ...prev]));
  }, []);
  const handleIncidentUpdate = useCallback((id: string, patch: Partial<Alert>) => {
    setAlerts((prev) => prev.map((x) => (x.id === id ? { ...x, ...patch } : x)));
  }, []);
  const { simulate } = useLiveAlerts({
    onIncident: handleIncoming,
    onIncidentUpdate: handleIncidentUpdate,
  });

  const pending = useMemo(() => alerts.filter((a) => a.status === "PENDING_VERIFICATION"), [alerts]);
  const activeCameras = cameras.filter((c) => c.status === "online").length;

  // Auto-show popup on a fresh HIGH alert (FR-M07-03)
  useEffect(() => {
    const high = pending.find((a) => a.priority === "HIGH");
    if (!high) return;
    if (sound && !playedFor.current.has(high.id)) {
      playedFor.current.add(high.id);
      playAlert();
    }
    if (popup && !popupAlert && !dismissAlert && view === "grid") {
      const t = setTimeout(() => setPopupAlert(high), 600);
      return () => clearTimeout(t);
    }
  }, [pending, popupAlert, dismissAlert, view, sound, popup, playAlert]);

  /* Single-click verify + 5-second undo ─────────────────────────────────── */
  const handleVerify = (a: Alert) => {
    // Optimistic flip
    setAlerts((prev) => prev.map((x) => (x.id === a.id ? { ...x, status: "VERIFIED" } : x)));
    if (popupAlert?.id === a.id) setPopupAlert(null);

    const tid = window.setTimeout(() => {
      pendingDispatch.current.delete(a.id);
      // Real fan-out commit would happen here.
    }, 5000);
    pendingDispatch.current.set(a.id, tid);

    toast.success(`Dispatched · ${a.crimeType}`, {
      description: online
        ? "Security Command notified via WhatsApp, SMS, email, FCM."
        : "Queued — will flush when internet returns.",
      duration: 5000,
      action: {
        label: "Undo",
        onClick: () => {
          // Cancel finalisation and revert.
          const handle = pendingDispatch.current.get(a.id);
          if (handle) {
            clearTimeout(handle);
            pendingDispatch.current.delete(a.id);
          }
          setAlerts((prev) =>
            prev.map((x) => (x.id === a.id ? { ...x, status: "PENDING_VERIFICATION" } : x)),
          );
          toast.info("Verification undone");
        },
      },
    });
  };

  /* Dismiss → bounded reason sheet ──────────────────────────────────────── */
  const handleDismissOpen = (a: Alert) => {
    setDismissAlert(a);
    // Close the popup if dismissing the alert that's currently shown
    if (popupAlert?.id === a.id) setPopupAlert(null);
  };

  const handleDismissSubmit = (reason: DismissReason, note?: string) => {
    if (!dismissAlert) return;
    const id = dismissAlert.id;
    setAlerts((prev) =>
      prev.map((x) => (x.id === id ? { ...x, status: "DISMISSED" } : x)),
    );
    // In milestone-2 this maps to POST /incidents/{id}/dismiss with body
    // { reason, note }. The active-learning exporter consumes the reason.
    console.info("[active-learning]", { id, reason, note });
    toast.info("Logged for retraining", {
      description: `Reason: ${reasonLabel(reason)}.`,
      duration: 4000,
    });
    setDismissAlert(null);
  };

  const handleViewEvidence = (a: Alert) => {
    setEvidenceAlert(a);
    setView("evidence");
  };

  return (
    <div className="flex h-screen flex-col bg-background">
      <Header
        pendingCount={pending.length}
        systemOnline={online}
        onNavigate={(v) => setView(v)}
        sidebarOpen={sidebarOpen}
        onToggleSidebar={() => setSidebarOpen((o) => !o)}
        queueOpen={queueOpen}
        onToggleQueue={() => setQueueOpen((o) => !o)}
        queueAvailable={view === "grid" || view === "evidence" || view === "alerts"}
      />
      <OfflineBanner
        online={online}
        queuedCount={3}
        onToggle={() => setOnline((o) => !o)}
      />
      <DismissalRateBanner
        alerts={alerts}
        onReview={() => setView("alerts")}
      />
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
                alerts={alerts}
                focused={focusedCamera}
                onFocusChange={setFocusedCamera}
              />
            )}
            {view === "alerts" && <AlertsOverview alerts={alerts} />}
            {view === "evidence" && (
              <EvidencePanel
                alert={evidenceAlert ?? pending[0] ?? null}
                onBack={() => setView("grid")}
              />
            )}
            {view === "trail" && <PersonTrailView />}
            {view === "system" && <SystemStatus />}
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
              alerts={alerts}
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

      <DismissReasonSheet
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
        onSimulate={simulate}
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
