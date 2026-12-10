/** @type {import('tailwindcss').Config} */
export default {
  // Nothing writes `dark:`; the tokens carry both themes. Defined so a `dark:`
  // written later follows the app's own theme attribute, not the OS setting.
  darkMode: ["selector", ':root:not([data-theme="light"])'],
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    container: {
      center: true,
      padding: "2rem",
      screens: { "2xl": "1400px" },
    },
    // **The whole palette, not an extension of Tailwind's** (FRONTEND_PLAN.md
    // §4). `bg-blue-500`, `text-gray-400`, `bg-black` and their kind do not
    // exist: colour comes from the semantic tokens in
    // `src/design-system/tokens.css`, measured in both themes by
    // `tokens.contrast.test.ts`, so a hue on screen always means something.
    colors: {
      transparent: "transparent",
      current: "currentColor",
      inherit: "inherit",

      canvas: "rgb(var(--n-canvas) / <alpha-value>)",
      panel: "rgb(var(--n-panel) / <alpha-value>)",
      raised: "rgb(var(--n-raised) / <alpha-value>)",
      line: {
        DEFAULT: "rgb(var(--n-line) / <alpha-value>)",
        strong: "rgb(var(--n-line-strong) / <alpha-value>)",
      },
      ink: {
        DEFAULT: "rgb(var(--n-ink) / <alpha-value>)",
        muted: "rgb(var(--n-ink-muted) / <alpha-value>)",
      },
      focus: "rgb(var(--n-focus) / <alpha-value>)",
      action: "rgb(var(--n-action) / <alpha-value>)",
      "on-action": "rgb(var(--n-on-action) / <alpha-value>)",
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
      video: "rgb(var(--n-video) / <alpha-value>)",
      "on-video": "rgb(var(--n-on-video) / <alpha-value>)",

      // ── Legacy names, aliased to the tokens ─────────────────────────────
      // The screens built before F0 say `bg-background`, `text-muted-foreground`,
      // `bg-primary`. Each now resolves to a semantic token, so those screens
      // draw from the same measured palette as everything new, in both themes,
      // without being rewritten first. A rebuilt screen uses the token names
      // directly, and these go when the last screen using them does.
      background: "rgb(var(--n-canvas) / <alpha-value>)",
      foreground: "rgb(var(--n-ink) / <alpha-value>)",
      surface: {
        DEFAULT: "rgb(var(--n-canvas) / <alpha-value>)",
        muted: "rgb(var(--n-panel) / <alpha-value>)",
      },
      card: {
        DEFAULT: "rgb(var(--n-panel) / <alpha-value>)",
        foreground: "rgb(var(--n-ink) / <alpha-value>)",
      },
      popover: {
        DEFAULT: "rgb(var(--n-raised) / <alpha-value>)",
        foreground: "rgb(var(--n-ink) / <alpha-value>)",
      },
      // The primary action is the action colour (steel blue).
      primary: {
        DEFAULT: "rgb(var(--n-action) / <alpha-value>)",
        foreground: "rgb(var(--n-on-action) / <alpha-value>)",
        glow: "rgb(var(--n-ink-muted) / <alpha-value>)",
      },
      secondary: {
        DEFAULT: "rgb(var(--n-raised) / <alpha-value>)",
        foreground: "rgb(var(--n-ink) / <alpha-value>)",
      },
      muted: {
        DEFAULT: "rgb(var(--n-raised) / <alpha-value>)",
        foreground: "rgb(var(--n-ink-muted) / <alpha-value>)",
      },
      accent: {
        DEFAULT: "rgb(var(--n-raised) / <alpha-value>)",
        foreground: "rgb(var(--n-ink) / <alpha-value>)",
      },
      destructive: {
        DEFAULT: "rgb(var(--n-sev-critical) / <alpha-value>)",
        foreground: "rgb(var(--n-on-critical) / <alpha-value>)",
      },
      warning: {
        DEFAULT: "rgb(var(--n-sev-high) / <alpha-value>)",
        foreground: "rgb(var(--n-canvas) / <alpha-value>)",
      },
      success: {
        DEFAULT: "rgb(var(--n-cam-healthy) / <alpha-value>)",
        foreground: "rgb(var(--n-canvas) / <alpha-value>)",
      },
      info: {
        DEFAULT: "rgb(var(--n-focus) / <alpha-value>)",
        foreground: "rgb(var(--n-canvas) / <alpha-value>)",
      },
      border: "rgb(var(--n-line) / <alpha-value>)",
      input: "rgb(var(--n-line-strong) / <alpha-value>)",
      ring: "rgb(var(--n-focus) / <alpha-value>)",
    },
    extend: {
      borderRadius: {
        tight: "2px",
        soft: "4px",
        // The legacy screens' radii, held to the system's 2 to 4px.
        lg: "4px",
        md: "4px",
        sm: "2px",
      },
      fontFamily: {
        // Type (src/design-system/fonts.ts).
        ui: ['"Atkinson Hyperlegible Next Variable"', "ui-sans-serif", "system-ui", "sans-serif"],
        data: ['"Atkinson Hyperlegible Mono Variable"', "ui-monospace", "monospace"],
        urdu: ['"Noto Nastaliq Urdu"', "serif"],
        "urdu-ui": ['"Noto Sans Arabic"', "sans-serif"],
        // The legacy screens' names, pointed at the approved faces.
        sans: ['"Atkinson Hyperlegible Next Variable"', "ui-sans-serif", "system-ui", "sans-serif"],
        mono: ['"Atkinson Hyperlegible Mono Variable"', "ui-monospace", "monospace"],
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
      // Legacy, for the operator console's alert pop-up until F2.
      keyframes: {
        blink: {
          "0%, 100%": { opacity: "1" },
          "50%": { opacity: "0.35" },
        },
      },
      animation: {
        blink: "blink 1.2s ease-in-out infinite",
      },
    },
  },
  plugins: [require("tailwindcss-animate")],
};
