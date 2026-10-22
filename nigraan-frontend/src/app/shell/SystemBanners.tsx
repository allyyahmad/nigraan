import { Banner, CLASS_LABEL, cx } from "@/design-system";
import { useCamerasQuery } from "@/domains/cameras/api";
import { useIncidentsQuery } from "@/domains/incidents/api";
import { useSystemStatusQuery } from "@/domains/system/api";
import { useAppSelector } from "@/store";
import type { Incident } from "@/types";

import { INCIDENT_ROLES, PAGE, type Screen } from "./screens";

/**
 * The banners that persist on every screen while their condition holds, and
 * cannot be dismissed: each is a fact about the estate, and hiding a fact does
 * not change it.
 *
 * - **The internet link is down** (FR-M07-11, NFR-PART-3), from B12's probe.
 *   Every role sees it; the guard app shows its own.
 * - **Notifications failed** (FR-M06-11, NFR-REL-4): incidents whose push and
 *   SMS both failed after their retries, so the assigned guard may not know.
 * - **No guard to dispatch** (FR-M06-04b): verified incidents with nobody on
 *   duty to send.
 *
 * The incident banners count every open incident with the flag (B13), not the
 * ones on the latest page, and only for the roles allowed to list incidents.
 *
 * On a `page` screen they sit in the page's column, so they line up with what
 * they are above; on a `wall` screen they span the window.
 */

const PKT: Intl.DateTimeFormatOptions = {
  timeZone: "Asia/Karachi",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
};

function time(iso: string | null | undefined): string {
  return iso ? new Date(iso).toLocaleTimeString("en-GB", PKT) : "";
}

/** " Robbery at Main gate exit, 03:06; Intrusion at North wall west, 03:12." or nothing. */
function examples(items: Incident[] | undefined, cameras: Map<string, string>): string {
  const named = (items ?? [])
    .slice(0, 3)
    .map(
      (i) =>
        `${CLASS_LABEL[i.crime_class]} at ${cameras.get(i.camera_id) ?? "an unknown camera"}, ${time(i.detection_time)}`,
    );
  return named.length ? ` ${named.join("; ")}.` : "";
}

function plural(n: number, one: string, many: string): string {
  return n === 1 ? one : many;
}

export function SystemBanners({ layout = "wall" }: { layout?: Screen["layout"] }) {
  const role = useAppSelector((s) => s.auth.user?.role);
  const seesIncidents = role ? INCIDENT_ROLES.has(role) : false;
  const { data: status } = useSystemStatusQuery();
  const failed = useIncidentsQuery(
    { notification_failed: true, open: true, page_size: 3 },
    { skip: !seesIncidents },
  ).data;
  const stranded = useIncidentsQuery(
    { unassignable: true, open: true, page_size: 3 },
    { skip: !seesIncidents },
  ).data;

  const cameraRows = useCamerasQuery(undefined, { skip: !seesIncidents }).data;
  const cameras = new Map((cameraRows ?? []).map((c) => [c.camera_id, c.name]));

  const down = status?.uplink.state === "down";
  if (!down && !failed?.total && !stranded?.total) return null;

  return (
    <section
      aria-label="System alerts"
      className={cx("shrink-0", layout === "page" ? cx(PAGE, "space-y-2 pt-4") : "space-y-px")}
    >
      {down && (
        <Banner kind="partition" title="Internet link down. Running on the local network.">
          Detection, the consoles and on-site dispatch continue. Remote notifications are queued and replay
          when the link returns.{status?.uplink.since ? ` Down since ${time(status.uplink.since)}.` : ""}
        </Banner>
      )}
      {failed && failed.total > 0 && (
        <Banner
          kind="notification-failed"
          title={`Notifications failed for ${failed.total} ${plural(failed.total, "incident", "incidents")}`}
        >
          Push and SMS both failed after their retries, so the guard may not know.
          {examples(failed.items, cameras)}
        </Banner>
      )}
      {stranded && stranded.total > 0 && (
        <Banner
          kind="unassignable"
          title={`No on-duty guard to dispatch for ${stranded.total} ${plural(stranded.total, "incident", "incidents")}`}
        >
          Put a guard on duty or assign one from the command map.{examples(stranded.items, cameras)}
        </Banner>
      )}
    </section>
  );
}
