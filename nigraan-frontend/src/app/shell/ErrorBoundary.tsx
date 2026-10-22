import { Component, type ErrorInfo, type ReactNode } from "react";

import { Button, StateBlock } from "@/design-system";

interface Props {
  children: ReactNode;
  /** Changing it clears the error, so navigating away from a broken screen works. */
  resetKey?: string;
}

interface State {
  error: Error | null;
}

/**
 * One screen failing must not take the console with it. The status header and
 * the banners sit outside this boundary, so an operator whose screen broke
 * still sees the connection, the pending count and a partition, and can move
 * to another screen; the broken one offers a reload.
 */
export class ErrorBoundary extends Component<Props, State> {
  state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error("a screen failed to render", error, info.componentStack);
  }

  componentDidUpdate(previous: Props): void {
    if (previous.resetKey !== this.props.resetKey && this.state.error) this.setState({ error: null });
  }

  render(): ReactNode {
    if (!this.state.error) return this.props.children;
    return (
      <div className="grid h-full place-items-center p-6">
        <StateBlock
          state="error"
          title="This screen failed to load"
          action={
            <Button size="sm" onClick={() => window.location.reload()}>
              Reload
            </Button>
          }
        >
          The rest of the console still works. Reload to try this screen again.
        </StateBlock>
      </div>
    );
  }
}
