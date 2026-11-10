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
 * Manages an HLS stream on a <video> element. Uses hls.js wherever it runs and
 * native HLS where it cannot (iPhone Safari). Reports lifecycle state so the caller can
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

    // hls.js first. Current Chrome also answers `canPlayType` for HLS, then
    // cannot parse the gateway's low-latency stream, so asking the browser
    // first left every full-size camera on a spinner. iPhone Safari has no
    // hls.js support (no MSE) and plays this natively.
    if (Hls.isSupported()) {
      hls = new Hls({ enableWorker: true, lowLatencyMode: true, backBufferLength: 30 });
      hls.loadSource(src);
      hls.attachMedia(video);
      hls.on(Hls.Events.MANIFEST_PARSED, () => {
        if (autoPlay) video.play().catch(() => setState("error"));
      });
      hls.on(Hls.Events.ERROR, (_e, data) => {
        if (data.fatal) setState("error");
      });
    } else if (video.canPlayType("application/vnd.apple.mpegurl")) {
      video.src = src;
      if (autoPlay) video.play().catch(() => setState("error"));
    } else {
      setState("error");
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
