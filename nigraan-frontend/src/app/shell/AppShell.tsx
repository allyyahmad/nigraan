import { Suspense } from "react";
import { Outlet, useLocation } from "react-router-dom";

import { StateBlock } from "@/design-system";

import { SessionGuard } from "@/domains/auth/SessionGuard";

import { ErrorBoundary } from "./ErrorBoundary";
import { Sidebar } from "./Sidebar";
import { StatusBar } from "./StatusBar";
import { screenAt } from "./screens";
import { SystemBanners } from "./SystemBanners";

/**
 * The frame every signed-in screen sits in (F1): the sidebar of screens, the
 * status header, the persistent banners, and the screen, behind its own error
 * boundary and loaded on demand. Screens fill the space below; none of them
 * draws its own frame.
 */
export function AppShell() {
  const location = useLocation();
  return (
    <div className="flex h-screen bg-canvas font-ui text-ink print:block print:h-auto print:bg-transparent">
      <div className="contents print:hidden">
        <Sidebar />
      </div>
      <div className="flex min-w-0 flex-1 flex-col print:block">
        {/* Paper carries the report alone (FR-M08-06), not the console around it. */}
        <div className="contents print:hidden">
          <StatusBar />
          <SessionGuard />
          <SystemBanners layout={screenAt(location.pathname)?.layout} />
        </div>
        <Screen pathname={location.pathname} />
      </div>
    </div>
  );
}

function Screen({ pathname }: { pathname: string }) {
  return (
    // `relative`: the containing block for every absolutely placed element
    // inside, `sr-only` labels included. Without it they resolve against the
    // page, sit at their unscrolled positions far below the fold and make the
    // document itself scroll, carrying the sidebar away with it.
    <main className="relative min-h-0 flex-1 overflow-auto print:overflow-visible">
      <ErrorBoundary resetKey={pathname}>
        <Suspense
          fallback={
            <div className="grid h-full place-items-center">
              <StateBlock state="loading" title="Opening the screen" />
            </div>
          }
        >
          <Outlet />
        </Suspense>
      </ErrorBoundary>
    </main>
  );
}
