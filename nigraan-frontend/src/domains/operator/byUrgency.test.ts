import { describe, expect, it } from "vitest";

import type { Incident } from "@/types";

import { byUrgency } from "./useArrivals";

const at = (id: string, priority: Incident["priority"]) => ({ incident_id: id, priority }) as Incident;
const ids = (queue: Incident[]) => queue.map((i) => i.incident_id);

describe("the alert card's queue", () => {
  it("puts a HIGH ahead of a MEDIUM that arrived first", () => {
    expect(ids(byUrgency([at("fight", "MEDIUM"), at("robbery", "HIGH")]))).toEqual(["robbery", "fight"]);
  });

  it("keeps arrival order within each priority", () => {
    const queue = [at("m1", "MEDIUM"), at("h1", "HIGH"), at("m2", "MEDIUM"), at("h2", "HIGH")];
    expect(ids(byUrgency(queue))).toEqual(["h1", "h2", "m1", "m2"]);
  });

  it("moves a MEDIUM raised to HIGH up with the others", () => {
    const queue = [at("h1", "HIGH"), at("m1", "MEDIUM"), at("raised", "HIGH")];
    expect(ids(byUrgency(queue))).toEqual(["h1", "raised", "m1"]);
  });
});
