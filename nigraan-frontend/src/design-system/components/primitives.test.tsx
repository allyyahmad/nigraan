/**
 * Behaviour the design system promises, asserted so it cannot quietly regress.
 */

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { INCIDENTS, NOW } from "../specimen/fixtures";
import { PRIORITIES } from "../severity";
import { CameraTile } from "./CameraTile";
import { CriticalAlertDialog } from "./CriticalAlertDialog";
import { elapsed, sourceLabel } from "../incident-format";
import { IncidentRow } from "./IncidentRow";
import { SeverityBadge } from "./SeverityBadge";

describe("SeverityBadge — never colour alone (NFR-USA-6)", () => {
  it.each(PRIORITIES)("%s prints its label and draws an icon", (priority) => {
    const { container } = render(<SeverityBadge priority={priority} />);
    expect(container.textContent?.toLowerCase()).toContain(priority.toLowerCase());
    expect(container.querySelector("svg")).not.toBeNull();
  });

  it("gives every priority a different icon shape", () => {
    const icons = PRIORITIES.map((p) => {
      const { container } = render(<SeverityBadge priority={p} />);
      return container.querySelector("svg")?.getAttribute("data-icon");
    });
    expect(new Set(icons).size).toBe(PRIORITIES.length);
  });

  it("fills only CRITICAL — salience proportional to severity", () => {
    const filled = PRIORITIES.filter((p) => {
      const { container } = render(<SeverityBadge priority={p} />);
      return /(^|\s)bg-sev-critical(\s|$)/.test(container.firstElementChild?.className ?? "");
    });
    expect(filled).toEqual(["CRITICAL"]);
  });
});

describe("IncidentRow", () => {
  const base = INCIDENTS[0];

  it("prints the model's confidence, and the source when no model ran", () => {
    expect(sourceLabel({ ...base, source: "MODEL", confidence: 0.94 })).toBe("94%");
    for (const [source, label] of [
      ["ZONE_RULE", "Zone rule"],
      ["PANIC", "Panic button"],
      ["SYSTEM", "System"],
    ] as const) {
      expect(sourceLabel({ ...base, source, confidence: 0 })).toBe(label);
      expect(sourceLabel({ ...base, source, confidence: 0 })).not.toMatch(/%/);
    }
  });

  it("formats elapsed time for a queue that is read at a glance", () => {
    expect(elapsed("2026-10-15T22:14:00Z", NOW)).toBe("30s");
    expect(elapsed("2026-10-15T22:10:18Z", NOW)).toBe("4m 12s");
    expect(elapsed("2026-10-15T20:09:30Z", NOW)).toBe("2h 05m");
    expect(elapsed("2026-10-13T20:09:30Z", NOW)).toBe("2d 02h");
  });

  it("names camera-loss events in words, not the enum", () => {
    const offline = INCIDENTS.find((i) => i.crime_class === "CAMERA_OFFLINE")!;
    render(<IncidentRow incident={offline} cameraName="Rear service lane" now={NOW} />);
    expect(screen.getByText("Camera offline")).toBeInTheDocument();
    expect(screen.queryByText("CAMERA_OFFLINE")).toBeNull();
  });

  it("exposes every flag to assistive technology by name", () => {
    const flagged = { ...base, weapon_signal: true, unassignable: true, notification_failed: true };
    render(<IncidentRow incident={flagged} cameraName="Main gate exit" now={NOW} />);
    for (const name of ["Weapon detected", "No on-duty guard to dispatch", "Notification failed"]) {
      expect(screen.getByRole("img", { name })).toBeInTheDocument();
    }
  });
});

describe("CriticalAlertDialog — the one blocking surface", () => {
  function open(onOpenChange: (open: boolean) => void = () => {}) {
    render(
      <CriticalAlertDialog
        open
        onOpenChange={onOpenChange}
        title="Shooting at Main gate entry"
        summary="Auto-verified and dispatched."
        facts={[{ label: "Camera", value: "Main gate entry" }]}
        onAcknowledge={() => {}}
        onRecall={() => {}}
      />,
    );
  }

  it("is an alertdialog with its title and summary announced", () => {
    open();
    const dialog = screen.getByRole("alertdialog", { name: "Shooting at Main gate entry" });
    expect(dialog).toHaveAccessibleDescription("Auto-verified and dispatched.");
  });

  it("puts initial focus on Acknowledge, so the keyboard path is one keystroke", () => {
    open();
    expect(screen.getByRole("button", { name: /acknowledge/i })).toHaveFocus();
  });

  it("does not close on Escape — a CRITICAL must be acted on, not dismissed by reflex", async () => {
    // Asserted on the callback, not on the DOM: the dialog is controlled, so it
    // would stay rendered regardless. What matters is that Escape never *asks*
    // to close it — which is exactly what `onEscapeKeyDown` prevents.
    const onOpenChange = vi.fn();
    open(onOpenChange);
    await userEvent.keyboard("{Escape}");
    expect(onOpenChange).not.toHaveBeenCalled();
  });

  it("does ask to close when the operator acknowledges", async () => {
    const onOpenChange = vi.fn();
    open(onOpenChange);
    await userEvent.click(screen.getByRole("button", { name: /acknowledge/i }));
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });
});

describe("CameraTile: what is happening on the camera, not only its health", () => {
  it("names an open alert over the frame, a MEDIUM one included", () => {
    render(
      <CameraTile name="Rear service lane" status="HEALTHY" alert="MEDIUM" alertLabel="Fighting · Medium" />,
    );
    expect(screen.getByText("Fighting · Medium")).toBeInTheDocument();
  });

  it("says Normal on a quiet camera, without an outline's severity", () => {
    render(<CameraTile name="North wall east" status="HEALTHY" alertLabel="Normal" />);
    expect(screen.getByText("Normal")).toBeInTheDocument();
    // Neutral: green on a tile means the camera is healthy, not that the scene is.
    expect(screen.getByText("Normal").className).toContain("text-ink-muted");
    expect(screen.getByText("Normal").className).not.toContain("cam-healthy");
  });

  it("shows Tier-2 at work instead of Healthy (FR-M07-12)", () => {
    render(<CameraTile name="Main gate entry" status="HEALTHY" verifying />);
    expect(screen.getByText("Verifying")).toBeInTheDocument();
    expect(screen.queryByText("Healthy")).not.toBeInTheDocument();
  });
});
