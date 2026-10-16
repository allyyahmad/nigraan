import { lazy, Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import LoginPage from "@/domains/auth/LoginPage";
import OperatorPage from "@/legacy/operator/OperatorPage";
import CommandPage from "@/legacy/command/CommandPage";
import PlaceholderPage from "@/legacy/PlaceholderPage";
import { RequireAuth } from "@/domains/auth/RequireAuth";
import { useSessionKeepAlive, useSessionRestore } from "@/domains/auth/useSession";
import { useRealtimeConnection } from "@/realtime/useRealtime";
import { useAppSelector } from "@/store";
import { HOME_ROUTE_BY_ROLE } from "@/lib/utils";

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

        <Route element={<RequireAuth allow={["OPERATOR", "ADMIN"]} />}>
          <Route path="/operator" element={<OperatorPage />} />
        </Route>

        <Route element={<RequireAuth allow={["SECURITY_COMMAND", "ADMIN"]} />}>
          <Route path="/command" element={<CommandPage />} />
        </Route>

        <Route element={<RequireAuth allow={["ADMIN"]} />}>
          <Route
            path="/admin"
            element={
              <PlaceholderPage
                title="Admin Panel"
                moduleId="M13"
                description="User CRUD, camera registry, AI pipeline configuration, audit log browser, watchdog. Implementation lands in milestone 2."
              />
            }
          />
        </Route>

        <Route element={<RequireAuth allow={["SOCIETY_MANAGER", "ADMIN", "SECURITY_COMMAND"]} />}>
          <Route
            path="/analytics"
            element={
              <PlaceholderPage
                title="Crime Analytics & Chatbot"
                moduleId="M09 + M12"
                description="Heatmaps, temporal trends, area risk scores, AI chatbot. Implementation lands in milestone 2."
              />
            }
          />
        </Route>

        <Route path="*" element={<RootRedirect />} />
      </Routes>
    </BrowserRouter>
  );
}
