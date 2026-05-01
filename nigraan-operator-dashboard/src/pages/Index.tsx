import { useEffect, useMemo, useState } from "react";
import { Header } from "@/components/operator/Header";
import { Sidebar, type View } from "@/components/operator/Sidebar";
import { CameraGrid } from "@/components/operator/CameraGrid";
import { AlertQueue } from "@/components/operator/AlertQueue";
import { AlertsOverview } from "@/components/operator/AlertsOverview";
import { StatusBar } from "@/components/operator/StatusBar";
import { AlertPopup } from "@/components/operator/AlertPopup";
import { EvidencePanel } from "@/components/operator/EvidencePanel";
import { PersonTrailView } from "@/components/operator/PersonTrailView";
import { SystemStatus } from "@/components/operator/SystemStatus";
import { Settings } from "@/components/operator/Settings";
import { initialAlerts, cameras, type Alert, type AlertStatus } from "@/data/mock";
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent,
  AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { toast } from "sonner";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/contexts/AuthContext";
import { usePreferences } from "@/contexts/PreferencesContext";
import { useAlertSound } from "@/hooks/useAlertSound";
import { useRef } from "react";

const Index = () => {
  const { user } = useAuth();
  const { sound, popup } = usePreferences();
  const playAlert = useAlertSound();
  const playedFor = useRef<Set<string>>(new Set());
  const [view, setView] = useState<View>("grid");
  const [alerts, setAlerts] = useState<Alert[]>(initialAlerts);
  const [popupAlert, setPopupAlert] = useState<Alert | null>(null);
  const [evidenceAlert, setEvidenceAlert] = useState<Alert | null>(null);
  const [confirm, setConfirm] = useState<{ kind: "verify" | "dismiss"; alert: Alert } | null>(null);

  const pending = useMemo(() => alerts.filter((a) => a.status === "PENDING"), [alerts]);
  const activeCameras = cameras.filter((c) => c.status === "online").length;

  // Auto-show popup on a fresh HIGH alert (M6)
  useEffect(() => {
    const high = pending.find((a) => a.priority === "HIGH");
    if (!high) return;
    if (sound && !playedFor.current.has(high.id)) {
      playedFor.current.add(high.id);
      playAlert();
    }
    if (popup && !popupAlert && !confirm && view === "grid") {
      const t = setTimeout(() => setPopupAlert(high), 600);
      return () => clearTimeout(t);
    }
  }, [pending, popupAlert, confirm, view, sound, popup, playAlert]);

  const handleVerify = (a: Alert) => setConfirm({ kind: "verify", alert: a });
  const handleDismiss = (a: Alert) => setConfirm({ kind: "dismiss", alert: a });
  const handleViewEvidence = (a: Alert) => { setEvidenceAlert(a); setView("evidence"); };

  const applyConfirm = async () => {
    if (!confirm) return;
    const targetId = confirm.alert.id;
    const next: AlertStatus = confirm.kind === "verify" ? "VERIFIED" : "FALSE_POSITIVE";
    setAlerts((prev) => prev.map((x) => (x.id === targetId ? { ...x, status: next } : x)));
    const isVerify = confirm.kind === "verify";
    const title = isVerify ? `Alert ${targetId} verified` : `Alert ${targetId} dismissed`;
    const body = isVerify
      ? `Police notified via SMS, Email & Push. Crime: ${confirm.alert.crimeType}.`
      : `Marked as false positive. Logged for model retraining.`;
    toast[isVerify ? "success" : "info"](body);
    setPopupAlert((p) => (p && p.id === targetId ? null : p));
    setConfirm(null);
    if (user) {
      supabase.from("notifications").insert({
        user_id: user.id, title, body, type: isVerify ? "success" : "info",
      }).then(() => {});
    }
  };

  return (
    <div className="flex h-screen flex-col bg-background">
      <Header pendingCount={pending.length} onNavigate={(v) => setView(v)} />
      <div className="flex flex-1 overflow-hidden">
        <Sidebar active={view} onChange={(v) => { setView(v); if (v !== "evidence") setEvidenceAlert(null); }} pendingCount={pending.length} />

        <main className="flex flex-1 overflow-hidden">
          <div className="flex flex-1 flex-col overflow-hidden">
            {view === "grid" && <CameraGrid alerts={alerts} />}
            {view === "alerts" && (
              <AlertsOverview alerts={alerts} />
            )}
            {view === "evidence" && (
              <EvidencePanel alert={evidenceAlert ?? pending[0] ?? null} onBack={() => setView("grid")} />
            )}
            {view === "trail" && <PersonTrailView />}
            {view === "system" && <SystemStatus />}
            {view === "settings" && <Settings />}

            <StatusBar
              activeCameras={activeCameras}
              totalCameras={cameras.length}
              pendingCount={pending.length}
              onVerify={() => pending[0] && handleVerify(pending[0])}
              onDismiss={() => pending[0] && handleDismiss(pending[0])}
            />
          </div>

          {(view === "grid" || view === "evidence" || view === "alerts") && (
            <AlertQueue alerts={alerts} onVerify={handleVerify} onDismiss={handleDismiss} onView={handleViewEvidence} />
          )}
        </main>
      </div>

      <AlertPopup
        alert={popupAlert}
        onClose={() => setPopupAlert(null)}
        onVerify={() => popupAlert && handleVerify(popupAlert)}
        onDismiss={() => popupAlert && handleDismiss(popupAlert)}
      />

      <AlertDialog open={!!confirm} onOpenChange={(o) => !o && setConfirm(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              {confirm?.kind === "verify" ? "Confirm Alert Verification" : "Dismiss Alert"}
            </AlertDialogTitle>
            <AlertDialogDescription>
              {confirm?.kind === "verify" ? (
                <>Are you sure you want to verify <span className="font-mono font-semibold">{confirm.alert.id}</span> and notify police? This action cannot be undone.</>
              ) : (
                <>Mark <span className="font-mono font-semibold">{confirm?.alert.id}</span> as a false positive? This will be recorded for model retraining.</>
              )}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              onClick={applyConfirm}
              className={confirm?.kind === "verify" ? "bg-success text-success-foreground hover:bg-success/90" : ""}
            >
              {confirm?.kind === "verify" ? "Verify & Report" : "Dismiss"}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
};

export default Index;
