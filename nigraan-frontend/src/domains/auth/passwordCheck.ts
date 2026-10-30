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
 * A first password for an administrator to hand over: four groups of four,
 * from letters and digits that cannot be mistaken for each other when read
 * aloud or copied from paper (no 0 and O, no 1, l and I), with at least one
 * digit. Sixteen random characters from 31 is about 79 bits, and it is
 * replaced at the first sign-in anyway (FR-M01-19). The console reset
 * (`app/reset_password.py`) makes the same kind.
 *
 * Length and the list of well-known passwords are the rules (FR-M01-18); a
 * required capital or symbol is not, because people meet one with a pattern
 * (`Password1!`) that guessing tries first.
 */
const ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789";
const DIGIT = /[2-9]/;

export function generatePassword(): string {
  for (;;) {
    const values = crypto.getRandomValues(new Uint32Array(16));
    const chars = Array.from(values, (v) => ALPHABET[v % ALPHABET.length]).join("");
    if (DIGIT.test(chars)) return chars.match(/.{4}/g)!.join("-");
  }
}
