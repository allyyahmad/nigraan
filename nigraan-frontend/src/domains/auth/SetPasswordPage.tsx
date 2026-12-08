import { CircleCheck, LinkIcon, LoaderCircle, Smartphone } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";

import { useDocumentTitle } from "@/app/useDocumentTitle";
import { Button, FIELD, Field } from "@/design-system";
import type { LinkInfo, PasswordFromLinkDone } from "@/types";

import { FORGOT_PASSWORD } from "./afterSignIn";
import { useCheckLinkMutation, usePasswordFromLinkMutation } from "./api";
import { PasswordRules } from "./PasswordRules";
import { meetsRules } from "./passwordCheck";
import { ProblemLine } from "./ProblemLine";
import { SignInLayout } from "./SignInLayout";
import { linkToken } from "./linkToken";

/**
 * The page an emailed link opens: an invitation, or a password reset.
 *
 * The token is after the `#` in the link, so it never reaches a server log, a
 * proxy or another site's `Referer`; the page reads it, takes it out of the
 * address bar so it is not left in the history, and asks the server whose it
 * is. A link that has expired, was used, or was replaced by a newer one says
 * so and offers a new one.
 *
 * Choosing the password ends every session the account had, and the person
 * then signs in with it: an administrator or security command still gives
 * their authenticator code then. A field guard is sent to the guard app,
 * since this console does not take them.
 */

type Stage =
  | { kind: "checking" }
  | { kind: "gone"; reason: string }
  | { kind: "ready"; info: LinkInfo }
  | { kind: "done"; result: PasswordFromLinkDone };

const GONE = "This link has expired, was already used, or a newer one was sent.";

function refusalOf(err: unknown): { gone: boolean; text: string } {
  const e = err as { status?: unknown; data?: { detail?: unknown } } | undefined;
  if (e?.status === 410) return { gone: true, text: GONE };
  if (e?.status === 429)
    return { gone: false, text: "Too many attempts from this address. Wait a minute and try again." };
  if (typeof e?.data?.detail === "string") return { gone: false, text: e.data.detail };
  return { gone: false, text: "The server did not answer. Check the connection and try again." };
}

export default function SetPasswordPage() {
  const navigate = useNavigate();
  const [token] = useState(() => linkToken(window.location.hash));
  const [stage, setStage] = useState<Stage>(() =>
    token ? { kind: "checking" } : { kind: "gone", reason: GONE },
  );
  const [check] = useCheckLinkMutation();
  const [save, { isLoading }] = usePasswordFromLinkMutation();
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [mismatch, setMismatch] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const asked = useRef(false);

  useDocumentTitle(
    stage.kind === "ready" && stage.info.purpose === "INVITE" ? "Welcome" : "Choose a password",
  );

  useEffect(() => {
    // Out of the address bar and the history, now that it is in memory.
    if (window.location.hash) window.history.replaceState(window.history.state, "", window.location.pathname);
    if (!token || asked.current) return;
    asked.current = true;
    check({ token })
      .unwrap()
      .then((info) => setStage({ kind: "ready", info }))
      .catch((err: unknown) => setStage({ kind: "gone", reason: refusalOf(err).text }));
  }, [check, token]);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setProblem(null);
    if (next !== again) {
      setMismatch(true);
      return;
    }
    setMismatch(false);
    try {
      const result = await save({ token, new_password: next }).unwrap();
      setStage({ kind: "done", result });
    } catch (err) {
      const refusal = refusalOf(err);
      if (refusal.gone) {
        setStage({ kind: "gone", reason: refusal.text });
        return;
      }
      setProblem(refusal.text);
      setAttempt((n) => n + 1);
    }
  };

  if (stage.kind === "checking") {
    return (
      <SignInLayout>
        <p role="status" className="flex items-center gap-2 text-body text-ink-muted">
          <LoaderCircle aria-hidden className="size-4 animate-spin [animation-duration:1.2s]" />
          Checking your link
        </p>
      </SignInLayout>
    );
  }

  if (stage.kind === "gone") {
    return (
      <SignInLayout
        footer={
          <Link
            to="/login"
            className="font-medium text-ink underline-offset-2 hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
          >
            Back to sign in
          </Link>
        }
      >
        <div className="flex items-start gap-3">
          <span className="grid size-10 shrink-0 place-items-center rounded-full bg-sev-high/15">
            <LinkIcon aria-hidden className="size-5 text-sev-high" />
          </span>
          <div>
            <h1 className="text-headline">This link no longer works</h1>
            <p className="mt-2 text-body text-ink-muted">{stage.reason}</p>
          </div>
        </div>
        <p className="mt-6 text-label text-ink-muted">
          A reset link works once, for 30 minutes. An invitation works for 3 days; after that, ask your
          administrator to send it again.
        </p>
        <Button variant="primary" className="mt-6 h-11 w-full" onClick={() => navigate(FORGOT_PASSWORD)}>
          Email me a new link
        </Button>
      </SignInLayout>
    );
  }

  if (stage.kind === "done") {
    const guard = stage.result.role === "FIELD_GUARD";
    return (
      <SignInLayout>
        <div className="flex items-start gap-3">
          <span className="grid size-10 shrink-0 place-items-center rounded-full bg-cam-healthy/15">
            <CircleCheck aria-hidden className="size-5 text-cam-healthy" />
          </span>
          <div>
            <h1 className="text-headline">Your password is set</h1>
            <p role="status" className="mt-2 text-body text-ink-muted">
              {stage.result.purpose === "RESET"
                ? "Every session on your account was signed out. Sign in with your new password."
                : "Sign in with your email and the password you just chose."}
            </p>
          </div>
        </div>
        {guard ? (
          <p className="mt-6 flex gap-2 rounded-soft bg-canvas px-3 py-2.5 text-label ring-1 ring-inset ring-line">
            <Smartphone aria-hidden className="mt-0.5 size-4 shrink-0 text-ink-muted" />
            Field guards sign in on the Nigraan guard app, not in this console.
          </p>
        ) : (
          <Button
            variant="primary"
            className="mt-6 h-11 w-full"
            onClick={() => navigate("/login", { replace: true, state: { email: stage.result.email } })}
          >
            Sign in
          </Button>
        )}
      </SignInLayout>
    );
  }

  const { info } = stage;
  const invited = info.purpose === "INVITE";
  const firstName = info.full_name.split(" ")[0] || info.full_name;
  return (
    <SignInLayout>
      <h1 className="text-headline">{invited ? `Welcome, ${firstName}` : "Choose a new password"}</h1>
      <p className="mt-1 text-body text-ink-muted">
        {invited
          ? `Choose the password for ${info.email}. Nobody else will know it.`
          : `For ${info.email}. Choosing it signs your account out everywhere else.`}
      </p>

      <form onSubmit={onSubmit} className="mt-7 space-y-4" noValidate>
        {/* For the browser's password manager: the account this password is for. */}
        <input type="email" autoComplete="username" value={info.email} readOnly hidden />
        <Field id="next" label="New password" hint={<PasswordRules password={next} />}>
          <input
            id="next"
            type="password"
            autoComplete="new-password"
            autoFocus
            required
            aria-describedby="next-hint"
            value={next}
            onChange={(e) => setNext(e.target.value)}
            className={FIELD}
          />
        </Field>
        <Field
          id="again"
          label="New password again"
          error={mismatch ? "The two passwords are different." : null}
        >
          <input
            id="again"
            type="password"
            autoComplete="new-password"
            required
            value={again}
            onChange={(e) => setAgain(e.target.value)}
            className={FIELD}
          />
        </Field>

        {problem && (
          <ProblemLine id="set-problem" attempt={attempt}>
            {problem}
          </ProblemLine>
        )}

        <Button
          type="submit"
          variant="primary"
          className="h-11 w-full"
          disabled={isLoading || !meetsRules(next) || !again}
        >
          {isLoading ? "Saving…" : "Save password"}
        </Button>
      </form>
    </SignInLayout>
  );
}
