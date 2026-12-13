import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { createFakeApi, createServices, loggedInSession } from "../../test/fakes.js";
import { renderWithProviders } from "../../test/utils.jsx";
import Layout from "./Layout.jsx";

describe("Layout", () => {
  it("makes the skip link the first stop for keyboard users", async () => {
    const user = userEvent.setup();
    renderWithProviders(<Layout><p>content</p></Layout>, { services: createServices() });
    await user.tab();
    expect(screen.getByRole("link", { name: "Skip to main content" })).toHaveFocus();
    expect(screen.getByRole("link", { name: "Skip to main content" })).toHaveAttribute("href", "#main");
  });

  it("has a banner and a main landmark that the skip link points at", () => {
    renderWithProviders(<Layout><p>content</p></Layout>, { services: createServices() });
    expect(screen.getByRole("banner")).toBeInTheDocument();
    expect(screen.getByRole("main")).toHaveAttribute("id", "main");
    expect(screen.getByText("content")).toBeInTheDocument();
  });

  it("shows who is signed in and logs out", async () => {
    const user = userEvent.setup();
    const api = createFakeApi();
    const services = createServices({ api, session: loggedInSession() });
    renderWithProviders(<Layout><p>content</p></Layout>, { services });
    expect(await screen.findByText("ada")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Log out" }));
    expect(api.logout).toHaveBeenCalledTimes(1);
    expect(services.sessionStore.load()).toBeNull();
    expect(screen.queryByRole("button", { name: "Log out" })).not.toBeInTheDocument();
  });

  it("applies display settings to the whole page", async () => {
    const user = userEvent.setup();
    renderWithProviders(<Layout><p>content</p></Layout>, { services: createServices() });
    await user.click(screen.getByText("Display settings"));
    const root = document.documentElement;

    await user.click(screen.getByRole("radio", { name: "Reduce motion" }));
    expect(root.dataset.motion).toBe("reduce");

    await user.click(screen.getByRole("checkbox", { name: "High contrast" }));
    expect(root.dataset.contrast).toBe("high");

    await user.click(screen.getByRole("radio", { name: "Largest" }));
    expect(root.style.fontSize).toBe("130%");

    await user.click(screen.getByRole("checkbox", { name: "High contrast" }));
    expect(root.dataset.contrast).toBe("normal");
  });
});
