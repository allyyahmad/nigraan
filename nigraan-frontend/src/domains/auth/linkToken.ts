/**
 * The token from an emailed link's `#…`, or an empty string.
 *
 * Only the characters a token is made of (URL-safe base64), so a mangled link
 * (a mail client that wrapped it, a stray full stop typed after it) reads as
 * what it was meant to be rather than as a token that cannot match.
 */
export function linkToken(hash: string): string {
  const raw = hash.startsWith("#") ? hash.slice(1) : hash;
  const match = /^[A-Za-z0-9_-]{16,128}/.exec(raw.trim());
  return match ? match[0] : "";
}
