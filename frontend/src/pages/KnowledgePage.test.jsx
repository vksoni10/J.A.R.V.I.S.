import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { createFakeApi, createServices, loggedInSession } from "../test/fakes.js";
import { renderWithProviders } from "../test/utils.jsx";
import KnowledgePage from "./KnowledgePage.jsx";

describe("KnowledgePage", () => {
  it("searches across sources with date filters", async () => {
    const api = createFakeApi({ searchAll: vi.fn(async () => ({ results: [{ type: "decision", id: 2, title: "Database", snippet: "Use SQLite", source: "/decisions", created_at: "2026-12-01T00:00:00Z" }] })) });
    renderWithProviders(<KnowledgePage />, { services: createServices({ api, session: loggedInSession() }) });
    fireEvent.change(screen.getByRole("textbox", { name: "Search all sources" }), { target: { value: "SQLite" } });
    fireEvent.change(screen.getByLabelText("Search from date"), { target: { value: "2026-01-01" } });
    fireEvent.click(screen.getByRole("button", { name: "Search" }));
    expect(await screen.findByRole("link", { name: /Database/ })).toHaveAttribute("href", "/decisions");
    expect(api.searchAll).toHaveBeenCalledWith({ q: "SQLite", startDate: "2026-01-01", endDate: "" });
  });

  it("requires consent before saving a decision", async () => {
    const api = createFakeApi();
    renderWithProviders(<KnowledgePage />, { services: createServices({ api, session: loggedInSession() }) });
    fireEvent.change(screen.getByRole("textbox", { name: "Topic" }), { target: { value: "Database" } });
    fireEvent.change(screen.getByRole("textbox", { name: "Decision" }), { target: { value: "Use SQLite locally" } });
    expect(screen.getByRole("button", { name: "Save decision" })).toBeDisabled();
    fireEvent.click(screen.getByRole("checkbox", { name: /I consent/ }));
    fireEvent.click(screen.getByRole("button", { name: "Save decision" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Decision saved with your consent");
    expect(api.createDecision).toHaveBeenCalledWith({ topic: "Database", content: "Use SQLite locally", source: null, consent: true });
  });
});
