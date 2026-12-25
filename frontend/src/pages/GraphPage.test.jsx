import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { createFakeApi, createServices, loggedInSession } from "../test/fakes.js";
import { renderWithProviders } from "../test/utils.jsx";
import GraphPage from "./GraphPage.jsx";

describe("GraphPage", () => {
  it("shows graph sources and supports refresh and approved folder watching", async () => {
    const api = createFakeApi({
      graphData: vi.fn(async () => ({
        entities: [{ id: 1, name: "SQLite", description: "Local database", confidence: 0.92,
          review: false, sources: 1, evidence: [{ document: "notes.md", chunk: "SQLite stores local data." }] }],
        relations: [], analysis: { nodes: 1, edges: 0, low_confidence: 0 },
      })),
      listWatchFolders: vi.fn(async () => ({ enabled: true, approved_roots: ["C:\\Notes"], folders: [] })),
      indexGraph: vi.fn(async () => ({ indexed: [{ document_id: 1, entities: 1, relations: 0 }], errors: [] })),
    });
    renderWithProviders(<GraphPage />, { services: createServices({ api, session: loggedInSession() }) });
    expect((await screen.findAllByText("SQLite")).length).toBeGreaterThan(0);
    expect(await screen.findByText(/notes.md: SQLite stores local data/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Build or refresh graph" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Graph updated for 1 document");
    fireEvent.change(screen.getByRole("textbox", { name: "Approved folder path" }), { target: { value: "C:\\Notes\\Work" } });
    fireEvent.click(screen.getByRole("button", { name: "Watch folder" }));
    expect(api.addWatchFolder).toHaveBeenCalledWith("C:\\Notes\\Work");
  });
});
