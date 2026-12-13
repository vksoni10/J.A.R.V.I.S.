import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AccessibilityProvider } from "../context/AccessibilityContext.jsx";
import { AuthProvider } from "../context/AuthContext.jsx";
import { ServicesProvider } from "../context/ServicesContext.jsx";
import { memoryStorage } from "./fakes.js";

/** Renders a component with the same providers the real app has, but fake services. */
export function renderWithProviders(ui, { services, route = "/" } = {}) {
  return render(
    <MemoryRouter initialEntries={[route]}>
      <ServicesProvider services={services}>
        <AccessibilityProvider storage={memoryStorage()}>
          <AuthProvider>{ui}</AuthProvider>
        </AccessibilityProvider>
      </ServicesProvider>
    </MemoryRouter>,
  );
}
