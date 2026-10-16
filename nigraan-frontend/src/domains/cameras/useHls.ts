import { useEffect, useRef, useState } from "react";
import Hls from "hls.js";

export type HlsState = "idle" | "loading" | "playing" | "stalled" | "error" | "paused";

interface Options {
  src: string | undefined;
  enabled?: boolean;
  autoPlay?: boolean;
  /** When true, pause playback while the video is scrolled off-screen (FR-M07-01). */
  pauseOffscreen?: boolean;
}

/**
 * Manages an HLS stream on a <video> element. Prefers native HLS on Safari,
 * falls back to hls.js elsewhere. Reports lifecycle state so the caller can
 * render poster/spinner/error overlays without owning the video API.
 */
export function useHls({ src, enabled = true, autoPlay = true, pauseOffscreen = false }: Options) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [state, setState] = useState<HlsState>("idle");

  // Pause off-screen tiles to keep CPU + bandwidth in check on grids of 8+ feeds.
  useEffect(() => {
    if (!pauseOffscreen) return;
    const video = videoRef.current;
    if (!video) return;
    const obs = new IntersectionObserver(
      ([entry]) => {
        if (!entry) return;
        if (entry.isIntersecting) {
          video.play().catch(() => undefined);
        } else {
          video.pause();
        }
      },
      { threshold: 0.1 },
    );
    obs.observe(video);
    return () => obs.disconnect();
  }, [pauseOffscreen, src, enabled]);

  useEffect(() => {
    const video = videoRef.current;
    if (!video || !src || !enabled) {
      setState("idle");
      return;
    }

    setState("loading");
    let hls: Hls | null = null;
    let cancelled = false;

    const attachListeners = () => {
      const onPlaying = () => !cancelled && setState("playing");
      const onWaiting = () => !cancelled && setState("stalled");
      const onError = () => !cancelled && setState("error");
      video.addEventListener("playing", onPlaying);
      video.addEventListener("waiting", onWaiting);
      video.addEventListener("error", onError);
      return () => {
        video.removeEventListener("playing", onPlaying);
        video.removeEventListener("waiting", onWaiting);
        video.removeEventListener("error", onError);
      };
    };

    const detach = attachListeners();

    if (video.canPlayType("application/vnd.apple.mpegurl")) {
      video.src = src;
      if (autoPlay) video.play().catch(() => setState("error"));
    } else if (Hls.isSupported()) {
      hls = new Hls({ enableWorker: true, lowLatencyMode: true, backBufferLength: 30 });
      hls.loadSource(src);
      hls.attachMedia(video);
      hls.on(Hls.Events.MANIFEST_PARSED, () => {
        if (autoPlay) video.play().catch(() => setState("error"));
      });
      hls.on(Hls.Events.ERROR, (_e, data) => {
        if (data.fatal) setState("error");
      });
    } else {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- see below
      setState("error");
      //
      // **The rule is right about the shape and wrong about the remedy here.**
      // `state` is a media-event state machine whose *initial* value depends on
      // `src` and on what this browser can play, and React's answer to that is
      // to derive it during render or remount on a `key` — a change to every
      // consumer of this hook, not to this line. The frontend restructure is
      // already scheduled; doing it here would be a refactor smuggled into a
      // lint fix.
      //
      // Suppressed narrowly and with the reason written down, because the
      // alternative was what the repo had until now: an `eslint` script the
      // workflow never ran, so nothing enforced any of it.
    }

    return () => {
      cancelled = true;
      detach();
      hls?.destroy();
      video.removeAttribute("src");
      video.load();
    };
  }, [src, enabled, autoPlay]);

  return { videoRef, state };
}
