import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { QueryState } from "./QueryState";

const empty = { title: "No pending alerts", body: "The queue is clear." };
const show = (items: string[]) => (
  <ul>
    {items.map((i) => (
      <li key={i}>{i}</li>
    ))}
  </ul>
);

describe("the data states, built once", () => {
  it("says it is loading", () => {
    render(
      <QueryState query={{ isLoading: true }} empty={empty} loading="Loading incidents">
        {show}
      </QueryState>,
    );
    expect(screen.getByText("Loading incidents")).toBeInTheDocument();
  });

  it("tells an empty result from a failed one", () => {
    const { rerender } = render(
      <QueryState
        query={{ isLoading: false, data: [] as string[] }}
        empty={empty}
        isEmpty={(d) => d.length === 0}
      >
        {show}
      </QueryState>,
    );
    expect(screen.getByText("No pending alerts")).toBeInTheDocument();

    rerender(
      <QueryState query={{ isLoading: false, error: { status: 500 } }} empty={empty}>
        {show}
      </QueryState>,
    );
    expect(screen.getByText("Could not load")).toBeInTheDocument();
    expect(screen.queryByText("No pending alerts")).not.toBeInTheDocument();
  });

  it("names an unreachable server as offline, not as an error", () => {
    render(
      <QueryState query={{ isLoading: false, error: { status: "FETCH_ERROR" } }} empty={empty}>
        {show}
      </QueryState>,
    );
    expect(screen.getByText("Console offline")).toBeInTheDocument();
  });

  it("shows the data, marked stale while the live stream is down", () => {
    // No socket connects in a test, so the stream reads as down.
    render(
      <QueryState
        query={{ isLoading: false, data: ["Intrusion"], fulfilledTimeStamp: Date.now() }}
        empty={empty}
      >
        {show}
      </QueryState>,
    );
    expect(screen.getByText("Intrusion")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(/live updates paused/i);
  });
});
