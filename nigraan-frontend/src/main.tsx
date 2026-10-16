import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { Provider } from "react-redux";
import { Toaster } from "sonner";

// Self-hosted type for every screen (DESIGN_SYSTEM.md §6); nothing from a CDN.
import "./design-system/fonts";
import "./index.css";
import App from "./App";
import { store } from "./store";
import { PreferencesProvider } from "./contexts/PreferencesContext";
import { applyTheme, getStoredTheme } from "./lib/theme";
import { forgetLegacyTokens } from "./store/authSlice";

// Apply persisted theme before React mounts to avoid flash-of-wrong-theme.
applyTheme(getStoredTheme());
forgetLegacyTokens();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Provider store={store}>
      <PreferencesProvider>
        <App />
        <Toaster position="top-right" richColors closeButton />
      </PreferencesProvider>
    </Provider>
  </StrictMode>,
);
