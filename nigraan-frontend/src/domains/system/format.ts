/** "940 GB", "160 KB": a size as a person reads it, in powers of 1000 as disks are sold. */
export function bytes(n: number | null | undefined): string {
  if (n === null || n === undefined) return "not known";
  const units = ["bytes", "KB", "MB", "GB", "TB"];
  let value = n;
  let unit = 0;
  while (value >= 1000 && unit < units.length - 1) {
    value /= 1000;
    unit += 1;
  }
  return `${unit === 0 ? value : value.toFixed(value < 10 ? 1 : 0)} ${units[unit]}`;
}

/** "45%": a fraction as a whole percentage. */
export function percent(fraction: number | null | undefined): string {
  return fraction === null || fraction === undefined ? "not known" : `${Math.round(fraction * 100)}%`;
}
