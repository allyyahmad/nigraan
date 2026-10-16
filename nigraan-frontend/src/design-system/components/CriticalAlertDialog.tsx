import * as AlertDialog from "@radix-ui/react-alert-dialog";
import { Check, Eye, Undo2 } from "lucide-react";
import type { ReactNode } from "react";

import { Button } from "./Button";
import { SeverityBadge } from "./SeverityBadge";

interface Fact {
  label: string;
  value: ReactNode;
  /** IDs and coordinates are set in the data face; everything else, times included, in the interface face. */
  data?: boolean;
}

interface CriticalAlertDialogProps {
  open: boolean;
  title: string;
  /** What happened and what the system has already done, in a sentence. */
  summary: string;
  facts: Fact[];
  onAcknowledge: () => void;
  /** FR-M07-17 / FR-M06-02b: recall an auto-dispatched CRITICAL in one action. */
  onRecall?: () => void;
  onOpenIncident?: () => void;
  /** Portal target, so the dialog inherits the surrounding `data-theme`. */
  container?: HTMLElement | null;
  /** Radix's open-state callback; it fires on the actions, never on Escape. */
  onOpenChange?: (open: boolean) => void;
}

/**
 * The one blocking surface in the console — **reserved for CRITICAL**
 * (FR-M07-03). HIGH is a banner; nothing else interrupts.
 *
 * - Built on Radix `AlertDialog`: focus is trapped, the role is `alertdialog`,
 *   and the title and summary are announced (NFR-USA-7).
 * - **Escape does not close it, and neither does a click outside.** A CRITICAL
 *   that vanished on a reflexive keypress would be the worst failure this
 *   surface could have. It closes on an explicit acknowledge or recall.
 * - Acknowledge takes initial focus, so the keyboard path is one keystroke.
 * - A CRITICAL usually arrives already verified and dispatched (FR-M06-02a),
 *   so the summary says what was done, and Recall is right there.
 */
export function CriticalAlertDialog({
  open,
  title,
  summary,
  facts,
  onAcknowledge,
  onRecall,
  onOpenIncident,
  container,
  onOpenChange,
}: CriticalAlertDialogProps) {
  return (
    <AlertDialog.Root open={open} onOpenChange={onOpenChange}>
      <AlertDialog.Portal container={container ?? undefined}>
        <AlertDialog.Overlay className="fixed inset-0 z-50 bg-canvas/80 data-[state=open]:animate-in data-[state=open]:fade-in-0 data-[state=open]:duration-150" />
        <AlertDialog.Content
          onEscapeKeyDown={(e) => e.preventDefault()}
          className="fixed left-1/2 top-1/2 z-50 w-[min(560px,calc(100vw-32px))] -translate-x-1/2 -translate-y-1/2 overflow-hidden rounded-soft bg-raised text-ink ring-1 ring-sev-critical font-ui data-[state=open]:animate-in data-[state=open]:fade-in-0 data-[state=open]:zoom-in-[0.98] data-[state=open]:duration-150"
        >
          <div aria-hidden className="h-1 bg-sev-critical" />
          <div className="space-y-4 p-5">
            <div className="space-y-2">
              <SeverityBadge priority="CRITICAL" size="md" />
              <AlertDialog.Title className="text-headline text-ink">{title}</AlertDialog.Title>
              <AlertDialog.Description className="text-body text-ink-muted">
                {summary}
              </AlertDialog.Description>
            </div>

            <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1.5 border-y border-line py-3">
              {facts.map((f) => (
                <div key={f.label} className="contents">
                  <dt className="text-label text-ink-muted">{f.label}</dt>
                  <dd
                    className={f.data ? "font-data text-label text-ink" : "text-label tabular-nums text-ink"}
                  >
                    {f.value}
                  </dd>
                </div>
              ))}
            </dl>

            <div className="flex flex-wrap items-center gap-2">
              <AlertDialog.Action asChild>
                <Button
                  variant="primary"
                  autoFocus
                  onClick={onAcknowledge}
                  icon={<Check aria-hidden className="size-4" />}
                  shortcut="A"
                >
                  Acknowledge
                </Button>
              </AlertDialog.Action>
              {onRecall && (
                <Button onClick={onRecall} icon={<Undo2 aria-hidden className="size-4" />} shortcut="R">
                  Recall dispatch
                </Button>
              )}
              {onOpenIncident && (
                <Button
                  variant="quiet"
                  onClick={onOpenIncident}
                  icon={<Eye aria-hidden className="size-4" />}
                  className="ml-auto"
                >
                  Open incident
                </Button>
              )}
            </div>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  );
}
