import { baseApi } from "@/store/baseApi";

/**
 * DEMO ONLY (local, not committed): the scripted demo's state, from `/demo/state`.
 * The route exists only when the backend runs with DEMO_MODE; anywhere else the
 * first request 404s and polling stops, so a normal build shows nothing of it.
 */
export interface DemoState {
  enabled: boolean;
  status: string;
  run_id: string | null;
  loop_position: number | null;
  loop_seconds: number | null;
  tiles: { camera_id: string; label: string; crime_class: string }[];
  markers: Record<string, number>;
}

export const demoApi = baseApi.injectEndpoints({
  endpoints: (builder) => ({
    demoState: builder.query<DemoState, void>({ query: () => ({ url: "/demo/state" }) }),
    demoCommand: builder.mutation<DemoState, "start" | "reset">({
      query: (action) => ({ url: `/demo/${action}`, method: "POST" }),
    }),
  }),
});

/**
 * Polls every second. Stops only when the route does not exist (404: no demo
 * mode); any other failure — a slow or busy API — is retried on the next tick.
 * (It used to stop on any error, and one slow reply froze every tile on "Normal".)
 */
export function useDemoState(): DemoState | undefined {
  const probe = demoApi.endpoints.demoState.useQueryState();
  const absent = probe.isError && (probe.error as { status?: number | string } | undefined)?.status === 404;
  const query = demoApi.useDemoStateQuery(undefined, { pollingInterval: absent ? 0 : 1000, skip: absent });
  return query.data ?? probe.data;
}

export const { useDemoCommandMutation } = demoApi;
