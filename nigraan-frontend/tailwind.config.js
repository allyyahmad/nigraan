/** @type {import('tailwindcss').Config} */
export default {
  darkMode: ["class"],
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    container: {
      center: true,
      padding: "2rem",
      screens: { "2xl": "1400px" },
    },
    extend: {
      colors: {
        // ── F0 design-system tokens (src/design-system/tokens.css) ──────────
        // Final names: F1 keeps these and removes everything else in this
        // block, along with Tailwind's default palette.
        canvas: "rgb(var(--n-canvas) / <alpha-value>)",
        panel: "rgb(var(--n-panel) / <alpha-value>)",
        raised: "rgb(var(--n-raised) / <alpha-value>)",
        line: { DEFAULT: "rgb(var(--n-line) / <alpha-value>)", strong: "rgb(var(--n-line-strong) / <alpha-value>)" },
        ink: { DEFAULT: "rgb(var(--n-ink) / <alpha-value>)", muted: "rgb(var(--n-ink-muted) / <alpha-value>)" },
        focus: "rgb(var(--n-focus) / <alpha-value>)",
        sev: {
          critical: "rgb(var(--n-sev-critical) / <alpha-value>)",
          "on-critical": "rgb(var(--n-on-critical) / <alpha-value>)",
          high: "rgb(var(--n-sev-high) / <alpha-value>)",
          medium: "rgb(var(--n-sev-medium) / <alpha-value>)",
          low: "rgb(var(--n-sev-low) / <alpha-value>)",
        },
        cam: {
          healthy: "rgb(var(--n-cam-healthy) / <alpha-value>)",
          degraded: "rgb(var(--n-cam-degraded) / <alpha-value>)",
          offline: "rgb(var(--n-cam-offline) / <alpha-value>)",
        },
        // ── legacy tokens, removed in F1 ─────────────────────────────────────
        border: "hsl(var(--border))",
        input: "hsl(var(--input))",
        ring: "hsl(var(--ring))",
        background: "hsl(var(--background))",
        foreground: "hsl(var(--foreground))",
        surface: {
          DEFAULT: "hsl(var(--surface))",
          muted: "hsl(var(--surface-muted))",
        },
        primary: {
          DEFAULT: "hsl(var(--primary))",
          foreground: "hsl(var(--primary-foreground))",
          glow: "hsl(var(--primary-glow))",
        },
        secondary: {
          DEFAULT: "hsl(var(--secondary))",
          foreground: "hsl(var(--secondary-foreground))",
        },
        destructive: {
          DEFAULT: "hsl(var(--destructive))",
          foreground: "hsl(var(--destructive-foreground))",
        },
        warning: {
          DEFAULT: "hsl(var(--warning))",
          foreground: "hsl(var(--warning-foreground))",
        },
        success: {
          DEFAULT: "hsl(var(--success))",
          foreground: "hsl(var(--success-foreground))",
        },
        info: {
          DEFAULT: "hsl(var(--info))",
          foreground: "hsl(var(--info-foreground))",
        },
        muted: {
          DEFAULT: "hsl(var(--muted))",
          foreground: "hsl(var(--muted-foreground))",
        },
        accent: {
          DEFAULT: "hsl(var(--accent))",
          foreground: "hsl(var(--accent-foreground))",
        },
        popover: {
          DEFAULT: "hsl(var(--popover))",
          foreground: "hsl(var(--popover-foreground))",
        },
        card: {
          DEFAULT: "hsl(var(--card))",
          foreground: "hsl(var(--card-foreground))",
        },
        sidebar: {
          DEFAULT: "hsl(var(--sidebar-background))",
          foreground: "hsl(var(--sidebar-foreground))",
          primary: "hsl(var(--sidebar-primary))",
          "primary-foreground": "hsl(var(--sidebar-primary-foreground))",
          accent: "hsl(var(--sidebar-accent))",
          "accent-foreground": "hsl(var(--sidebar-accent-foreground))",
          border: "hsl(var(--sidebar-border))",
          ring: "hsl(var(--sidebar-ring))",
        },
      },
      borderRadius: {
        tight: "2px", // F0
        soft: "4px", // F0
        lg: "var(--radius)",
        md: "calc(var(--radius) - 2px)",
        sm: "calc(var(--radius) - 4px)",
      },
      backgroundImage: {
        "gradient-header": "var(--gradient-header)",
        "gradient-accent": "var(--gradient-accent)",
      },
      boxShadow: {
        elevated: "var(--shadow-elevated)",
        card: "var(--shadow-card)",
        popup: "var(--shadow-popup)",
      },
      fontFamily: {
        // F0 type (src/design-system/fonts.ts).
        ui: ['"Atkinson Hyperlegible Next Variable"', "ui-sans-serif", "system-ui", "sans-serif"],
        data: ['"Atkinson Hyperlegible Mono Variable"', "ui-monospace", "monospace"],
        urdu: ['"Noto Nastaliq Urdu"', "serif"],
        "urdu-ui": ['"Noto Sans Arabic"', "sans-serif"],
        // The legacy screens' names, pointed at the approved faces until each
        // screen is rebuilt. Inter and Fraunces only ever came from Google's CDN,
        // which NFR-PART-1 forbids; `serif` goes with the landing page.
        sans: ['"Atkinson Hyperlegible Next Variable"', "ui-sans-serif", "system-ui", "sans-serif"],
        mono: ['"Atkinson Hyperlegible Mono Variable"', "ui-monospace", "monospace"],
        serif: ['"Atkinson Hyperlegible Next Variable"', "ui-sans-serif", "system-ui", "sans-serif"],
      },
      fontSize: {
        caption: ["12px", { lineHeight: "16px" }],
        label: ["13px", { lineHeight: "18px" }],
        body: ["14px", { lineHeight: "20px" }],
        "body-lg": ["16px", { lineHeight: "24px" }],
        title: ["20px", { lineHeight: "28px", fontWeight: "600" }],
        headline: ["24px", { lineHeight: "32px", fontWeight: "600" }],
        display: ["32px", { lineHeight: "40px", fontWeight: "600" }],
      },
      keyframes: {
        "accordion-down": {
          from: { height: "0" },
          to: { height: "var(--radix-accordion-content-height)" },
        },
        "accordion-up": {
          from: { height: "var(--radix-accordion-content-height)" },
          to: { height: "0" },
        },
        "pulse-dot": {
          "0%, 100%": { boxShadow: "0 0 0 0 hsl(var(--destructive) / 0.55)" },
          "70%": { boxShadow: "0 0 0 8px hsl(var(--destructive) / 0)" },
        },
        blink: {
          "0%, 100%": { opacity: "1" },
          "50%": { opacity: "0.35" },
        },
      },
      animation: {
        "accordion-down": "accordion-down 0.2s ease-out",
        "accordion-up": "accordion-up 0.2s ease-out",
        "pulse-dot": "pulse-dot 1.6s ease-out infinite",
        blink: "blink 1.2s ease-in-out infinite",
      },
    },
  },
  plugins: [require("tailwindcss-animate")],
};
