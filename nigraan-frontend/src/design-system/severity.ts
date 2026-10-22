/**
 * What each incident priority looks like — and why it looks like that.
 *
 * Severity is carried three ways at once, so no single channel is load-bearing
 * (NFR-USA-6: never by colour alone):
 *
 * - **Shape.** Octagon, triangle, circle, info mark. Distinguishable in
 *   greyscale and by red-green colour-blind operators, for whom CRITICAL red
 *   and HIGH orange look alike.
 * - **Label.** The word is always printed.
 * - **Weight.** Salience is proportional to severity: CRITICAL is the only
 *   filled badge, HIGH and MEDIUM are tinted, LOW is an outline in neutral grey
 *   because it has not earned attention.
 */

import { CircleAlert, Info, OctagonAlert, TriangleAlert, type LucideIcon } from "lucide-react";

import type { components } from "@/types/api";

export type Priority = components["schemas"]["IncidentPriority"];

export interface SeverityMeta {
  label: string;
  icon: LucideIcon;
  /** Higher sorts first in the alert queue. */
  rank: number;
  /** Tailwind classes for the badge. Tokens only — no raw colours. */
  badge: string;
  /** For text and icons outside a badge. */
  text: string;
}

export const SEVERITY: Record<Priority, SeverityMeta> = {
  CRITICAL: {
    label: "Critical",
    icon: OctagonAlert,
    rank: 4,
    badge: "bg-sev-critical text-sev-on-critical font-semibold",
    text: "text-sev-critical",
  },
  HIGH: {
    label: "High",
    icon: TriangleAlert,
    rank: 3,
    badge: "bg-sev-high/10 text-sev-high ring-1 ring-inset ring-sev-high/40 font-medium",
    text: "text-sev-high",
  },
  MEDIUM: {
    label: "Medium",
    icon: CircleAlert,
    rank: 2,
    badge: "bg-sev-medium/10 text-sev-medium ring-1 ring-inset ring-sev-medium/40 font-medium",
    text: "text-sev-medium",
  },
  LOW: {
    label: "Low",
    icon: Info,
    rank: 1,
    badge: "text-sev-low ring-1 ring-inset ring-line-strong/60",
    text: "text-sev-low",
  },
};

export const PRIORITIES: Priority[] = ["CRITICAL", "HIGH", "MEDIUM", "LOW"];
