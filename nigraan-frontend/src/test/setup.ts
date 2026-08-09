import "@testing-library/jest-dom/vitest";

// Node 22+ ships a stub `localStorage` that requires an on-disk file.
// In tests we want jsdom's in-memory `window.localStorage` instead.
if (typeof window !== "undefined" && window.localStorage) {
  globalThis.localStorage = window.localStorage;
}
