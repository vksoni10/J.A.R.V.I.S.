import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { createFakeApi, createServices, loggedInSession } from "../test/fakes.js";
import { renderWithProviders } from "../test/utils.jsx";
import FeedbackPage from "./FeedbackPage.jsx";

describe("FeedbackPage", () => {
  it("shows account-scoped analytics and enables dataset export when ratings exist", async () => {
    const api = createFakeApi({ feedbackAnalytics: async () => ({ total: 2, ratings: { up: 1, down: 1 }, by_model: [{ model: "qwen2.5:3b", count: 2 }] }) });
    renderWithProviders(<FeedbackPage />, { services: createServices({ api, session: loggedInSession() }) });
    expect(await screen.findByText("qwen2.5:3b")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Export my feedback dataset" })).toBeEnabled();
  });
});
