import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App.jsx";
import { AccessibilityProvider } from "./context/AccessibilityContext.jsx";
import { AuthProvider } from "./context/AuthContext.jsx";
import { ServicesProvider } from "./context/ServicesContext.jsx";
import "./index.css";

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <BrowserRouter>
      <ServicesProvider>
        <AccessibilityProvider>
          <AuthProvider>
            <App />
          </AuthProvider>
        </AccessibilityProvider>
      </ServicesProvider>
    </BrowserRouter>
  </StrictMode>,
);
