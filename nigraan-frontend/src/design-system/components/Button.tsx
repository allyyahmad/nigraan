import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from "react";

import { cx } from "../cx";
import { Kbd } from "./Kbd";

type Variant = "primary" | "secondary" | "quiet";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: "sm" | "md";
  icon?: ReactNode;
  /** A keyboard shortcut shown on the button itself (FR-M07-13). */
  shortcut?: string;
}

/**
 * Three weights, no colour. **Colour is reserved for meaning**, so a button
 * never carries severity red or health green: primary is the inverted pair
 * (ink on canvas reversed), secondary sits on the raised surface with a
 * control border that clears 3:1, quiet is text.
 *
 * Verify and Dismiss are both `secondary` on purpose — FR-M07-05 asks for
 * symmetric interaction cost, and a louder Verify is an asymmetry an operator
 * feels at 3 a.m.
 */
export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = "secondary", size = "md", icon, shortcut, className, children, type = "button", ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      type={type}
      className={cx(
        "inline-flex select-none items-center justify-center gap-1.5 rounded-soft font-medium",
        "transition-colors duration-150 ease-out",
        "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus",
        "disabled:cursor-not-allowed disabled:opacity-50",
        size === "sm" ? "h-7 px-2.5 text-label" : "h-9 px-3.5 text-body",
        variant === "primary" && "bg-ink text-canvas hover:bg-ink/90",
        variant === "secondary" && "bg-raised text-ink ring-1 ring-inset ring-line-strong hover:bg-line/60",
        variant === "quiet" && "text-ink-muted hover:bg-raised hover:text-ink",
        className,
      )}
      {...rest}
    >
      {icon}
      {children}
      {shortcut && <Kbd className="ml-1">{shortcut}</Kbd>}
    </button>
  );
});
