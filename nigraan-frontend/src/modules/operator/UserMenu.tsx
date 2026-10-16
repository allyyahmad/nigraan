import { useNavigate } from "react-router-dom";
import { LogOut, User as UserIcon, Settings as SettingsIcon, ShieldCheck, KeyRound } from "lucide-react";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useAuth } from "@/contexts/AuthContext";
import { toast } from "sonner";

export const UserMenu = ({ onNavigate }: { onNavigate?: (v: "settings" | "system") => void }) => {
  const { user, profile, signOut } = useAuth();
  const nav = useNavigate();

  const initials = (profile?.full_name || user?.email || "OP")
    .split(/[ @.]/)
    .filter(Boolean)
    .slice(0, 2)
    .map((s) => s[0]?.toUpperCase())
    .join("");

  const handleSignOut = async () => {
    await signOut();
    toast.success("Signed out");
    nav("/login", { replace: true });
  };

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button className="flex items-center gap-2 rounded-sm border border-primary-foreground/15 bg-primary-foreground/5 px-2 py-1 hover:bg-primary-foreground/10">
          <div className="flex h-7 w-7 items-center justify-center rounded-full bg-accent text-[11px] font-bold text-accent-foreground">
            {initials || "OP"}
          </div>
          <div className="hidden flex-col items-start leading-tight md:flex">
            <span className="text-xs font-semibold">{profile?.full_name ?? user?.email}</span>
            <span className="font-mono text-[10px] text-primary-foreground/60">
              {[profile?.badge, profile?.role_title ?? "Operator"].filter(Boolean).join(" · ")}
            </span>
          </div>
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-60">
        <DropdownMenuLabel>
          <div className="flex flex-col">
            <span className="text-sm">{profile?.full_name ?? "Operator"}</span>
            <span className="text-[11px] font-normal text-muted-foreground">{user?.email}</span>
            <span className="mt-1 font-mono text-[10px] text-muted-foreground">{profile?.badge}</span>
          </div>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem onClick={() => onNavigate?.("settings")}>
          <UserIcon className="mr-2 h-4 w-4" /> Profile
        </DropdownMenuItem>
        <DropdownMenuItem onClick={() => onNavigate?.("settings")}>
          <SettingsIcon className="mr-2 h-4 w-4" /> Settings
        </DropdownMenuItem>
        <DropdownMenuItem onClick={() => onNavigate?.("system")}>
          <ShieldCheck className="mr-2 h-4 w-4" /> System status
        </DropdownMenuItem>
        <DropdownMenuItem onClick={() => toast.info("Use Settings → Change password")}>
          <KeyRound className="mr-2 h-4 w-4" /> Change password
        </DropdownMenuItem>
        <DropdownMenuSeparator />
        <DropdownMenuItem onClick={handleSignOut} className="text-destructive focus:text-destructive">
          <LogOut className="mr-2 h-4 w-4" /> Sign out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
};
