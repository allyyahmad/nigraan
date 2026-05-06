import { AnimatePresence, motion } from "framer-motion";
import { CloudOff, RefreshCw } from "lucide-react";

interface Props {
  online: boolean;
  queuedCount?: number;
  onToggle?: () => void;
}

/**
 * Persistent offline banner — pinned below the header.
 *
 * Per IDEA §9: when internet drops, on-site detection continues but off-site
 * notifications queue locally. UI surfaces this state explicitly so the
 * operator never has to wonder why WhatsApp/SMS/Email haven't fired.
 *
 * Until M06's Socket.IO `connectivity:status` event is wired, the `online`
 * prop is driven by mock state in OperatorPage. Same shape post-wiring.
 */
export function OfflineBanner({ online, queuedCount = 0, onToggle }: Props) {
  return (
    <AnimatePresence initial={false}>
      {!online && (
        <motion.div
          key="offline"
          initial={{ height: 0, opacity: 0 }}
          animate={{ height: "auto", opacity: 1 }}
          exit={{ height: 0, opacity: 0 }}
          transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
          className="overflow-hidden border-b border-warning/25 bg-warning/[0.08]"
        >
          <div className="flex items-center gap-3 px-4 py-2 text-[12.5px]">
            <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-warning/20 text-warning">
              <CloudOff className="h-3.5 w-3.5" />
            </span>
            <div className="flex-1">
              <span className="font-medium text-foreground">LAN-only mode</span>
              <span className="ml-2 text-muted-foreground">
                Detection, dashboards, and mobile on local Wi-Fi continue normally.
                {queuedCount > 0 && (
                  <>
                    {" "}
                    <span className="font-mono text-foreground/85">{queuedCount}</span>{" "}
                    notification{queuedCount === 1 ? "" : "s"} queued — will flush on reconnect.
                  </>
                )}
              </span>
            </div>
            {onToggle && (
              <button
                onClick={onToggle}
                className="inline-flex items-center gap-1.5 rounded-md border border-warning/30 bg-warning/10 px-2.5 py-1 font-mono text-[10.5px] uppercase tracking-wider text-warning transition-colors hover:bg-warning/15"
              >
                <RefreshCw className="h-3 w-3" />
                retry now
              </button>
            )}
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
