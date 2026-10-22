import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import LoginPage from "@/domains/auth/LoginPage";
import { CHANGE_PASSWORD, RequireAuth } from "@/domains/auth/RequireAuth";
import { useSessionKeepAlive, useSessionRestore } from "@/domains/auth/useSession";
import { useRealtimeConnection } from "@/realtime/useRealtime";
import { useAppSelector } from "@/store";

import { AppShell } from "./shell/AppShell";
import { HOME_ROUTE_BY_ROLE, screen } from "./shell/screens";

// Each screen is its own chunk, loaded when first opened (NFR-PER-6), so the
// sign-in page does not download the operator console, the command map and
// their libraries before anyone has signed in. `scripts/check-bundle.mjs`
// holds the entry to its budget in CI.
const OperatorPage = lazy(() => import("@/legacy/operator/OperatorPage"));
const CommandPage = lazy(() => import("@/legacy/command/CommandPage"));
const PlaceholderPage = lazy(() => import("@/legacy/PlaceholderPage"));
const AdminHome = lazy(() => import("@/domains/admin/AdminHome"));
const AccountsPage = lazy(() => import("@/domains/admin/AccountsPage"));
const ChangePasswordPage = lazy(() => import("@/domains/auth/ChangePasswordPage"));

// F0's design specimen (docs/FRONTEND_PLAN.md, 6.0a). Development builds only:
// the condition is evaluated at build time, so in production the dynamic
// import is dead code and no specimen chunk is emitted.
const SpecimenPage = import.meta.env.DEV ? lazy(() => import("@/design-system/specimen/SpecimenPage")) : null;

function RootRedirect() {
  const status = useAppSelector((s) => s.auth.status);
  const user = useAppSelector((s) => s.auth.user);
  if (status === "checking") return null;
  return <Navigate to={user ? HOME_ROUTE_BY_ROLE[user.role] : "/login"} replace />;
}

export default function App() {
  // The session lives in HttpOnly cookies: ask the server whether one survived
  // the reload, and keep it renewed while the console is open.
  useSessionRestore();
  useSessionKeepAlive();
  // One connection for the whole app, live on every screen (src/realtime).
  useRealtimeConnection();
  return (
    <BrowserRouter>
      <Routes>
        {/* No marketing page inside the console (FRONTEND_PLAN.md §4): the root
            goes to the role's home, or to sign-in. F8 builds the project page. */}
        <Route path="/" element={<RootRedirect />} />
        <Route path="/login" element={<LoginPage />} />
        {SpecimenPage && (
          <Route
            path="/design"
            element={
              <Suspense fallback={null}>
                <SpecimenPage />
              </Suspense>
            }
          />
        )}

        {/* Signed in: the shell, then each screen behind its role guard, read
            from the same list the navigation is drawn from. */}
        <Route element={<RequireAuth />}>
          {/* Outside the shell: until the password is changed, nothing else opens (FR-M01-19). */}
          <Route
            path={CHANGE_PASSWORD}
            element={
              <Suspense fallback={null}>
                <ChangePasswordPage />
              </Suspense>
            }
          />
          <Route element={<AppShell />}>
            <Route element={<RequireAuth allow={screen("/operator").allow} />}>
              <Route path="/operator" element={<OperatorPage />} />
            </Route>
            <Route element={<RequireAuth allow={screen("/command").allow} />}>
              <Route path="/command" element={<CommandPage />} />
            </Route>
            <Route element={<RequireAuth allow={screen("/admin").allow} />}>
              <Route path="/admin" element={<AdminHome />} />
              <Route path="/admin/accounts" element={<AccountsPage />} />
            </Route>
            <Route element={<RequireAuth allow={screen("/analytics").allow} />}>
              <Route
                path="/analytics"
                element={
                  <PlaceholderPage
                    title="Analytics"
                    phase="F6"
                    description="Incident trends, the heatmap, patrol planning and model performance."
                  />
                }
              />
            </Route>
          </Route>
        </Route>

        <Route path="*" element={<RootRedirect />} />
      </Routes>
    </BrowserRouter>
  );
}
