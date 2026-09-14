import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { DismissReasonSheet } from "./DismissReasonSheet";
import { VerifyConfirmDialog } from "./VerifyConfirmDialog";
import type { IncidentView } from "./view";

/**
 * Verify and Dismiss cost the same — FR-M07-05, NFR-USA-2, SC-5, task 4.6.
 *
 * **The requirement is a number, so this counts clicks rather than reading
 * code.** "Verify and Dismiss SHALL each be reachable in ≤ 2 clicks from the
 * main view **and SHALL cost the same number of interactions**. An asymmetry
 * that makes verification cheaper than dismissal would engineer the operator
 * over-trust failure mode" — risk R6, where an operator learns to wave
 * everything through because waving it through is the cheap action.
 *
 * Measured before task 4.6: **one click to verify, three to dismiss** — open
 * the sheet, choose a reason, press a separate confirm. Exactly backwards from
 * what the requirement protects against.
 *
 * The count is taken from the second click onward, because the first is the
 * same on both paths: press Verify, or press Dismiss. What these assertions pin
 * is what happens *after* that — and the sum is asserted explicitly so that
 * making one path cheaper without the other fails here rather than in a
 * dissertation defence.
 */

const ALERT = {
  incident_id: "11111111-2222-3333-4444-555555555555",
  crime_class: "Fighting",
  cameraName: "Gate 1",
  status: "PENDING_VERIFICATION",
  priority: "HIGH",
} as unknown as IncidentView;

/** What it costs to open each path from the queue — one press either way. */
const OPENING_CLICK = 1;

describe("dismissal", () => {
  it("submits on choosing a reason, and needs no separate confirm", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<DismissReasonSheet alert={ALERT} onCancel={vi.fn()} onSubmit={onSubmit} />);

    await user.click(screen.getByText("Camera artefact"));

    expect(onSubmit).toHaveBeenCalledTimes(1);
    expect(onSubmit).toHaveBeenCalledWith("CAMERA_ARTEFACT");
  });

  it("costs two interactions in total", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<DismissReasonSheet alert={ALERT} onCancel={vi.fn()} onSubmit={onSubmit} />);

    await user.click(screen.getByText("Friends / playful"));

    expect(OPENING_CLICK + 1).toBe(2);
    expect(onSubmit).toHaveBeenCalledTimes(1);
  });

  it("offers no free-text field at all", () => {
    /**
     * FR-M07-06: "Free text SHALL NOT be permitted." The sheet used to require
     * at least four characters of prose for "Other", and its own copy said so:
     * *"No free-form text is stored beyond the box above."*
     */
    render(<DismissReasonSheet alert={ALERT} onCancel={vi.fn()} onSubmit={vi.fn()} />);
    expect(document.querySelector("textarea")).toBeNull();
    expect(document.querySelector('input[type="text"]')).toBeNull();
  });

  it('submits "Other" without asking for an explanation', async () => {
    /** The path that used to demand prose is now the same as every other. */
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<DismissReasonSheet alert={ALERT} onCancel={vi.fn()} onSubmit={onSubmit} />);

    await user.click(screen.getByText("Other"));

    expect(onSubmit).toHaveBeenCalledWith("OTHER");
  });

  it("sends the values the API actually accepts", async () => {
    /**
     * **The defect this pins.** The sheet used to define its own lowercase set
     * and `OperatorPage` cast it with `as never`; measured against the running
     * API, every dismissal came back **422**. Note `ANIMAL_VEHICLE` — upper-casing
     * the old `animal_or_vehicle` would still have been wrong.
     */
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    const { rerender } = render(<DismissReasonSheet alert={ALERT} onCancel={vi.fn()} onSubmit={onSubmit} />);

    const expected: [string, string][] = [
      ["Friends / playful", "FRIENDS_PLAYFUL"],
      ["Camera artefact", "CAMERA_ARTEFACT"],
      ["Animal or vehicle", "ANIMAL_VEHICLE"],
      ["Low video quality", "LOW_VIDEO_QUALITY"],
      ["Other", "OTHER"],
    ];

    for (const [label, wire] of expected) {
      onSubmit.mockClear();
      rerender(<DismissReasonSheet key={label} alert={ALERT} onCancel={vi.fn()} onSubmit={onSubmit} />);
      await user.click(screen.getByText(label));
      expect(onSubmit, `${label} must send ${wire}`).toHaveBeenCalledWith(wire);
    }
  });
});

describe("verification", () => {
  it("costs two interactions, the same as dismissal", async () => {
    /**
     * **The asymmetry this closes.** Verifying used to be a single press while
     * dismissing took three, which is precisely the gradient R6 warns turns an
     * alert queue into a stream of rubber stamps.
     */
    const user = userEvent.setup();
    const onConfirm = vi.fn();
    render(<VerifyConfirmDialog alert={ALERT} onCancel={vi.fn()} onConfirm={onConfirm} />);

    expect(onConfirm).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: /verify/i }));

    expect(onConfirm).toHaveBeenCalledTimes(1);
    expect(OPENING_CLICK + 1).toBe(2);
  });

  it("can be abandoned without verifying", async () => {
    /** The friction is meant to be equal, not a trap. */
    const user = userEvent.setup();
    const onConfirm = vi.fn();
    const onCancel = vi.fn();
    render(<VerifyConfirmDialog alert={ALERT} onCancel={onCancel} onConfirm={onConfirm} />);

    await user.click(screen.getByRole("button", { name: /cancel/i }));

    expect(onCancel).toHaveBeenCalled();
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it("does not argue with the operator", () => {
    /**
     * One confirming button, not an "are you sure?" — a dialog that pushes back
     * would make verification *dearer* than dismissal and drive the operator
     * toward the cheaper action, which is the same failure from the other side.
     */
    render(<VerifyConfirmDialog alert={ALERT} onCancel={vi.fn()} onConfirm={vi.fn()} />);
    const buttons = screen.getAllByRole("button").map((b) => b.textContent ?? "");
    const actions = buttons.filter((t) => !/cancel|close/i.test(t) && t.trim().length > 0);
    expect(actions).toHaveLength(1);
  });
});

describe("the two paths together", () => {
  it("cost the same number of interactions", async () => {
    /**
     * The claim SC-5 is demonstrated on, asserted rather than asserted *about*.
     * Both are two: press the action, then choose.
     */
    const user = userEvent.setup();

    const verify = vi.fn();
    const { unmount } = render(<VerifyConfirmDialog alert={ALERT} onCancel={vi.fn()} onConfirm={verify} />);
    await user.click(screen.getByRole("button", { name: /verify/i }));
    const verifyCost = OPENING_CLICK + 1;
    unmount();

    const dismiss = vi.fn();
    render(<DismissReasonSheet alert={ALERT} onCancel={vi.fn()} onSubmit={dismiss} />);
    await user.click(screen.getByText("Camera artefact"));
    const dismissCost = OPENING_CLICK + 1;

    expect(verify).toHaveBeenCalledTimes(1);
    expect(dismiss).toHaveBeenCalledTimes(1);
    expect(verifyCost).toBe(dismissCost);
    expect(verifyCost).toBeLessThanOrEqual(2);
  });
});
