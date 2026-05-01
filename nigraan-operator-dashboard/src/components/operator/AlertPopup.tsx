import { Dialog, DialogContent } from "@/components/ui/dialog";
import type { Alert } from "@/data/mock";
import { Button } from "@/components/ui/button";
import { AlertTriangle, ShieldCheck, X } from "lucide-react";
import { crimeLabel, formatRelative, formatTime } from "./utils";
import { cameras } from "@/data/mock";

interface Props {
  alert: Alert | null;
  onVerify: () => void;
  onDismiss: () => void;
  onClose: () => void;
}

export const AlertPopup = ({ alert, onVerify, onDismiss, onClose }: Props) => {
  if (!alert) return null;
  const camera = cameras.find((c) => c.id === alert.cameraId);
  return (
    <Dialog open={!!alert} onOpenChange={(o) => !o && onClose()}>
      <DialogContent
        className="max-w-2xl overflow-hidden border-2 border-destructive bg-surface p-0 shadow-popup"
        onInteractOutside={(e) => e.preventDefault()}
      >
        <div className="bg-destructive px-5 py-3 text-destructive-foreground">
          <div className="flex items-center gap-2 font-mono text-xs uppercase tracking-[0.25em]">
            <AlertTriangle className="h-4 w-4 animate-blink" />
            High-Priority Alert · AI Detected
          </div>
        </div>
        <div className="p-6">
          <div className="mb-4 flex items-start justify-between gap-4">
            <div>
              <div className="text-3xl font-bold uppercase tracking-wide text-destructive">
                {crimeLabel(alert.crimeType)}
              </div>
              <div className="mt-1 inline-flex items-center gap-2 rounded-sm bg-destructive/10 px-2 py-1 text-xs">
                <span className="font-mono font-bold text-destructive">{Math.round(alert.confidence * 100)}% confidence</span>
                <span className="text-muted-foreground">·</span>
                <span className="font-mono text-muted-foreground">{alert.id}</span>
              </div>
            </div>
            <div className="text-right font-mono text-xs text-muted-foreground">
              <div className="tabular-nums">{formatTime(alert.createdAt)}</div>
              <div>{formatRelative(alert.createdAt)}</div>
            </div>
          </div>

          <div className="mb-4 grid grid-cols-3 gap-3 rounded-sm border border-border bg-surface-muted p-3 text-xs">
            <div>
              <div className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">Camera</div>
              <div className="font-semibold">{alert.cameraId}</div>
            </div>
            <div>
              <div className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">Location</div>
              <div className="font-semibold">{alert.cameraName}</div>
            </div>
            <div>
              <div className="font-mono text-[10px] uppercase tracking-wider text-muted-foreground">Zone</div>
              <div className="font-semibold">{alert.zone}</div>
            </div>
          </div>

          <div className="relative mb-4 overflow-hidden rounded-sm border border-border bg-black">
            <img src={alert.thumbnail} alt="Trigger frame" className="aspect-video w-full object-cover" />
            <div className="absolute inset-0 scanlines pointer-events-none" />
            <div className="absolute left-1/3 top-1/4 h-1/2 w-1/3 border-2 border-destructive">
              <span className="absolute -top-5 left-0 rounded-sm bg-destructive px-1.5 py-0.5 text-[10px] font-bold text-destructive-foreground">
                {crimeLabel(alert.crimeType)} · {Math.round(alert.confidence * 100)}%
              </span>
            </div>
            <div className="absolute bottom-2 left-2 font-mono text-[10px] text-white/80">Trigger frame · key snapshot</div>
          </div>

          <div className="flex gap-2">
            <Button variant="outline" className="gap-2" onClick={onDismiss}>
              <X className="h-4 w-4" /> Dismiss
            </Button>
            <Button className="ml-auto gap-2 bg-success text-success-foreground hover:bg-success/90" onClick={onVerify}>
              <ShieldCheck className="h-4 w-4" /> Verify & Notify Police
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
};