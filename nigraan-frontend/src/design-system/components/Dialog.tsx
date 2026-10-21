import * as Radix from "@radix-ui/react-dialog";
import * as Alert from "@radix-ui/react-alert-dialog";
import { X } from "lucide-react";
import type { ReactNode } from "react";

import { Button } from "./Button";

/**
 * Dialogs for the administrator's screens, on Radix so focus is trapped and
 * returned, and Escape closes. The blocking CRITICAL dialog is its own thing
 * (`CriticalAlertDialog`); these are ordinary work: a form, or a question
 * before a change that is hard to take back.
 */

const OVERLAY = "fixed inset-0 z-50 bg-canvas/80";
const PANEL =
  "fixed left-1/2 top-1/2 z-50 w-[min(520px,calc(100vw-32px))] max-h-[calc(100vh-48px)] -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-soft bg-raised p-5 text-ink ring-1 ring-line-strong font-ui";

interface DialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: ReactNode;
  children: ReactNode;
}

/** A form in a dialog. The children supply the fields and their own buttons. */
export function Dialog({ open, onOpenChange, title, description, children }: DialogProps) {
  return (
    <Radix.Root open={open} onOpenChange={onOpenChange}>
      <Radix.Portal>
        <Radix.Overlay className={OVERLAY} />
        <Radix.Content className={PANEL}>
          <div className="mb-4 flex items-start justify-between gap-4">
            <div className="space-y-1">
              <Radix.Title className="text-title">{title}</Radix.Title>
              {description ? (
                <Radix.Description className="text-body text-ink-muted">{description}</Radix.Description>
              ) : (
                <Radix.Description className="sr-only">{title}</Radix.Description>
              )}
            </div>
            <Radix.Close asChild>
              <Button
                variant="quiet"
                size="sm"
                aria-label="Close"
                icon={<X aria-hidden className="size-4" />}
              />
            </Radix.Close>
          </div>
          {children}
        </Radix.Content>
      </Radix.Portal>
    </Radix.Root>
  );
}

interface ConfirmProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  /** What happens, in plain words: who is affected and how to undo it. */
  body: ReactNode;
  confirm: string;
  onConfirm: () => void;
  busy?: boolean;
  error?: string | null;
}

/** A question before a change that is hard to take back. Cancel has focus. */
export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  body,
  confirm,
  onConfirm,
  busy,
  error,
}: ConfirmProps) {
  return (
    <Alert.Root open={open} onOpenChange={onOpenChange}>
      <Alert.Portal>
        <Alert.Overlay className={OVERLAY} />
        <Alert.Content className={PANEL}>
          <Alert.Title className="text-title">{title}</Alert.Title>
          <Alert.Description className="mt-2 text-body text-ink-muted">{body}</Alert.Description>
          {error && (
            <p role="alert" className="mt-3 text-label text-sev-high">
              {error}
            </p>
          )}
          <div className="mt-5 flex justify-end gap-2">
            <Alert.Cancel asChild>
              <Button>Cancel</Button>
            </Alert.Cancel>
            <Button
              variant="primary"
              disabled={busy}
              onClick={(e) => {
                // Stay open until the change has been made, so a refusal can be read.
                e.preventDefault();
                onConfirm();
              }}
            >
              {busy ? "Working…" : confirm}
            </Button>
          </div>
        </Alert.Content>
      </Alert.Portal>
    </Alert.Root>
  );
}
