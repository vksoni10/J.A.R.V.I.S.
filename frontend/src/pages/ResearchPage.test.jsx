import { fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import ResearchPage from "./ResearchPage.jsx";
import { createFakeApi, createServices, loggedInSession } from "../test/fakes.js";
import { renderWithProviders } from "../test/utils.jsx";

describe("ResearchPage news", () => {
  it("loads dated stories and links to their sources", async () => {
    const api = createFakeApi({
      latestNews: vi.fn(async () => [{
        title: "Local AI update", url: "https://news.example/story", source: "Example",
        published_at: "2026-12-25T10:00:00+00:00", summary: "A new local model was released.",
      }]),
    });
    const services = createServices({ api, session: loggedInSession() });
    renderWithProviders(<ResearchPage />, { services });
    fireEvent.click(screen.getByRole("button", { name: "Refresh news" }));
    expect(await screen.findByRole("link", { name: "Local AI update" })).toHaveAttribute(
      "href", "https://news.example/story",
    );
    expect(screen.getByText(/Example/)).toBeInTheDocument();
    await waitFor(() => expect(api.latestNews).toHaveBeenCalledOnce());
  });
});
