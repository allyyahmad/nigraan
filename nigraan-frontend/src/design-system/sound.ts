/**
 * Alert sounds — designed, not stock beeps (FRONTEND_PLAN §3.4).
 *
 * FR-M07-03 asks for an audible chime on HIGH; NFR-PART-4 for a siren on the
 * operator dashboard as the redundant channel; FR-M06-04 for a siren when an
 * alert goes unattended. Three cues, each with a **different shape**, so an
 * operator facing another screen knows which it was without turning round:
 *
 * - **critical** — an alternating hi-lo pair, three times. Urgent, and the only
 *   cue that repeats.
 * - **high** — one rising two-note chime. Noticeable, not alarming.
 * - **escalation** — a rising sweep, twice: "this has been waiting too long".
 *
 * Synthesised with Web Audio rather than shipped as files: nothing to fetch,
 * so the cues work with the internet down (NFR-PART-1), and tuning one is a
 * code change reviewed like any other.
 *
 * Browsers keep audio suspended until the page gets a user gesture. A sign-in
 * click satisfies that; **reloading a console that is already signed in does
 * not**, and the first CRITICAL after it would play nothing. F2 must show when
 * sound is not armed and arm it on the operator's first interaction —
 * `playCue` cannot fix this from here (DESIGN_SYSTEM.md §9).
 */

export type Cue = "critical" | "high" | "escalation";

let context: AudioContext | null = null;

function audio(): AudioContext | null {
  if (typeof window === "undefined" || !("AudioContext" in window)) return null;
  context ??= new AudioContext();
  if (context.state === "suspended") void context.resume();
  return context;
}

function tone(
  ctx: AudioContext,
  freq: number,
  start: number,
  duration: number,
  type: OscillatorType = "sine",
  peak = 0.16,
): void {
  const osc = ctx.createOscillator();
  const gain = ctx.createGain();
  osc.type = type;
  osc.frequency.setValueAtTime(freq, start);
  // Fast attack, exponential release: a clean onset without a click.
  gain.gain.setValueAtTime(0.0001, start);
  gain.gain.exponentialRampToValueAtTime(peak, start + 0.008);
  gain.gain.exponentialRampToValueAtTime(0.0001, start + duration);
  osc.connect(gain).connect(ctx.destination);
  osc.start(start);
  osc.stop(start + duration + 0.02);
}

function sweep(ctx: AudioContext, from: number, to: number, start: number, duration: number): void {
  const osc = ctx.createOscillator();
  const gain = ctx.createGain();
  osc.type = "triangle";
  osc.frequency.setValueAtTime(from, start);
  osc.frequency.exponentialRampToValueAtTime(to, start + duration);
  gain.gain.setValueAtTime(0.0001, start);
  gain.gain.exponentialRampToValueAtTime(0.14, start + 0.03);
  gain.gain.setValueAtTime(0.14, start + duration - 0.06);
  gain.gain.exponentialRampToValueAtTime(0.0001, start + duration);
  osc.connect(gain).connect(ctx.destination);
  osc.start(start);
  osc.stop(start + duration + 0.02);
}

/** Play a cue. Returns false when the browser has no audio, so callers can say so. */
export function playCue(cue: Cue): boolean {
  const ctx = audio();
  if (!ctx) return false;
  const t = ctx.currentTime + 0.02;
  if (cue === "critical") {
    for (let i = 0; i < 3; i++) {
      tone(ctx, 880, t + i * 0.32, 0.14, "triangle");
      tone(ctx, 659.25, t + i * 0.32 + 0.16, 0.14, "triangle");
    }
  } else if (cue === "high") {
    tone(ctx, 659.25, t, 0.22);
    tone(ctx, 987.77, t + 0.12, 0.4);
  } else {
    sweep(ctx, 440, 880, t, 0.55);
    sweep(ctx, 440, 880, t + 0.7, 0.55);
  }
  return true;
}
