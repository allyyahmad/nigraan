import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { AnimatePresence, motion, useScroll, useSpring } from "framer-motion";
import {
  ArrowRight,
  ArrowUpRight,
  Camera,
  CheckCircle2,
  Cpu,
  Eye,
  Fingerprint,
  Map as MapIcon,
  Pause,
  Radar,
  Radio,
  Shield,
  ShieldCheck,
  Smartphone,
  Sparkles,
  TrendingUp,
  WifiOff,
  Zap,
} from "lucide-react";

import { useAppSelector } from "../store";
import { HOME_ROUTE_BY_ROLE } from "../lib/utils";
import { ThemeToggle } from "../components/ThemeToggle";

/* ────────────────────────────────────────────────────────────────────────── */
/* Crime classes — feeds the marquee + terminal in sync                      */
/* ────────────────────────────────────────────────────────────────────────── */
const CRIME_CLASSES = ["FIGHTING", "ASSAULT", "ROBBERY", "SHOOTING", "INTRUSION"] as const;

/* Deterministic 0..1 pseudo-random — keeps render pure under React 19. */
function det(i: number, salt = 1): number {
  const x = Math.sin(i * 12.9898 + salt * 78.233) * 43758.5453;
  return x - Math.floor(x);
}

/* ────────────────────────────────────────────────────────────────────────── */
/* Brand mark — animated radar/aperture                                      */
/* ────────────────────────────────────────────────────────────────────────── */
function BrandMark({ size = 28 }: { size?: number }) {
  return (
    <span className="relative inline-flex" style={{ width: size, height: size }}>
      <svg viewBox="0 0 32 32" className="h-full w-full">
        <defs>
          <linearGradient id="mark-grad" x1="0" y1="0" x2="32" y2="32" gradientUnits="userSpaceOnUse">
            <stop offset="0" stopColor="#5B82F8" />
            <stop offset="1" stopColor="#A4BBFC" />
          </linearGradient>
        </defs>
        <circle
          cx="16"
          cy="16"
          r="14"
          stroke="url(#mark-grad)"
          strokeWidth="1.2"
          fill="none"
          opacity="0.55"
        />
        <circle cx="16" cy="16" r="9" stroke="url(#mark-grad)" strokeWidth="1.2" fill="none" opacity="0.85" />
        <circle cx="16" cy="16" r="3" fill="url(#mark-grad)" />
      </svg>
      <motion.span
        aria-hidden
        className="absolute inset-0"
        style={{ originX: "50%", originY: "50%" }}
        animate={{ rotate: 360 }}
        transition={{ duration: 6, ease: "linear", repeat: Infinity }}
      >
        <svg viewBox="0 0 32 32" className="h-full w-full">
          <defs>
            <linearGradient id="sweep" x1="16" y1="16" x2="32" y2="16" gradientUnits="userSpaceOnUse">
              <stop offset="0" stopColor="#5B82F8" stopOpacity="0.0" />
              <stop offset="1" stopColor="#5B82F8" stopOpacity="0.95" />
            </linearGradient>
          </defs>
          <path d="M16 16 L30 12 A14 14 0 0 1 30 20 Z" fill="url(#sweep)" />
        </svg>
      </motion.span>
    </span>
  );
}

/* ────────────────────────────────────────────────────────────────────────── */
/* Headroom-style auto-hide on scroll                                        */
/* ────────────────────────────────────────────────────────────────────────── */
function useHideOnScroll(idleMs = 2800) {
  const [hidden, setHidden] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const lastY = useRef(0);
  const idle = useRef<number | null>(null);

  useEffect(() => {
    const armIdle = () => {
      if (idle.current) window.clearTimeout(idle.current);
      idle.current = window.setTimeout(() => {
        if (window.scrollY > 64) setHidden(true);
      }, idleMs);
    };

    const onScroll = () => {
      const y = window.scrollY;
      const dy = y - lastY.current;
      setScrolled(y > 8);

      if (y < 32) {
        setHidden(false);
      } else if (dy > 6) {
        setHidden(true); // scrolling down
      } else if (dy < -6) {
        setHidden(false); // scrolling up
      }
      lastY.current = y;
      armIdle();
    };

    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    // Reveal on any pointer activity (so a quiet hover near the top brings it back)
    const onMove = (e: MouseEvent) => {
      if (e.clientY < 80) setHidden(false);
    };
    window.addEventListener("mousemove", onMove);

    return () => {
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("mousemove", onMove);
      if (idle.current) window.clearTimeout(idle.current);
    };
  }, [idleMs]);

  return { hidden, scrolled };
}

/* ────────────────────────────────────────────────────────────────────────── */
/* Top navigation                                                            */
/* ────────────────────────────────────────────────────────────────────────── */
function Nav() {
  const user = useAppSelector((s) => s.auth.user);
  const navigate = useNavigate();
  const { hidden, scrolled } = useHideOnScroll();

  const ctaTarget = user ? HOME_ROUTE_BY_ROLE[user.role] : "/login";

  return (
    <motion.header
      initial={{ y: -80, opacity: 0 }}
      animate={{ y: hidden ? -96 : 0, opacity: 1 }}
      transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}
      className="fixed inset-x-0 top-0 z-40 px-3 pt-3 sm:px-5 sm:pt-4"
    >
      <div
        className={`mx-auto flex h-14 max-w-[1320px] items-center gap-6 rounded-full border px-2 pl-5 pr-2 transition-colors ${
          scrolled
            ? "border-foreground/10 bg-background/85 shadow-[0_10px_40px_-12px_hsl(var(--foreground)/0.18)] backdrop-blur-2xl"
            : "border-foreground/8 bg-background/55 backdrop-blur-xl"
        }`}
      >
        <Link to="/" className="flex items-center gap-2.5 text-foreground">
          <BrandMark />
          <span className="text-[15px] font-semibold tracking-tight">Nigraan</span>
        </Link>

        <nav className="ml-auto hidden items-center gap-7 text-sm text-foreground/70 lg:flex">
          {[
            ["How it works", "#how"],
            ["Pipeline", "#pipeline"],
            ["Roles", "#roles"],
            ["Offline", "#offline"],
          ].map(([label, href]) => (
            <a key={href} href={href} className="transition-colors hover:text-foreground">
              {label}
            </a>
          ))}
        </nav>

        {/* CTA cluster — sign-in (text) · demo (filled) · theme toggle (far right) */}
        <div className="ml-auto flex items-center gap-3 lg:ml-0">
          {!user && (
            <Link
              to="/login"
              className="hidden text-sm font-medium text-foreground/70 transition-colors hover:text-foreground sm:inline"
            >
              Sign in
            </Link>
          )}
          <button
            onClick={() => navigate(ctaTarget)}
            className="group relative inline-flex items-center gap-1.5 overflow-hidden rounded-full bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground shadow-[0_4px_18px_-4px_hsl(var(--primary)/0.55)] transition-transform hover:scale-[1.02]"
          >
            <span className="relative z-10">{user ? "Open dashboard" : "Get a demo"}</span>
            <ArrowRight className="relative z-10 h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
            <span className="absolute inset-0 -translate-x-full bg-gradient-to-r from-transparent via-foreground/30 to-transparent transition-transform duration-700 group-hover:translate-x-full" />
          </button>
          <span aria-hidden className="hidden h-5 w-px bg-foreground/10 sm:block" />
          <ThemeToggle />
        </div>
      </div>
    </motion.header>
  );
}

/* ────────────────────────────────────────────────────────────────────────── */
/* Hero — Agents-style two-column with framed showcase card                  */
/* ────────────────────────────────────────────────────────────────────────── */
function Hero() {
  return (
    <section className="relative px-3 pt-24 sm:px-5 sm:pt-28">
      <div className="mx-auto max-w-[1440px]">
        <div
          className="relative overflow-hidden rounded-[28px] border"
          style={{
            background: "hsl(var(--hero-card))",
            color: "hsl(var(--hero-card-foreground))",
            borderColor: "hsl(var(--hero-card-border))",
          }}
        >
          {/* subtle radial halo top-right */}
          <div
            aria-hidden
            className="pointer-events-none absolute inset-0"
            style={{
              background:
                "radial-gradient(ellipse 60% 50% at 80% 0%, hsl(var(--primary)/0.18), transparent 60%)",
            }}
          />
          {/* faint grid mask */}
          <div
            aria-hidden
            className="pointer-events-none absolute inset-0 opacity-[0.06]"
            style={{
              backgroundImage:
                "linear-gradient(currentColor 1px, transparent 1px), linear-gradient(90deg, currentColor 1px, transparent 1px)",
              backgroundSize: "64px 64px",
              maskImage: "radial-gradient(ellipse at center, black 30%, transparent 75%)",
              WebkitMaskImage: "radial-gradient(ellipse at center, black 30%, transparent 75%)",
            }}
          />

          <div className="relative grid items-center gap-12 px-6 py-14 sm:px-10 sm:py-20 lg:grid-cols-[1.05fr_1fr] lg:gap-16 lg:px-16 lg:py-24">
            {/* LEFT — text */}
            <div className="max-w-xl">
              <motion.div
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.5 }}
                className="inline-flex items-center gap-2 rounded-full border border-current/20 bg-current/[0.05] px-3 py-1 font-mono text-[10.5px] uppercase tracking-[0.18em] text-current/85 backdrop-blur"
              >
                <span className="relative flex h-1.5 w-1.5">
                  <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-warning opacity-75" />
                  <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-warning" />
                </span>
                On-premises AI surveillance
              </motion.div>

              <motion.h1
                initial={{ opacity: 0, y: 18 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.7, delay: 0.08 }}
                className="mt-8 font-serif text-[68px] font-medium leading-[0.92] tracking-[-0.025em] sm:text-[88px] lg:text-[124px]"
              >
                Vigilance.
              </motion.h1>

              <motion.p
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.6, delay: 0.18 }}
                className="mt-7 max-w-[24rem] text-[15px] leading-relaxed text-current/65"
              >
                Real-time AI detection for cameras you already own.
              </motion.p>

              <motion.div
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.5, delay: 0.28 }}
                className="mt-10 flex flex-wrap items-center gap-1"
              >
                <a
                  href="#cta"
                  className="group relative inline-flex items-center gap-2 overflow-hidden rounded-full bg-warning px-6 py-3 text-sm font-semibold text-warning-foreground shadow-[0_6px_24px_-6px_hsl(var(--warning)/0.45)] transition-transform hover:scale-[1.02]"
                >
                  <span className="relative z-10">Schedule a demo</span>
                  <ArrowRight className="relative z-10 h-4 w-4 transition-transform group-hover:translate-x-0.5" />
                  <span className="absolute inset-0 -translate-x-full bg-gradient-to-r from-transparent via-white/30 to-transparent transition-transform duration-700 group-hover:translate-x-full" />
                </a>
                <a
                  href="#pipeline"
                  className="group inline-flex items-center gap-2 px-4 py-3 text-sm font-medium text-current/70 transition-colors hover:text-current"
                >
                  See how it works
                  <ArrowRight className="h-3.5 w-3.5 opacity-60 transition-transform group-hover:translate-x-0.5" />
                </a>
              </motion.div>
            </div>

            {/* RIGHT — showcase */}
            <HeroShowcase />
          </div>
        </div>
      </div>
    </section>
  );
}

/* ── Stylized product showcase (replaces the busy product mock) ────────── */
function HeroShowcase() {
  return (
    <div className="relative mx-auto w-full max-w-[460px]">
      {/* Top: 3 concept circles with sparkle decorations */}
      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.6, delay: 0.35 }}
        className="relative flex items-center justify-center gap-3"
      >
        <ConceptCircle icon={Eye} />
        <ConceptCircle icon={Camera} />
        <ConceptCircle icon={ShieldCheck} />

        <Sparkles className="absolute -left-2 -top-3 h-3.5 w-3.5 text-current/40" aria-hidden />
        <Sparkles className="absolute -right-3 top-1 h-3 w-3 text-warning/80" aria-hidden />
      </motion.div>

      {/* DETECT / VERIFY / DISPATCH */}
      <motion.div
        initial={{ opacity: 0, y: 12 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.6, delay: 0.5 }}
        className="mt-8 flex items-center justify-center gap-2"
      >
        <StagePill label="DETECT" />
        <StagePill label="VERIFY" active />
        <StagePill label="DISPATCH" />
      </motion.div>

      {/* Alert card */}
      <motion.div
        initial={{ opacity: 0, y: 14 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.7, delay: 0.65 }}
        className="mt-6 rounded-2xl border border-current/15 bg-current/[0.04] p-4 backdrop-blur-sm"
      >
        <div className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-[0.2em] text-current/50">
          <span className="relative flex h-1.5 w-1.5">
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-destructive opacity-75" />
            <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-destructive" />
          </span>
          Alert · CAM-04 · Lobby
        </div>
        <p className="mt-2 font-serif text-[20px] font-medium leading-tight">Intrusion detected · 0.94</p>
        <div className="mt-4 flex items-center gap-2">
          <span className="rounded-full bg-success/90 px-3 py-1 font-mono text-[10px] font-semibold uppercase tracking-wider text-success-foreground">
            Verify
          </span>
          <span className="rounded-full border border-current/20 px-3 py-1 font-mono text-[10px] font-semibold uppercase tracking-wider text-current/75">
            Evidence
          </span>
          <span className="ml-auto font-mono text-[10px] text-current/40">+2s</span>
        </div>
      </motion.div>

      {/* Crime class chips */}
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.6, delay: 0.8 }}
        className="mt-7 flex flex-wrap items-center justify-center gap-1.5"
      >
        {CRIME_CLASSES.map((c) => (
          <span
            key={c}
            className="rounded-full border border-current/15 bg-current/[0.03] px-2.5 py-1 font-mono text-[9.5px] uppercase tracking-[0.16em] text-current/70"
          >
            {c}
          </span>
        ))}
      </motion.div>
    </div>
  );
}

function ConceptCircle({ icon: Icon }: { icon: typeof Eye }) {
  return (
    <span className="flex h-14 w-14 items-center justify-center rounded-full border border-current/20 bg-current/[0.05] backdrop-blur">
      <Icon className="h-5 w-5 text-current/85" />
    </span>
  );
}

function StagePill({ label, active }: { label: string; active?: boolean }) {
  if (active) {
    return (
      <span className="inline-flex items-center gap-2 rounded-full bg-warning px-4 py-1.5 font-mono text-[11px] font-bold uppercase tracking-[0.16em] text-warning-foreground shadow-[0_4px_16px_-4px_hsl(var(--warning)/0.45)]">
        <span className="h-1.5 w-1.5 rounded-full bg-warning-foreground" />
        {label}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center rounded-full border border-current/15 bg-current/[0.04] px-4 py-1.5 font-mono text-[11px] font-medium uppercase tracking-[0.16em] text-current/65">
      {label}
    </span>
  );
}

/* ────────────────────────────────────────────────────────────────────────── */
/* Stat strip below hero                                                     */
/* ────────────────────────────────────────────────────────────────────────── */
function StatStrip() {
  const items = [
    { kpi: "< 3s", label: "Detection latency, end-to-end" },
    { kpi: "< 1%", label: "Frames reach the heavy model" },
    { kpi: "5", label: "Crime classes recognised" },
    { kpi: "0", label: "Cloud dependencies for core flow" },
  ];
  return (
    <section className="relative border-y border-foreground/5 bg-card">
      <div className="mx-auto grid max-w-[1440px] grid-cols-2 divide-x divide-foreground/5 px-5 sm:px-8 md:grid-cols-4 lg:px-12">
        {items.map((it, i) => (
          <motion.div
            key={it.kpi}
            initial={{ opacity: 0, y: 14 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: "-80px" }}
            transition={{ delay: i * 0.08, duration: 0.6 }}
            className="px-6 py-7"
          >
            <p className="font-serif text-3xl font-medium tracking-tight text-foreground sm:text-4xl">
              {it.kpi}
            </p>
            <p className="mt-1 text-xs text-foreground/55">{it.label}</p>
          </motion.div>
        ))}
      </div>
    </section>
  );
}

/* ────────────────────────────────────────────────────────────────────────── */
/* Section: The Three Problems                                               */
/* ────────────────────────────────────────────────────────────────────────── */
function Problems() {
  const items = [
    {
      icon: Eye,
      title: "Detection gap",
      body: "A two-person night shift cannot stay vigilant across 30 camera tiles. Operator attention measurably collapses inside 20 minutes.",
    },
    {
      icon: Radar,
      title: "Night-time blindness",
      body: "Standard cameras and motion analytics fall apart in low light — exactly when most premise crimes occur.",
    },
    {
      icon: Radio,
      title: "Communication delay",
      body: "Even when something is spotted, alerting field guards is a phone call: no evidence attached, no record kept.",
    },
  ];
  return (
    <section id="how" className="relative py-28">
      <div className="mx-auto max-w-[1440px] px-5 sm:px-8 lg:px-12">
        <SectionLabel kicker="The problem" title="Most CCTV is a passive evidence archive." />
        <div className="mt-16 grid gap-6 md:grid-cols-3">
          {items.map((it, i) => (
            <motion.div
              key={it.title}
              initial={{ opacity: 0, y: 24 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, margin: "-100px" }}
              transition={{ delay: i * 0.1, duration: 0.7 }}
              className="group relative overflow-hidden rounded-2xl border border-foreground/8 bg-gradient-to-b from-white/[0.03] to-transparent p-7 transition-colors hover:border-primary/25"
            >
              <div className="mb-5 inline-flex h-10 w-10 items-center justify-center rounded-xl bg-foreground/[0.04] text-primary transition-colors group-hover:bg-primary/10">
                <it.icon className="h-5 w-5" />
              </div>
              <h3 className="font-serif text-2xl font-medium text-foreground">{it.title}</h3>
              <p className="mt-3 text-sm leading-relaxed text-foreground/60">{it.body}</p>
              <span className="absolute -right-10 -top-10 h-32 w-32 rounded-full bg-primary/10 opacity-0 blur-2xl transition-opacity group-hover:opacity-100" />
            </motion.div>
          ))}
        </div>
      </div>
    </section>
  );
}

function SectionLabel({ kicker, title }: { kicker: string; title: string }) {
  return (
    <div className="max-w-3xl">
      <motion.p
        initial={{ opacity: 0, y: 8 }}
        whileInView={{ opacity: 1, y: 0 }}
        viewport={{ once: true }}
        transition={{ duration: 0.5 }}
        className="mb-3 font-mono text-[11px] uppercase tracking-[0.22em] text-primary/85"
      >
        {kicker}
      </motion.p>
      <motion.h2
        initial={{ opacity: 0, y: 16 }}
        whileInView={{ opacity: 1, y: 0 }}
        viewport={{ once: true }}
        transition={{ duration: 0.7 }}
        className="text-balance font-serif text-4xl font-medium leading-[1.05] tracking-tight text-foreground sm:text-5xl"
      >
        {title}
      </motion.h2>
    </div>
  );
}

/* ────────────────────────────────────────────────────────────────────────── */
/* Section: The Pipeline animation                                           */
/* ────────────────────────────────────────────────────────────────────────── */
function Pipeline() {
  const stages = [
    { name: "Ingest", detail: "30 fps · RTSP", survive: 1.0 },
    { name: "Frame skip", detail: "1 of N kept", survive: 0.33 },
    { name: "Motion", detail: "MOG2 gate", survive: 0.18 },
    { name: "Person", detail: "YOLOv8n", survive: 0.09 },
    { name: "Chaos", detail: "Optical flow", survive: 0.04 },
    { name: "Tier-1", detail: "EfficientNet", survive: 0.018 },
    { name: "Aggregate", detail: "8-of-10 vote", survive: 0.012 },
    { name: "Tier-2", detail: "VideoMAE", survive: 0.008 },
    { name: "Triage", detail: "HIGH / MED / LOW", survive: 0.008 },
  ];

  return (
    <section id="pipeline" className="relative overflow-hidden py-28">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_center,hsl(var(--primary)/0.08),transparent_70%)]" />
      <div className="mx-auto max-w-[1440px] px-5 sm:px-8 lg:px-12">
        <div className="flex flex-col items-start justify-between gap-6 md:flex-row md:items-end">
          <SectionLabel
            kicker="Why it runs on a mini-PC"
            title="A multi-stage funnel that drops 99% of frames before the heavy model ever wakes up."
          />
          <p className="max-w-sm text-sm text-foreground/55">
            Each gate kills work that doesn&rsquo;t deserve a GPU. What survives is rare, urgent, and worth
            verifying.
          </p>
        </div>

        <div className="mt-14 overflow-hidden rounded-3xl border border-foreground/8 bg-gradient-to-b from-white/[0.02] to-transparent p-6 sm:p-10">
          <div className="grid grid-cols-9 gap-1 font-mono text-[10px] uppercase tracking-wider text-foreground/45">
            {stages.map((s) => (
              <div key={s.name} className="text-center">
                <div className="text-primary/85">{s.name}</div>
                <div className="mt-0.5 text-[9px] text-foreground/30">{s.detail}</div>
              </div>
            ))}
          </div>

          <div className="relative mt-6 h-[280px]">
            <PipelineLane stages={stages} />
          </div>

          <div className="mt-8 grid grid-cols-9 gap-1">
            {stages.map((s, i) => (
              <div key={i} className="relative h-1 overflow-hidden rounded-full bg-foreground/10">
                <motion.span
                  initial={{ scaleX: 0 }}
                  whileInView={{ scaleX: s.survive }}
                  viewport={{ once: true }}
                  transition={{ duration: 1.2, delay: 0.2 + i * 0.08, ease: "easeOut" }}
                  className="absolute inset-y-0 left-0 origin-left rounded-full bg-gradient-to-r from-[#A4BBFC] to-[#5B82F8]"
                />
              </div>
            ))}
          </div>
          <div className="mt-3 grid grid-cols-9 gap-1 text-center font-mono text-[10px] text-foreground/55">
            {stages.map((s, i) => (
              <div key={i} className="tabular-nums">
                {Math.round(s.survive * 100)}%
              </div>
            ))}
          </div>

          <motion.div
            initial={{ opacity: 0, y: 12 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true }}
            transition={{ duration: 0.7 }}
            className="mt-10 flex flex-col items-center gap-3 rounded-xl border border-primary/20 bg-primary/[0.04] py-5 text-center"
          >
            <span className="font-mono text-[11px] uppercase tracking-[0.2em] text-primary/90">Result</span>
            <p className="max-w-md text-balance font-serif text-2xl text-foreground">
              From <span className="tabular-nums">100</span> frames per second per camera, fewer than{" "}
              <span className="text-primary tabular-nums">1</span> ever wake the heavy model.
            </p>
          </motion.div>
        </div>
      </div>
    </section>
  );
}

function PipelineLane({ stages }: { stages: { survive: number }[] }) {
  const particles = useMemo(
    () =>
      Array.from({ length: 30 }, (_, i) => ({
        id: i,
        delay: (i * 0.2) % 6,
        seed: det(i, 3),
        track: det(i, 11),
      })),
    [],
  );

  return (
    <>
      {stages.map((_, i) => (
        <div
          key={i}
          className="absolute inset-y-0 w-px bg-foreground/10"
          style={{ left: `${(i / (stages.length - 1)) * 100}%` }}
        />
      ))}
      {[0.18, 0.34, 0.5, 0.66, 0.82].map((y, i) => (
        <div key={i} className="absolute h-px w-full bg-foreground/[0.04]" style={{ top: `${y * 100}%` }} />
      ))}
      {particles.map((p) => (
        <PipelineParticle key={p.id} delay={p.delay} seed={p.seed} track={p.track} stages={stages} />
      ))}
    </>
  );
}

function PipelineParticle({
  delay,
  seed,
  track,
  stages,
}: {
  delay: number;
  seed: number;
  track: number;
  stages: { survive: number }[];
}) {
  const dieIdx = useMemo(() => {
    for (let i = 1; i < stages.length; i++) {
      if (seed > stages[i].survive) return i;
    }
    return stages.length - 1;
  }, [seed, stages]);

  const startX = 0;
  const endX = ((dieIdx + 0.4) / (stages.length - 1)) * 100;
  const yPct = 0.18 + track * 0.7;
  const isSurvivor = dieIdx === stages.length - 1;

  return (
    <motion.span
      className={`absolute h-1.5 w-1.5 rounded-full ${
        isSurvivor ? "bg-primary shadow-[0_0_10px_hsl(var(--primary)/0.7)]" : "bg-foreground/55"
      }`}
      style={{ top: `${yPct * 100}%`, left: `${startX}%` }}
      initial={{ opacity: 0, x: 0 }}
      animate={{
        opacity: [0, 1, 1, isSurvivor ? 1 : 0],
        x: [`${startX}%`, `${(endX / 100) * 1000}px`],
      }}
      transition={{
        duration: 4 + (isSurvivor ? 1 : 0),
        delay,
        repeat: Infinity,
        repeatDelay: 1.2,
        ease: "linear",
        times: [0, 0.1, 0.85, 1],
      }}
    />
  );
}

/* ────────────────────────────────────────────────────────────────────────── */
/* Section: Five Roles                                                       */
/* ────────────────────────────────────────────────────────────────────────── */
function Roles() {
  const roles = [
    {
      icon: Eye,
      name: "Operator",
      body: "Live camera grid, alert queue, and one-click verify.",
      tag: "Web · M07",
    },
    {
      icon: MapIcon,
      name: "Security Command",
      body: "Map-first dispatch with suspect-trail polylines.",
      tag: "Web · M08",
    },
    {
      icon: Smartphone,
      name: "Field Guard",
      body: "Mobile push, panic button, offline queue.",
      tag: "Mobile · M11",
    },
    {
      icon: Cpu,
      name: "Administrator",
      body: "User CRUD, camera registry, hot-applied tuning.",
      tag: "Web · M13",
    },
    {
      icon: TrendingUp,
      name: "Society Manager",
      body: "Heatmaps, trends, risk scores, plain-English chatbot.",
      tag: "Web · M09 + M12",
    },
  ];

  return (
    <section id="roles" className="relative py-28">
      <div className="mx-auto max-w-[1440px] px-5 sm:px-8 lg:px-12">
        <SectionLabel
          kicker="One system · five surfaces"
          title="A focused interface for everyone who keeps the premises safe."
        />
        <div className="mt-14 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {roles.map((r, i) => (
            <motion.div
              key={r.name}
              initial={{ opacity: 0, y: 24 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, margin: "-80px" }}
              transition={{ delay: i * 0.08, duration: 0.6 }}
              whileHover={{ y: -4 }}
              className="group relative flex flex-col overflow-hidden rounded-2xl border border-foreground/8 bg-foreground/[0.02] p-5 transition-colors hover:border-primary/25 hover:bg-foreground/[0.04]"
            >
              <div className="mb-5 inline-flex h-9 w-9 items-center justify-center rounded-xl bg-foreground/[0.04] text-primary">
                <r.icon className="h-4.5 w-4.5" />
              </div>
              <h3 className="font-serif text-xl font-medium text-foreground">{r.name}</h3>
              <p className="mt-2 flex-1 text-[13px] leading-relaxed text-foreground/55">{r.body}</p>
              <span className="mt-5 font-mono text-[10px] uppercase tracking-[0.18em] text-foreground/35">
                {r.tag}
              </span>
              <span className="absolute right-4 top-4 text-foreground/20 transition-all group-hover:translate-x-1 group-hover:translate-y-[-2px] group-hover:text-primary">
                <ArrowUpRight className="h-4 w-4" />
              </span>
            </motion.div>
          ))}
        </div>
      </div>
    </section>
  );
}

/* ────────────────────────────────────────────────────────────────────────── */
/* Section: Internet-down moment                                             */
/* ────────────────────────────────────────────────────────────────────────── */
function OfflineMoment() {
  const [unplugged, setUnplugged] = useState(false);
  useEffect(() => {
    const t = setInterval(() => setUnplugged((u) => !u), 4500);
    return () => clearInterval(t);
  }, []);

  return (
    <section id="offline" className="relative overflow-hidden py-28">
      <div className="mx-auto grid max-w-[1440px] items-center gap-14 px-5 sm:px-8 lg:grid-cols-2 lg:px-12">
        <div>
          <SectionLabel kicker="The unplug test" title="Pull the cable. Nigraan keeps detecting." />
          <p className="mt-6 max-w-md text-[15px] leading-relaxed text-foreground/65">
            When the internet drops, every on-site function continues — detection, dashboards, mobile app on
            local Wi-Fi, evidence recording. Off-site notifications queue locally and flush the moment
            connectivity returns.
          </p>
          <ul className="mt-8 space-y-3 text-sm text-foreground/70">
            {[
              "Operator + command dashboards stay live on LAN",
              "Mobile app queues incidents and syncs in under 30 seconds",
              "WhatsApp / SMS / email alerts replay automatically when online",
            ].map((t) => (
              <li key={t} className="flex items-start gap-3">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
                <span>{t}</span>
              </li>
            ))}
          </ul>

          <button
            onClick={() => setUnplugged((u) => !u)}
            className="group mt-10 inline-flex items-center gap-2 rounded-full border border-foreground/15 bg-foreground/[0.03] px-5 py-2.5 text-sm font-medium text-foreground/85 transition-colors hover:bg-foreground/[0.07]"
          >
            <span>{unplugged ? "Plug it back in" : "Unplug the cable"}</span>
            <Zap className="h-3.5 w-3.5 text-primary transition-transform group-hover:rotate-12" />
          </button>
        </div>

        <div className="relative h-[460px] overflow-hidden rounded-3xl border border-foreground/8 bg-gradient-to-br from-white/[0.04] via-transparent to-transparent">
          <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_50%_30%,hsl(var(--primary)/0.10),transparent_60%)]" />

          <div className="absolute left-1/2 top-7 -translate-x-1/2">
            <AnimatePresence mode="wait">
              {unplugged ? (
                <motion.div
                  key="off"
                  initial={{ opacity: 0, y: -8, scale: 0.96 }}
                  animate={{ opacity: 1, y: 0, scale: 1 }}
                  exit={{ opacity: 0, y: 8, scale: 0.96 }}
                  className="inline-flex items-center gap-2 rounded-full border border-amber-400/30 bg-amber-400/10 px-3.5 py-1.5 text-[12px] font-medium text-amber-300"
                >
                  <WifiOff className="h-3.5 w-3.5" />
                  LAN-only · 3 events queued
                </motion.div>
              ) : (
                <motion.div
                  key="on"
                  initial={{ opacity: 0, y: -8, scale: 0.96 }}
                  animate={{ opacity: 1, y: 0, scale: 1 }}
                  exit={{ opacity: 0, y: 8, scale: 0.96 }}
                  className="inline-flex items-center gap-2 rounded-full border border-emerald-400/30 bg-emerald-400/10 px-3.5 py-1.5 text-[12px] font-medium text-emerald-300"
                >
                  <span className="relative flex h-1.5 w-1.5">
                    <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
                    <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-emerald-400" />
                  </span>
                  Online · all channels flushing
                </motion.div>
              )}
            </AnimatePresence>
          </div>

          <div className="absolute inset-0 flex items-center justify-center">
            <svg viewBox="0 0 360 200" className="h-[200px] w-[360px]">
              <rect x="6" y="80" width="60" height="40" rx="6" fill="#1A1E24" stroke="#ffffff20" />
              <rect x="14" y="92" width="44" height="16" rx="3" fill="#000" />
              <rect x="294" y="80" width="60" height="40" rx="6" fill="#1A1E24" stroke="#ffffff20" />
              <rect x="302" y="92" width="44" height="16" rx="3" fill="#000" />
              <text x="36" y="135" textAnchor="middle" className="fill-white/40 font-mono" fontSize="9">
                EDGE SERVER
              </text>
              <text x="324" y="135" textAnchor="middle" className="fill-white/40 font-mono" fontSize="9">
                INTERNET
              </text>

              <motion.path
                d="M66 100 C 110 100 130 100 175 100"
                stroke="#5B82F8"
                strokeWidth="2.5"
                strokeLinecap="round"
                fill="none"
                animate={{ opacity: unplugged ? 0.4 : 1 }}
              />
              <motion.path
                d="M185 100 C 230 100 250 100 294 100"
                stroke="#5B82F8"
                strokeWidth="2.5"
                strokeLinecap="round"
                fill="none"
                animate={
                  unplugged
                    ? { d: "M210 130 C 240 150 260 160 294 100", opacity: 0.4 }
                    : { d: "M185 100 C 230 100 250 100 294 100", opacity: 1 }
                }
                transition={{ duration: 0.7, ease: "easeInOut" }}
              />
              <motion.rect
                x="170"
                y="92"
                width="20"
                height="16"
                rx="2"
                fill="#5B82F8"
                animate={unplugged ? { x: 195, y: 122, rotate: 18 } : { x: 170, y: 92, rotate: 0 }}
                style={{ originX: "50%", originY: "50%" }}
                transition={{ duration: 0.7, ease: "easeInOut" }}
              />

              <AnimatePresence>
                {unplugged && (
                  <motion.g
                    initial={{ opacity: 0, scale: 0.5 }}
                    animate={{ opacity: [0, 1, 0], scale: [0.6, 1.2, 1] }}
                    transition={{ duration: 0.7 }}
                  >
                    {[0, 60, 120, 180, 240, 300].map((deg) => (
                      <line
                        key={deg}
                        x1="190"
                        y1="100"
                        x2={190 + Math.cos((deg * Math.PI) / 180) * 14}
                        y2={100 + Math.sin((deg * Math.PI) / 180) * 14}
                        stroke="#FF453A"
                        strokeWidth="1.5"
                        strokeLinecap="round"
                      />
                    ))}
                  </motion.g>
                )}
              </AnimatePresence>
            </svg>
          </div>

          <div className="absolute inset-x-6 bottom-6 grid grid-cols-3 gap-3">
            {[
              { icon: Eye, label: "Detection" },
              { icon: ShieldCheck, label: "Dashboards" },
              { icon: Smartphone, label: "Mobile" },
            ].map((s) => (
              <div
                key={s.label}
                className="flex items-center gap-2 rounded-xl border border-foreground/8 bg-foreground/[0.02] px-3 py-2.5"
              >
                <s.icon className="h-3.5 w-3.5 text-emerald-400" />
                <span className="text-[12px] text-foreground/75">{s.label}</span>
                <span className="ml-auto font-mono text-[10px] uppercase tracking-wider text-emerald-400">
                  on
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}

/* ────────────────────────────────────────────────────────────────────────── */
/* Section: Privacy + capability strip                                       */
/* ────────────────────────────────────────────────────────────────────────── */
function CapabilityStrip() {
  const items = [
    {
      icon: Fingerprint,
      title: "No biometrics, ever",
      body: "Cross-camera tracking uses appearance only — clothing, body shape. No face matching.",
    },
    {
      icon: Shield,
      title: "Auto-blurred evidence",
      body: "Bystander faces and number plates are blurred before any human reviews a clip. Unmask is audit-logged.",
    },
    {
      icon: Sparkles,
      title: "Gets smarter every shift",
      body: "Every operator dismissal becomes labelled data for the next model release. No retraining drift.",
    },
  ];
  return (
    <section className="relative border-y border-foreground/5 bg-gradient-to-b from-[#13161B] to-background py-28">
      <div className="mx-auto max-w-[1440px] px-5 sm:px-8 lg:px-12">
        <SectionLabel kicker="Designed for trust" title="Privacy is the default — not a checkbox." />
        <div className="mt-14 grid gap-px overflow-hidden rounded-3xl border border-foreground/8 bg-foreground/[0.03] sm:grid-cols-3">
          {items.map((it, i) => (
            <motion.div
              key={it.title}
              initial={{ opacity: 0, y: 16 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, margin: "-80px" }}
              transition={{ delay: i * 0.08, duration: 0.6 }}
              className="bg-background p-8"
            >
              <div className="mb-5 inline-flex h-10 w-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
                <it.icon className="h-5 w-5" />
              </div>
              <h3 className="font-serif text-xl text-foreground">{it.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-foreground/55">{it.body}</p>
            </motion.div>
          ))}
        </div>
      </div>
    </section>
  );
}

/* ────────────────────────────────────────────────────────────────────────── */
/* Final CTA                                                                 */
/* ────────────────────────────────────────────────────────────────────────── */
function FinalCta() {
  return (
    <section id="cta" className="relative overflow-hidden py-32">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_center,hsl(var(--primary)/0.20),transparent_60%)]" />
      <div className="pointer-events-none absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2">
        {[280, 420, 580, 760].map((r, i) => (
          <motion.div
            key={r}
            className="absolute -translate-x-1/2 -translate-y-1/2 rounded-full border border-primary/10"
            style={{ width: r, height: r }}
            animate={{ rotate: i % 2 === 0 ? 360 : -360 }}
            transition={{ duration: 30 + i * 8, ease: "linear", repeat: Infinity }}
          >
            <span
              className="absolute h-1.5 w-1.5 rounded-full bg-primary/80"
              style={{ left: "50%", top: 0, transform: "translate(-50%, -50%)" }}
            />
          </motion.div>
        ))}
      </div>

      <div className="relative mx-auto max-w-4xl px-5 text-center sm:px-8 lg:px-12">
        <motion.h2
          initial={{ opacity: 0, y: 20 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          transition={{ duration: 0.7 }}
          className="text-balance font-serif text-5xl font-medium leading-[0.98] tracking-tight text-foreground sm:text-6xl"
        >
          Bring sight to the cameras
          <br />
          <span className="italic text-foreground/85">already on your walls.</span>
        </motion.h2>
        <motion.p
          initial={{ opacity: 0, y: 14 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          transition={{ duration: 0.6, delay: 0.1 }}
          className="mx-auto mt-6 max-w-xl text-balance text-[15px] text-foreground/60"
        >
          A 30-minute demo on your own camera feed. Bring an RTSP URL — leave with a working triage queue.
        </motion.p>
        <motion.div
          initial={{ opacity: 0, y: 14 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          transition={{ duration: 0.6, delay: 0.2 }}
          className="mt-10 flex flex-col items-center justify-center gap-3 sm:flex-row"
        >
          <Link
            to="/login"
            className="group relative inline-flex items-center gap-2 overflow-hidden rounded-full bg-primary px-7 py-3.5 text-sm font-semibold text-primary-foreground shadow-[0_4px_24px_-6px_hsl(var(--primary)/0.55)] transition-transform hover:scale-[1.02]"
          >
            <span className="relative z-10">Schedule a demo</span>
            <ArrowRight className="relative z-10 h-4 w-4 transition-transform group-hover:translate-x-0.5" />
            <span className="absolute inset-0 -translate-x-full bg-gradient-to-r from-transparent via-white/40 to-transparent transition-transform duration-700 group-hover:translate-x-full" />
          </Link>
          <a
            href="#how"
            className="inline-flex items-center gap-2 rounded-full border border-foreground/15 bg-foreground/[0.03] px-6 py-3.5 text-sm text-foreground/85 backdrop-blur transition-colors hover:bg-foreground/[0.07]"
          >
            <Pause className="h-4 w-4" /> Read the deck
          </a>
        </motion.div>
      </div>
    </section>
  );
}

/* ────────────────────────────────────────────────────────────────────────── */
/* Footer                                                                    */
/* ────────────────────────────────────────────────────────────────────────── */
function Footer() {
  return (
    <footer className="border-t border-foreground/5 bg-card/60 py-12 text-sm text-foreground/55">
      <div className="mx-auto flex max-w-[1440px] flex-col items-start justify-between gap-8 px-5 sm:px-8 md:flex-row md:items-center lg:px-12">
        <div className="flex items-center gap-2.5 text-foreground">
          <BrandMark size={22} />
          <span className="text-[14px] font-semibold tracking-tight">Nigraan</span>
        </div>
        <nav className="flex flex-wrap gap-x-7 gap-y-2">
          {["Solutions", "Pricing", "Docs", "Security", "Contact"].map((l) => (
            <a key={l} href="#" className="transition-colors hover:text-foreground">
              {l}
            </a>
          ))}
        </nav>
        <p className="text-xs text-foreground/35">
          © {new Date().getFullYear()} Nigraan. Built for bounded premises.
        </p>
      </div>
    </footer>
  );
}

/* ────────────────────────────────────────────────────────────────────────── */
/* Page                                                                      */
/* ────────────────────────────────────────────────────────────────────────── */
export default function LandingPage() {
  useEffect(() => {
    const el = document.documentElement;
    const prevBg = el.style.backgroundColor;
    el.style.backgroundColor = "#0B0D10";
    el.classList.add("landing-active");
    return () => {
      el.style.backgroundColor = prevBg;
      el.classList.remove("landing-active");
    };
  }, []);

  return (
    <div
      className="relative min-h-screen overflow-x-clip bg-background font-sans text-foreground antialiased selection:bg-primary/30"
      style={{ colorScheme: "dark" }}
    >
      <ScrollProgress />
      <Nav />
      <Hero />
      <StatStrip />
      <Problems />
      <Pipeline />
      <Roles />
      <OfflineMoment />
      <CapabilityStrip />
      <FinalCta />
      <Footer />
    </div>
  );
}

function ScrollProgress() {
  const { scrollYProgress } = useScroll();
  const scaleX = useSpring(scrollYProgress, { stiffness: 120, damping: 20 });
  return (
    <motion.span
      style={{ scaleX }}
      className="fixed inset-x-0 top-0 z-50 h-[2px] origin-left bg-gradient-to-r from-[#A4BBFC] via-[#5B82F8] to-[#FF453A]"
    />
  );
}
