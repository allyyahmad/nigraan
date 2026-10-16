/**
 * WCAG 2.x relative luminance and contrast ratio.
 *
 * Used twice: by `tokens.contrast.test.ts`, which fails CI if a token pair
 * drops below its threshold, and by the specimen, which prints the measured
 * ratio beside every swatch so readability is shown rather than asserted.
 */

export type RGB = readonly [number, number, number];

export function parseTriplet(value: string): RGB {
  const parts = value.trim().split(/\s+/).map(Number);
  if (parts.length !== 3 || parts.some((n) => Number.isNaN(n))) {
    throw new Error(`not an RGB triplet: ${JSON.stringify(value)}`);
  }
  return [parts[0], parts[1], parts[2]];
}

export function toHex([r, g, b]: RGB): string {
  return `#${[r, g, b]
    .map((n) => n.toString(16).padStart(2, "0"))
    .join("")
    .toUpperCase()}`;
}

function channel(c: number): number {
  const s = c / 255;
  return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
}

export function luminance([r, g, b]: RGB): number {
  return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b);
}

export function contrast(a: RGB, b: RGB): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

/** `fg` at `alpha` over `bg` — what a tinted badge background actually is. */
export function blend(fg: RGB, bg: RGB, alpha: number): RGB {
  return [0, 1, 2].map((i) => Math.round(fg[i] * alpha + bg[i] * (1 - alpha))) as unknown as RGB;
}
