import { useState, type FormEvent } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { ArrowRight, Eye, EyeOff, Loader2 } from "lucide-react";
import { motion } from "framer-motion";

import { useLazyMeQuery, useLoginMutation } from "../store/api/authApi";
import { setTokens, setUser } from "../store/authSlice";
import { useAppDispatch } from "../store";
import { HOME_ROUTE_BY_ROLE } from "../lib/utils";
import { ThemeToggle } from "../components/ThemeToggle";

/* ── Brand mark — radar/aperture (SVG, no images) ─────────────────────── */
function BrandMark({ size = 24 }: { size?: number }) {
  return (
    <span className="relative inline-flex" style={{ width: size, height: size }}>
      <svg viewBox="0 0 32 32" className="h-full w-full">
        <defs>
          <linearGradient id="login-mark-grad" x1="0" y1="0" x2="32" y2="32" gradientUnits="userSpaceOnUse">
            <stop offset="0" stopColor="hsl(var(--primary))" />
            <stop offset="1" stopColor="hsl(var(--primary-glow))" />
          </linearGradient>
        </defs>
        <circle
          cx="16"
          cy="16"
          r="14"
          stroke="url(#login-mark-grad)"
          strokeWidth="1.2"
          fill="none"
          opacity="0.55"
        />
        <circle
          cx="16"
          cy="16"
          r="9"
          stroke="url(#login-mark-grad)"
          strokeWidth="1.2"
          fill="none"
          opacity="0.85"
        />
        <circle cx="16" cy="16" r="3" fill="url(#login-mark-grad)" />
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
            <linearGradient
              id="login-mark-sweep"
              x1="16"
              y1="16"
              x2="32"
              y2="16"
              gradientUnits="userSpaceOnUse"
            >
              <stop offset="0" stopColor="hsl(var(--primary))" stopOpacity="0.0" />
              <stop offset="1" stopColor="hsl(var(--primary))" stopOpacity="0.95" />
            </linearGradient>
          </defs>
          <path d="M16 16 L30 12 A14 14 0 0 1 30 20 Z" fill="url(#login-mark-sweep)" />
        </svg>
      </motion.span>
    </span>
  );
}

export default function LoginPage() {
  const [email, setEmail] = useState("operator@nigraan.local");
  const [password, setPassword] = useState("demo");
  const [showPwd, setShowPwd] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [login, { isLoading }] = useLoginMutation();
  const [fetchMe] = useLazyMeQuery();
  const dispatch = useAppDispatch();
  const navigate = useNavigate();
  const location = useLocation();

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      // Two calls, because that is the contract: login returns tokens, and the
      // identity comes from `/auth/me`. The role gating every route is read
      // from the database row rather than cached inside a login response, so a
      // token minted before a demotion cannot carry the old role around
      // (FR-M01-14).
      const tokens = await login({ email, password }).unwrap();
      dispatch(setTokens(tokens));

      const profile = await fetchMe().unwrap();
      dispatch(setUser(profile));

      const intended = (location.state as { from?: { pathname?: string } } | null)?.from?.pathname;
      const target = intended && intended !== "/login" ? intended : HOME_ROUTE_BY_ROLE[profile.role];
      navigate(target, { replace: true });
    } catch (err) {
      const msg =
        err &&
        typeof err === "object" &&
        "data" in err &&
        err.data &&
        typeof err.data === "object" &&
        "message" in err.data
          ? String((err.data as { message: unknown }).message)
          : "Sign in failed. Check your credentials.";
      setError(msg);
    }
  };

  const isDev = import.meta.env.DEV;

  return (
    <div className="flex min-h-screen w-full bg-background text-foreground">
      {/* ───────────────────────── LEFT — form ───────────────────────── */}
      <div className="flex w-full flex-col items-center px-6 py-8 sm:px-12 sm:py-10 lg:w-[46%] lg:px-16">
        <div className="flex w-full items-center justify-between">
          <a href="/" className="flex items-center gap-2.5">
            <BrandMark size={26} />
            <span className="text-[15px] font-semibold tracking-tight">Nigraan</span>
          </a>
          <ThemeToggle />
        </div>

        <div className="my-auto w-full max-w-sm py-12 text-center">
          <motion.h1
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5 }}
            className="font-serif text-[34px] font-medium leading-[1.1] tracking-tight"
          >
            Welcome back.
          </motion.h1>
          <motion.p
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, delay: 0.08 }}
            className="mt-2 text-sm text-muted-foreground"
          >
            Sign in to your console. Use the email your administrator assigned.
          </motion.p>

          <motion.form
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.5, delay: 0.16 }}
            onSubmit={onSubmit}
            className="mt-8 space-y-4 text-left"
          >
            <div>
              <label htmlFor="email" className="mb-1.5 block text-[13px] font-medium text-foreground">
                Email
              </label>
              <input
                id="email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="w-full rounded-md border border-input bg-card px-3.5 py-2.5 text-sm text-foreground transition-colors placeholder:text-muted-foreground/60 focus:border-primary/60 focus:outline-none focus:ring-2 focus:ring-ring/40"
                placeholder="you@your-society.local"
              />
            </div>

            <div>
              <div className="mb-1.5 flex items-center justify-between">
                <label htmlFor="password" className="text-[13px] font-medium text-foreground">
                  Password
                </label>
                <a
                  href="#"
                  className="text-[12px] font-medium text-primary transition-opacity hover:opacity-80"
                >
                  Forgot password?
                </a>
              </div>
              <div className="relative">
                <input
                  id="password"
                  type={showPwd ? "text" : "password"}
                  autoComplete="current-password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-md border border-input bg-card px-3.5 py-2.5 pr-11 text-sm text-foreground transition-colors placeholder:text-muted-foreground/60 focus:border-primary/60 focus:outline-none focus:ring-2 focus:ring-ring/40"
                />
                <button
                  type="button"
                  onClick={() => setShowPwd((s) => !s)}
                  aria-label={showPwd ? "Hide password" : "Show password"}
                  className="absolute inset-y-0 right-0 flex w-10 items-center justify-center text-muted-foreground transition-colors hover:text-foreground"
                >
                  {showPwd ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            {error && (
              <motion.div
                initial={{ opacity: 0, y: -4 }}
                animate={{ opacity: 1, y: 0 }}
                className="rounded-md border border-destructive/30 bg-destructive/[0.08] px-3 py-2 text-[13px] text-destructive"
              >
                {error}
              </motion.div>
            )}

            <button
              type="submit"
              disabled={isLoading}
              className="group relative flex w-full items-center justify-center gap-2 overflow-hidden rounded-md bg-primary px-4 py-2.5 text-sm font-semibold text-primary-foreground shadow-[0_4px_18px_-4px_hsl(var(--primary)/0.55)] transition-transform hover:scale-[1.005] disabled:opacity-60 disabled:hover:scale-100"
            >
              {isLoading && <Loader2 className="h-4 w-4 animate-spin" />}
              <span>Sign in</span>
              {!isLoading && (
                <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5" />
              )}
              <span className="absolute inset-0 -translate-x-full bg-gradient-to-r from-transparent via-white/20 to-transparent transition-transform duration-700 group-hover:translate-x-full" />
            </button>
          </motion.form>

          {isDev && (
            <details className="mt-6 rounded-md border border-border bg-card/40 px-3 py-2 text-left text-[12px] text-muted-foreground">
              <summary className="cursor-pointer font-medium text-foreground/85">
                Demo accounts (dev only)
              </summary>
              <div className="mt-2 space-y-0.5 font-mono">
                <p>operator@nigraan.local · OPERATOR</p>
                <p>command@nigraan.local · SECURITY_COMMAND</p>
                <p>admin@nigraan.local · ADMIN</p>
                <p>manager@nigraan.local · SOCIETY_MANAGER</p>
                <p className="pt-1 text-foreground/85">password: demo</p>
              </div>
            </details>
          )}

          <p className="mt-8 text-[12px] text-muted-foreground">
            New to Nigraan?{" "}
            <a href="#" className="font-medium text-primary hover:opacity-80">
              Talk to sales
            </a>
          </p>
        </div>

        <p className="self-stretch text-center font-mono text-[10.5px] uppercase tracking-[0.18em] text-muted-foreground/70">
          © {new Date().getFullYear()} Nigraan · Built for bounded premises
        </p>
      </div>

      {/* ─────────────────────── RIGHT — immersive ─────────────────────── */}
      <ImmersivePane />
    </div>
  );
}

/* ────────────────────────────────────────────────────────────────────── */
function ImmersivePane() {
  return (
    <div className="relative hidden flex-1 overflow-hidden border-l border-border bg-muted/40 lg:block">
      {/* warm corner gradient */}
      <div
        aria-hidden
        className="absolute inset-0 bg-[radial-gradient(circle_at_55%_45%,hsl(var(--primary)/0.18),transparent_55%),radial-gradient(circle_at_8%_92%,hsl(var(--primary-deep)/0.25),transparent_50%)]"
      />
      {/* perspective floor */}
      <PerspectiveFloor />
      {/* concentric ripple rings */}
      <RippleRings />
      {/* central brand mark */}
      <div className="absolute inset-0 flex items-center justify-center">
        <BrandMark size={140} />
      </div>
      {/* floating mini cards */}
      <FloatingPill className="left-[8%] top-[14%]" tone="muted" delay={0.15}>
        <span className="h-1.5 w-1.5 rounded-full bg-success" />
        CAM-04 · LIVE
      </FloatingPill>
      <FloatingPill className="right-[10%] top-[20%]" tone="alarm" delay={0.35}>
        <span className="h-1.5 w-1.5 rounded-full bg-destructive" />
        ALERT · INTRUSION 0.94
      </FloatingPill>
      <FloatingPill className="left-[14%] bottom-[20%]" tone="success" delay={0.55}>
        <span className="h-1.5 w-1.5 rounded-full bg-success" />
        OFFICER DISPATCHED
      </FloatingPill>
      <FloatingPill className="right-[14%] bottom-[14%]" tone="muted" delay={0.75}>
        TRAIL · 3 cameras
      </FloatingPill>

      {/* corner brand watermark */}
      <div className="absolute bottom-6 left-6 max-w-[260px] font-serif text-[15px] font-medium leading-snug text-foreground/60">
        “Eyes on every camera <span className="text-foreground">you already own.”</span>
      </div>
    </div>
  );
}

function PerspectiveFloor() {
  return (
    <svg
      aria-hidden
      viewBox="0 0 800 800"
      preserveAspectRatio="xMidYMax slice"
      className="absolute inset-x-0 bottom-0 h-[60%] w-full"
    >
      <defs>
        <linearGradient id="floor-fade" x1="0" y1="0" x2="0" y2="800">
          <stop offset="0" stopColor="hsl(var(--border))" stopOpacity="0" />
          <stop offset="0.6" stopColor="hsl(var(--border))" stopOpacity="0.7" />
          <stop offset="1" stopColor="hsl(var(--border))" stopOpacity="1" />
        </linearGradient>
      </defs>
      {/* horizontal lines (perspective) */}
      {[0.55, 0.66, 0.74, 0.81, 0.87, 0.92, 0.96, 0.99].map((y, i) => (
        <line
          key={i}
          x1="0"
          y1={y * 800}
          x2="800"
          y2={y * 800}
          stroke="url(#floor-fade)"
          strokeWidth={i > 4 ? 1 : 0.6}
          opacity={0.7}
        />
      ))}
      {/* vanishing-point lines */}
      {Array.from({ length: 13 }).map((_, i) => {
        const x = (i / 12) * 800;
        return (
          <line
            key={i}
            x1={x}
            y1="800"
            x2="400"
            y2="440"
            stroke="url(#floor-fade)"
            strokeWidth="0.5"
            opacity={0.5}
          />
        );
      })}
    </svg>
  );
}

function RippleRings() {
  return (
    <div aria-hidden className="absolute inset-0 flex items-center justify-center">
      {[0, 1, 2].map((i) => (
        <motion.span
          key={i}
          className="absolute rounded-full border border-primary/25"
          initial={{ width: 160, height: 160, opacity: 0 }}
          animate={{ width: 460, height: 460, opacity: [0, 0.7, 0] }}
          transition={{
            duration: 5,
            delay: i * 1.6,
            repeat: Infinity,
            ease: "easeOut",
          }}
        />
      ))}
    </div>
  );
}

function FloatingPill({
  children,
  className,
  tone = "muted",
  delay = 0,
}: {
  children: React.ReactNode;
  className?: string;
  tone?: "muted" | "alarm" | "success";
  delay?: number;
}) {
  const toneClass =
    tone === "alarm"
      ? "border-destructive/30 bg-destructive/[0.08] text-destructive"
      : tone === "success"
        ? "border-success/30 bg-success/[0.08] text-success"
        : "border-border bg-card/80 text-foreground/85";

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: [0, -4, 0] }}
      transition={{
        opacity: { duration: 0.6, delay },
        y: { duration: 4 + delay, repeat: Infinity, ease: "easeInOut" },
      }}
      className={`absolute inline-flex items-center gap-2 rounded-full border px-3 py-1.5 font-mono text-[10.5px] uppercase tracking-[0.16em] backdrop-blur ${toneClass} ${className ?? ""}`}
    >
      {children}
    </motion.div>
  );
}
