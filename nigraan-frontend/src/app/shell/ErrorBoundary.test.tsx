import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ErrorBoundary } from "./ErrorBoundary";

function Broken(): never {
  throw new Error("render failed");
}

describe("a screen that breaks", () => {
  afterEach(() => vi.restoreAllMocks());

  it("is contained, and offers a reload instead of a blank console", () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    render(
      <ErrorBoundary resetKey="/operator">
        <Broken />
      </ErrorBoundary>,
    );
    expect(screen.getByText("This screen failed to load")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reload" })).toBeInTheDocument();
  });

  it("clears when the user moves to another screen", () => {
    vi.spyOn(console, "error").mockImplementation(() => undefined);
    const { rerender } = render(
      <ErrorBoundary resetKey="/operator">
        <Broken />
      </ErrorBoundary>,
    );
    rerender(
      <ErrorBoundary resetKey="/command">
        <p>Command map</p>
      </ErrorBoundary>,
    );
    expect(screen.getByText("Command map")).toBeInTheDocument();
  });
});
