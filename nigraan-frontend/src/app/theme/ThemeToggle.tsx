import { motion, AnimatePresence, useReducedMotion } from "framer-motion";
import { Moon, Sun } from "lucide-react";

import { cx } from "@/design-system";
import { useTheme } from "./useTheme";

interface Props {
  className?: string;
  /** `chrome` blends into the header; `pill` stands on its own, as on sign-in. */
  variant?: "chrome" | "pill";
  /** Where the tooltip opens. `above` at the foot of the sidebar, where one
   * below would hang past the window and make the whole page scroll. */
  tip?: "below" | "above";
}

/**
 * Light or dark, with its action in a tooltip on hover and keyboard focus. The
 * tooltip is drawn by the page, not the browser's `title`, so it appears at
 * once and in the console's type; the button's name carries the same words
 * for a screen reader, and the tooltip is hidden from it.
 */
export function ThemeToggle({ className, variant = "chrome", tip = "below" }: Props) {
  const { theme, toggle } = useTheme();
  const isDark = theme === "dark";
  const still = useReducedMotion();
  const label = isDark ? "Switch to light mode" : "Switch to dark mode";
  const Icon = isDark ? Moon : Sun;

  return (
    <span className={cx("group relative inline-flex", className)}>
      <button
        type="button"
        onClick={toggle}
        aria-label={label}
        className={cx(
          "relative inline-flex size-9 shrink-0 items-center justify-center overflow-hidden rounded-full text-ink-muted transition-colors hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus",
          variant === "pill"
            ? "bg-panel ring-1 ring-inset ring-line hover:bg-raised hover:ring-line-strong"
            : "hover:bg-raised",
        )}
      >
        <AnimatePresence initial={false} mode="wait">
          <motion.span
            key={theme}
            initial={still ? false : { y: 14, opacity: 0, rotate: -30 }}
            animate={{ y: 0, opacity: 1, rotate: 0 }}
            exit={still ? undefined : { y: -14, opacity: 0, rotate: 30 }}
            transition={{ duration: 0.22, ease: "easeOut" }}
            className="absolute"
          >
            <Icon aria-hidden className="size-4" />
          </motion.span>
        </AnimatePresence>
      </button>
      <span
        aria-hidden
        className={cx(
          "pointer-events-none absolute z-40 whitespace-nowrap rounded-soft bg-raised px-2 py-1 font-ui text-caption text-ink opacity-0 ring-1 ring-line-strong transition-opacity delay-150 group-hover:opacity-100 group-has-[:focus-visible]:opacity-100",
          tip === "above" ? "bottom-full left-0 mb-2" : "right-0 top-full mt-2",
        )}
      >
        {label}
      </span>
    </span>
  );
}
