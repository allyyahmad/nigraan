import { motion, AnimatePresence } from 'framer-motion';
import { Moon, Sun } from 'lucide-react';
import { useTheme } from '@/hooks/useTheme';
import { cn } from '@/lib/utils';

interface Props {
  className?: string;
  /** Tone of the icon button — `chrome` blends into the nav, `pill` shows a border. */
  variant?: 'chrome' | 'pill';
}

export function ThemeToggle({ className, variant = 'chrome' }: Props) {
  const { theme, toggle } = useTheme();
  const isDark = theme === 'dark';

  return (
    <button
      type="button"
      onClick={toggle}
      aria-label={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
      title={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
      className={cn(
        'relative inline-flex h-9 w-9 shrink-0 items-center justify-center overflow-hidden rounded-full transition-colors',
        variant === 'pill'
          ? 'border border-border bg-card hover:bg-muted'
          : 'hover:bg-muted/60',
        className,
      )}
    >
      <AnimatePresence initial={false} mode="wait">
        {isDark ? (
          <motion.span
            key="moon"
            initial={{ y: 14, opacity: 0, rotate: -30 }}
            animate={{ y: 0, opacity: 1, rotate: 0 }}
            exit={{ y: -14, opacity: 0, rotate: 30 }}
            transition={{ duration: 0.22, ease: 'easeOut' }}
            className="absolute"
          >
            <Moon className="h-[15px] w-[15px] text-foreground/85" />
          </motion.span>
        ) : (
          <motion.span
            key="sun"
            initial={{ y: 14, opacity: 0, rotate: -30 }}
            animate={{ y: 0, opacity: 1, rotate: 0 }}
            exit={{ y: -14, opacity: 0, rotate: 30 }}
            transition={{ duration: 0.22, ease: 'easeOut' }}
            className="absolute"
          >
            <Sun className="h-[15px] w-[15px] text-foreground/85" />
          </motion.span>
        )}
      </AnimatePresence>
    </button>
  );
}
