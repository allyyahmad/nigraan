import { motion, useReducedMotion } from "framer-motion";
import { CircleAlert, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

/**
 * What went wrong at a sign-in step, in one line: an amber box, its icon on a
 * small round badge. Keyed by the attempt, it slides in again each time, so a
 * second refusal visibly answers rather than leaving the page looking
 * unchanged. Shared by the password and code steps so both refuse alike.
 */
export function ProblemLine({
  id,
  attempt,
  icon: Icon = CircleAlert,
  children,
  detail,
}: {
  id?: string;
  attempt: number;
  icon?: LucideIcon;
  children: ReactNode;
  /** A second, smaller line, for something the person should weigh. */
  detail?: ReactNode;
}) {
  const still = useReducedMotion();
  return (
    <motion.div
      key={attempt}
      role="alert"
      id={id}
      initial={still ? false : { opacity: 0, y: -4 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.18, ease: "easeOut" }}
      className="flex items-start gap-2.5 rounded-soft bg-sev-high/10 px-3 py-2.5 ring-[1.5px] ring-inset ring-sev-high/50"
    >
      <span className="grid size-5 shrink-0 place-items-center rounded-full bg-sev-high/15">
        <Icon aria-hidden className="size-3.5 text-sev-high" strokeWidth={2.25} />
      </span>
      <div className="min-w-0 pt-px">
        <p className="text-label font-medium text-ink">{children}</p>
        {detail && <p className="mt-0.5 text-caption font-medium text-ink">{detail}</p>}
      </div>
    </motion.div>
  );
}
