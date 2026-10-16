/**
 * Alert sounds, designed rather than stock beeps (DESIGN_SYSTEM.md §9).
 *
 * The SRS names two kinds of sound, and the cues keep them apart:
 *
 * - a **siren** means *act now*. FR-M06-04 sounds it when an alert has been left
 *   unattended, and NFR-PART-4 makes it the redundant channel for alerts of
 *   HIGH priority and above;
 * - a **chime** means *look*. FR-M07-03 gives HIGH a chime with its banner.
 *
 * Three cues, so an operator facing another screen knows which it was without
 * turning round:
 *
 * - **critical**: a wailing siren, a slow rise and fall, sounding until the
 *   operator acknowledges. Control-room alarm practice: an alarm keeps sounding
 *   until someone owns it.
 * - **high**: a two-tone chime, high then low, twice. Bell-like, so it reads as
 *   "look at the queue" and never as a siren.
 * - **escalation**: the same siren voice at yelp speed, four sweeps a second.
 *   The most agitated sound in the set, because the first alert has already
 *   been missed once.
 *
 * Urgency is carried by the things that research on alarm design finds people
 * hear as urgent: a faster tempo, a wider pitch sweep, and repetition. The
 * chime has none of them; the yelp has all three.
 *
 * Synthesised with Web Audio rather than shipped as files: nothing to fetch,
 * so the cues work with the internet down (NFR-PART-1), and tuning one is a
 * code change reviewed like any other.
 *
 * Browsers keep audio suspended until the page gets a user gesture. A sign-in
 * click satisfies that; **reloading a console that is already signed in does
 * not**, and the first CRITICAL after it would play nothing. F2 must show when
 * sound is not armed and arm it on the operator's first interaction.
 */

export type Cue = "critical" | "high" | "escalation";

/** Length of one unit of each cue; a looping cue repeats at this period. */
const UNIT_SECONDS: Record<Cue, number> = { critical: 1.8, high: 1.9, escalation: 2.2 };

let context: AudioContext | null = null;

function audio(): AudioContext | null {
  if (typeof window === "undefined" || !("AudioContext" in window)) return null;
  context ??= new AudioContext();
  if (context.state === "suspended") void context.resume();
  return context;
}

type Sources = AudioScheduledSourceNode[];

/** One struck bell note: a sine fundamental with a quieter inharmonic partial. */
function bell(ctx: BaseAudioContext, out: AudioNode, freq: number, at: number, sources: Sources): void {
  for (const [ratio, peak, decay] of [
    [1, 0.2, 0.9],
    [2.76, 0.05, 0.35],
  ] as const) {
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.frequency.setValueAtTime(freq * ratio, at);
    // A 5 ms attack and an exponential decay: struck, with no click.
    gain.gain.setValueAtTime(0.0001, at);
    gain.gain.exponentialRampToValueAtTime(peak, at + 0.005);
    gain.gain.exponentialRampToValueAtTime(0.0001, at + decay);
    osc.connect(gain).connect(out);
    osc.start(at);
    osc.stop(at + decay + 0.02);
    sources.push(osc);
  }
}

/**
 * A siren voice: a sawtooth, low-passed so it is urgent without being shrill,
 * swept between two pitches `sweeps` times.
 */
function siren(
  ctx: BaseAudioContext,
  out: AudioNode,
  at: number,
  duration: number,
  sweeps: number,
  sources: Sources,
): void {
  const low = 620;
  const high = 1240;
  const osc = ctx.createOscillator();
  const filter = ctx.createBiquadFilter();
  const gain = ctx.createGain();
  osc.type = "sawtooth";
  filter.type = "lowpass";
  filter.frequency.setValueAtTime(2600, at);
  const half = duration / sweeps / 2;
  osc.frequency.setValueAtTime(low, at);
  for (let i = 0; i < sweeps; i++) {
    const t = at + i * half * 2;
    osc.frequency.linearRampToValueAtTime(high, t + half);
    osc.frequency.linearRampToValueAtTime(low, t + half * 2);
  }
  gain.gain.setValueAtTime(0.0001, at);
  gain.gain.exponentialRampToValueAtTime(0.2, at + 0.04);
  gain.gain.setValueAtTime(0.2, at + duration - 0.05);
  gain.gain.exponentialRampToValueAtTime(0.0001, at + duration);
  osc.connect(filter).connect(gain).connect(out);
  osc.start(at);
  osc.stop(at + duration + 0.02);
  sources.push(osc);
}

/**
 * Schedule one unit of a cue on any audio context, from `at`. `playCue` uses it
 * live; an `OfflineAudioContext` renders it, which is how the levels are
 * checked without speakers.
 */
export function scheduleCue(
  ctx: BaseAudioContext,
  out: AudioNode,
  cue: Cue,
  at: number,
  sources: Sources = [],
): Sources {
  if (cue === "critical") {
    siren(ctx, out, at, 1.7, 1, sources);
  } else if (cue === "high") {
    for (const pair of [0, 0.85]) {
      bell(ctx, out, 880, at + pair, sources);
      bell(ctx, out, 659.25, at + pair + 0.32, sources);
    }
  } else {
    siren(ctx, out, at, 2.0, 8, sources);
  }
  return sources;
}

/**
 * Sound a cue. With `loop`, it repeats until the returned function is called,
 * which is how a CRITICAL siren runs until acknowledged. Returns `null` when
 * the browser has no audio, so the caller can say so.
 */
export function playCue(cue: Cue, { loop = false }: { loop?: boolean } = {}): (() => void) | null {
  const ctx = audio();
  if (!ctx) return null;
  const master = ctx.createGain();
  master.connect(ctx.destination);
  const sources: Sources = [];
  let timer: ReturnType<typeof setTimeout> | undefined;
  let next = ctx.currentTime + 0.02;

  const schedule = () => {
    const started = sources.length;
    scheduleCue(ctx, master, cue, next, sources);
    for (const s of sources.slice(started)) {
      s.onended = () => sources.splice(sources.indexOf(s), 1);
    }
    next += UNIT_SECONDS[cue];
    // Queue the next unit a quarter-second before this one ends, so the loop
    // has no gap however busy the main thread is.
    if (loop) timer = setTimeout(schedule, Math.max(0, (next - ctx.currentTime - 0.25) * 1000));
  };
  schedule();

  let stopped = false;
  return () => {
    if (stopped) return;
    stopped = true;
    clearTimeout(timer);
    const now = ctx.currentTime;
    master.gain.setTargetAtTime(0, now, 0.03);
    for (const s of [...sources]) {
      try {
        s.stop(now + 0.2);
      } catch {
        // Already ended.
      }
    }
    setTimeout(() => master.disconnect(), 400);
  };
}
