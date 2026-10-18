import { useCamerasQuery } from "@/domains/cameras/api";
import { useSystemStatusQuery } from "@/domains/system/api";

import { useAccountsQuery } from "./api";

/**
 * What needs the administrator, per screen (FR-M13-16): drawn as counts on the
 * administration tabs, and their total on the header's Admin tab so it is seen
 * from the consoles too. Accounts: locked, or paused after wrong passwords.
 * Cameras: offline. System: the internet link down, a state rather than a
 * count, and outside the total since every screen's banner already says it.
 * Read every 30 s, so a lock made in another session shows without a reload.
 */
export interface AdminAttention {
  accounts: number;
  cameras: number;
  uplinkDown: boolean;
  total: number;
}

export function useAdminAttention(enabled = true): AdminAttention {
  const live = { skip: !enabled, pollingInterval: 30_000 };
  const { data: accounts } = useAccountsQuery(undefined, live);
  const { data: cameras } = useCamerasQuery(undefined, live);
  const { data: status } = useSystemStatusQuery(undefined, { skip: !enabled });

  const accountCount = (accounts ?? []).filter(
    (a) => a.is_active && (a.locked_by_admin || a.paused_until),
  ).length;
  const cameraCount = (cameras ?? []).filter((c) => c.status === "OFFLINE").length;
  return {
    accounts: accountCount,
    cameras: cameraCount,
    uplinkDown: status?.uplink?.state === "down",
    total: accountCount + cameraCount,
  };
}

/** The words a tab's count stands for, for its accessible name. */
export function attentionLabel(count: number, one: string, many = `${one}s`): string {
  return count === 0 ? "" : `, ${count} ${count === 1 ? one : many} need${count === 1 ? "s" : ""} attention`;
}
