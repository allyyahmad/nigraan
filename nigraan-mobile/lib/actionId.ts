/**
 * Client-generated idempotency keys for guard actions.
 *
 * The rule (FR-M06-06, workflow C4): ONE id per logical user action, reused
 * for the live attempt and every offline-queued retry of that same action.
 *
 * Generating a fresh id on retry defeats the entire mechanism — the server
 * would see two distinct actions and apply the transition twice. Generate the
 * id BEFORE the try block, not inside the catch.
 */
export function newActionId(): string {
  return `act-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}
