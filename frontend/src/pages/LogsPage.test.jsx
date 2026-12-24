import { screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { createFakeApi, createServices, loggedInSession } from "../test/fakes.js";
import { renderWithProviders } from "../test/utils.jsx";
import LogsPage from "./LogsPage.jsx";

describe("LogsPage", () => {
  it("shows only the sanitized log record returned by the server", async () => {
    const api = createFakeApi({ systemLogs: vi.fn(async () => ({ enabled: true, entries: [{ time: "2026-01-01T00:00:00Z", level: "WARNING", logger: "jarvis", request_id: "abc", message: "A local event" }] })) });
    renderWithProviders(<LogsPage />, { services: createServices({ api, session: loggedInSession() }) });
    expect(await screen.findByText("A local event")).toBeInTheDocument();
    expect(screen.getByText("WARNING", { selector: "span" })).toBeInTheDocument();
  });
});
