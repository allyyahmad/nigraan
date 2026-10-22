import { Check, Circle, TriangleAlert } from "lucide-react";

import { cx } from "@/design-system";

import { MAX_BYTES, MIN_CHARACTERS, checkRules } from "./passwordCheck";

/** The rules beside a password field, met or not, in words as well as marks. */
export function PasswordRules({ password, id }: { password: string; id?: string }) {
  const { longEnough, notTooLong } = checkRules(password);
  return (
    <ul id={id} className="space-y-1 text-caption">
      <Rule met={longEnough}>At least {MIN_CHARACTERS} characters</Rule>
      {!notTooLong && (
        <li className="flex items-center gap-1.5 text-sev-high">
          <TriangleAlert aria-hidden className="size-3.5 shrink-0" />
          Too long: at most {MAX_BYTES} bytes
        </li>
      )}
      <li className="flex items-center gap-1.5 text-ink-muted">
        <Circle aria-hidden className="size-3.5 shrink-0" />
        Not on the list of well-known passwords, like password1234 (checked when you save)
      </li>
    </ul>
  );
}

function Rule({ met, children }: { met: boolean; children: React.ReactNode }) {
  return (
    <li className={cx("flex items-center gap-1.5", met ? "text-ink" : "text-ink-muted")}>
      {met ? (
        <Check aria-hidden className="size-3.5 shrink-0 text-cam-healthy" />
      ) : (
        <Circle aria-hidden className="size-3.5 shrink-0" />
      )}
      {children}
      <span className="sr-only">{met ? ", met" : ", not yet met"}</span>
    </li>
  );
}
