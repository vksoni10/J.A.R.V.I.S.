import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { createFakeApi, createServices, loggedInSession } from "../test/fakes.js";
import { renderWithProviders } from "../test/utils.jsx";
import DashboardPage from "./DashboardPage.jsx";

describe("DashboardPage", () => {
  it("shows live resource and service state from the system API", async () => {
    const api = createFakeApi();
    renderWithProviders(<DashboardPage />, { services: createServices({ api, session: loggedInSession() }) });
    expect(await screen.findByRole("heading", { name: "Welcome, ada" })).toBeInTheDocument();
    expect(await screen.findByText("CPU load")).toBeInTheDocument();
    expect(screen.getByText("qwen2.5:3b")).toBeInTheDocument();
    expect(api.systemOverview).toHaveBeenCalled();
  });
});
