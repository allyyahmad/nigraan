import { useEffect, useState } from "react";

/**
 * Time as the estate keeps it. Every screen shows Pakistan time whatever zone
 * the machine is set to: a guard-room PC on UTC, or a laptop that travelled,
 * would otherwise put a different clock beside each incident.
 */

const ZONE = "Asia/Karachi";

/** 24-hour time in Pakistan, as `03:14:22`. */
export function pakistanTime(at: Date): string {
  return at.toLocaleTimeString("en-GB", { timeZone: ZONE, hour12: false });
}

/** The date in Pakistan, as `Wednesday, 21 October 2026`. */
export function pakistanDate(at: Date): string {
  return at.toLocaleDateString("en-GB", {
    timeZone: ZONE,
    weekday: "long",
    day: "numeric",
    month: "long",
    year: "numeric",
  });
}

/** The date in Pakistan as `2026-10-21`, for a date field and the server. */
export function pakistanIsoDate(at: Date): string {
  return at.toLocaleDateString("en-CA", { timeZone: ZONE });
}

/** Date and time in Pakistan, as `21 Oct 2026, 23:57`, for a record of when something happened. */
export function pakistanDateTime(at: Date): string {
  return at.toLocaleString("en-GB", {
    timeZone: ZONE,
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });
}

/** The current time, re-rendered once a second. */
export function useNow(): Date {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  return now;
}
