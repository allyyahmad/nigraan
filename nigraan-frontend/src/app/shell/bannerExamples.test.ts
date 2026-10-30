import { describe, expect, it } from "vitest";

import type { Incident } from "@/types";

import { examples } from "./bannerExamples";

const at = (camera: string, crime_class: string, detection_time: string) =>
  ({ camera_id: camera, crime_class, detection_time }) as unknown as Incident;

describe("the banners' examples", () => {
  const cameras = new Map([
    ["rear", "Rear service lane"],
    ["gate", "Main gate exit"],
  ]);

  it("names one class at one camera once, with how many and since when", () => {
    const text = examples(
      [
        at("rear", "Fighting", "2026-10-22T00:33:00Z"),
        at("rear", "Fighting", "2026-10-22T00:32:00Z"),
        at("rear", "Fighting", "2026-10-22T00:28:00Z"),
        at("gate", "Robbery", "2026-10-22T00:20:00Z"),
      ],
      cameras,
    );
    expect(text).toBe(" Fighting at Rear service lane, 3 since 05:28; Robbery at Main gate exit, 05:20.");
  });

  it("says nothing when there is nothing", () => {
    expect(examples([], cameras)).toBe("");
  });
});
