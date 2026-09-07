import { useState } from "react";
import { Bell, CheckCheck, Trash2 } from "lucide-react";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { useAuth } from "@/contexts/AuthContext";
import { toast } from "sonner";
import { formatDistanceToNow } from "date-fns";

/**
 * What arrived on the socket **this session**.
 *
 * Deliberately not persisted, and deliberately not pretending to be. The
 * `notifications` table and its fan-out are M06's, and they land with dispatch
 * at plan task **4.10**; until then there is no history to read on login and no
 * read/unread state that survives a refresh.
 *
 * The alternative was the in-memory fixture this replaced, which produced a
 * populated, plausible notification history for an account that had never
 * received anything.
 */
export interface LiveNotification {
  id: string;
  title: string;
  body: string;
  at: string;
  read: boolean;
}

interface Props {
  pendingCount: number;
  items: LiveNotification[];
  onMarkAllRead: () => void;
  onClear: () => void;
}

export const NotificationsMenu = ({ pendingCount, items, onMarkAllRead, onClear }: Props) => {
  const { user } = useAuth();
  const [open, setOpen] = useState(false);

  const unread = items.filter((i) => !i.read).length + pendingCount;

  const markAll = () => {
    onMarkAllRead();
    toast.success("All notifications marked as read");
  };
  const clearAll = () => {
    onClear();
    toast.info("Notifications cleared");
  };

  if (!user) return null;

  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild>
        <button
          className="relative rounded-sm border border-primary-foreground/15 bg-primary-foreground/5 p-1.5 hover:bg-primary-foreground/10"
          aria-label="Notifications"
        >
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
              <p className="text-xs font-semibold text-destructive">
                ⚠ {pendingCount} pending alert(s) awaiting verification
              </p>
            </div>
          )}
          {items.length === 0 ? (
            <div className="px-3 py-8 text-center text-xs text-muted-foreground">No notifications</div>
          ) : (
            items.map((n) => (
              <div
                key={n.id}
                className={`border-b border-border/60 px-3 py-2 text-xs ${!n.read ? "bg-accent/5" : ""}`}
              >
                <div className="flex items-center justify-between">
                  <p className="font-semibold">{n.title}</p>
                  <span className="font-mono text-[10px] text-muted-foreground">
                    {formatDistanceToNow(new Date(n.at), { addSuffix: true })}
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
