/** The server's reason for a refusal, which it words for the screen. */
export function refusal(err: unknown, fallback: string): string {
  const detail = (err as { data?: { detail?: unknown } } | undefined)?.data?.detail;
  if (typeof detail === "string") return detail;
  // A schema refusal (422 from validation) arrives as a list; name the field.
  if (Array.isArray(detail) && detail[0]?.msg) return String(detail[0].msg).replace(/^Value error, /, "");
  return fallback;
}
