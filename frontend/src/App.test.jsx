import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "./App.jsx";
import { createFakeApi, createServices, loggedInSession } from "./test/fakes.js";
import { renderWithProviders } from "./test/utils.jsx";

describe("routing and access", () => {
  it("sends visitors who are not logged in to the login page", async () => {
    renderWithProviders(<App />, { services: createServices(), route: "/" });
    expect(await screen.findByRole("heading", { level: 1, name: "Log in to JARVIS" })).toBeInTheDocument();
  });

  it("shows the live dashboard to a logged-in user", async () => {
    const services = createServices({ session: loggedInSession() });
    renderWithProviders(<App />, { services, route: "/" });
    expect(await screen.findByRole("heading", { level: 1, name: "Welcome, ada" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Log out" })).toBeInTheDocument();
  });

  it("checks a saved login with the server, and falls back to the login page if it was revoked", async () => {
    const api = createFakeApi({
      me: vi.fn(async () => {
        throw Object.assign(new Error("Your session is invalid or has expired."), { status: 401 });
      }),
    });
    const services = createServices({ api, session: loggedInSession() });
    renderWithProviders(<App />, { services, route: "/" });
    expect(await screen.findByRole("heading", { level: 1, name: "Log in to JARVIS" })).toBeInTheDocument();
    expect(services.sessionStore.load()).toBeNull();
  });

  it("keeps a saved login when the server cannot be reached", async () => {
    const api = createFakeApi({
      me: vi.fn(async () => {
        throw Object.assign(new Error("Cannot reach the JARVIS server."), { status: 0 });
      }),
    });
    const services = createServices({ api, session: loggedInSession() });
    renderWithProviders(<App />, { services, route: "/" });
    expect(await screen.findByRole("heading", { level: 1, name: "Welcome, ada" })).toBeInTheDocument();
    expect(services.sessionStore.load()).not.toBeNull();
  });

  it("does not show the login page to someone who is already logged in", async () => {
    const services = createServices({ session: loggedInSession() });
    renderWithProviders(<App />, { services, route: "/login" });
    expect(await screen.findByRole("heading", { level: 1, name: "Welcome, ada" })).toBeInTheDocument();
  });

  it("shows a helpful page for unknown addresses", async () => {
    renderWithProviders(<App />, { services: createServices(), route: "/nowhere" });
    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to dashboard" })).toHaveAttribute("href", "/");
  });
});
