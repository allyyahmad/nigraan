import { ArrowLeft, LoaderCircle, Mail, MailCheck } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useLocation } from "react-router-dom";

import { useDocumentTitle } from "@/app/useDocumentTitle";
import { Button, FIELD, cx } from "@/design-system";

import { useForgotPasswordMutation } from "./api";
import { ProblemLine } from "./ProblemLine";
import { SignInLayout } from "./SignInLayout";

/**
 * Asking for a link to choose a new password, by email.
 *
 * The server answers the same words whether or not an account uses the
 * address, so this page cannot be used to find out who has one, and it shows
 * the same thing for both. The link works once, for thirty minutes; the page
 * says so, and that a spam folder is worth checking. The address typed on the
 * sign-in page comes along, so nobody types it twice.
 */

const FIELD_LOOK = cx(FIELD, "h-11 pl-10 ring-[1.5px] transition-colors focus:bg-canvas");

function problemOf(err: unknown): string {
  const status = (err as { status?: unknown } | undefined)?.status;
  if (status === 429) return "Too many attempts from this address. Wait a minute and try again.";
  if (status === 422) return "That does not look like an email address.";
  return "The server did not answer. Check the connection and try again.";
}

export default function ForgotPasswordPage() {
  const location = useLocation();
  const [email, setEmail] = useState(() => (location.state as { email?: string } | null)?.email ?? "");
  const [sent, setSent] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [ask, { isLoading }] = useForgotPasswordMutation();
  const emailRef = useRef<HTMLInputElement>(null);

  useDocumentTitle("Reset your password");
  useEffect(() => emailRef.current?.focus(), []);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setProblem(null);
    try {
      const answer = await ask({ email: email.trim() }).unwrap();
      setSent(answer.detail);
    } catch (err) {
      setProblem(problemOf(err));
      setAttempt((n) => n + 1);
    }
  };

  const back = (
    <Link
      to="/login"
      state={{ email: email.trim() }}
      className="inline-flex items-center gap-1.5 font-medium text-ink underline-offset-2 hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
    >
      <ArrowLeft aria-hidden className="size-4" />
      Back to sign in
    </Link>
  );

  if (sent) {
    return (
      <SignInLayout footer={back}>
        <div className="flex items-start gap-3">
          <span className="grid size-10 shrink-0 place-items-center rounded-full bg-cam-healthy/15">
            <MailCheck aria-hidden className="size-5 text-cam-healthy" />
          </span>
          <div>
            <h1 className="text-headline">Check your inbox</h1>
            <p role="status" className="mt-2 text-body text-ink-muted">
              {sent}
            </p>
          </div>
        </div>
        <ul className="mt-6 space-y-2 text-label text-ink-muted">
          <li>The link works once, for 30 minutes.</li>
          <li>Nothing arrived? Wait a minute, then ask again, or ask your administrator.</li>
        </ul>
        <Button className="mt-6 h-11 w-full" onClick={() => setSent(null)}>
          Use a different address
        </Button>
      </SignInLayout>
    );
  }

  return (
    <SignInLayout footer={back}>
      <h1 className="text-headline">Reset your password</h1>
      <p className="mt-1 text-body text-ink-muted">
        Enter the email address of your account, and we will email you a link to choose a new password.
      </p>

      <form onSubmit={onSubmit} className="mt-7 space-y-4">
        <div className="space-y-1.5">
          <label htmlFor="email" className="block text-label font-medium">
            Email
          </label>
          <div className="relative">
            <Mail
              aria-hidden
              className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-ink-muted"
            />
            <input
              ref={emailRef}
              id="email"
              type="email"
              autoComplete="username"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className={FIELD_LOOK}
            />
          </div>
        </div>

        {problem && (
          <ProblemLine id="forgot-problem" attempt={attempt}>
            {problem}
          </ProblemLine>
        )}

        <Button type="submit" variant="primary" className="h-11 w-full" disabled={isLoading || !email.trim()}>
          {isLoading ? (
            <>
              <LoaderCircle aria-hidden className="size-4 animate-spin [animation-duration:1.2s]" />
              Sending
            </>
          ) : (
            "Email me a link"
          )}
        </Button>
      </form>
    </SignInLayout>
  );
}
