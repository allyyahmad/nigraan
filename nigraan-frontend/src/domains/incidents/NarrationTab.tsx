import { useNarrateMutation } from "@/domains/assistant/api";
import { AssistantText, UsageLine } from "@/domains/assistant/AssistantText";
import { Button } from "@/design-system";
import { refusal } from "@/store/refusal";

/**
 * The incident in words (F5, scene 5; FR-M12-03): written on request, since it
 * counts against the reader's 30 questions an hour, by the narrator the answer
 * names, in the reader's language (B15).
 */
export function NarrationTab({ incidentId }: { incidentId: string }) {
  const [narrate, state] = useNarrateMutation();
  return (
    <div className="space-y-4">
      {state.data ? (
        <AssistantText text={state.data.narrative} generation={state.data.generation} />
      ) : (
        <p className="text-body text-ink-muted">
          A plain account of this incident from its record: what was seen, what was done, what was found.
        </p>
      )}
      <div className="flex items-center gap-4">
        <Button onClick={() => void narrate(incidentId)} disabled={state.isLoading}>
          {state.data ? "Write it again" : "Write the account"}
        </Button>
        <UsageLine />
      </div>
      {state.error && (
        <p role="alert" className="text-label text-sev-high">
          {refusal(state.error, "The account could not be written.")}
        </p>
      )}
    </div>
  );
}
