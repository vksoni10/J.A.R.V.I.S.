import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { useLocation } from "react-router-dom";
import { createFakeApi, createServices, loggedInSession } from "../../test/fakes.js";
import { renderWithProviders } from "../../test/utils.jsx";
import Layout from "./Layout.jsx";

function RouteProbe() {
  const location = useLocation();
  return <output data-testid="route">{location.pathname}</output>;
}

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

  it("opens the shortcut guide from the keyboard and restores focus on close", async () => {
    const user = userEvent.setup();
    renderWithProviders(<Layout><p>content</p></Layout>, { services: createServices({ session: loggedInSession() }) });
    await user.keyboard("?");
    expect(screen.getByRole("dialog", { name: "Keyboard shortcuts" })).toBeInTheDocument();
    expect(screen.getAllByText("Alt")).toHaveLength(3);
    expect(screen.getByRole("heading", { name: "Keyboard shortcuts" })).toHaveFocus();
    await user.keyboard("{Shift>}{Tab}{/Shift}");
    expect(screen.getByRole("button", { name: "Close" })).toHaveFocus();
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Keyboard shortcuts" })).toHaveFocus();
  });

  it("navigates with an advertised shortcut and ignores it while typing", async () => {
    const user = userEvent.setup();
    renderWithProviders(<Layout><label htmlFor="shortcut-check">Field</label><input id="shortcut-check" /><RouteProbe /></Layout>, {
      services: createServices({ session: loggedInSession() }),
    });
    await user.click(screen.getByLabelText("Field"));
    await user.keyboard("{Alt>}{Shift>}c{/Shift}{/Alt}");
    expect(screen.getByTestId("route")).toHaveTextContent("/");
    await user.click(screen.getByRole("button", { name: "Keyboard shortcuts" }));
    await user.keyboard("{Alt>}{Shift>}c{/Shift}{/Alt}");
    expect(screen.getByTestId("route")).toHaveTextContent("/chat");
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
