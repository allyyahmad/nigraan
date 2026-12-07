import qrcode from "qrcode-generator";
import { useMemo } from "react";

/**
 * A QR code drawn in the page (FR-M01-12: no outside service ever sees the
 * secret). One SVG path of dark modules on a light quiet zone, in the video
 * tokens that stay the same in both themes, because a phone camera reads
 * dark on light. The size is rounded to whole pixels per module, so every
 * module is drawn the same width and none blur into their neighbours.
 */
export function QrCode({ value, label, size = 200 }: { value: string; label: string; size?: number }) {
  const { path, count } = useMemo(() => {
    const qr = qrcode(0, "M");
    qr.addData(value);
    qr.make();
    const n = qr.getModuleCount();
    let d = "";
    for (let row = 0; row < n; row++) {
      for (let col = 0; col < n; col++) {
        if (qr.isDark(row, col)) d += `M${col + 4} ${row + 4}h1v1h-1z`;
      }
    }
    return { path: d, count: n + 8 };
  }, [value]);
  const drawn = Math.max(2, Math.round(size / count)) * count;

  return (
    <svg
      role="img"
      aria-label={label}
      viewBox={`0 0 ${count} ${count}`}
      width={drawn}
      height={drawn}
      shapeRendering="crispEdges"
      className="rounded-soft bg-on-video"
    >
      <path d={path} className="fill-video" />
    </svg>
  );
}
