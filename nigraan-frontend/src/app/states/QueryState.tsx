import type { ReactNode } from "react";

import { Button, StateBlock } from "@/design-system";
import { useRealtimeStatus } from "@/realtime/useRealtime";

/**
 * The data states, built once (FRONTEND_PLAN.md F1): every screen that shows
 * server data renders it through this, so loading, empty, error, offline and
 * stale look and read the same everywhere, and "nothing to show" can never be
 * mistaken for "could not load". The sixth state, partitioned, is the shell's
 * banner: it is about the estate's internet link, not about one query.
 */

interface QueryLike<T> {
  data?: T;
  error?: unknown;
  isLoading: boolean;
  /** When the data was last fetched, for the stale notice. */
  fulfilledTimeStamp?: number;
  refetch?: () => unknown;
}

interface Props<T> {
  query: QueryLike<T>;
  /** What the data being absent means here, in the screen's own words. */
  empty: { title: string; body?: string };
  isEmpty?: (data: T) => boolean;
  loading?: string;
  children: (data: T) => ReactNode;
}

function isOffline(error: unknown): boolean {
  return (error as { status?: unknown } | undefined)?.status === "FETCH_ERROR";
}

const at = (ms: number) =>
  new Date(ms).toLocaleTimeString("en-GB", {
    timeZone: "Asia/Karachi",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });

export function QueryState<T>({ query, empty, isEmpty, loading = "Loading", children }: Props<T>) {
  const { connected } = useRealtimeStatus();

  if (query.isLoading) return <StateBlock state="loading" title={loading} />;

  if (query.data === undefined) {
    if (!query.error) return null;
    if (isOffline(query.error)) {
      return (
        <StateBlock state="offline" title="Console offline">
          This screen cannot reach the edge server.
        </StateBlock>
      );
    }
    return (
      <StateBlock
        state="error"
        title="Could not load"
        action={
          query.refetch && (
            <Button size="sm" onClick={() => query.refetch?.()}>
              Try again
            </Button>
          )
        }
      >
        The server did not answer.
      </StateBlock>
    );
  }

  if (isEmpty?.(query.data)) {
    return (
      <StateBlock state="empty" title={empty.title}>
        {empty.body}
      </StateBlock>
    );
  }

  // Data on screen, but the live stream is down: it may be out of date, and
  // the screen says so rather than presenting it as current.
  const stale = !connected && query.fulfilledTimeStamp !== undefined;
  return (
    <>
      {stale && (
        <p role="status" className="border-b border-line bg-sev-medium/10 px-4 py-1.5 text-caption">
          Live updates paused. Showing data from {at(query.fulfilledTimeStamp!)}.
        </p>
      )}
      {children(query.data)}
    </>
  );
}
