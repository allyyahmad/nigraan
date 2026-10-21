interface Props {
  title: string;
  /** The frontend phase that builds this screen (docs/FRONTEND_PLAN.md §6). */
  phase: string;
  description: string;
}

/**
 * A screen that is planned and not yet built. Content only: the app shell
 * draws the header, the user and the sign-out around it.
 */
export default function PlaceholderPage({ title, phase, description }: Props) {
  return (
    <div className="grid h-full place-items-center p-6">
      <div className="max-w-md space-y-2 text-center">
        <h1 className="text-title">{title}</h1>
        <p className="text-body text-ink-muted">{description}</p>
        <p className="text-caption text-ink-muted">
          Not built yet. It arrives in phase {phase} of the frontend plan.
        </p>
      </div>
    </div>
  );
}
