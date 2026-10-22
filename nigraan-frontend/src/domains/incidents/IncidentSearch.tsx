import { Search } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import { pakistanDateTime } from "@/app/time";
import { CLASS_LABEL, cx } from "@/design-system";
import type { Camera } from "@/types";

import { useIncidentsQuery } from "./api";

/**
 * Finding any incident (F5, scene 3; FR-M08-08, B7): by an id read out from its
 * start, a camera's name or area, or a class, searched by the server across
 * every incident, not the hundred the page has loaded. A radio call about last
 * week's robbery is usually about something long closed.
 */
export function IncidentSearch({ cameras }: { cameras: Map<string, Camera> }) {
  const navigate = useNavigate();
  const [text, setText] = useState("");
  const [term, setTerm] = useState("");
  const [active, setActive] = useState(0);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    const timer = setTimeout(() => setTerm(text.trim()), 300);
    return () => clearTimeout(timer);
  }, [text]);

  const found = useIncidentsQuery({ q: term, page_size: 8 }, { skip: term.length < 2 });
  const items = term.length >= 2 ? (found.data?.items ?? []) : [];
  const go = (id: string) => {
    setOpen(false);
    setText("");
    navigate(`/incidents/${id}`);
  };

  return (
    <div className="relative w-72">
      <Search
        aria-hidden
        className="pointer-events-none absolute left-2 top-1/2 size-4 -translate-y-1/2 text-ink-muted"
      />
      <input
        role="combobox"
        aria-expanded={open && items.length > 0}
        aria-controls="incident-search-results"
        aria-label="Search every incident"
        placeholder="Incident id, camera or class"
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setOpen(true);
          setActive(0);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 150)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") setActive((n) => Math.min(n + 1, items.length - 1));
          else if (e.key === "ArrowUp") setActive((n) => Math.max(n - 1, 0));
          else if (e.key === "Enter" && items[active]) go(items[active].incident_id);
          else if (e.key === "Escape") setOpen(false);
          else return;
          e.preventDefault();
        }}
        className="w-full rounded-soft bg-raised py-1.5 pl-8 pr-2 text-label ring-1 ring-inset ring-line-strong focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
      />
      {open && term.length >= 2 && (
        <div className="absolute right-0 z-[1000] mt-1 w-[26rem] rounded-soft bg-raised ring-1 ring-line-strong">
          <p className="border-b border-line px-3 py-1.5 text-caption text-ink-muted" aria-live="polite">
            {found.isFetching
              ? "Searching"
              : `${(found.data?.total ?? 0).toLocaleString("en-GB")} ${found.data?.total === 1 ? "incident" : "incidents"} match`}
          </p>
          <ul id="incident-search-results" role="listbox" aria-label="Matching incidents">
            {items.map((i, n) => (
              <li
                key={i.incident_id}
                role="option"
                aria-selected={n === active}
                onMouseDown={(e) => {
                  e.preventDefault();
                  go(i.incident_id);
                }}
                className={cx("cursor-pointer px-3 py-2 text-label", n === active && "bg-line/50")}
              >
                <span className="font-medium">{CLASS_LABEL[i.crime_class]}</span> at{" "}
                {cameras.get(i.camera_id)?.name ?? "an unknown camera"}
                <span className="block text-caption text-ink-muted">
                  {pakistanDateTime(new Date(i.detection_time))} ·{" "}
                  {i.status.replaceAll("_", " ").toLowerCase()} ·{" "}
                  <span className="font-data">{i.incident_id.slice(0, 8)}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
