import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import { ZoneCanvas } from "./ZoneCanvas";
import type { Point } from "./validate";

/**
 * The click-to-coordinate conversion — FR-M07-09, task 3.6; carried from the
 * legacy editor's canvas to the rebuilt one (F3), whose geometry it kept.
 *
 * **This is the one thing in the editor that has to be exactly right.** A
 * polygon is stored in normalised frame coordinates, and the rule engine tests
 * a person's ground point against it. If a click at the middle of the frame
 * records anything other than `[0.5, 0.5]`, every zone is drawn in one place
 * and armed in another — and nothing about the result looks wrong. The zone
 * renders where the operator drew it, saves without error, and fires on the
 * wrong part of the scene.
 *
 * It is also the kind of bug that only a *measured* click can catch. Reading
 * the code, `(clientX - rect.left) / rect.width` looks obviously correct; what
 * it cannot tell you is whether the element being measured is the one the
 * pointer coordinates are relative to.
 *
 * jsdom returns a zero-sized `getBoundingClientRect`, so it is stubbed to a
 * real 640x360 frame. That stub is what makes the assertion meaningful rather
 * than a division by zero.
 */

/** A 1x1 transparent GIF, so `<img>` has a src without a network. */
const PIXEL = "data:image/gif;base64,R0lGODlhAQABAAAAACw=";

const FRAME = { left: 100, top: 50, width: 640, height: 360 };

function stubFrameGeometry() {
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockReturnValue({
    ...FRAME,
    right: FRAME.left + FRAME.width,
    bottom: FRAME.top + FRAME.height,
    x: FRAME.left,
    y: FRAME.top,
    toJSON: () => ({}),
  } as DOMRect);
}

/** A harness that owns the points, so a click's effect is observable. */
function Harness({ initial = [] as Point[] }: { initial?: Point[] }) {
  const [points, setPoints] = useState<Point[]>(initial);
  return (
    <>
      <ZoneCanvas imageUrl={PIXEL} cameraName="Gate" points={points} onChange={setPoints} />
      <output data-testid="points">{JSON.stringify(points)}</output>
    </>
  );
}

const readPoints = (): Point[] => JSON.parse(screen.getByTestId("points").textContent || "[]");

/** Click at a position given in fractions of the frame. */
async function clickAt(fx: number, fy: number) {
  const surface = screen.getByRole("application");
  await userEvent.pointer({
    target: surface,
    coords: { clientX: FRAME.left + fx * FRAME.width, clientY: FRAME.top + fy * FRAME.height },
    keys: "[MouseLeft]",
  });
}

describe("ZoneCanvas", () => {
  it("records a click at the centre of the frame as [0.5, 0.5]", async () => {
    stubFrameGeometry();
    render(<Harness />);

    await clickAt(0.5, 0.5);

    const [point] = readPoints();
    expect(point[0]).toBeCloseTo(0.5, 5);
    expect(point[1]).toBeCloseTo(0.5, 5);
  });

  it("subtracts the frame's own offset, not the viewport's", async () => {
    /**
     * **The mistake this catches.** The frame sits at (100, 50); a click at
     * client (100, 50) is its top-left corner and must record `[0, 0]`. Omit
     * `rect.left`/`rect.top` and it records `[0.156, 0.139]` instead — a
     * plausible-looking coordinate inside the frame, so every zone is offset
     * by the panel's position on the page and nothing looks broken.
     */
    stubFrameGeometry();
    render(<Harness />);

    await clickAt(0, 0);

    expect(readPoints()[0]).toEqual([0, 0]);
  });

  it("maps a click to the same fraction it was made at", async () => {
    stubFrameGeometry();
    render(<Harness />);

    await clickAt(0.25, 0.75);

    const [point] = readPoints();
    expect(point[0]).toBeCloseTo(0.25, 5);
    expect(point[1]).toBeCloseTo(0.75, 5);
  });

  it("clamps a click outside the frame to its edge", async () => {
    // Clamped rather than rejected: the API refuses coordinates outside [0, 1],
    // so an unclamped drag past the edge would fail on save rather than at the
    // moment the operator did it.
    stubFrameGeometry();
    render(<Harness />);

    await clickAt(1.5, -0.5);

    expect(readPoints()[0]).toEqual([1, 0]);
  });

  it("does not record a second point on top of the first", async () => {
    // Rule 3: the API rejects consecutive duplicate vertices, and a
    // double-click is the obvious way to produce one.
    stubFrameGeometry();
    render(<Harness />);

    await clickAt(0.5, 0.5);
    await clickAt(0.5, 0.5);

    expect(readPoints()).toHaveLength(1);
  });

  it("renders one handle per point", async () => {
    stubFrameGeometry();
    render(
      <Harness
        initial={[
          [0.2, 0.2],
          [0.8, 0.2],
          [0.5, 0.8],
        ]}
      />,
    );

    expect(screen.getAllByRole("button", { name: /^Point \d of 3/ })).toHaveLength(3);
  });

  it("closes the shape only once it has three points", () => {
    // Rendered directly rather than through `Harness`: the harness seeds its
    // own state from `initial` on mount only, so a rerender with more points
    // would change nothing and the test would pass or fail for the wrong
    // reason.
    stubFrameGeometry();
    const { rerender } = render(
      <ZoneCanvas
        imageUrl={PIXEL}
        cameraName="Gate"
        points={[
          [0.2, 0.2],
          [0.8, 0.2],
        ]}
        onChange={() => {}}
      />,
    );
    // Two points is an open path: a `polygon` would draw a filled sliver and
    // imply an area the operator has not defined yet.
    expect(document.querySelector("polygon")).toBeNull();
    expect(document.querySelector("polyline")).not.toBeNull();

    rerender(
      <ZoneCanvas
        imageUrl={PIXEL}
        cameraName="Gate"
        points={[
          [0.2, 0.2],
          [0.8, 0.2],
          [0.5, 0.8],
        ]}
        onChange={() => {}}
      />,
    );
    expect(document.querySelector("polygon")).not.toBeNull();
    expect(document.querySelector("polyline")).toBeNull();
  });

  it("says how many more points are needed", () => {
    stubFrameGeometry();
    render(<Harness initial={[[0.2, 0.2]]} />);
    expect(screen.getByText(/2 more needed/)).toBeInTheDocument();
  });

  it("explains itself when there is no frame to draw on", () => {
    // Drawing on a placeholder produces a zone aimed at nothing, and nothing
    // about the saved result would look wrong.
    render(<ZoneCanvas imageUrl={null} cameraName="Gate" points={[]} onChange={() => {}} />);
    expect(screen.getByText(/would be aimed at nothing/)).toBeInTheDocument();
  });

  it("adds nothing when read-only", async () => {
    // Read-only is having no `onChange`: the frame is a picture, not a canvas.
    stubFrameGeometry();
    render(<ZoneCanvas imageUrl={PIXEL} cameraName="Gate" points={[[0.2, 0.2]]} />);

    expect(screen.queryByRole("application")).toBeNull();
    expect(screen.getByRole("img", { name: /Gate's frame/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Point/ })).toBeNull();
  });
});
