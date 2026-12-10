import * as Menu from "@radix-ui/react-dropdown-menu";
import { Check, ChevronDown } from "lucide-react";

import { cx } from "../cx";
import { FIELD } from "./Field";

export interface MultiSelectOption<V extends string> {
  value: V;
  label: string;
  /** How many items carry this option, shown beside it. */
  count?: number;
}

interface Props<V extends string> {
  /** The filter's name, for its accessible name: "Role", "Status". */
  label: string;
  options: MultiSelectOption<V>[];
  selected: readonly V[];
  onChange: (next: V[]) => void;
  /** What the closed control reads, for the current choice. */
  summary: string;
  /** What *Clear* goes back to; nothing ticked by default. */
  reset?: readonly V[];
  className?: string;
}

/**
 * A filter that takes several values at once: a field-shaped button opening a
 * list of tick boxes, each with its count. The list stays open while ticking,
 * so a choice of three takes three clicks, not three trips; *Clear* goes back
 * to the default. Keyboard and screen reader through Radix's menu: arrows
 * move, Space ticks, Esc closes.
 */
export function MultiSelect<V extends string>({
  label,
  options,
  selected,
  onChange,
  summary,
  reset = [],
  className,
}: Props<V>) {
  const toggle = (value: V, on: boolean) =>
    onChange(on ? [...selected, value] : selected.filter((v) => v !== value));
  const atReset = reset.length === selected.length && reset.every((v) => selected.includes(v));

  return (
    <Menu.Root modal={false}>
      <Menu.Trigger
        aria-label={`${label}: ${summary}`}
        className={cx(FIELD, "relative cursor-pointer truncate pr-10 text-left", className)}
      >
        {summary}
        <ChevronDown
          aria-hidden
          className="pointer-events-none absolute right-3 top-1/2 size-4 -translate-y-1/2 text-ink-muted"
        />
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Content
          align="start"
          sideOffset={4}
          className="z-40 min-w-[var(--radix-dropdown-menu-trigger-width)] rounded-soft bg-raised p-1 font-ui text-ink ring-1 ring-line-strong"
        >
          {options.map((o) => (
            <Menu.CheckboxItem
              key={o.value}
              checked={selected.includes(o.value)}
              onCheckedChange={(on) => toggle(o.value, on)}
              // Keep the list open between ticks.
              onSelect={(e) => e.preventDefault()}
              className="flex cursor-default select-none items-center gap-2 rounded-tight px-2 py-1.5 text-label outline-none data-[highlighted]:bg-line/60"
            >
              <span
                aria-hidden
                className={cx(
                  "grid size-4 shrink-0 place-items-center rounded-tight ring-1 ring-inset",
                  selected.includes(o.value)
                    ? "bg-action/15 font-medium text-ink ring-action"
                    : "ring-line-strong",
                )}
              >
                <Menu.ItemIndicator>
                  <Check className="size-3" strokeWidth={3} />
                </Menu.ItemIndicator>
              </span>
              <span className="flex-1">{o.label}</span>
              {o.count !== undefined && (
                <span className="font-data tabular-nums text-ink-muted">{o.count}</span>
              )}
            </Menu.CheckboxItem>
          ))}
          <Menu.Separator className="my-1 h-px bg-line" />
          <Menu.Item
            disabled={atReset}
            onSelect={(e) => {
              e.preventDefault();
              onChange([...reset]);
            }}
            className="cursor-default select-none rounded-tight px-2 py-1.5 text-label text-ink-muted outline-none data-[disabled]:opacity-50 data-[highlighted]:bg-line/60 data-[highlighted]:text-ink"
          >
            Clear
          </Menu.Item>
        </Menu.Content>
      </Menu.Portal>
    </Menu.Root>
  );
}
