/**
 * How incident facts are worded in the console. Kept out of the component
 * files so they can be shared and tested without breaking fast refresh.
 */

import { BellOff, Crosshair, History, Link2, UserX, type LucideIcon } from "lucide-react";

import type { components } from "@/types/api";

export type Incident = components["schemas"]["IncidentOut"];

export const CLASS_LABEL: Record<Incident["crime_class"], string> = {
  Fighting: "Fighting",
  Assault: "Assault",
  Robbery: "Robbery",
  Shooting: "Shooting",
  Intrusion: "Intrusion",
  UNCLASSIFIED: "Unclassified anomaly",
  CAMERA_OFFLINE: "Camera offline",
};

/**
 * What an incident is, in words: its class, or "Panic button" for a guard's
 * panic, which names no crime. As "Unclassified anomaly" the console called a
 * guard pressing for help a vague movement the model could not place, while
 * the guard's phone and the source line both said "Panic button".
 */
export function incidentName(i: Pick<Incident, "crime_class" | "source">): string {
  if (i.source === "PANIC" && i.crime_class === "UNCLASSIFIED") return "Panic button";
  return CLASS_LABEL[i.crime_class];
}

/**
 * What produced the incident, in words — and the confidence only when a model
 * produced it. Zone rules, panic presses and camera-loss events all carry
 * `confidence = 0.0` because no model ran; printing "0 %" beside them would
 * read as a detection the system doubted.
 */
export function sourceLabel(incident: Incident): string {
  switch (incident.source) {
    case "MODEL":
      return `${Math.round(incident.confidence * 100)}%`;
    case "ZONE_RULE":
      return "Zone rule";
    case "PANIC":
      return "Panic button";
    case "SYSTEM":
      return "System";
  }
}

export interface IncidentFlag {
  icon: LucideIcon;
  label: string;
  applies: (incident: Incident) => boolean;
}

/**
 * The flags a queue row can carry, in display order. Each is an icon *with a
 * name*: the name is the hover title and the screen-reader label, and the
 * specimen's legend is rendered from this same table, so the legend cannot
 * drift from what the queue shows.
 */
export const INCIDENT_FLAGS: readonly IncidentFlag[] = [
  {
    icon: Link2,
    label: "Corroborated: zone rule and model",
    applies: (i) => {
      const sources = i.contributing_sources ?? [];
      return sources.includes("ZONE_RULE") && sources.includes("MODEL");
    },
  },
  { icon: Crosshair, label: "Weapon detected", applies: (i) => i.weapon_signal },
  { icon: History, label: "Stale: detected while the link was down", applies: (i) => i.is_stale },
  { icon: UserX, label: "No on-duty guard to dispatch", applies: (i) => i.unassignable },
  { icon: BellOff, label: "Notification failed", applies: (i) => i.notification_failed },
];

export function elapsed(from: string, now: Date): string {
  const s = Math.max(0, Math.floor((now.getTime() - new Date(from).getTime()) / 1000));
  if (s < 60) return `${s}s`;
  if (s < 3600) return `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, "0")}s`;
  // Past two days, hours stop being readable ("470h 50m"): days and hours instead.
  if (s >= 48 * 3600)
    return `${Math.floor(s / 86400)}d ${String(Math.floor((s % 86400) / 3600)).padStart(2, "0")}h`;
  return `${Math.floor(s / 3600)}h ${String(Math.floor((s % 3600) / 60)).padStart(2, "0")}m`;
}
