import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';

import LandingPage from './pages/LandingPage';
import LoginPage from './pages/LoginPage';
import OperatorPage from './pages/OperatorPage';
import PlaceholderPage from './pages/PlaceholderPage';
import { RequireAuth } from './components/RequireAuth';
import { useAppSelector } from './store';
import { HOME_ROUTE_BY_ROLE } from './lib/utils';

function RootRedirect() {
  const user = useAppSelector((s) => s.auth.user);
  return <Navigate to={user ? HOME_ROUTE_BY_ROLE[user.role] : '/login'} replace />;
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<LandingPage />} />
        <Route path="/login" element={<LoginPage />} />

        <Route element={<RequireAuth allow={['OPERATOR', 'ADMIN']} />}>
          <Route path="/operator" element={<OperatorPage />} />
        </Route>

        <Route element={<RequireAuth allow={['SECURITY_COMMAND', 'ADMIN']} />}>
          <Route
            path="/command"
            element={
              <PlaceholderPage
                title="Security Command Dashboard"
                moduleId="M08"
                description="Map view, dispatch controls, suspect-trail polylines, PDF reports. Implementation lands in milestone 2."
              />
            }
          />
        </Route>

        <Route element={<RequireAuth allow={['ADMIN']} />}>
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

        <Route element={<RequireAuth allow={['SOCIETY_MANAGER', 'ADMIN', 'SECURITY_COMMAND']} />}>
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
