import { describe, expect, it } from "vitest";

import { incidentName } from "./incident-format";

describe("incidentName", () => {
  it("names a guard's panic as one, not as an unclassified anomaly", () => {
    expect(incidentName({ crime_class: "UNCLASSIFIED", source: "PANIC" })).toBe("Panic button");
  });

  it("names everything else by its class", () => {
    expect(incidentName({ crime_class: "UNCLASSIFIED", source: "MODEL" })).toBe("Unclassified anomaly");
    expect(incidentName({ crime_class: "Robbery", source: "MODEL" })).toBe("Robbery");
    expect(incidentName({ crime_class: "Intrusion", source: "ZONE_RULE" })).toBe("Intrusion");
  });
});
