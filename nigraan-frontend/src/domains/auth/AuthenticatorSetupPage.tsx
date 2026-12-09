import {
  ArrowRight,
  Check,
  Clock,
  Copy,
  Download,
  LoaderCircle,
  TriangleAlert,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { useLocation, useNavigate } from "react-router-dom";

import { useDocumentTitle } from "@/app/useDocumentTitle";
import { Button, StateBlock, cx } from "@/design-system";
import { refusal } from "@/store/refusal";
import type { EnrolmentDone, EnrolmentStart } from "@/types";
import { useConfirmEnrolmentMutation, useStartEnrolmentMutation } from "./api";
import { afterSignIn } from "./afterSignIn";
import { CODE_LENGTH, CodeBoxes } from "./CodeBoxes";
import { ProblemLine } from "./ProblemLine";
import { QrCode } from "./QrCode";
import { SignInLayout } from "./SignInLayout";

/**
 * Setting up the authenticator (F2, scene 3; FR-M01-12), at the first sign-in
 * of an administrator or security command account. Scan the QR code (or copy
 * the key), give the first code it shows, and keep the recovery codes, which
 * are shown this once. Nothing is kept on the account until the first code
 * proves the phone has the secret, so leaving halfway only means setting it
 * up again next time.
 *
 * The first code goes into the same six boxes as the code page and is checked
 * the moment the sixth digit is in. A line above the heading follows the
 * whole setup (scan, confirm, save codes), so saving the codes reads as part
 * of it rather than an extra; the numbered steps tick as they are done.
 *
 * The codes screen asks the browser to confirm leaving until they are marked
 * saved: a stray reload would lose them for good, and only an administrator's
 * reset would bring new ones.
 */
export default function AuthenticatorSetupPage() {
  const [start, starting] = useStartEnrolmentMutation();
  const [secret, setSecret] = useState<EnrolmentStart | null>(null);
  const [expired, setExpired] = useState(false);
  const [done, setDone] = useState<EnrolmentDone | null>(null);
  const [typing, setTyping] = useState(false);
  const asked = useRef(false);

  useDocumentTitle(done ? "Recovery codes" : "Set up authenticator");

  useEffect(() => {
    // Once: a second request would replace the secret the first one showed.
    if (asked.current) return;
    asked.current = true;
    start()
      .unwrap()
      .then(setSecret)
      .catch(() => setExpired(true));
  }, [start]);

  if (done) return <RecoveryCodes done={done} />;

  return (
    <SignInLayout wide above={<SetupProgress at={typing ? 1 : 0} />}>
      <h1 className="text-headline">Set up your authenticator</h1>
      <p className="mt-2 text-body text-ink-muted">
        Your account can change how the estate is watched, so signing in also needs a code from your phone.
      </p>
      {expired ? (
        <div className="mt-6 space-y-4">
          <ProblemLine attempt={0} icon={Clock}>
            Sign-in took too long, so it was cancelled.
          </ProblemLine>
          <SignInAgain />
        </div>
      ) : !secret || starting.isLoading ? (
        <div className="mt-8">
          <StateBlock state="loading" title="Preparing your authenticator key" />
        </div>
      ) : (
        <Steps secret={secret} onTyping={setTyping} onDone={setDone} onExpired={() => setExpired(true)} />
      )}
    </SignInLayout>
  );
}

function SignInAgain() {
  const navigate = useNavigate();
  return (
    <Button variant="primary" className="h-11 w-full" onClick={() => navigate("/login", { replace: true })}>
      Sign in again
      <ArrowRight aria-hidden className="size-4" />
    </Button>
  );
}

const STAGES = ["Scan", "Confirm", "Save codes"] as const;

/**
 * The whole setup above the card, as wide as it: a bar per stage, filled up
 * to the current one, with the stage named under it. Finished stages are
 * ticked; no numbers, which belong to the steps inside the card.
 */
function SetupProgress({ at }: { at: number }) {
  return (
    <ol aria-label="Setup progress" className="grid grid-cols-3 gap-2">
      {STAGES.map((stage, i) => (
        <li key={stage} aria-current={i === at ? "step" : undefined} className="space-y-2">
          <span
            aria-hidden
            className={cx(
              "block h-1 rounded-full transition-colors",
              i <= at ? "bg-ink" : "bg-line-strong/60",
            )}
          />
          <span
            className={cx(
              "flex items-center gap-2 text-label font-medium",
              i <= at ? "text-ink" : "text-ink-muted",
            )}
          >
            <span
              aria-hidden
              className={cx(
                "grid size-5 shrink-0 place-items-center rounded-full transition-colors",
                i < at && "bg-action text-on-action",
                i === at && "ring-[1.5px] ring-inset ring-action",
                i > at && "ring-[1.5px] ring-inset ring-line-strong",
              )}
            >
              {i < at ? (
                <Check className="size-3" strokeWidth={3} />
              ) : (
                i === at && <span className="size-2 rounded-full bg-ink" />
              )}
            </span>
            {stage}
            {i < at && <span className="sr-only">, done</span>}
          </span>
        </li>
      ))}
    </ol>
  );
}

/**
 * Copies text, and says so for two seconds. The console is usually opened
 * over plain HTTP on the estate's network, where the browser offers no
 * clipboard API, so the old copy command stands in.
 */
function useCopy(): [boolean, (text: string) => void] {
  const [done, flash] = useFlash();
  const copy = (text: string) => {
    const fallback = () => {
      // Selecting the hidden text takes focus; it goes back to the button after.
      const button = document.activeElement as HTMLElement | null;
      const area = document.createElement("textarea");
      area.value = text;
      area.setAttribute("readonly", "");
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      const ok = document.execCommand("copy");
      area.remove();
      button?.focus();
      if (ok) flash();
    };
    if (navigator.clipboard) void navigator.clipboard.writeText(text).then(flash, fallback);
    else fallback();
  };
  return [done, copy];
}

/** True for two seconds after each call, so a second press answers again. */
function useFlash(): [boolean, () => void] {
  const [on, setOn] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  useEffect(() => () => window.clearTimeout(timer.current), []);
  return [
    on,
    () => {
      setOn(true);
      window.clearTimeout(timer.current);
      timer.current = window.setTimeout(() => setOn(false), 2000);
    },
  ];
}

function Steps({
  secret,
  onTyping,
  onDone,
  onExpired,
}: {
  secret: EnrolmentStart;
  onTyping: (typing: boolean) => void;
  onDone: (done: EnrolmentDone) => void;
  onExpired: () => void;
}) {
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [accepted, setAccepted] = useState(false);
  const [confirm, confirming] = useConfirmEnrolmentMutation();
  const [copiedKey, copyKey] = useCopy();
  const input = useRef<HTMLInputElement>(null);
  const groups = secret.secret.match(/.{1,4}/g) ?? [secret.secret];
  const half = Math.ceil(groups.length / 2);
  // Typing a code shows the app is installed and has Nigraan in it.
  const added = accepted || code.length > 0 || attempt > 0;

  const check = async (value: string) => {
    if (confirming.isLoading) return;
    setError(null);
    try {
      const done = await confirm({ code: value }).unwrap();
      // A moment on the ticked step, so the change of screen reads as success.
      setAccepted(true);
      window.setTimeout(() => onDone(done), 500);
    } catch (err) {
      const text = refusal(err, "The code could not be checked. Try again.");
      if (text === "Sign in again") {
        onExpired();
        return;
      }
      setError(text);
      setAttempt((n) => n + 1);
      setCode("");
      // Back into the box for the next code; after the render that enables it.
      requestAnimationFrame(() => input.current?.focus());
    }
  };

  return (
    <ol className="mt-5 space-y-4">
      <Step n={1} done={added} title="Install an authenticator app">
        Google or Microsoft Authenticator, or similar.
      </Step>
      <Step n={2} done={added} title="Add Nigraan to it">
        <div className="mt-2.5 flex flex-col items-start gap-3 sm:flex-row sm:gap-4">
          <span className="shrink-0 rounded-soft ring-[1.5px] ring-line-strong/60">
            <QrCode value={secret.otpauth_uri} label="QR code for your authenticator app" size={144} />
          </span>
          <div className="w-full min-w-0 space-y-2 sm:flex-1">
            <p className="text-label">Scan the code with the app, or type this key:</p>
            <p aria-label="Authenticator key" className="font-data text-label font-medium text-ink">
              <span className="block">{groups.slice(0, half).join(" ")}</span>
              <span className="block">{groups.slice(half).join(" ")}</span>
            </p>
            <Button
              size="sm"
              className="h-8"
              icon={
                copiedKey ? <Check aria-hidden className="size-4" /> : <Copy aria-hidden className="size-4" />
              }
              onClick={() => copyKey(secret.secret)}
            >
              {copiedKey ? "Copied" : "Copy key"}
            </Button>
            <p className="truncate text-caption" title={secret.account}>
              Account: {secret.account}
            </p>
          </div>
        </div>
      </Step>
      <Step n={3} done={accepted} title="Type the code it shows">
        <div className="mt-2.5 space-y-3">
          <div className="space-y-1.5">
            <label htmlFor="code" className="sr-only">
              Six-digit code
            </label>
            <CodeBoxes
              ref={input}
              id="code"
              value={code}
              invalid={Boolean(error)}
              disabled={confirming.isLoading || accepted}
              describedBy={error ? "code-hint code-problem" : "code-hint"}
              onChange={(digits) => {
                setCode(digits);
                onTyping(digits.length > 0 || attempt > 0);
                if (error) setError(null);
                // Checked the moment the sixth digit is in, typed or pasted.
                if (digits.length === CODE_LENGTH) void check(digits);
              }}
            />
            <p
              id="code-hint"
              role="status"
              className="flex min-h-5 items-center gap-1.5 pt-0.5 text-caption text-ink-muted"
            >
              {accepted ? (
                <>
                  <Check aria-hidden className="size-3.5 text-ink" strokeWidth={2.5} />
                  <span className="text-ink">Code accepted</span>
                </>
              ) : confirming.isLoading ? (
                <>
                  <LoaderCircle aria-hidden className="size-3.5 animate-spin [animation-duration:1.2s]" />
                  Verifying
                </>
              ) : (
                "Checked as soon as all six digits are in."
              )}
            </p>
          </div>
          {error && (
            <ProblemLine id="code-problem" attempt={attempt}>
              {error}
            </ProblemLine>
          )}
        </div>
      </Step>
    </ol>
  );
}

function Step({
  n,
  done,
  title,
  children,
}: {
  n: number;
  done: boolean;
  title: string;
  children: ReactNode;
}) {
  return (
    <li className="flex gap-3">
      <span
        aria-hidden
        className={cx(
          "grid size-7 shrink-0 place-items-center rounded-full font-data text-label transition-colors",
          done ? "bg-action text-on-action" : "ring-[1.5px] ring-inset ring-line-strong",
        )}
      >
        {done ? <Check className="size-4" strokeWidth={2.75} /> : n}
      </span>
      <div className="min-w-0 flex-1 pt-1 text-body">
        <p className="font-medium">
          {title}
          {done && <span className="sr-only">, done</span>}
        </p>
        <div className="mt-0.5 text-label text-ink-muted">{children}</div>
      </div>
    </li>
  );
}

/** The recovery codes, shown this once, to copy or save before going on. */
function RecoveryCodes({ done }: { done: EnrolmentDone }) {
  const navigate = useNavigate();
  const location = useLocation();
  const [saved, setSaved] = useState(false);
  const [copied, copy] = useCopy();
  const [downloaded, flashDownloaded] = useFlash();
  const text = [
    "Nigraan recovery codes",
    `Account: ${done.session.user.email}`,
    "Each code signs you in once if your phone is lost.",
    "",
    ...done.recovery_codes,
  ].join("\n");

  useEffect(() => {
    if (saved) return;
    // Until they are marked saved, leaving asks first: they are not shown again.
    const stay = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", stay);
    return () => window.removeEventListener("beforeunload", stay);
  }, [saved]);

  const download = () => {
    const url = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "nigraan-recovery-codes.txt";
    a.click();
    URL.revokeObjectURL(url);
    flashDownloaded();
  };

  return (
    <SignInLayout wide above={<SetupProgress at={2} />}>
      <h1 className="text-headline">Keep your recovery codes</h1>
      <p className="mt-2 text-body text-ink-muted">
        The authenticator is on. If your phone is lost, each code signs you in once.
      </p>

      <div className="mt-4 flex items-center gap-2.5 rounded-soft bg-sev-high/10 px-3 py-2.5 ring-[1.5px] ring-inset ring-sev-high/50">
        <span className="grid size-5 shrink-0 place-items-center rounded-full bg-sev-high/15">
          <TriangleAlert aria-hidden className="size-3.5 text-sev-high" strokeWidth={2.25} />
        </span>
        <p className="text-label text-ink">
          <span className="font-medium">Shown only once.</span> Save them before you continue.
        </p>
      </div>

      <ol
        aria-label="Recovery codes"
        className="mt-4 grid grid-flow-col grid-rows-5 gap-x-6 gap-y-2 rounded-soft border-[1.5px] border-dashed border-line-strong bg-panel px-5 py-4 font-data text-body text-ink [counter-reset:code]"
      >
        {done.recovery_codes.map((c) => (
          <li
            key={c}
            className="flex items-baseline gap-3 [counter-increment:code] before:w-5 before:text-right before:text-caption before:tabular-nums before:text-ink-muted before:content-[counter(code)]"
          >
            {c}
          </li>
        ))}
      </ol>

      <div className="mt-3 grid grid-cols-2 gap-2">
        <SaveAction
          icon={Copy}
          label={copied ? "Copied" : "Copy codes"}
          hint="As text, to paste"
          done={copied}
          onClick={() => copy(text)}
        />
        <SaveAction
          icon={Download}
          label={downloaded ? "Downloaded" : "Download"}
          hint="As a text file"
          done={downloaded}
          onClick={download}
        />
      </div>

      <label className="mt-5 flex w-fit cursor-pointer items-center gap-3 text-body">
        <span className="relative grid size-5 shrink-0 place-items-center">
          <input
            type="checkbox"
            checked={saved}
            onChange={(e) => setSaved(e.target.checked)}
            className="peer size-5 cursor-pointer appearance-none rounded-tight bg-raised ring-[1.5px] ring-inset ring-line-strong transition-colors checked:bg-ink checked:ring-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
          />
          <Check
            aria-hidden
            className="pointer-events-none absolute size-3.5 text-canvas opacity-0 peer-checked:opacity-100"
            strokeWidth={3}
          />
        </span>
        I have saved these codes
      </label>

      <Button
        variant="primary"
        className="group/submit mt-4 h-11 w-full"
        disabled={!saved}
        onClick={() => navigate(afterSignIn(done.session.user, location), { replace: true })}
      >
        Continue
        <ArrowRight
          aria-hidden
          className="size-4 transition-transform duration-150 group-hover/submit:translate-x-0.5"
        />
      </Button>
    </SignInLayout>
  );
}

/**
 * One way to keep the codes: a tile with its icon on a round badge, which
 * fills in on hover and turns to a tick for two seconds once done.
 */
function SaveAction({
  icon: Icon,
  label,
  hint,
  done,
  onClick,
}: {
  icon: LucideIcon;
  label: string;
  hint: string;
  done: boolean;
  onClick: () => void;
}) {
  const hintId = useId();
  return (
    <button
      type="button"
      onClick={onClick}
      aria-describedby={hintId}
      className="group/save flex items-center gap-3 rounded-soft bg-panel px-3 py-2.5 text-left ring-[1.5px] ring-inset ring-line-strong transition-colors hover:bg-canvas hover:ring-ink-muted focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
    >
      <span
        className={cx(
          "grid size-9 shrink-0 place-items-center rounded-full transition-colors",
          done
            ? "bg-action text-on-action"
            : "bg-action/15 text-ink group-hover/save:bg-action group-hover/save:text-on-action",
        )}
      >
        {done ? (
          <Check aria-hidden className="size-4" strokeWidth={2.5} />
        ) : (
          <Icon aria-hidden className="size-4" />
        )}
      </span>
      <span className="min-w-0">
        <span aria-live="polite" className="block text-label font-medium text-ink">
          {label}
        </span>
        <span id={hintId} className="block truncate text-caption text-ink-muted">
          {hint}
        </span>
      </span>
    </button>
  );
}
