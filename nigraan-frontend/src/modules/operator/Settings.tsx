import { useState } from "react";
import { Switch } from "@/components/ui/switch";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { toast } from "sonner";
import { useAuth } from "@/contexts/AuthContext";
import { usePreferences } from "@/hooks/usePreferences";
import { useAlertSound } from "@/hooks/useAlertSound";
import { Volume2 } from "lucide-react";

export const Settings = () => {
  const { user, profile, refreshProfile } = useAuth();
  const prefs = usePreferences();
  const playAlert = useAlertSound();
  const [fullName, setFullName] = useState(profile?.full_name ?? "");
  const [shift, setShift] = useState(profile?.shift ?? "");
  const [savingProfile, setSavingProfile] = useState(false);
  const [currentPw, setCurrentPw] = useState("");
  const [newPw, setNewPw] = useState("");
  const [confirmPw, setConfirmPw] = useState("");

  const initials = (profile?.full_name || user?.email || "OP")
    .split(/[ @.]/)
    .filter(Boolean)
    .slice(0, 2)
    .map((s) => s[0]?.toUpperCase())
    .join("");

  const saveProfile = async () => {
    if (!user) return;
    // TODO(milestone-2): RTK Query mutation against PATCH /users/me
    setSavingProfile(true);
    await new Promise((r) => setTimeout(r, 250));
    setSavingProfile(false);
    toast.success("Profile updated (mock)");
    refreshProfile();
  };

  const updatePassword = async () => {
    if (newPw.length < 8) return toast.error("New password must be at least 8 characters");
    if (newPw !== confirmPw) return toast.error("Passwords do not match");
    // TODO(milestone-2): RTK Query mutation against POST /auth/change-password
    toast.success("Password updated (mock)");
    setCurrentPw("");
    setNewPw("");
    setConfirmPw("");
  };

  return (
    <div className="min-h-0 flex-1 overflow-y-auto bg-background p-4">
      <h2 className="mb-4 font-mono text-xs uppercase tracking-widest text-muted-foreground">
        Operator Settings & Profile
      </h2>

      <div className="grid gap-4 lg:grid-cols-3">
        <section className="rounded-sm border border-border bg-surface p-4 shadow-card lg:col-span-1">
          <div className="flex items-center gap-3 border-b border-border pb-4">
            <div className="flex h-16 w-16 items-center justify-center rounded-full bg-gradient-header text-2xl font-bold text-primary-foreground">
              {initials || "OP"}
            </div>
            <div>
              <p className="text-base font-bold">{profile?.full_name ?? "Operator"}</p>
              <p className="text-xs text-muted-foreground">
                {profile?.role_title ?? "Surveillance Operator"}
              </p>
              <p className="font-mono text-[11px] text-muted-foreground">{profile?.badge ?? "No badge"}</p>
            </div>
          </div>
          <dl className="mt-3 space-y-2 text-xs">
            <Row k="Email" v={user?.email ?? "Not set"} />
            <Row k="Shift" v={profile?.shift ?? "Not set"} />
            <Row k="Last sign-in" v="Not recorded" />
          </dl>
          <div className="mt-4 space-y-2">
            <div>
              <Label className="text-xs">Full name</Label>
              <Input className="mt-1 h-9" value={fullName} onChange={(e) => setFullName(e.target.value)} />
            </div>
            <div>
              <Label className="text-xs">Shift</Label>
              <Input className="mt-1 h-9" value={shift} onChange={(e) => setShift(e.target.value)} />
            </div>
            <Button size="sm" onClick={saveProfile} disabled={savingProfile}>
              Save profile
            </Button>
          </div>
        </section>

        <section className="rounded-sm border border-border bg-surface p-4 shadow-card">
          <h3 className="mb-3 text-sm font-bold">Notification preferences</h3>
          <div className="space-y-3 text-sm">
            <Toggle
              label="Alert sound"
              sub="Audible chime on HIGH alerts"
              v={prefs.sound}
              setV={(b) => prefs.set("sound", b)}
            />
            <Toggle
              label="Alert pop-up"
              sub="Full-screen overlay on HIGH alerts"
              v={prefs.popup}
              setV={(b) => prefs.set("popup", b)}
            />
            <Toggle
              label="Browser notifications"
              sub="Native OS notifications"
              v={prefs.browser}
              setV={async (b) => {
                if (b && "Notification" in window && Notification.permission !== "granted") {
                  const r = await Notification.requestPermission();
                  if (r !== "granted") {
                    toast.error("Permission denied");
                    return;
                  }
                }
                prefs.set("browser", b);
              }}
            />
            <Button size="sm" variant="outline" className="mt-2 gap-2" onClick={() => playAlert()}>
              <Volume2 className="h-3.5 w-3.5" /> Test alert sound
            </Button>
          </div>
        </section>

        <section className="rounded-sm border border-border bg-surface p-4 shadow-card">
          <h3 className="mb-3 text-sm font-bold">Alert queue configuration</h3>
          <div className="space-y-3 text-sm">
            <div>
              <Label className="text-xs">Sort by</Label>
              <Select
                value={prefs.sortBy}
                onValueChange={(v) => prefs.set("sortBy", v as "priority" | "time")}
              >
                <SelectTrigger className="mt-1 h-8">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="priority">Priority (HIGH first)</SelectItem>
                  <SelectItem value="time">Newest first</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <Toggle
              label="Show LOW confidence alerts"
              sub="Display alerts below 60% confidence"
              v={prefs.showLow}
              setV={(b) => prefs.set("showLow", b)}
            />
          </div>
        </section>

        <section className="rounded-sm border border-border bg-surface p-4 shadow-card lg:col-span-2">
          <h3 className="mb-3 text-sm font-bold">Change password</h3>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div>
              <Label className="text-xs">Current password</Label>
              <Input
                type="password"
                className="mt-1 h-9"
                value={currentPw}
                onChange={(e) => setCurrentPw(e.target.value)}
              />
            </div>
            <div>
              <Label className="text-xs">New password</Label>
              <Input
                type="password"
                className="mt-1 h-9"
                value={newPw}
                onChange={(e) => setNewPw(e.target.value)}
              />
            </div>
            <div>
              <Label className="text-xs">Confirm new password</Label>
              <Input
                type="password"
                className="mt-1 h-9"
                value={confirmPw}
                onChange={(e) => setConfirmPw(e.target.value)}
              />
            </div>
          </div>
          <p className="mt-2 text-[11px] text-muted-foreground">
            Min 8 chars · leaked-password protection enabled.
          </p>
          <Button className="mt-3" onClick={updatePassword}>
            Update password
          </Button>
        </section>
      </div>
    </div>
  );
};

const Row = ({ k, v }: { k: string; v: string }) => (
  <div className="flex justify-between gap-3 border-b border-border/60 pb-1 last:border-0">
    <span className="text-muted-foreground">{k}</span>
    <span className="text-right font-medium">{v}</span>
  </div>
);

const Toggle = ({
  label,
  sub,
  v,
  setV,
}: {
  label: string;
  sub: string;
  v: boolean;
  setV: (b: boolean) => void;
}) => (
  <div className="flex items-center justify-between">
    <div>
      <div className="text-sm font-medium">{label}</div>
      <div className="text-[11px] text-muted-foreground">{sub}</div>
    </div>
    <Switch checked={v} onCheckedChange={setV} />
  </div>
);
