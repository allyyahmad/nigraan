import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { Provider } from "react-redux";
import { Toaster } from "sonner";

import "./index.css";
import App from "./App";
import { store } from "./store";
import { PreferencesProvider } from "./contexts/PreferencesContext";
import { applyTheme, getStoredTheme } from "./lib/theme";

// Apply persisted theme before React mounts to avoid flash-of-wrong-theme.
applyTheme(getStoredTheme());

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
