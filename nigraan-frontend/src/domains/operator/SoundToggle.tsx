import { Volume2, VolumeX } from "lucide-react";

import { usePreferences } from "@/app/preferences/usePreferences";

/**
 * Alert sounds on or off (FR-M07-15), kept on this browser. Off silences the
 * HIGH chime and the CRITICAL siren; the CRITICAL dialog still opens, because
 * a muted console must not also be a blind one.
 */
export function SoundToggle({ prominent = false }: { prominent?: boolean }) {
  const { sound, set } = usePreferences();
  return (
    <button
      type="button"
      aria-pressed={sound}
      onClick={() => set("sound", !sound)}
      title={
        sound
          ? "Alert sounds are on. Click to turn them off."
          : "Alert sounds are off. Click to turn them on."
      }
      className={
        prominent
          ? "flex h-7 items-center gap-1.5 rounded-tight px-2 text-caption ring-1 ring-inset ring-line-strong hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
          : "flex items-center gap-1 rounded-tight px-1.5 py-0.5 hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-focus"
      }
    >
      {sound ? <Volume2 aria-hidden className="size-3.5" /> : <VolumeX aria-hidden className="size-3.5" />}
      {sound ? "Sound on" : "Sound off"}
    </button>
  );
}
