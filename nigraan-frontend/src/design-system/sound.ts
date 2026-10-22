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
 * - **critical**: a wailing siren, one slow rise and fall, repeating with a rest
 *   between until the operator acknowledges. Control-room alarm practice: an
 *   alarm keeps sounding until someone owns it.
 * - **high**: a two-tone chime, high then low, twice. Bell-like, so it reads as
 *   "look at the queue" and never as a siren.
 * - **escalation**: the same siren voice at yelp speed, nearly four sweeps a
 *   second. The most agitated sound in the set, because the first alert has
 *   already been missed once.
 *
 * **Urgent without being grating.** An operator hears these all shift, so the
 * urgency comes from tempo, pitch movement and repetition rather than from
 * volume or harshness:
 *
 * - the siren voice is a low-passed triangle wave, not a sawtooth. Most of what
 *   makes an alarm unpleasant is energy at 2 to 4 kHz, where hearing is most
 *   sensitive; a triangle has little there;
 * - the sweep stays between 560 and 1000 Hz;
 * - a looping CRITICAL rests between wails, and starts 6 dB down, rising 2 dB a
 *   repeat to full. An operator who acknowledges at once hears it softly; one
 *   who does not hears it grow.
 *
 * Synthesised with Web Audio rather than shipped as files: nothing to fetch,
 * so the cues work with the internet down (NFR-PART-1), and tuning one is a
 * code change reviewed like any other.
 *
 * Browsers keep audio suspended until the page gets a user gesture. A sign-in
 * click satisfies that; **reloading a console that is already signed in does
 * not**, and the first CRITICAL after it would play nothing. F3 must show when
 * sound is not armed and arm it on the operator's first interaction.
 */

export type Cue = "critical" | "high" | "escalation";

/** Period of each cue; a looping cue repeats at this interval. CRITICAL's 1.7 s wail rests 1.5 s. */
const PERIOD_SECONDS: Record<Cue, number> = { critical: 3.2, high: 1.9, escalation: 1.8 };

/** Peak amplitude of the siren voice at full level. */
const SIREN_PEAK = 0.12;

let context: AudioContext | null = null;

function audio(): AudioContext | null {
  if (typeof window === "undefined" || !("AudioContext" in window)) return null;
  context ??= new AudioContext();
  if (context.state === "suspended") void context.resume();
  return context;
}

/**
 * Whether a cue would be heard now. False until the page has had a gesture
 * since it loaded (a reload of a signed-in console has had none), so the
 * console can say so and ask for one click (F3; DESIGN_SYSTEM.md §13).
 */
export function soundArmed(): boolean {
  return typeof window !== "undefined" && "AudioContext" in window && context?.state === "running";
}

/** Arm sound from inside a user gesture's handler; resolves once it runs. */
export async function armSound(): Promise<boolean> {
  const ctx = audio();
  if (!ctx) return false;
  if (ctx.state !== "running") await ctx.resume().catch(() => undefined);
  return ctx.state === "running";
}

type Sources = AudioScheduledSourceNode[];

/** One struck bell note: a sine fundamental with a quieter inharmonic partial. */
function bell(ctx: BaseAudioContext, out: AudioNode, freq: number, at: number, sources: Sources): void {
  for (const [ratio, peak, decay] of [
    [1, 0.11, 0.9],
    [2.76, 0.02, 0.3],
  ] as const) {
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.frequency.setValueAtTime(freq * ratio, at);
    // An 8 ms attack and an exponential decay: struck, with no click.
    gain.gain.setValueAtTime(0.0001, at);
    gain.gain.exponentialRampToValueAtTime(peak, at + 0.008);
    gain.gain.exponentialRampToValueAtTime(0.0001, at + decay);
    osc.connect(gain).connect(out);
    osc.start(at);
    osc.stop(at + decay + 0.02);
    sources.push(osc);
  }
}

/** The siren voice: a low-passed triangle swept between two pitches `sweeps` times. */
function siren(
  ctx: BaseAudioContext,
  out: AudioNode,
  at: number,
  duration: number,
  sweeps: number,
  sources: Sources,
): void {
  const low = 560;
  const high = 1000;
  const osc = ctx.createOscillator();
  const filter = ctx.createBiquadFilter();
  const gain = ctx.createGain();
  osc.type = "triangle";
  filter.type = "lowpass";
  filter.frequency.setValueAtTime(1800, at);
  const half = duration / sweeps / 2;
  osc.frequency.setValueAtTime(low, at);
  for (let i = 0; i < sweeps; i++) {
    const t = at + i * half * 2;
    osc.frequency.linearRampToValueAtTime(high, t + half);
    osc.frequency.linearRampToValueAtTime(low, t + half * 2);
  }
  gain.gain.setValueAtTime(0.0001, at);
  gain.gain.exponentialRampToValueAtTime(SIREN_PEAK, at + 0.06);
  gain.gain.setValueAtTime(SIREN_PEAK, at + duration - 0.08);
  gain.gain.exponentialRampToValueAtTime(0.0001, at + duration);
  osc.connect(filter).connect(gain).connect(out);
  osc.start(at);
  osc.stop(at + duration + 0.02);
  sources.push(osc);
}

/**
 * Schedule one unit of a cue on any audio context, from `at`, at full level.
 * `playCue` uses it live; an `OfflineAudioContext` renders it, which is how the
 * levels are checked without speakers.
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
      bell(ctx, out, 660, at + pair, sources);
      bell(ctx, out, 495, at + pair + 0.32, sources);
    }
  } else {
    siren(ctx, out, at, 1.6, 6, sources);
  }
  return sources;
}

/**
 * Level of the `n`th unit of a cue, 0 to 1. A looping CRITICAL starts at half
 * amplitude (−6 dB) and rises about 2 dB a repeat, reaching full on the fourth.
 */
export function unitLevel(cue: Cue, n: number): number {
  return cue === "critical" ? Math.min(1, 0.5 * 1.26 ** n) : 1;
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
  let n = 0;

  const schedule = () => {
    master.gain.setValueAtTime(unitLevel(cue, n++), next);
    const started = sources.length;
    scheduleCue(ctx, master, cue, next, sources);
    for (const s of sources.slice(started)) {
      s.onended = () => sources.splice(sources.indexOf(s), 1);
    }
    next += PERIOD_SECONDS[cue];
    // Queue the next unit a quarter-second early, so the loop keeps time
    // however busy the main thread is.
    if (loop) timer = setTimeout(schedule, Math.max(0, (next - ctx.currentTime - 0.25) * 1000));
  };
  schedule();

  let stopped = false;
  return () => {
    if (stopped) return;
    stopped = true;
    clearTimeout(timer);
    const now = ctx.currentTime;
    master.gain.cancelScheduledValues(now);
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
