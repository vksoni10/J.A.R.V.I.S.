import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { createFakeApi, createServices, loggedInSession } from "../test/fakes.js";
import { renderWithProviders } from "../test/utils.jsx";
import PluginsPage from "./PluginsPage.jsx";

describe("PluginsPage", () => {
  it("keeps plugin calls pending until the user explicitly approves", async () => {
    const api = createFakeApi({
      listPlugins: async () => ({
        enabled_by_config: true,
        plugins: [{ name: "local_demo", version: "1.0.0", description: "Demo", enabled: true, review_required: false, reviewed_permissions: ["read_documents"], requested_permissions: ["read_documents"], tools: [] }],
      }),
      pluginTools: async () => [{ name: "local_demo__read_demo", description: "Read", permission: "read_documents" }],
    });
    const user = userEvent.setup();
    renderWithProviders(<PluginsPage />, { services: createServices({ api, session: loggedInSession() }) });
    await user.click(await screen.findByRole("button", { name: "Refresh tools" }));
    await user.click(await screen.findByRole("button", { name: "Request approval" }));
    expect(api.executePlugin).toHaveBeenCalledTimes(1);
    expect(api.decideApproval).not.toHaveBeenCalled();
    await user.click(await screen.findByRole("button", { name: "Approve and execute" }));
    await waitFor(() => expect(api.decideApproval).toHaveBeenCalledWith(1, "approved"));
    expect(api.executePlugin).toHaveBeenCalledTimes(2);
  });
});
