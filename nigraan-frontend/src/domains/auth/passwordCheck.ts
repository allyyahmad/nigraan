/**
 * The password rules (FR-M01-18) as a person types. The server is the one that
 * enforces them (`app/auth/password_policy.py`); these say early what it will
 * say anyway. The list of commonly used passwords stays on the server and is
 * checked when the form is saved, rather than shipped to every browser.
 */

export const MIN_CHARACTERS = 12;
export const MAX_BYTES = 72;

/** Characters as the server counts them: code points, not UTF-16 units. */
export function characters(password: string): number {
  return [...password].length;
}

export function bytes(password: string): number {
  return new TextEncoder().encode(password).length;
}

export interface RuleCheck {
  longEnough: boolean;
  notTooLong: boolean;
}

export function checkRules(password: string): RuleCheck {
  return {
    longEnough: characters(password) >= MIN_CHARACTERS,
    notTooLong: bytes(password) <= MAX_BYTES,
  };
}

export function meetsRules(password: string): boolean {
  const c = checkRules(password);
  return c.longEnough && c.notTooLong;
}

/**
 * A first password for an administrator to hand over: three groups of four,
 * from letters and digits that cannot be mistaken for each other when read
 * aloud or copied from paper (no 0 and O, no 1, l and I). Fourteen characters,
 * and replaced at the first sign-in anyway (FR-M01-19).
 */
const ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789";

export function generatePassword(): string {
  const values = crypto.getRandomValues(new Uint32Array(12));
  const chars = Array.from(values, (v) => ALPHABET[v % ALPHABET.length]);
  return [chars.slice(0, 4), chars.slice(4, 8), chars.slice(8, 12)].map((g) => g.join("")).join("-");
}
