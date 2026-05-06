import type { Alert, AlertPriority, CrimeType } from "@/data/mock";

export const formatRelative = (iso: string) => {
  const diff = Math.floor((Date.now() - new Date(iso).getTime()) / 1000);
  if (diff < 60) return `${diff}s ago`;
  if (diff < 3600) return `${Math.floor(diff / 60)} min ago`;
  return `${Math.floor(diff / 3600)}h ago`;
};

export const formatTime = (iso: string) =>
  new Date(iso).toLocaleTimeString("en-GB", { hour12: false });

export const crimeLabel = (c: CrimeType) =>
  c.replace(/_/g, " ");

export const priorityForConfidence = (conf: number): AlertPriority => {
  if (conf >= 0.95) return "CRITICAL";
  if (conf >= 0.9) return "HIGH";
  if (conf >= 0.6) return "MEDIUM";
  return "LOW";
};

export const sortAlerts = (alerts: Alert[]) => {
  const order: Record<AlertPriority, number> = { CRITICAL: 0, HIGH: 1, MEDIUM: 2, LOW: 3 };
  return [...alerts].sort((a, b) => {
    if (order[a.priority] !== order[b.priority]) return order[a.priority] - order[b.priority];
    return new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime();
  });
};
