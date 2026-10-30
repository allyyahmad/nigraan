/**
 * Self-hosted type (DESIGN_SYSTEM.md §6). All OFL; nothing loads from a CDN,
 * because the console has to work with the internet link down (NFR-PART-1).
 *
 * - **Atkinson Hyperlegible Next** for the interface. The Braille Institute
 *   drew it so that characters cannot be mistaken for one another: I, l and 1
 *   differ, and zero is slashed. An operator twelve hours into a night shift
 *   reads with tired eyes, and a camera ID read wrong is a guard sent to the
 *   wrong gate.
 * - **Atkinson Hyperlegible Mono**, its companion, for machine data only: IDs,
 *   coordinates and the timestamp burned over video.
 * - **Noto Nastaliq Urdu** for Urdu prose, the script Urdu readers expect.
 * - **Noto Sans Arabic** for short Urdu labels, where Nastaliq's height breaks
 *   dense layouts.
 */

import "@fontsource-variable/atkinson-hyperlegible-next/index.css";
import "@fontsource-variable/atkinson-hyperlegible-mono/index.css";
import "@fontsource/noto-nastaliq-urdu/400.css";
import "@fontsource/noto-nastaliq-urdu/600.css";
import "@fontsource/noto-sans-arabic/400.css";
import "@fontsource/noto-sans-arabic/500.css";
import "@fontsource/noto-sans-arabic/600.css";
