import { forwardRef, type ClipboardEvent } from "react";

import { cx } from "@/design-system";

export const CODE_LENGTH = 6;

interface Props {
  id: string;
  value: string;
  onChange: (digits: string) => void;
  invalid?: boolean;
  disabled?: boolean;
  describedBy?: string;
  autoFocus?: boolean;
}

/**
 * Six boxes for a six-digit code, drawn over one real input. Typing fills the
 * next box, Backspace empties the last, and a pasted code fills all six. The
 * input underneath keeps what the boxes cannot: the phone's offer to fill a
 * code it received (`one-time-code`), one label for a screen reader, and one
 * value for the form. The caret always sits after the last digit, so the
 * boxes and the value never disagree.
 */
export const CodeBoxes = forwardRef<HTMLInputElement, Props>(function CodeBoxes(
  { id, value, onChange, invalid, disabled, describedBy, autoFocus },
  ref,
) {
  const keepCaretAtEnd = (input: HTMLInputElement) => {
    const end = input.value.length;
    input.setSelectionRange(end, end);
  };
  const onPaste = (e: ClipboardEvent<HTMLInputElement>) => {
    e.preventDefault();
    onChange(e.clipboardData.getData("text").replace(/\D/g, "").slice(0, CODE_LENGTH));
  };
  const active = Math.min(value.length, CODE_LENGTH - 1);

  return (
    <div className="group/code relative">
      <div aria-hidden className="grid grid-cols-6 gap-2">
        {Array.from({ length: CODE_LENGTH }, (_, i) => {
          const digit = value[i];
          const current = i === active;
          return (
            <span
              key={i}
              className={cx(
                "relative grid h-14 place-items-center rounded-soft bg-panel font-data text-headline tabular-nums text-ink ring-[1.5px] ring-inset transition-colors",
                invalid ? "ring-sev-high" : digit ? "ring-ink-muted" : "ring-line-strong",
                // The box the next digit goes into, while the input has focus.
                current &&
                  "group-has-[:focus-visible]/code:bg-canvas group-has-[:focus-visible]/code:outline group-has-[:focus-visible]/code:outline-2 group-has-[:focus-visible]/code:outline-offset-1 group-has-[:focus-visible]/code:outline-focus",
              )}
            >
              {digit ?? ""}
              {current && !digit && (
                <span className="absolute h-6 w-0.5 bg-ink opacity-0 group-has-[:focus-visible]/code:animate-[blink_1.1s_steps(1)_infinite] group-has-[:focus-visible]/code:opacity-100" />
              )}
            </span>
          );
        })}
      </div>
      <input
        ref={ref}
        id={id}
        autoFocus={autoFocus}
        autoComplete="one-time-code"
        inputMode="numeric"
        pattern="[0-9]*"
        spellCheck={false}
        maxLength={CODE_LENGTH}
        disabled={disabled}
        value={value}
        aria-invalid={invalid || undefined}
        aria-describedby={describedBy}
        onChange={(e) => onChange(e.target.value.replace(/\D/g, "").slice(0, CODE_LENGTH))}
        onPaste={onPaste}
        onFocus={(e) => keepCaretAtEnd(e.currentTarget)}
        onClick={(e) => keepCaretAtEnd(e.currentTarget)}
        onKeyUp={(e) => keepCaretAtEnd(e.currentTarget)}
        // Over the boxes, so a click anywhere on them focuses it; its own text
        // and caret are invisible, the boxes draw both.
        className="absolute inset-0 h-full w-full cursor-text rounded-soft bg-transparent text-transparent caret-transparent outline-none selection:bg-transparent disabled:cursor-not-allowed"
      />
    </div>
  );
});
