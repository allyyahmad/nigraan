import { useEffect, useState } from "react";
import { Bell, CheckCheck, Trash2 } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { supabase } from "@/integrations/supabase/client";
import { useAuth } from "@/contexts/AuthContext";
import { toast } from "sonner";
import { formatDistanceToNow } from "date-fns";

interface Notif {
  id: string;
  title: string;
  body: string | null;
  type: string;
  read: boolean;
  created_at: string;
}

export const NotificationsMenu = ({ pendingCount }: { pendingCount: number }) => {
  const { user } = useAuth();
  const [items, setItems] = useState<Notif[]>([]);
  const [open, setOpen] = useState(false);

  const load = async () => {
    if (!user) return;
    const { data } = await supabase
      .from("notifications")
      .select("*")
      .order("created_at", { ascending: false })
      .limit(30);
    setItems((data as Notif[]) ?? []);
  };

  useEffect(() => {
    load();
    if (!user) return;
    const ch = supabase
      .channel("notif-" + user.id)
      .on("postgres_changes", { event: "*", schema: "public", table: "notifications", filter: `user_id=eq.${user.id}` }, load)
      .subscribe();
    return () => { supabase.removeChannel(ch); };
  }, [user]);

  const unread = items.filter((i) => !i.read).length + pendingCount;

  const markAll = async () => {
    if (!user) return;
    await supabase.from("notifications").update({ read: true }).eq("user_id", user.id).eq("read", false);
    toast.success("All notifications marked as read");
    load();
  };
  const clearAll = async () => {
    if (!user) return;
    await supabase.from("notifications").delete().eq("user_id", user.id);
    toast.info("Notifications cleared");
    load();
  };

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button className="relative rounded-sm border border-primary-foreground/15 bg-primary-foreground/5 p-1.5 hover:bg-primary-foreground/10" aria-label="Notifications">
          <Bell className="h-4 w-4" />
          {unread > 0 && (
            <span className="absolute -right-1 -top-1 inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-destructive px-1 text-[10px] font-bold text-destructive-foreground">
              {unread}
            </span>
          )}
        </button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-80 p-0">
        <div className="flex items-center justify-between border-b border-border px-3 py-2">
          <p className="text-sm font-bold">Notifications</p>
          <div className="flex items-center gap-1">
            <Button variant="ghost" size="sm" className="h-7 px-2" onClick={markAll}>
              <CheckCheck className="mr-1 h-3 w-3" /> Read
            </Button>
            <Button variant="ghost" size="sm" className="h-7 px-2" onClick={clearAll}>
              <Trash2 className="mr-1 h-3 w-3" /> Clear
            </Button>
          </div>
        </div>
        <ScrollArea className="max-h-80">
          {pendingCount > 0 && (
            <div className="border-b border-border bg-destructive/5 px-3 py-2">
              <p className="text-xs font-semibold text-destructive">⚠ {pendingCount} pending alert(s) awaiting verification</p>
            </div>
          )}
          {items.length === 0 ? (
            <div className="px-3 py-8 text-center text-xs text-muted-foreground">No notifications</div>
          ) : (
            items.map((n) => (
              <div key={n.id} className={`border-b border-border/60 px-3 py-2 text-xs ${!n.read ? "bg-accent/5" : ""}`}>
                <div className="flex items-center justify-between">
                  <p className="font-semibold">{n.title}</p>
                  <span className="font-mono text-[10px] text-muted-foreground">
                    {formatDistanceToNow(new Date(n.created_at), { addSuffix: true })}
                  </span>
                </div>
                {n.body && <p className="mt-0.5 text-muted-foreground">{n.body}</p>}
              </div>
            ))
          )}
        </ScrollArea>
      </PopoverContent>
    </Popover>
  );
};