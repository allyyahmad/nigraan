import { CLASS_LABEL } from "@/design-system";
import type { Incident } from "@/types";

const PKT: Intl.DateTimeFormatOptions = {
  timeZone: "Asia/Karachi",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
};

export function time(iso: string | null | undefined): string {
  return iso ? new Date(iso).toLocaleTimeString("en-GB", PKT) : "";
}

/**
 * " Robbery at Main gate exit, 03:06; Fighting at Rear service lane, 3 since
 * 05:32." or nothing. Repeats of one class at one camera are one entry with a
 * count (decided in F4): the no-guard banner once read "Fighting at Rear
 * service lane" three times, which named one problem and hid the others.
 */
export function examples(items: Incident[] | undefined, cameras: Map<string, string>): string {
  const groups = new Map<string, Incident[]>();
  for (const i of items ?? []) {
    const key = `${i.crime_class}|${i.camera_id}`;
    groups.set(key, [...(groups.get(key) ?? []), i]);
  }
  const named = [...groups.values()].slice(0, 3).map((group) => {
    const first = group[0];
    const what = `${CLASS_LABEL[first.crime_class]} at ${cameras.get(first.camera_id) ?? "an unknown camera"}`;
    if (group.length === 1) return `${what}, ${time(first.detection_time)}`;
    const earliest = group.reduce((a, b) => (a.detection_time < b.detection_time ? a : b));
    return `${what}, ${group.length} since ${time(earliest.detection_time)}`;
  });
  return named.length ? ` ${named.join("; ")}.` : "";
}
