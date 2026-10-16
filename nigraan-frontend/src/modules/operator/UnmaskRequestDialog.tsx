import { useState } from "react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Checkbox } from "@/components/ui/checkbox";
import { ShieldAlert, Lock } from "lucide-react";
import { toast } from "sonner";
import { useAuth } from "@/contexts/AuthContext";

interface Props {
  incidentId: string | null;
  onClose: () => void;
}

/**
 * Audit-logged unmask flow (FR-M05-05). Operator role cannot fulfil the
 * request directly — the dialog files an unmask request to Security
 * Command with mandatory justification text.
 */
export const UnmaskRequestDialog = ({ incidentId, onClose }: Props) => {
  // Who is asking. FR-M05-05 makes the unmask audit-logged with a mandatory
  // reason, so the requester must be the real signed-in operator rather than a
  // name baked into a fixture.
  const { profile } = useAuth();
  const [reason, setReason] = useState("");
  const [ack, setAck] = useState(false);
  const open = !!incidentId;
  const valid = reason.trim().length >= 10 && ack;

  const submit = () => {
    if (!valid || !incidentId) return;
    const entry = {
      type: "UNMASK_REQUESTED",
      incidentId,
      requestedBy: profile?.badge ?? profile?.id ?? "unknown",
      ip: "10.0.4.18",
      reason: reason.trim(),
      ts: new Date().toISOString(),
    };
    console.info("[audit_logs]", entry);
    toast.success("Unmask request submitted", {
      description: "Security Command has been notified. Audit entry recorded.",
      duration: 4500,
    });
    setReason("");
    setAck(false);
    onClose();
  };

  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <ShieldAlert className="h-5 w-5 text-warning" />
            Request original (unblurred) evidence
          </DialogTitle>
          <DialogDescription className="text-xs">
            Bystander faces and license plates are auto-blurred. Operators cannot unmask directly; this
            request is forwarded to Security Command and recorded in the audit log.
          </DialogDescription>
        </DialogHeader>

        <div className="space-y-3 text-sm">
          <div className="rounded-sm border border-border bg-surface-muted px-3 py-2 font-mono text-[11px] text-muted-foreground">
            <div>
              Incident: <span className="text-foreground">{incidentId}</span>
            </div>
            <div>
              Requestor:{" "}
              <span className="text-foreground">
                {[profile?.badge, profile?.full_name ?? "Unknown operator"].filter(Boolean).join(" · ")}
              </span>
            </div>
            <div>
              Action: <span className="text-foreground">UNMASK_REQUESTED</span>
            </div>
          </div>

          <div>
            <label htmlFor="unmask-reason" className="mb-1 block text-xs font-medium">
              Justification <span className="text-destructive">*</span>
              <span className="ml-1 text-muted-foreground">(min 10 characters)</span>
            </label>
            <Textarea
              id="unmask-reason"
              rows={3}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              placeholder="e.g. Identifying suspect for police FIR, court evidence subpoena reference…"
            />
          </div>

          <label className="flex items-start gap-2 text-xs text-muted-foreground">
            <Checkbox checked={ack} onCheckedChange={(v) => setAck(v === true)} className="mt-0.5" />
            <span>
              I understand this request, the justification, and my identity will be recorded in the immutable
              audit log per the data-protection policy.
            </span>
          </label>
        </div>

        <DialogFooter className="gap-2">
          <Button variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={submit} disabled={!valid} className="gap-1.5">
            <Lock className="h-3.5 w-3.5" /> Submit unmask request
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
};
