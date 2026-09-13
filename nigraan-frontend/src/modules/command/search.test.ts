import { describe, expect, it } from "vitest";

import type { Camera, Incident } from "@/types";
import { search } from "./search";

/**
 * Map search — FR-M08-08, task 4.8.
 *
 * *"Map search by incident ID, location, or crime type."* Three kinds of thing
 * behind one box, and the tests that matter are about what happens when they
 * overlap.
 */

const CAMERAS = [
  { camera_id: "cam-1", name: "Main gate — exit" },
  { camera_id: "cam-2", name: "Children's park" },
] as unknown as Camera[];

const incident = (id: string, camera: string, crime: string, priority = "HIGH") =>
  ({
    incident_id: id,
    camera_id: camera,
    crime_class: crime,
    priority,
  }) as unknown as Incident;

const INCIDENTS = [
  incident("aaaa1111-2222-3333-4444-555555555555", "cam-1", "Fighting", "CRITICAL"),
  incident("bbbb1111-2222-3333-4444-555555555555", "cam-2", "Intrusion", "HIGH"),
  incident("cccc1111-2222-3333-4444-555555555555", "cam-1", "Robbery", "MEDIUM"),
];

describe("by incident id", () => {
  it("matches on a short prefix, the way a radio call gives one", () => {
    /** An operator reading an id aloud gets through the first block before
     *  anyone has finished writing it down. */
    const hits = search("aaaa1111", INCIDENTS, CAMERAS);
    expect(hits).toHaveLength(1);
    expect(hits[0].reason).toBe("id");
  });

  it("short-circuits the other kinds entirely", () => {
    /**
     * **The property worth having.** Somebody pasting an id has *one* incident
     * in mind; returning it alongside nine fuzzy matches for the same hex
     * digits buries the thing they asked for.
     */
    const hits = search("aaaa1111-2222-3333-4444-555555555555", INCIDENTS, CAMERAS);
    expect(hits).toHaveLength(1);
    expect(hits.every((h) => h.reason === "id")).toBe(true);
  });

  it("ignores a fragment too short to mean anything", () => {
    /** Two characters match almost everything, and a result list that always
     *  has results is not a result list. */
    const hits = search("aa", INCIDENTS, CAMERAS);
    expect(hits.every((h) => h.reason !== "id")).toBe(true);
  });
});

describe("by location", () => {
  it("matches the camera's name, because that is what an operator says", () => {
    const hits = search("gate", INCIDENTS, CAMERAS);
    expect(hits).toHaveLength(2);
    expect(hits.every((h) => h.incident.camera_id === "cam-1")).toBe(true);
    expect(hits[0].reason).toBe("camera");
  });

  it("is case-insensitive and tolerates surrounding space", () => {
    expect(search("  CHILDREN'S  ", INCIDENTS, CAMERAS)).toHaveLength(1);
  });
});

describe("by crime type", () => {
  it("matches the class", () => {
    const hits = search("intrusion", INCIDENTS, CAMERAS);
    expect(hits).toHaveLength(1);
    expect(hits[0].reason).toBe("class");
  });

  it("matches a priority too, rather than returning nothing", () => {
    /** Not in FR-M08-08's list. An operator typing "critical" mid-incident
     *  means something unambiguous, and an empty result looks like a broken
     *  search rather than a narrow one. */
    const hits = search("critical", INCIDENTS, CAMERAS);
    expect(hits).toHaveLength(1);
    expect(hits[0].reason).toBe("priority");
  });
});

describe("the result list itself", () => {
  it("never repeats an incident that matched two ways", () => {
    /** `Fighting` at `Main gate` matches both the class and the camera when a
     *  query hits both; a list showing it twice looks like two incidents. */
    const hits = search("i", INCIDENTS, CAMERAS);
    const ids = hits.map((h) => h.incident.incident_id);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it("is empty for an empty query rather than everything", () => {
    expect(search("", INCIDENTS, CAMERAS)).toEqual([]);
    expect(search("   ", INCIDENTS, CAMERAS)).toEqual([]);
  });

  it("is empty when nothing matches", () => {
    expect(search("zzzz-no-such-thing", INCIDENTS, CAMERAS)).toEqual([]);
  });

  it("labels a hit with something an operator can read", () => {
    const [hit] = search("gate", INCIDENTS, CAMERAS);
    expect(hit.label).toContain("Main gate");
  });
});
