import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { createFakeApi, createServices, loggedInSession } from "../test/fakes.js";
import { renderWithProviders } from "../test/utils.jsx";
import SettingsPage from "./SettingsPage.jsx";

describe("SettingsPage", () => {
  it("shows local model and consented memory controls", async () => {
    const api = createFakeApi();
    renderWithProviders(<SettingsPage />, { services: createServices({ api, session: loggedInSession() }) });
    expect(await screen.findByRole("combobox", { name: "Active model" })).toHaveValue("qwen2.5:3b");
    expect(screen.getByRole("checkbox", { name: "Use my saved memories in replies" })).toBeChecked();
    expect(api.getMemoryEnabled).toHaveBeenCalled();
  });
});
