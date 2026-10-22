import { Check, Copy, Download, TriangleAlert } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";

import { Button, FIELD, Field, StateBlock } from "@/design-system";
import { refusal } from "@/store/refusal";
import type { EnrolmentDone, EnrolmentStart } from "@/types";
import { useConfirmEnrolmentMutation, useStartEnrolmentMutation } from "./api";
import { afterSignIn, type SignInState } from "./afterSignIn";
import { QrCode } from "./QrCode";
import { SignInLayout } from "./SignInLayout";

/**
 * Setting up the authenticator (F2, scene 3; FR-M01-12), at the first sign-in
 * of an administrator or security command account. Three steps on one page:
 * scan the QR code (or type the key), give the first code it shows, and keep
 * the recovery codes, which are shown this once. Nothing is kept on the
 * account until the first code proves the phone has the secret, so leaving
 * halfway only means setting it up again next time.
 */
export default function AuthenticatorSetupPage() {
  const location = useLocation();
  const name = (location.state as SignInState | null)?.name;
  const [start, starting] = useStartEnrolmentMutation();
  const [secret, setSecret] = useState<EnrolmentStart | null>(null);
  const [expired, setExpired] = useState(false);
  const [done, setDone] = useState<EnrolmentDone | null>(null);
  const asked = useRef(false);

  useEffect(() => {
    // Once: a second request would replace the secret the first one showed.
    if (asked.current) return;
    asked.current = true;
    start()
      .unwrap()
      .then(setSecret)
      .catch(() => setExpired(true));
  }, [start]);

  if (expired) {
    return (
      <SignInLayout>
        <h1 className="text-headline">Set up your authenticator</h1>
        <div
          role="alert"
          className="mt-8 rounded-soft bg-panel px-3 py-3 text-body ring-1 ring-inset ring-line"
        >
          Sign-in took too long, so it has been cancelled.{" "}
          <Link to="/login" className="font-medium underline underline-offset-2">
            Sign in again
          </Link>
        </div>
      </SignInLayout>
    );
  }

  if (done) return <RecoveryCodes done={done} />;

  return (
    <SignInLayout>
      <h1 className="text-headline">Set up your authenticator</h1>
      <p className="mt-1 text-body text-ink-muted">
        {name ? `${name}, your` : "Your"} account can change how the estate is watched, so signing in needs a
        code from your phone as well as your password.
      </p>
      {!secret || starting.isLoading ? (
        <div className="mt-10">
          <StateBlock state="loading" title="Preparing your authenticator key" />
        </div>
      ) : (
        <Steps secret={secret} onDone={setDone} onExpired={() => setExpired(true)} />
      )}
    </SignInLayout>
  );
}

function Steps({
  secret,
  onDone,
  onExpired,
}: {
  secret: EnrolmentStart;
  onDone: (done: EnrolmentDone) => void;
  onExpired: () => void;
}) {
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [confirm, confirming] = useConfirmEnrolmentMutation();
  const grouped = secret.secret.match(/.{1,4}/g)?.join(" ") ?? secret.secret;

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      onDone(await confirm({ code }).unwrap());
    } catch (err) {
      const text = refusal(err, "The code could not be checked. Try again.");
      if (text === "Sign in again") onExpired();
      else setError(text);
      setCode("");
    }
  };

  return (
    <ol className="mt-8 space-y-6">
      <Step n={1} title="Install an authenticator app">
        Google Authenticator, Microsoft Authenticator or any app that shows six-digit codes. It works without
        the internet.
      </Step>
      <Step n={2} title="Add Nigraan to it">
        <div className="mt-3 flex flex-wrap items-start gap-5">
          <QrCode value={secret.otpauth_uri} label="QR code for your authenticator app" size={168} />
          <div className="min-w-[180px] flex-1 space-y-1.5">
            <p>Scan the code with the app, or type this key:</p>
            <p className="font-data text-body" aria-label="Authenticator key">
              {grouped}
            </p>
            <p className="text-caption text-ink-muted">Account: {secret.account}</p>
          </div>
        </div>
      </Step>
      <Step n={3} title="Type the code it shows">
        <form onSubmit={onSubmit} className="mt-3 space-y-3" noValidate>
          <Field id="code" label="Six-digit code">
            <input
              id="code"
              autoComplete="one-time-code"
              inputMode="numeric"
              maxLength={6}
              placeholder="123456"
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
              className={`${FIELD} font-data text-body-lg tracking-[0.2em]`}
            />
          </Field>
          {error && (
            <div
              role="alert"
              className="flex gap-2 rounded-soft bg-sev-high/10 px-3 py-2 text-label ring-1 ring-inset ring-sev-high/40"
            >
              <TriangleAlert aria-hidden className="mt-0.5 size-4 shrink-0 text-sev-high" />
              <span>{error}</span>
            </div>
          )}
          <Button
            type="submit"
            variant="primary"
            className="w-full"
            disabled={confirming.isLoading || code.length !== 6}
          >
            {confirming.isLoading ? "Checking…" : "Turn on the authenticator"}
          </Button>
        </form>
      </Step>
    </ol>
  );
}

function Step({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  return (
    <li className="flex gap-4">
      <span
        aria-hidden
        className="grid size-7 shrink-0 place-items-center rounded-full font-data text-label ring-1 ring-inset ring-line-strong"
      >
        {n}
      </span>
      <div className="min-w-0 flex-1 text-body">
        <p className="font-medium">{title}</p>
        <div className="text-ink-muted">{children}</div>
      </div>
    </li>
  );
}

/** The recovery codes, shown this once, to copy or save before going on. */
function RecoveryCodes({ done }: { done: EnrolmentDone }) {
  const navigate = useNavigate();
  const location = useLocation();
  const [saved, setSaved] = useState(false);
  const [copied, setCopied] = useState(false);
  const text = [
    "Nigraan recovery codes",
    `Account: ${done.session.user.email}`,
    "Each code signs you in once if your phone is lost.",
    "",
    ...done.recovery_codes,
  ].join("\n");

  const download = () => {
    const url = URL.createObjectURL(new Blob([text], { type: "text/plain" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = "nigraan-recovery-codes.txt";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <SignInLayout>
      <h1 className="text-headline">Keep your recovery codes</h1>
      <p className="mt-1 text-body text-ink-muted">
        The authenticator is on. If your phone is ever lost, each of these codes signs you in once. They are
        shown only now, so save them somewhere safe away from your phone.
      </p>
      <ul
        aria-label="Recovery codes"
        className="mt-6 grid grid-cols-2 gap-x-6 gap-y-2 rounded-soft bg-panel px-4 py-4 font-data text-body ring-1 ring-inset ring-line"
      >
        {done.recovery_codes.map((c) => (
          <li key={c}>{c}</li>
        ))}
      </ul>
      <div className="mt-3 flex gap-2">
        <Button
          size="sm"
          icon={copied ? <Check aria-hidden className="size-4" /> : <Copy aria-hidden className="size-4" />}
          onClick={() => void navigator.clipboard?.writeText(text).then(() => setCopied(true))}
        >
          {copied ? "Copied" : "Copy"}
        </Button>
        <Button size="sm" icon={<Download aria-hidden className="size-4" />} onClick={download}>
          Download
        </Button>
      </div>
      <label className="mt-6 flex items-center gap-2 text-body">
        <input
          type="checkbox"
          checked={saved}
          onChange={(e) => setSaved(e.target.checked)}
          className="size-4 accent-ink"
        />
        I have saved these codes
      </label>
      <Button
        variant="primary"
        className="mt-4 w-full"
        disabled={!saved}
        onClick={() => navigate(afterSignIn(done.session.user, location), { replace: true })}
      >
        Continue
      </Button>
    </SignInLayout>
  );
}
