import { useMemo } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { TrendingDown, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { IncidentView } from "./view";

interface Props {
  alerts: IncidentView[];
  threshold?: number; // 0–1, default 0.30
  windowSize?: number; // sample at least this many decisions before warning
  onDismiss?: () => void;
  onReview?: () => void;
}

/**
 * R4 mitigation banner: surfaces when the rolling false-positive rate
 * crosses the configured threshold. Forces a feedback signal back to the
 * operator that the model (or current threshold setting) is misfiring.
 */
export const DismissalRateBanner = ({
  alerts,
  threshold = 0.3,
  windowSize = 5,
  onDismiss,
  onReview,
}: Props) => {
  const { rate, sample, dismissed } = useMemo(() => {
    const decided = alerts.filter((a) => a.status === "VERIFIED" || a.status === "DISMISSED");
    const dismissed = decided.filter((a) => a.status === "DISMISSED").length;
    return {
      sample: decided.length,
      dismissed,
      rate: decided.length === 0 ? 0 : dismissed / decided.length,
    };
  }, [alerts]);

  const show = sample >= windowSize && rate > threshold;

  return (
    <AnimatePresence>
      {show && (
        <motion.div
          initial={{ y: -40, opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          exit={{ y: -40, opacity: 0 }}
          transition={{ type: "spring", stiffness: 320, damping: 30 }}
          className="flex items-center gap-3 border-b border-warning/40 bg-warning/10 px-4 py-2 text-warning-foreground"
          role="alert"
        >
          <TrendingDown className="h-4 w-4 text-warning" />
          <div className="flex-1 text-xs">
            <span className="font-semibold text-warning">
              False-positive rate {Math.round(rate * 100)}% &gt; {Math.round(threshold * 100)}% threshold
            </span>
            <span className="ml-2 text-muted-foreground">
              {dismissed} of last {sample} alerts dismissed. Consider raising confidence cutoff or flagging
              cameras for re-tuning.
            </span>
          </div>
          {onReview && (
            <Button
              size="sm"
              variant="outline"
              className="h-7 border-warning/60 text-warning hover:bg-warning/20"
              onClick={onReview}
            >
              Review dismissals
            </Button>
          )}
          {onDismiss && (
            <button
              onClick={onDismiss}
              aria-label="Dismiss banner"
              className="rounded-sm p-1 hover:bg-warning/20"
            >
              <X className="h-3.5 w-3.5 text-warning" />
            </button>
          )}
        </motion.div>
      )}
    </AnimatePresence>
  );
};
