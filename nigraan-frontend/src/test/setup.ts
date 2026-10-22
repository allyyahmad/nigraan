import "@testing-library/jest-dom/vitest";

// Node 22+ ships a stub `localStorage` that requires an on-disk file.
// In tests we want jsdom's in-memory `window.localStorage` instead.
if (typeof window !== "undefined" && window.localStorage) {
  globalThis.localStorage = window.localStorage;
}

// jsdom replaces AbortController but not Request, and Node's Request refuses a
// signal that is not its own and a relative URL with no page to resolve it
// against, so every RTK Query request in a test failed before it was sent and
// any test of an API path passed or failed for the wrong reason. No test here
// aborts a request, so the signal is dropped; relative URLs resolve against
// jsdom's page.
if (typeof window !== "undefined") {
  const NodeRequest = globalThis.Request;
  globalThis.Request = class extends NodeRequest {
    constructor(input: RequestInfo | URL, init?: RequestInit) {
      super(
        typeof input === "string" ? new URL(input, window.location.href).href : input,
        init && { ...init, signal: null },
      );
    }
  } as typeof Request;
}
