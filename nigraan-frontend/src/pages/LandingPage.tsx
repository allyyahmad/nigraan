import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  AnimatePresence,
  motion,
  useScroll,
  useSpring,
  useTransform,
  type MotionValue,
} from 'framer-motion';
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  Bell,
  CheckCircle2,
  ChevronRight,
  Cpu,
  Eye,
  FileVideo,
  Fingerprint,
  Footprints,
  Globe2,
  LayoutGrid,
  Map as MapIcon,
  Pause,
  PlayCircle,
  Radar,
  Radio,
  Shield,
  ShieldCheck,
  Siren,
  Smartphone,
  Sparkles,
  TrendingUp,
  WifiOff,
  Zap,
} from 'lucide-react';

import { useAppSelector } from '../store';
import { HOME_ROUTE_BY_ROLE } from '../lib/utils';

/* ────────────────────────────────────────────────────────────────────────── */
/* Hero photography (used inside ProductMock camera tiles)                   */
/* ────────────────────────────────────────────────────────────────────────── */
const NIGHT_FEED =
  'https://images.unsplash.com/photo-1528312635006-8ea0bc49ec63?fm=jpg&q=80&w=600&auto=format&fit=crop';
const STAIR_FEED =
  'https://images.unsplash.com/photo-1496368077930-c1e31b4e5b44?fm=jpg&q=80&w=600&auto=format&fit=crop';
const POST_FEED =
  'https://images.unsplash.com/photo-1712095314547-31ab72fdc1b9?fm=jpg&q=80&w=600&auto=format&fit=crop';

/* ────────────────────────────────────────────────────────────────────────── */
/* Crime classes — feeds the marquee + terminal in sync                      */
/* ────────────────────────────────────────────────────────────────────────── */
const CRIME_CLASSES = ['FIGHTING', 'ASSAULT', 'ROBBERY', 'SHOOTING', 'INTRUSION'] as const;
type CrimeClass = (typeof CRIME_CLASSES)[number];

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
            <stop offset="0" stopColor="#5DD5A3" />
            <stop offset="1" stopColor="#A8E8CD" />
          </linearGradient>
        </defs>
        <circle cx="16" cy="16" r="14" stroke="url(#mark-grad)" strokeWidth="1.2" fill="none" opacity="0.55" />
        <circle cx="16" cy="16" r="9" stroke="url(#mark-grad)" strokeWidth="1.2" fill="none" opacity="0.85" />
        <circle cx="16" cy="16" r="3" fill="url(#mark-grad)" />
      </svg>
      <motion.span
        aria-hidden
        className="absolute inset-0"
        style={{ originX: '50%', originY: '50%' }}
        animate={{ rotate: 360 }}
        transition={{ duration: 6, ease: 'linear', repeat: Infinity }}
      >
        <svg viewBox="0 0 32 32" className="h-full w-full">
          <defs>
            <linearGradient id="sweep" x1="16" y1="16" x2="32" y2="16" gradientUnits="userSpaceOnUse">
              <stop offset="0" stopColor="#5DD5A3" stopOpacity="0.0" />
              <stop offset="1" stopColor="#5DD5A3" stopOpacity="0.95" />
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
    window.addEventListener('scroll', onScroll, { passive: true });
    // Reveal on any pointer activity (so a quiet hover near the top brings it back)
    const onMove = (e: MouseEvent) => {
      if (e.clientY < 80) setHidden(false);
    };
    window.addEventListener('mousemove', onMove);

    return () => {
      window.removeEventListener('scroll', onScroll);
      window.removeEventListener('mousemove', onMove);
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
  const [tab, setTab] = useState<'society' | 'campus'>('society');
  const { hidden, scrolled } = useHideOnScroll();

  const ctaTarget = user ? HOME_ROUTE_BY_ROLE[user.role] : '/login';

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
            ? 'border-white/10 bg-[#06110E]/80 shadow-[0_10px_40px_-12px_rgba(0,0,0,0.7)] backdrop-blur-2xl'
            : 'border-white/8 bg-[#06110E]/45 backdrop-blur-xl'
        }`}
      >
        <Link to="/" className="flex items-center gap-2.5 text-[#F5F2EC]">
          <BrandMark />
          <span className="text-[15px] font-semibold tracking-tight">Nigraan</span>
        </Link>

        <div className="ml-2 hidden items-center gap-1 rounded-full border border-white/10 bg-white/[0.03] p-1 md:flex">
          {(['society', 'campus'] as const).map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`relative rounded-full px-3.5 py-1.5 text-xs font-medium capitalize transition-colors ${
                tab === t ? 'text-[#06110E]' : 'text-white/65 hover:text-white'
              }`}
            >
              {tab === t && (
                <motion.span
                  layoutId="nav-tab"
                  className="absolute inset-0 rounded-full bg-[#F5F2EC]"
                  transition={{ type: 'spring', stiffness: 400, damping: 32 }}
                />
              )}
              <span className="relative">{t === 'society' ? 'Societies' : 'Campuses'}</span>
            </button>
          ))}
        </div>

        <nav className="ml-auto hidden items-center gap-7 text-sm text-white/70 lg:flex">
          {[
            ['How it works', '#how'],
            ['Pipeline', '#pipeline'],
            ['Roles', '#roles'],
            ['Offline', '#offline'],
          ].map(([label, href]) => (
            <a key={href} href={href} className="transition-colors hover:text-white">
              {label}
            </a>
          ))}
        </nav>

        {/* CTA cluster — divider visually separates Sign in from Get a Demo */}
        <div className="ml-auto flex items-center gap-3 lg:ml-0">
          {!user && (
            <>
              <Link
                to="/login"
                className="hidden items-center rounded-full border border-white/15 bg-white/[0.02] px-4 py-2 text-sm font-medium text-white/85 transition-colors hover:border-white/25 hover:bg-white/[0.06] hover:text-white sm:inline-flex"
              >
                Sign in
              </Link>
              <span aria-hidden className="hidden h-5 w-px bg-white/10 sm:block" />
            </>
          )}
          <button
            onClick={() => navigate(ctaTarget)}
            className="group relative inline-flex items-center gap-1.5 overflow-hidden rounded-full bg-[#5DD5A3] px-4 py-2 text-sm font-semibold text-[#06110E] shadow-[0_8px_30px_-8px_rgba(93,213,163,0.55)] transition-transform hover:scale-[1.02]"
          >
            <span className="relative z-10">{user ? 'Open dashboard' : 'Get a demo'}</span>
            <ArrowRight className="relative z-10 h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
            <span className="absolute inset-0 -translate-x-full bg-gradient-to-r from-transparent via-white/40 to-transparent transition-transform duration-700 group-hover:translate-x-full" />
          </button>
        </div>
      </div>
    </motion.header>
  );
}

/* ────────────────────────────────────────────────────────────────────────── */
/* Hero — Humanly composition: centered hero + arc + product mock below      */
/* ────────────────────────────────────────────────────────────────────────── */
function Hero() {
  const heroRef = useRef<HTMLDivElement>(null);
  const { scrollYProgress } = useScroll({ target: heroRef, offset: ['start start', 'end start'] });
  const mockY = useTransform(scrollYProgress, [0, 1], [0, 60]);
  const [activeClass, setActiveClass] = useState<CrimeClass>('INTRUSION');

  return (
    <section
      ref={heroRef}
      className="relative overflow-hidden pb-20 pt-28 sm:pt-32"
    >
      <BackgroundField scrollProgress={scrollYProgress} />

      {/* CENTERED HERO COPY ─────────────────────────────────────────── */}
      <div className="relative mx-auto max-w-[1440px] px-5 sm:px-8 lg:px-12">
        <div className="relative mx-auto max-w-[920px] text-center">
          <HorizonArc />

          <motion.div
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.1, duration: 0.7 }}
            className="relative inline-flex items-center gap-2 rounded-full border border-[#5DD5A3]/25 bg-[#5DD5A3]/10 px-3.5 py-1.5 text-[11px] font-semibold uppercase tracking-[0.18em] text-[#A8E8CD] backdrop-blur"
          >
            <span className="relative flex h-1.5 w-1.5">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-[#5DD5A3] opacity-75" />
              <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-[#5DD5A3]" />
            </span>
            Born to watch · Built to alert
          </motion.div>

          <motion.h1
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.18, duration: 0.85 }}
            className="relative mt-6 text-balance font-serif text-[44px] font-medium leading-[0.95] tracking-[-0.02em] text-[#F5F2EC] sm:text-6xl lg:text-[82px]"
          >
            <span className="block">AI eyes on every</span>
            <span className="block italic">
              camera{' '}
              <span className="bg-[linear-gradient(180deg,#A8E8CD_0%,#5DD5A3_55%,#2A9978_100%)] bg-clip-text text-transparent">
                you already own.
              </span>
            </span>
          </motion.h1>

          <motion.p
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.32, duration: 0.7 }}
            className="relative mx-auto mt-7 max-w-xl text-balance text-[15px] leading-relaxed text-white/65 sm:text-base"
          >
            Real-time detection of fighting, assault, robbery, shooting, and intrusion across every RTSP feed
            in your premises. Triage in under three seconds. Zero cloud dependency.
          </motion.p>

          <motion.div
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.42, duration: 0.6 }}
            className="relative mt-10 flex flex-wrap items-center justify-center gap-3"
          >
            <a
              href="#cta"
              className="group relative inline-flex items-center gap-2 overflow-hidden rounded-full bg-[#5DD5A3] px-6 py-3 text-sm font-semibold text-[#06110E] shadow-[0_10px_40px_-8px_rgba(93,213,163,0.45)] transition-transform hover:scale-[1.02]"
            >
              <span className="relative z-10">Schedule a demo</span>
              <ArrowRight className="relative z-10 h-4 w-4" />
              <span className="absolute inset-0 -translate-x-full bg-gradient-to-r from-transparent via-white/40 to-transparent transition-transform duration-700 group-hover:translate-x-full" />
            </a>
            <a
              href="#pipeline"
              className="group inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/[0.03] px-5 py-3 text-sm text-white/85 backdrop-blur transition-colors hover:bg-white/[0.07]"
            >
              <PlayCircle className="h-4 w-4 text-[#5DD5A3]" />
              See the pipeline
              <ChevronRight className="-mr-1 h-3.5 w-3.5 opacity-60 transition-transform group-hover:translate-x-0.5" />
            </a>
          </motion.div>
        </div>

        {/* PRODUCT MOCK — operator dashboard preview ─────────────── */}
        <motion.div
          style={{ y: mockY }}
          initial={{ opacity: 0, y: 60 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.6, duration: 1.0, ease: [0.22, 1, 0.36, 1] }}
          className="relative mx-auto mt-20 max-w-[1180px]"
        >
          {/* glow pad behind the mock — bleeds the arc into the screenshot */}
          <div className="pointer-events-none absolute inset-x-0 -top-24 h-48 bg-[radial-gradient(ellipse_at_center,rgba(93,213,163,0.28),transparent_70%)] blur-2xl" />
          <ProductMock />
          {/* fade at the bottom of the mock so it dissolves into the page */}
          <div className="pointer-events-none absolute inset-x-0 bottom-0 h-32 bg-gradient-to-b from-transparent to-[#06110E]" />
        </motion.div>

        {/* STAT ROW under the mock */}
        <motion.div
          initial={{ opacity: 0, y: 16 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true, margin: '-100px' }}
          transition={{ duration: 0.7 }}
          className="mx-auto mt-10 grid max-w-[920px] grid-cols-1 gap-3 sm:grid-cols-3"
        >
          <StatusCard icon={Globe2} kicker="Cameras" value="8–30" sub="Per site · any vendor" />
          <StatusCard icon={TrendingUp} kicker="Latency" value="2.4s" sub="Camera → operator">
            <Sparkline />
          </StatusCard>
          <StatusCard icon={ShieldCheck} kicker="Confidence" value="94%" sub="Tier-2 verified" />
        </motion.div>
      </div>

      {/* CRIME MARQUEE — synced with terminal */}
      <CrimeMarquee active={activeClass} />

      {/* INFERENCE TERMINAL — drives the active class */}
      <div className="relative mx-auto mt-10 max-w-[1180px] px-5 sm:px-8 lg:px-12">
        <InferenceTerminal onActiveClass={setActiveClass} />
      </div>

      {/* fade into next section */}
      <div className="pointer-events-none absolute inset-x-0 bottom-0 h-24 bg-gradient-to-b from-transparent to-[#06110E]" />
    </section>
  );
}

/* Animated grid + drifting beams + periodic scan-line sweep */
function BackgroundField({ scrollProgress }: { scrollProgress: MotionValue<number> }) {
  const gridY = useTransform(scrollProgress, [0, 1], [0, 60]);
  return (
    <>
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top_right,rgba(93,213,163,0.08),transparent_60%)]" />
      <motion.div
        aria-hidden
        style={{ y: gridY }}
        className="pointer-events-none absolute inset-0 [mask-image:radial-gradient(ellipse_at_center,black_30%,transparent_75%)]"
      >
        <div
          className="absolute inset-0 opacity-[0.16]"
          style={{
            backgroundImage:
              'linear-gradient(rgba(245,242,236,0.06) 1px, transparent 1px), linear-gradient(90deg, rgba(245,242,236,0.06) 1px, transparent 1px)',
            backgroundSize: '64px 64px',
          }}
        />
      </motion.div>
      {/* vertical light beams */}
      <div aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden">
        {[12, 28, 52, 74, 88].map((leftPct, i) => (
          <motion.span
            key={i}
            className="absolute top-0 h-full w-px bg-gradient-to-b from-transparent via-[#5DD5A3]/15 to-transparent"
            style={{ left: `${leftPct}%` }}
            initial={{ opacity: 0 }}
            animate={{ opacity: [0, 0.7, 0] }}
            transition={{ duration: 4 + i * 0.6, delay: i * 0.4, repeat: Infinity, ease: 'easeInOut' }}
          />
        ))}
      </div>
      {/* periodic full-height scan sweep */}
      <motion.div
        aria-hidden
        className="pointer-events-none absolute inset-y-0 w-[180px]"
        style={{
          background:
            'linear-gradient(90deg, transparent 0%, rgba(93,213,163,0.04) 35%, rgba(93,213,163,0.18) 50%, rgba(93,213,163,0.04) 65%, transparent 100%)',
        }}
        initial={{ x: '-180px' }}
        animate={{ x: ['-180px', 'calc(100vw + 180px)'] }}
        transition={{ duration: 7, repeat: Infinity, ease: 'easeInOut', repeatDelay: 3 }}
      />
    </>
  );
}

/* ── Luminous horizon arc behind the headline (Humanly-inspired, retuned to NV-green) ── */
function HorizonArc() {
  return (
    <motion.div
      aria-hidden
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ delay: 0.8, duration: 1.4 }}
      className="pointer-events-none absolute inset-x-[-18%] top-[52%] -z-0 h-[480px]"
    >
      <svg viewBox="0 0 1000 420" preserveAspectRatio="none" className="h-full w-full">
        <defs>
          <linearGradient id="arc-grad" x1="0" y1="0" x2="1000" y2="0" gradientUnits="userSpaceOnUse">
            <stop offset="0" stopColor="#5DD5A3" stopOpacity="0" />
            <stop offset="0.18" stopColor="#5DD5A3" stopOpacity="0.55" />
            <stop offset="0.5" stopColor="#A8E8CD" stopOpacity="1" />
            <stop offset="0.82" stopColor="#5DD5A3" stopOpacity="0.55" />
            <stop offset="1" stopColor="#5DD5A3" stopOpacity="0" />
          </linearGradient>
          <filter id="arc-blur-soft" x="-20%" y="-20%" width="140%" height="140%">
            <feGaussianBlur stdDeviation="14" />
          </filter>
          <filter id="arc-blur-tight" x="-20%" y="-20%" width="140%" height="140%">
            <feGaussianBlur stdDeviation="2" />
          </filter>
        </defs>
        {/* outer halo (very soft) */}
        <motion.path
          d="M -50 80 Q 500 460 1050 80"
          fill="none"
          stroke="url(#arc-grad)"
          strokeWidth="14"
          filter="url(#arc-blur-soft)"
          opacity="0.55"
          initial={{ pathLength: 0 }}
          animate={{ pathLength: 1 }}
          transition={{ duration: 1.6, ease: 'easeOut', delay: 0.3 }}
        />
        {/* mid glow */}
        <motion.path
          d="M -50 80 Q 500 460 1050 80"
          fill="none"
          stroke="url(#arc-grad)"
          strokeWidth="3"
          filter="url(#arc-blur-tight)"
          opacity="0.95"
          initial={{ pathLength: 0 }}
          animate={{ pathLength: 1 }}
          transition={{ duration: 1.6, ease: 'easeOut', delay: 0.45 }}
        />
        {/* sharp line on top */}
        <motion.path
          d="M -50 80 Q 500 460 1050 80"
          fill="none"
          stroke="url(#arc-grad)"
          strokeWidth="1"
          opacity="0.9"
          initial={{ pathLength: 0 }}
          animate={{ pathLength: 1 }}
          transition={{ duration: 1.8, ease: 'easeOut', delay: 0.55 }}
        />
        {/* sweeping bright pulse along the arc */}
        <motion.circle
          r="3.5"
          fill="#A8E8CD"
          filter="url(#arc-blur-tight)"
        >
          <animateMotion dur="6s" repeatCount="indefinite" path="M -50 80 Q 500 460 1050 80" />
        </motion.circle>
      </svg>
    </motion.div>
  );
}

/* ── Operator-dashboard product mock (Humanly-style hero anchor) ──────── */
function ProductMock() {
  return (
    <div
      className="relative overflow-hidden rounded-[20px] border border-white/10 bg-[rgba(9,21,19,0.85)] shadow-[0_60px_120px_-30px_rgba(0,0,0,0.95),0_0_0_1px_rgba(93,213,163,0.06)] backdrop-blur-2xl"
      style={{ transform: 'perspective(2000px) rotateX(2deg)' }}
    >
      {/* window chrome */}
      <div className="flex items-center gap-3 border-b border-white/8 bg-[rgba(6,17,14,0.7)] px-4 py-2.5">
        <div className="flex gap-1.5">
          <span className="h-2.5 w-2.5 rounded-full bg-rose-500/80" />
          <span className="h-2.5 w-2.5 rounded-full bg-amber-400/80" />
          <span className="h-2.5 w-2.5 rounded-full bg-emerald-500/80" />
        </div>
        <div className="ml-3 hidden items-center gap-2 font-mono text-[11px] text-white/45 sm:flex">
          <BrandMark size={14} />
          <span>nigraan / operator console</span>
        </div>
        <div className="ml-auto flex items-center gap-1.5 rounded-full border border-emerald-400/25 bg-emerald-400/10 px-2.5 py-0.5 font-mono text-[9.5px] uppercase tracking-[0.18em] text-emerald-300">
          <span className="relative flex h-1.5 w-1.5">
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
            <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-emerald-400" />
          </span>
          live · 12 streams
        </div>
      </div>

      {/* dashboard body: sidebar + camera grid + alert queue */}
      <div className="grid h-[460px] grid-cols-[180px_1fr] sm:grid-cols-[180px_1fr_280px]">
        {/* sidebar */}
        <div className="hidden border-r border-white/8 bg-[rgba(4,12,10,0.5)] p-3 sm:block">
          <div className="mb-3 px-2 font-mono text-[9px] uppercase tracking-[0.2em] text-white/35">
            Operator console
          </div>
          {[
            { icon: LayoutGrid, label: 'Camera Grid', active: true },
            { icon: Bell, label: 'Alerts', count: 7 },
            { icon: FileVideo, label: 'Evidence' },
            { icon: Footprints, label: 'Trail' },
            { icon: Activity, label: 'System' },
          ].map((item) => {
            const Ic = item.icon;
            return (
              <div
                key={item.label}
                className={`mb-1 flex items-center gap-2.5 rounded-md px-2.5 py-2 text-xs ${
                  item.active
                    ? 'bg-[#5DD5A3]/12 text-[#A8E8CD]'
                    : 'text-white/55'
                }`}
              >
                <Ic className={`h-3.5 w-3.5 ${item.active ? 'text-[#5DD5A3]' : 'text-white/45'}`} />
                <span className="flex-1 truncate">{item.label}</span>
                {item.count != null && (
                  <span className="rounded-full bg-rose-500/85 px-1.5 text-[9px] font-bold text-white">
                    {item.count}
                  </span>
                )}
              </div>
            );
          })}
          <div className="mt-6 rounded-lg border border-white/8 bg-white/[0.02] p-2.5">
            <div className="font-mono text-[9px] uppercase tracking-wider text-white/40">Pipeline</div>
            <div className="mt-1.5 flex items-center gap-2 text-[11px] text-white/70">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
              All gates green
            </div>
          </div>
        </div>

        {/* main camera grid */}
        <div className="overflow-hidden p-4">
          <div className="mb-3 flex items-center justify-between">
            <div>
              <div className="font-mono text-[9px] uppercase tracking-[0.2em] text-white/35">
                live camera grid
              </div>
              <div className="text-[12px] font-semibold text-white/85">8 active feeds · 12 cameras</div>
            </div>
            <div className="hidden gap-1 rounded-md border border-white/8 bg-white/[0.02] p-1 text-[10px] sm:flex">
              {['2×2', '3×3', '4×4'].map((l, i) => (
                <span
                  key={l}
                  className={`rounded-sm px-2 py-1 font-mono ${
                    i === 1 ? 'bg-[#5DD5A3]/15 text-[#A8E8CD]' : 'text-white/55'
                  }`}
                >
                  {l}
                </span>
              ))}
            </div>
          </div>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            <CameraTileMock src={NIGHT_FEED} id="01" zone="LOBBY" alert />
            <CameraTileMock id="02" zone="GATE-N" gradient={1} />
            <CameraTileMock src={POST_FEED} id="04" zone="PERIMETER" />
            <CameraTileMock id="05" zone="POOL" gradient={2} />
            <CameraTileMock src={STAIR_FEED} id="07" zone="STAIRS" />
            <CameraTileMock id="11" zone="BLOCK-C" gradient={3} offline />
          </div>
        </div>

        {/* alert queue panel */}
        <div className="hidden border-l border-white/8 bg-[rgba(4,12,10,0.45)] p-3 lg:block">
          <div className="mb-3 flex items-center justify-between">
            <div>
              <div className="font-mono text-[9px] uppercase tracking-[0.2em] text-white/35">
                alert queue
              </div>
              <div className="text-[12px] font-semibold text-white/85">Live AI detections</div>
            </div>
            <span className="rounded-full bg-rose-500 px-2 py-0.5 text-[10px] font-bold text-white">3</span>
          </div>
          <AlertRowMock priority="HIGH" crime="INTRUSION" cam="04" conf={0.94} ago="just now" />
          <AlertRowMock priority="MEDIUM" crime="FIGHTING" cam="08" conf={0.79} ago="42s" />
          <AlertRowMock priority="LOW" crime="LOITER" cam="02" conf={0.61} ago="2m" />
        </div>
      </div>
    </div>
  );
}

function CameraTileMock({
  src,
  id,
  zone,
  alert,
  offline,
  gradient,
}: {
  src?: string;
  id: string;
  zone: string;
  alert?: boolean;
  offline?: boolean;
  gradient?: 1 | 2 | 3;
}) {
  const grad =
    gradient === 1
      ? 'bg-gradient-to-br from-[#0e1d18] via-[#0a1612] to-[#06110E]'
      : gradient === 2
      ? 'bg-gradient-to-tr from-[#0c1a16] via-[#0a1714] to-[#06110E]'
      : 'bg-gradient-to-bl from-[#0d1b17] via-[#091513] to-[#06110E]';

  return (
    <div
      className={`relative overflow-hidden rounded-md border ${
        alert ? 'border-rose-500/60 shadow-[0_0_0_1px_rgba(244,63,94,0.35)]' : 'border-white/8'
      } ${grad}`}
    >
      <div className="aspect-video w-full">
        {src && !offline ? (
          <img
            src={src}
            alt=""
            className="h-full w-full object-cover opacity-80 [filter:saturate(0.55)_brightness(0.85)_contrast(1.05)]"
          />
        ) : null}
        {offline && (
          <div className="flex h-full w-full flex-col items-center justify-center text-white/35">
            <WifiOff className="mb-1 h-4 w-4" />
            <span className="font-mono text-[8.5px] uppercase tracking-widest">signal lost</span>
          </div>
        )}
      </div>
      {/* scanlines */}
      {!offline && (
        <div
          className="pointer-events-none absolute inset-0 mix-blend-overlay opacity-40"
          style={{
            backgroundImage:
              'repeating-linear-gradient(0deg, rgba(0,0,0,0.5) 0px, rgba(0,0,0,0.5) 1px, transparent 1px, transparent 3px)',
          }}
        />
      )}
      {/* top label */}
      <div className="absolute inset-x-0 top-0 flex items-center justify-between px-1.5 py-1 text-[8.5px] text-white">
        <span className="flex items-center gap-1 rounded-sm bg-black/55 px-1 py-0.5 font-mono backdrop-blur">
          <span className={`h-1 w-1 rounded-full ${offline ? 'bg-rose-500' : 'bg-emerald-400'}`} />
          CAM-{id}
        </span>
        {!offline && (
          <span className="flex items-center gap-1 rounded-sm bg-black/55 px-1 py-0.5 font-mono backdrop-blur">
            <span className="h-1 w-1 animate-pulse rounded-full bg-rose-500" />
            REC
          </span>
        )}
      </div>
      {/* bottom zone */}
      <div className="absolute inset-x-0 bottom-0 px-1.5 py-1 text-[8.5px] text-white/60">
        <span className="rounded-sm bg-black/45 px-1 py-0.5 font-mono backdrop-blur">{zone}</span>
      </div>
      {/* alert overlay */}
      {alert && (
        <>
          <motion.div
            className="absolute left-[28%] top-[18%] h-[58%] w-[44%] border-2 border-rose-500"
            initial={{ scale: 0.94, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            transition={{ delay: 1.4, duration: 0.5 }}
            style={{ boxShadow: '0 0 16px rgba(244,63,94,0.4)' }}
          >
            <span className="absolute -top-4 left-0 rounded-sm bg-rose-500 px-1 py-0.5 font-mono text-[8px] font-bold uppercase tracking-wider text-white">
              Intrusion · 94%
            </span>
          </motion.div>
          <span
            className="pointer-events-none absolute inset-0 rounded-md"
            style={{ boxShadow: 'inset 0 0 24px rgba(244,63,94,0.18)' }}
          />
        </>
      )}
    </div>
  );
}

function AlertRowMock({
  priority,
  crime,
  cam,
  conf,
  ago,
}: {
  priority: 'HIGH' | 'MEDIUM' | 'LOW';
  crime: string;
  cam: string;
  conf: number;
  ago: string;
}) {
  const tone =
    priority === 'HIGH'
      ? 'border-rose-500/40 bg-rose-500/[0.06] text-rose-300'
      : priority === 'MEDIUM'
      ? 'border-amber-400/35 bg-amber-400/[0.05] text-amber-300'
      : 'border-white/10 bg-white/[0.02] text-white/55';

  return (
    <div className="mb-2 rounded-lg border border-white/8 bg-white/[0.015] p-2.5">
      <div className="mb-1.5 flex items-center justify-between">
        <span
          className={`inline-flex items-center gap-1 rounded-sm border px-1.5 py-0.5 font-mono text-[9px] font-bold uppercase tracking-wider ${tone}`}
        >
          <Siren className="h-2.5 w-2.5" />
          {priority}
        </span>
        <span className="font-mono text-[9px] text-white/35">{ago}</span>
      </div>
      <div className="text-[11px] font-semibold text-white/85">{crime}</div>
      <div className="mt-0.5 flex items-center justify-between text-[10px] text-white/45">
        <span className="font-mono">CAM-{cam}</span>
        <span className="font-mono">conf {Math.round(conf * 100)}%</span>
      </div>
      <div className="mt-2 flex gap-1">
        <span className="flex-1 rounded-sm bg-emerald-500/15 px-1.5 py-1 text-center font-mono text-[9px] font-bold text-emerald-300">
          VERIFY
        </span>
        <span className="flex-1 rounded-sm bg-white/[0.04] px-1.5 py-1 text-center font-mono text-[9px] text-white/50">
          DISMISS
        </span>
      </div>
    </div>
  );
}

/* ── Status card row (left column under CTAs) ─────────────────────────── */
function StatusCard({
  icon: Icon,
  kicker,
  value,
  sub,
  children,
}: {
  icon: typeof Globe2;
  kicker: string;
  value: string;
  sub: string;
  children?: ReactNode;
}) {
  return (
    <div className="rounded-2xl border border-white/8 bg-[rgba(14,26,23,0.7)] p-3.5 backdrop-blur-xl">
      <div className="flex items-center justify-between">
        <span className="font-mono text-[10px] uppercase tracking-[0.18em] text-white/50">{kicker}</span>
        <span className="flex h-7 w-7 items-center justify-center rounded-md bg-white/[0.05] text-[#5DD5A3]">
          <Icon className="h-3.5 w-3.5" />
        </span>
      </div>
      <p className="mt-2 font-serif text-[26px] font-medium tabular-nums leading-none text-[#F5F2EC]">
        {value}
      </p>
      <p className="mt-1 text-[11px] text-white/45">{sub}</p>
      {children}
    </div>
  );
}

function Sparkline() {
  const points = useMemo(
    () => Array.from({ length: 24 }, (_, i) => 0.3 + det(i, 7) * 0.7),
    [],
  );
  const path = points
    .map((p, i) => `${i === 0 ? 'M' : 'L'} ${(i / (points.length - 1)) * 180} ${28 - p * 24}`)
    .join(' ');
  return (
    <svg viewBox="0 0 180 32" className="mt-2 h-7 w-full">
      <motion.path
        d={path}
        fill="none"
        stroke="#5DD5A3"
        strokeWidth="1.5"
        strokeLinecap="round"
        initial={{ pathLength: 0 }}
        animate={{ pathLength: 1 }}
        transition={{ duration: 2.2, ease: 'easeOut', delay: 1.4 }}
      />
    </svg>
  );
}

/* ────────────────────────────────────────────────────────────────────────── */
/* Crime marquee                                                             */
/* ────────────────────────────────────────────────────────────────────────── */
function CrimeMarquee({ active }: { active: CrimeClass }) {
  // Build a long list so the loop is seamless.
  const loop = useMemo(() => Array.from({ length: 6 }, () => CRIME_CLASSES).flat(), []);
  return (
    <div className="relative mt-16 border-y border-white/8 bg-[rgba(9,21,19,0.6)] py-5 backdrop-blur-sm">
      <div className="absolute inset-y-0 left-0 z-10 w-32 bg-gradient-to-r from-[#06110E] to-transparent" />
      <div className="absolute inset-y-0 right-0 z-10 w-32 bg-gradient-to-l from-[#06110E] to-transparent" />
      <motion.div
        className="flex gap-12 whitespace-nowrap"
        animate={{ x: ['0%', '-50%'] }}
        transition={{ duration: 38, ease: 'linear', repeat: Infinity }}
      >
        {loop.map((c, i) => {
          const isActive = c === active;
          return (
            <span
              key={i}
              className={`flex shrink-0 items-center gap-3 font-serif text-[34px] font-medium tracking-tight transition-colors duration-500 sm:text-[44px] ${
                isActive ? 'text-[#5DD5A3]' : 'text-white/30'
              }`}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full transition-colors duration-500 ${
                  isActive ? 'bg-[#5DD5A3] shadow-[0_0_14px_rgba(93,213,163,0.6)]' : 'bg-white/20'
                }`}
              />
              <span className="italic">{c}</span>
            </span>
          );
        })}
      </motion.div>
    </div>
  );
}

/* ────────────────────────────────────────────────────────────────────────── */
/* Streaming inference terminal                                              */
/* ────────────────────────────────────────────────────────────────────────── */
type LogLine = {
  ts: string;
  body: string;
  tone: 'muted' | 'accept' | 'tier' | 'alert';
  cls?: CrimeClass;
};

const SCRIPT: LogLine[] = [
  { ts: '03:12:18', body: 'cam-12 · motion 4.2% · accept', tone: 'muted' },
  { ts: '03:12:18', body: 'cam-04 · person yolo · bbox(0.42, 0.31, 0.18, 0.62)', tone: 'accept' },
  { ts: '03:12:19', body: 'cam-04 · tier-1 efficientnet · class=intrusion · 0.87', tone: 'tier', cls: 'INTRUSION' },
  { ts: '03:12:20', body: 'cam-04 · tier-2 videomae · class=intrusion · 0.94 ✓', tone: 'tier', cls: 'INTRUSION' },
  { ts: '03:12:20', body: 'alert#A-2841 · priority=HIGH · push→operator', tone: 'alert', cls: 'INTRUSION' },
  { ts: '03:12:31', body: 'cam-08 · person yolo · bbox(0.51, 0.22, 0.21, 0.69)', tone: 'accept' },
  { ts: '03:12:32', body: 'cam-08 · tier-1 efficientnet · class=fighting · 0.79', tone: 'tier', cls: 'FIGHTING' },
  { ts: '03:12:33', body: 'cam-08 · tier-2 videomae · class=fighting · 0.91 ✓', tone: 'tier', cls: 'FIGHTING' },
  { ts: '03:12:33', body: 'alert#A-2842 · priority=HIGH · push→operator', tone: 'alert', cls: 'FIGHTING' },
  { ts: '03:12:48', body: 'cam-02 · weapon-detector · firearm · 0.88', tone: 'tier', cls: 'SHOOTING' },
  { ts: '03:12:49', body: 'alert#A-2843 · priority=CRITICAL · push→all', tone: 'alert', cls: 'SHOOTING' },
  { ts: '03:13:02', body: 'cam-07 · tier-1 efficientnet · class=robbery · 0.82', tone: 'tier', cls: 'ROBBERY' },
  { ts: '03:13:03', body: 'cam-07 · tier-2 videomae · class=robbery · 0.93 ✓', tone: 'tier', cls: 'ROBBERY' },
  { ts: '03:13:18', body: 'cam-15 · tier-1 efficientnet · class=assault · 0.76', tone: 'tier', cls: 'ASSAULT' },
  { ts: '03:13:19', body: 'cam-15 · tier-2 videomae · class=assault · 0.89 ✓', tone: 'tier', cls: 'ASSAULT' },
];

function InferenceTerminal({ onActiveClass }: { onActiveClass: (c: CrimeClass) => void }) {
  const [cursor, setCursor] = useState(0);

  useEffect(() => {
    const id = setInterval(() => setCursor((c) => (c + 1) % SCRIPT.length), 1800);
    return () => clearInterval(id);
  }, []);

  // Notify parent whenever a line with a class scrolls to the bottom (most-recent).
  useEffect(() => {
    const recent = SCRIPT[cursor];
    if (recent.cls) onActiveClass(recent.cls);
  }, [cursor, onActiveClass]);

  // Render the last 5 lines ending at cursor.
  const visible = useMemo(() => {
    const arr: LogLine[] = [];
    for (let k = 4; k >= 0; k--) {
      arr.push(SCRIPT[(cursor - k + SCRIPT.length) % SCRIPT.length]);
    }
    return arr;
  }, [cursor]);

  return (
    <div className="overflow-hidden rounded-2xl border border-white/8 bg-[rgba(9,21,19,0.55)] shadow-[0_30px_80px_-30px_rgba(0,0,0,0.8)] backdrop-blur-xl">
      <div className="flex items-center justify-between border-b border-white/8 px-4 py-2.5">
        <div className="flex items-center gap-2">
          <span className="h-2.5 w-2.5 rounded-full bg-rose-500/80" />
          <span className="h-2.5 w-2.5 rounded-full bg-amber-400/80" />
          <span className="h-2.5 w-2.5 rounded-full bg-emerald-500/80" />
          <span className="ml-3 font-mono text-[11px] uppercase tracking-[0.18em] text-white/45">
            inference.log · live tail
          </span>
        </div>
        <div className="flex items-center gap-2 font-mono text-[10px] uppercase tracking-wider text-white/45">
          <span className="relative flex h-1.5 w-1.5">
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
            <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-emerald-400" />
          </span>
          streaming
        </div>
      </div>

      <div className="relative h-[160px] px-4 py-3 font-mono text-[12.5px] leading-[1.85]">
        <AnimatePresence initial={false}>
          {visible.map((line, idx) => {
            const opacity = 0.35 + idx * 0.16;
            const isLast = idx === visible.length - 1;
            return (
              <motion.div
                key={`${cursor}-${idx}`}
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity, y: 0 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.4 }}
                className="flex gap-3 truncate"
              >
                <span className="text-white/35">[{line.ts}]</span>
                <span
                  className={
                    line.tone === 'muted'
                      ? 'text-white/55'
                      : line.tone === 'accept'
                      ? 'text-white/75'
                      : line.tone === 'tier'
                      ? 'text-[#5DD5A3]'
                      : 'text-rose-400'
                  }
                >
                  {line.body}
                  {isLast && (
                    <motion.span
                      className="ml-1 inline-block h-3.5 w-[7px] translate-y-0.5 bg-[#5DD5A3]"
                      animate={{ opacity: [1, 0, 1] }}
                      transition={{ duration: 1, repeat: Infinity, ease: 'linear' }}
                    />
                  )}
                </span>
              </motion.div>
            );
          })}
        </AnimatePresence>
      </div>
    </div>
  );
}

/* ────────────────────────────────────────────────────────────────────────── */
/* Stat strip below hero                                                     */
/* ────────────────────────────────────────────────────────────────────────── */
function StatStrip() {
  const items = [
    { kpi: '< 3s', label: 'Detection latency, end-to-end' },
    { kpi: '< 1%', label: 'Frames reach the heavy model' },
    { kpi: '5', label: 'Crime classes recognised' },
    { kpi: '0', label: 'Cloud dependencies for core flow' },
  ];
  return (
    <section className="relative border-y border-white/5 bg-[#091513]">
      <div className="mx-auto grid max-w-[1440px] grid-cols-2 divide-x divide-white/5 px-5 sm:px-8 md:grid-cols-4 lg:px-12">
        {items.map((it, i) => (
          <motion.div
            key={it.kpi}
            initial={{ opacity: 0, y: 14 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, margin: '-80px' }}
            transition={{ delay: i * 0.08, duration: 0.6 }}
            className="px-6 py-7"
          >
            <p className="font-serif text-3xl font-medium tracking-tight text-[#F5F2EC] sm:text-4xl">
              {it.kpi}
            </p>
            <p className="mt-1 text-xs text-white/55">{it.label}</p>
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
      title: 'Detection gap',
      body:
        'A two-person night shift cannot stay vigilant across 30 camera tiles. Operator attention measurably collapses inside 20 minutes.',
    },
    {
      icon: Radar,
      title: 'Night-time blindness',
      body:
        'Standard cameras and motion analytics fall apart in low light — exactly when most premise crimes occur.',
    },
    {
      icon: Radio,
      title: 'Communication delay',
      body:
        'Even when something is spotted, alerting field guards is a phone call: no evidence attached, no record kept.',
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
              viewport={{ once: true, margin: '-100px' }}
              transition={{ delay: i * 0.1, duration: 0.7 }}
              className="group relative overflow-hidden rounded-2xl border border-white/8 bg-gradient-to-b from-white/[0.03] to-transparent p-7 transition-colors hover:border-[#5DD5A3]/25"
            >
              <div className="mb-5 inline-flex h-10 w-10 items-center justify-center rounded-xl bg-white/[0.04] text-[#5DD5A3] transition-colors group-hover:bg-[#5DD5A3]/10">
                <it.icon className="h-5 w-5" />
              </div>
              <h3 className="font-serif text-2xl font-medium text-[#F5F2EC]">{it.title}</h3>
              <p className="mt-3 text-sm leading-relaxed text-white/60">{it.body}</p>
              <span className="absolute -right-10 -top-10 h-32 w-32 rounded-full bg-[#5DD5A3]/10 opacity-0 blur-2xl transition-opacity group-hover:opacity-100" />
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
        className="mb-3 font-mono text-[11px] uppercase tracking-[0.22em] text-[#5DD5A3]/85"
      >
        {kicker}
      </motion.p>
      <motion.h2
        initial={{ opacity: 0, y: 16 }}
        whileInView={{ opacity: 1, y: 0 }}
        viewport={{ once: true }}
        transition={{ duration: 0.7 }}
        className="text-balance font-serif text-4xl font-medium leading-[1.05] tracking-tight text-[#F5F2EC] sm:text-5xl"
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
    { name: 'Ingest', detail: '30 fps · RTSP', survive: 1.0 },
    { name: 'Frame skip', detail: '1 of N kept', survive: 0.33 },
    { name: 'Motion', detail: 'MOG2 gate', survive: 0.18 },
    { name: 'Person', detail: 'YOLOv8n', survive: 0.09 },
    { name: 'Chaos', detail: 'Optical flow', survive: 0.04 },
    { name: 'Tier-1', detail: 'EfficientNet', survive: 0.018 },
    { name: 'Aggregate', detail: '8-of-10 vote', survive: 0.012 },
    { name: 'Tier-2', detail: 'VideoMAE', survive: 0.008 },
    { name: 'Triage', detail: 'HIGH / MED / LOW', survive: 0.008 },
  ];

  return (
    <section id="pipeline" className="relative overflow-hidden py-28">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_center,rgba(93,213,163,0.08),transparent_70%)]" />
      <div className="mx-auto max-w-[1440px] px-5 sm:px-8 lg:px-12">
        <div className="flex flex-col items-start justify-between gap-6 md:flex-row md:items-end">
          <SectionLabel
            kicker="Why it runs on a mini-PC"
            title="A multi-stage funnel that drops 99% of frames before the heavy model ever wakes up."
          />
          <p className="max-w-sm text-sm text-white/55">
            Each gate kills work that doesn&rsquo;t deserve a GPU. What survives is rare, urgent, and worth
            verifying.
          </p>
        </div>

        <div className="mt-14 overflow-hidden rounded-3xl border border-white/8 bg-gradient-to-b from-white/[0.02] to-transparent p-6 sm:p-10">
          <div className="grid grid-cols-9 gap-1 font-mono text-[10px] uppercase tracking-wider text-white/45">
            {stages.map((s) => (
              <div key={s.name} className="text-center">
                <div className="text-[#5DD5A3]/85">{s.name}</div>
                <div className="mt-0.5 text-[9px] text-white/30">{s.detail}</div>
              </div>
            ))}
          </div>

          <div className="relative mt-6 h-[280px]">
            <PipelineLane stages={stages} />
          </div>

          <div className="mt-8 grid grid-cols-9 gap-1">
            {stages.map((s, i) => (
              <div key={i} className="relative h-1 overflow-hidden rounded-full bg-white/8">
                <motion.span
                  initial={{ scaleX: 0 }}
                  whileInView={{ scaleX: s.survive }}
                  viewport={{ once: true }}
                  transition={{ duration: 1.2, delay: 0.2 + i * 0.08, ease: 'easeOut' }}
                  className="absolute inset-y-0 left-0 origin-left rounded-full bg-gradient-to-r from-[#A8E8CD] to-[#5DD5A3]"
                />
              </div>
            ))}
          </div>
          <div className="mt-3 grid grid-cols-9 gap-1 text-center font-mono text-[10px] text-white/55">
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
            className="mt-10 flex flex-col items-center gap-3 rounded-xl border border-[#5DD5A3]/20 bg-[#5DD5A3]/[0.04] py-5 text-center"
          >
            <span className="font-mono text-[11px] uppercase tracking-[0.2em] text-[#5DD5A3]/90">Result</span>
            <p className="max-w-md text-balance font-serif text-2xl text-[#F5F2EC]">
              From <span className="tabular-nums">100</span> frames per second per camera, fewer than{' '}
              <span className="text-[#5DD5A3] tabular-nums">1</span> ever wake the heavy model.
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
          className="absolute inset-y-0 w-px bg-white/8"
          style={{ left: `${(i / (stages.length - 1)) * 100}%` }}
        />
      ))}
      {[0.18, 0.34, 0.5, 0.66, 0.82].map((y, i) => (
        <div key={i} className="absolute h-px w-full bg-white/[0.04]" style={{ top: `${y * 100}%` }} />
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
        isSurvivor ? 'bg-[#5DD5A3] shadow-[0_0_10px_rgba(93,213,163,0.7)]' : 'bg-white/55'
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
        ease: 'linear',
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
    { icon: Eye, name: 'Operator', body: 'Live camera grid, alert queue, and one-click verify.', tag: 'Web · M07' },
    { icon: MapIcon, name: 'Security Command', body: 'Map-first dispatch with suspect-trail polylines.', tag: 'Web · M08' },
    { icon: Smartphone, name: 'Field Guard', body: 'Mobile push, panic button, offline queue.', tag: 'Mobile · M11' },
    { icon: Cpu, name: 'Administrator', body: 'User CRUD, camera registry, hot-applied tuning.', tag: 'Web · M13' },
    { icon: TrendingUp, name: 'Society Manager', body: 'Heatmaps, trends, risk scores, plain-English chatbot.', tag: 'Web · M09 + M12' },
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
              viewport={{ once: true, margin: '-80px' }}
              transition={{ delay: i * 0.08, duration: 0.6 }}
              whileHover={{ y: -4 }}
              className="group relative flex flex-col overflow-hidden rounded-2xl border border-white/8 bg-white/[0.02] p-5 transition-colors hover:border-[#5DD5A3]/25 hover:bg-white/[0.04]"
            >
              <div className="mb-5 inline-flex h-9 w-9 items-center justify-center rounded-xl bg-white/[0.04] text-[#5DD5A3]">
                <r.icon className="h-4.5 w-4.5" />
              </div>
              <h3 className="font-serif text-xl font-medium text-[#F5F2EC]">{r.name}</h3>
              <p className="mt-2 flex-1 text-[13px] leading-relaxed text-white/55">{r.body}</p>
              <span className="mt-5 font-mono text-[10px] uppercase tracking-[0.18em] text-white/35">
                {r.tag}
              </span>
              <span className="absolute right-4 top-4 text-white/20 transition-all group-hover:translate-x-1 group-hover:translate-y-[-2px] group-hover:text-[#5DD5A3]">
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
          <p className="mt-6 max-w-md text-[15px] leading-relaxed text-white/65">
            When the internet drops, every on-site function continues — detection, dashboards, mobile app on
            local Wi-Fi, evidence recording. Off-site notifications queue locally and flush the moment
            connectivity returns.
          </p>
          <ul className="mt-8 space-y-3 text-sm text-white/70">
            {[
              'Operator + command dashboards stay live on LAN',
              'Mobile app queues incidents and syncs in under 30 seconds',
              'WhatsApp / SMS / email alerts replay automatically when online',
            ].map((t) => (
              <li key={t} className="flex items-start gap-3">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#5DD5A3]" />
                <span>{t}</span>
              </li>
            ))}
          </ul>

          <button
            onClick={() => setUnplugged((u) => !u)}
            className="group mt-10 inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/[0.03] px-5 py-2.5 text-sm font-medium text-white/85 transition-colors hover:bg-white/[0.07]"
          >
            <span>{unplugged ? 'Plug it back in' : 'Unplug the cable'}</span>
            <Zap className="h-3.5 w-3.5 text-[#5DD5A3] transition-transform group-hover:rotate-12" />
          </button>
        </div>

        <div className="relative h-[460px] overflow-hidden rounded-3xl border border-white/8 bg-gradient-to-br from-white/[0.04] via-transparent to-transparent">
          <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_50%_30%,rgba(93,213,163,0.10),transparent_60%)]" />

          <div className="absolute left-1/2 top-7 -translate-x-1/2">
            <AnimatePresence mode="wait">
              {unplugged ? (
                <motion.div
                  key="off"
                  initial={{ opacity: 0, y: -8, scale: 0.96 }}
                  animate={{ opacity: 1, y: 0, scale: 1 }}
                  exit={{ opacity: 0, y: 8, scale: 0.96 }}
                  className="inline-flex items-center gap-2 rounded-full border border-[#5DD5A3]/30 bg-[#5DD5A3]/10 px-3.5 py-1.5 text-[12px] font-medium text-[#A8E8CD]"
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
              <rect x="6" y="80" width="60" height="40" rx="6" fill="#0E1A17" stroke="#ffffff20" />
              <rect x="14" y="92" width="44" height="16" rx="3" fill="#000" />
              <rect x="294" y="80" width="60" height="40" rx="6" fill="#0E1A17" stroke="#ffffff20" />
              <rect x="302" y="92" width="44" height="16" rx="3" fill="#000" />
              <text x="36" y="135" textAnchor="middle" className="fill-white/40 font-mono" fontSize="9">
                EDGE SERVER
              </text>
              <text x="324" y="135" textAnchor="middle" className="fill-white/40 font-mono" fontSize="9">
                INTERNET
              </text>

              <motion.path
                d="M66 100 C 110 100 130 100 175 100"
                stroke="#5DD5A3"
                strokeWidth="2.5"
                strokeLinecap="round"
                fill="none"
                animate={{ opacity: unplugged ? 0.4 : 1 }}
              />
              <motion.path
                d="M185 100 C 230 100 250 100 294 100"
                stroke="#5DD5A3"
                strokeWidth="2.5"
                strokeLinecap="round"
                fill="none"
                animate={
                  unplugged
                    ? { d: 'M210 130 C 240 150 260 160 294 100', opacity: 0.4 }
                    : { d: 'M185 100 C 230 100 250 100 294 100', opacity: 1 }
                }
                transition={{ duration: 0.7, ease: 'easeInOut' }}
              />
              <motion.rect
                x="170"
                y="92"
                width="20"
                height="16"
                rx="2"
                fill="#5DD5A3"
                animate={unplugged ? { x: 195, y: 122, rotate: 18 } : { x: 170, y: 92, rotate: 0 }}
                style={{ originX: '50%', originY: '50%' }}
                transition={{ duration: 0.7, ease: 'easeInOut' }}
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
              { icon: Eye, label: 'Detection' },
              { icon: ShieldCheck, label: 'Dashboards' },
              { icon: Smartphone, label: 'Mobile' },
            ].map((s) => (
              <div
                key={s.label}
                className="flex items-center gap-2 rounded-xl border border-white/8 bg-white/[0.02] px-3 py-2.5"
              >
                <s.icon className="h-3.5 w-3.5 text-emerald-400" />
                <span className="text-[12px] text-white/75">{s.label}</span>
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
      title: 'No biometrics, ever',
      body: 'Cross-camera tracking uses appearance only — clothing, body shape. No face matching.',
    },
    {
      icon: Shield,
      title: 'Auto-blurred evidence',
      body: 'Bystander faces and number plates are blurred before any human reviews a clip. Unmask is audit-logged.',
    },
    {
      icon: Sparkles,
      title: 'Gets smarter every shift',
      body: 'Every operator dismissal becomes labelled data for the next model release. No retraining drift.',
    },
  ];
  return (
    <section className="relative border-y border-white/5 bg-gradient-to-b from-[#0A1714] to-[#06110E] py-28">
      <div className="mx-auto max-w-[1440px] px-5 sm:px-8 lg:px-12">
        <SectionLabel kicker="Designed for trust" title="Privacy is the default — not a checkbox." />
        <div className="mt-14 grid gap-px overflow-hidden rounded-3xl border border-white/8 bg-white/[0.03] sm:grid-cols-3">
          {items.map((it, i) => (
            <motion.div
              key={it.title}
              initial={{ opacity: 0, y: 16 }}
              whileInView={{ opacity: 1, y: 0 }}
              viewport={{ once: true, margin: '-80px' }}
              transition={{ delay: i * 0.08, duration: 0.6 }}
              className="bg-[#06110E] p-8"
            >
              <div className="mb-5 inline-flex h-10 w-10 items-center justify-center rounded-xl bg-[#5DD5A3]/10 text-[#5DD5A3]">
                <it.icon className="h-5 w-5" />
              </div>
              <h3 className="font-serif text-xl text-[#F5F2EC]">{it.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-white/55">{it.body}</p>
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
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_center,rgba(93,213,163,0.20),transparent_60%)]" />
      <div className="pointer-events-none absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2">
        {[280, 420, 580, 760].map((r, i) => (
          <motion.div
            key={r}
            className="absolute -translate-x-1/2 -translate-y-1/2 rounded-full border border-[#5DD5A3]/10"
            style={{ width: r, height: r }}
            animate={{ rotate: i % 2 === 0 ? 360 : -360 }}
            transition={{ duration: 30 + i * 8, ease: 'linear', repeat: Infinity }}
          >
            <span
              className="absolute h-1.5 w-1.5 rounded-full bg-[#5DD5A3]/80"
              style={{ left: '50%', top: 0, transform: 'translate(-50%, -50%)' }}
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
          className="text-balance font-serif text-5xl font-medium leading-[0.98] tracking-tight text-[#F5F2EC] sm:text-6xl"
        >
          Bring sight to the cameras
          <br />
          <span className="italic text-white/85">already on your walls.</span>
        </motion.h2>
        <motion.p
          initial={{ opacity: 0, y: 14 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={{ once: true }}
          transition={{ duration: 0.6, delay: 0.1 }}
          className="mx-auto mt-6 max-w-xl text-balance text-[15px] text-white/60"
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
            className="group relative inline-flex items-center gap-2 overflow-hidden rounded-full bg-[#5DD5A3] px-7 py-3.5 text-sm font-semibold text-[#06110E] shadow-[0_10px_40px_-8px_rgba(93,213,163,0.45)] transition-transform hover:scale-[1.02]"
          >
            <span className="relative z-10">Schedule a demo</span>
            <ArrowRight className="relative z-10 h-4 w-4 transition-transform group-hover:translate-x-0.5" />
            <span className="absolute inset-0 -translate-x-full bg-gradient-to-r from-transparent via-white/40 to-transparent transition-transform duration-700 group-hover:translate-x-full" />
          </Link>
          <a
            href="#how"
            className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/[0.03] px-6 py-3.5 text-sm text-white/85 backdrop-blur transition-colors hover:bg-white/[0.07]"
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
    <footer className="border-t border-white/5 bg-[#040C0A] py-12 text-sm text-white/55">
      <div className="mx-auto flex max-w-[1440px] flex-col items-start justify-between gap-8 px-5 sm:px-8 md:flex-row md:items-center lg:px-12">
        <div className="flex items-center gap-2.5 text-[#F5F2EC]">
          <BrandMark size={22} />
          <span className="text-[14px] font-semibold tracking-tight">Nigraan</span>
        </div>
        <nav className="flex flex-wrap gap-x-7 gap-y-2">
          {['Solutions', 'Pricing', 'Docs', 'Security', 'Contact'].map((l) => (
            <a key={l} href="#" className="transition-colors hover:text-[#F5F2EC]">
              {l}
            </a>
          ))}
        </nav>
        <p className="text-xs text-white/35">© {new Date().getFullYear()} Nigraan. Built for bounded premises.</p>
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
    el.style.backgroundColor = '#06110E';
    el.classList.add('landing-active');
    return () => {
      el.style.backgroundColor = prevBg;
      el.classList.remove('landing-active');
    };
  }, []);

  return (
    <div
      className="relative min-h-screen overflow-x-clip bg-[#06110E] font-sans text-[#F5F2EC] antialiased selection:bg-[#5DD5A3]/30"
      style={{ colorScheme: 'dark' }}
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
      className="fixed inset-x-0 top-0 z-50 h-[2px] origin-left bg-gradient-to-r from-[#A8E8CD] via-[#5DD5A3] to-[#FF453A]"
    />
  );
}

