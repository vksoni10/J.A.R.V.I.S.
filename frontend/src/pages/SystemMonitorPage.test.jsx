import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { createFakeApi, createServices, loggedInSession } from "../test/fakes.js";
import { renderWithProviders } from "../test/utils.jsx";
import SystemMonitorPage from "./SystemMonitorPage.jsx";

describe("SystemMonitorPage", () => {
  it("renders current host gauges and explains absent session timings", async () => {
    renderWithProviders(<SystemMonitorPage />, { services: createServices({ api: createFakeApi(), session: loggedInSession() }) });
    expect(await screen.findByRole("heading", { name: "System monitor" })).toBeInTheDocument();
    expect(await screen.findByText("Latency appears after an assistant response completes.")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "RAM used: 50 percent" })).toBeInTheDocument();
  });
});
