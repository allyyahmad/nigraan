import { describe, it, expect } from "vitest";
import type { CrimeClass, IncidentSource, IncidentStatus, ModelCrimeClass, Role } from "./index";

/**
 * These tests don't exercise runtime logic — they pin the canonical
 * domain unions so anyone removing a value gets a build-time failure.
 *
 * If these tests fail you have either: (a) intentionally redesigned the
 * domain — in which case update the docs first, OR (b) accidentally
 * broken the SRS contract.
 */
describe("canonical domain types", () => {
  it("Role union has exactly 5 members per SRS_v2 §2.3", () => {
    const all: Role[] = ["OPERATOR", "SECURITY_COMMAND", "FIELD_GUARD", "ADMIN", "SOCIETY_MANAGER"];
    expect(all).toHaveLength(5);
    expect(new Set(all).size).toBe(5);
  });

  it("IncidentStatus has the 8 canonical states + DISMISSED branch per FR-M06-02", () => {
    const all: IncidentStatus[] = [
      "DETECTED",
      "PENDING_VERIFICATION",
      "VERIFIED",
      "DISPATCHED",
      "ACKNOWLEDGED",
      "ON_SCENE",
      "RESOLVED",
      "DISMISSED",
    ];
    expect(all).toHaveLength(8);
    expect(new Set(all).size).toBe(8);
    expect(all).toContain("ON_SCENE");
    expect(all).toContain("DISMISSED");
  });

  it("Tier-2 assigns exactly 4 classes — Intrusion is NOT one of them (BDR-003)", () => {
    const modelAssigned: ModelCrimeClass[] = ["Fighting", "Assault", "Robbery", "Shooting"];
    expect(modelAssigned).toHaveLength(4);

    // Intrusion is raised by the zone-and-schedule rule engine with no model
    // involvement. If this line ever compiles, someone has folded it back into
    // the classifier's output and the architecture argument is broken.
    // @ts-expect-error Intrusion is not a ModelCrimeClass
    const notAModelClass: ModelCrimeClass = "Intrusion";
    expect(notAModelClass).toBe("Intrusion");
  });

  it("CrimeClass covers the 4 model classes, rule-raised Intrusion, and the two system classes", () => {
    const all: CrimeClass[] = [
      "Fighting",
      "Assault",
      "Robbery",
      "Shooting",
      "Intrusion",
      // Tier-2 unavailable — reported honestly rather than guessed (FR-M03-17)
      "UNCLASSIFIED",
      // A camera going dark is a security event, not just a red tile (FR-M02-04a)
      "CAMERA_OFFLINE",
    ];
    expect(all).toHaveLength(7);
    expect(new Set(all).size).toBe(7);
  });

  it("IncidentSource distinguishes the four ways an incident is raised", () => {
    const all: IncidentSource[] = ["MODEL", "ZONE_RULE", "PANIC", "SYSTEM"];
    expect(all).toHaveLength(4);
    expect(all).toContain("ZONE_RULE");
  });
});
