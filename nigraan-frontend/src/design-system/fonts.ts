/**
 * Self-hosted type — F0 (docs/FRONTEND_PLAN.md §3.3). All OFL; nothing loads
 * from a CDN, because the console has to work with the internet link down
 * (NFR-PART-1).
 *
 * - **Archivo**, with its width axis (62–125 %): condensed in queues and dense
 *   tables, normal elsewhere. `wdth.css` carries both weight and width.
 * - **IBM Plex Mono** for IDs, timestamps, confidence and coordinates.
 * - **Noto Nastaliq Urdu** for Urdu prose, the script Urdu readers expect.
 * - **Noto Sans Arabic** for short Urdu labels, where Nastaliq's height breaks
 *   dense layouts.
 */

import "@fontsource-variable/archivo/wdth.css";
import "@fontsource/ibm-plex-mono/400.css";
import "@fontsource/ibm-plex-mono/500.css";
import "@fontsource/noto-nastaliq-urdu/400.css";
import "@fontsource/noto-nastaliq-urdu/600.css";
import "@fontsource/noto-sans-arabic/400.css";
import "@fontsource/noto-sans-arabic/500.css";
import "@fontsource/noto-sans-arabic/600.css";
