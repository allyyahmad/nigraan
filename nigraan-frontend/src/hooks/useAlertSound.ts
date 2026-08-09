import { useCallback, useEffect, useRef } from "react";

/**
 * Plays a 3-tone urgent alert chime via the Web Audio API.
 * No external audio file required.
 */
export const useAlertSound = () => {
  const ctxRef = useRef<AudioContext | null>(null);

  const ensureCtx = () => {
    if (!ctxRef.current) {
      // Safari still exposes the prefixed constructor and no lib.dom type covers it.
      const legacy = window as Window & { webkitAudioContext?: typeof AudioContext };
      const Ctor = window.AudioContext || legacy.webkitAudioContext;
      if (!Ctor) return null;
      ctxRef.current = new Ctor();
    }
    if (ctxRef.current.state === "suspended") {
      ctxRef.current.resume().catch(() => {});
    }
    return ctxRef.current;
  };

  const playBeep = useCallback((freq: number, startAt: number, duration = 0.18, gain = 0.18) => {
    const ctx = ensureCtx();
    if (!ctx) return;
    const osc = ctx.createOscillator();
    const g = ctx.createGain();
    osc.type = "square";
    osc.frequency.value = freq;
    g.gain.setValueAtTime(0, ctx.currentTime + startAt);
    g.gain.linearRampToValueAtTime(gain, ctx.currentTime + startAt + 0.01);
    g.gain.linearRampToValueAtTime(0, ctx.currentTime + startAt + duration);
    osc.connect(g).connect(ctx.destination);
    osc.start(ctx.currentTime + startAt);
    osc.stop(ctx.currentTime + startAt + duration + 0.02);
  }, []);

  const play = useCallback(() => {
    // Three rising urgent beeps
    playBeep(880, 0);
    playBeep(1175, 0.22);
    playBeep(1480, 0.44, 0.28, 0.22);
  }, [playBeep]);

  useEffect(
    () => () => {
      ctxRef.current?.close().catch(() => {});
    },
    [],
  );

  return play;
};
