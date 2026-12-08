import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import {
  FORGOT_PASSWORD,
  SET_PASSWORD,
  SIGN_IN_AUTHENTICATOR,
  SIGN_IN_CODE,
} from "@/domains/auth/afterSignIn";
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
const loadOperatorConsole = () => import("@/domains/operator/OperatorConsole");
const loadCommandConsole = () => import("@/domains/command/CommandConsole");
const OperatorConsole = lazy(loadOperatorConsole);
const CommandConsole = lazy(loadCommandConsole);
const AccountsPage = lazy(() => import("@/domains/admin/AccountsPage"));
const CamerasPage = lazy(() => import("@/domains/admin/CamerasPage"));
const ZonesPage = lazy(() => import("@/domains/admin/ZonesPage"));
const AiSettingsPage = lazy(() => import("@/domains/admin/AiSettingsPage"));
const SystemPage = lazy(() => import("@/domains/admin/SystemPage"));
const AuditLogPage = lazy(() => import("@/domains/admin/AuditLogPage"));
const StatusPage = lazy(() => import("@/domains/system/StatusPage"));
const IncidentPage = lazy(() => import("@/domains/incidents/IncidentPage"));
const AssistantPage = lazy(() => import("@/domains/assistant/AssistantPage"));
const AnalyticsPage = lazy(() => import("@/domains/analytics/AnalyticsPage"));
const ProjectPage = lazy(() => import("@/domains/project/ProjectPage"));
const ChangePasswordPage = lazy(() => import("@/domains/auth/ChangePasswordPage"));
const SecondFactorPage = lazy(() => import("@/domains/auth/SecondFactorPage"));
const AuthenticatorSetupPage = lazy(() => import("@/domains/auth/AuthenticatorSetupPage"));
const ForgotPasswordPage = lazy(() => import("@/domains/auth/ForgotPasswordPage"));
const SetPasswordPage = lazy(() => import("@/domains/auth/SetPasswordPage"));

// F0's design specimen (docs/FRONTEND_PLAN.md, 6.0a). Development builds only:
// the condition is evaluated at build time, so in production the dynamic
// import is dead code and no specimen chunk is emitted.
const SpecimenPage = import.meta.env.DEV ? lazy(() => import("@/design-system/specimen/SpecimenPage")) : null;

// The two dashboards NFR-PER-6 times start downloading with the session check
// when the address names one (a reload, a bookmark), rather than after it
// answers: measured on F9's audit, waiting cost about 0.3 s of the two.
const PRELOAD: Record<string, () => Promise<unknown>> = {
  "/operator": loadOperatorConsole,
  "/command": loadCommandConsole,
};
void PRELOAD[window.location.pathname]?.();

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
            goes to the role's home, or to sign-in. The project page (F8) stands
            apart from that flow, open to anyone. */}
        <Route path="/" element={<RootRedirect />} />
        <Route path="/login" element={<LoginPage />} />
        <Route
          path="/project"
          element={
            <Suspense fallback={null}>
              <ProjectPage />
            </Suspense>
          }
        />
        {/* A forgotten password, and the page an emailed link (an invitation or a
            reset) opens: for people who cannot sign in, so no guard. */}
        <Route
          path={FORGOT_PASSWORD}
          element={
            <Suspense fallback={null}>
              <ForgotPasswordPage />
            </Suspense>
          }
        />
        <Route
          path={SET_PASSWORD}
          element={
            <Suspense fallback={null}>
              <SetPasswordPage />
            </Suspense>
          }
        />
        {/* Between the password and the session (FR-M01-12): no session yet, so no guard. */}
        <Route
          path={SIGN_IN_CODE}
          element={
            <Suspense fallback={null}>
              <SecondFactorPage />
            </Suspense>
          }
        />
        <Route
          path={SIGN_IN_AUTHENTICATOR}
          element={
            <Suspense fallback={null}>
              <AuthenticatorSetupPage />
            </Suspense>
          }
        />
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
              <Route path="/operator" element={<OperatorConsole />} />
            </Route>
            <Route element={<RequireAuth allow={screen("/command").allow} />}>
              <Route path="/command" element={<CommandConsole />} />
            </Route>
            <Route element={<RequireAuth allow={screen("/admin").allow} />}>
              <Route path="/admin" element={<Navigate to="/admin/accounts" replace />} />
              <Route path="/admin/accounts" element={<AccountsPage />} />
              <Route path="/admin/cameras" element={<CamerasPage />} />
              <Route path="/admin/zones" element={<ZonesPage />} />
              <Route path="/admin/ai" element={<AiSettingsPage />} />
              <Route path="/admin/system" element={<SystemPage />} />
              <Route path="/admin/audit" element={<AuditLogPage />} />
            </Route>
            <Route element={<RequireAuth allow={screen("/incidents").allow} />}>
              <Route path="/incidents/:id" element={<IncidentPage />} />
            </Route>
            <Route element={<RequireAuth allow={screen("/assistant").allow} />}>
              <Route path="/assistant" element={<AssistantPage />} />
            </Route>
            <Route element={<RequireAuth allow={screen("/status").allow} />}>
              <Route path="/status" element={<StatusPage />} />
            </Route>
            <Route element={<RequireAuth allow={screen("/analytics").allow} />}>
              <Route path="/analytics" element={<AnalyticsPage />} />
            </Route>
          </Route>
        </Route>

        <Route path="*" element={<RootRedirect />} />
      </Routes>
    </BrowserRouter>
  );
}
