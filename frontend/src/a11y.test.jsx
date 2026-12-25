import { act, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { axe } from "vitest-axe";
import { describe, expect, it, vi } from "vitest";
import Layout from "./components/common/Layout.jsx";
import LoginPage from "./pages/LoginPage.jsx";
import ChatPage from "./pages/ChatPage.jsx";
import DashboardPage from "./pages/DashboardPage.jsx";
import SystemMonitorPage from "./pages/SystemMonitorPage.jsx";
import SettingsPage from "./pages/SettingsPage.jsx";
import LogsPage from "./pages/LogsPage.jsx";
import FeedbackPage from "./pages/FeedbackPage.jsx";
import KnowledgePage from "./pages/KnowledgePage.jsx";
import GraphPage from "./pages/GraphPage.jsx";
import { createFakeApi, createServices, loggedInSession } from "./test/fakes.js";
import { renderWithProviders } from "./test/utils.jsx";

async function expectAxeClean(container) {
  // jsdom cannot compute rendered colors; CSS token contrast is covered by contrast.test.js.
  expect(await axe(container, { rules: { "color-contrast": { enabled: false } } })).toHaveNoViolations();
}

// axe checks the page structure against the WCAG rules. It cannot judge colour contrast in this
// test environment; contrast of the palette was checked separately.
describe("accessibility (axe)", () => {
  it.each([
    ["dashboard", DashboardPage, "Welcome, ada"],
    ["system monitor", SystemMonitorPage, "System monitor"],
    ["settings", SettingsPage, "Settings"],
    ["logs", LogsPage, "Application logs"],
    ["feedback", FeedbackPage, "Feedback analytics"],
    ["knowledge", KnowledgePage, "Knowledge tools"],
    ["graph", GraphPage, "Knowledge graph and watched folders"],
  ])("%s page", async (_name, Page, heading) => {
    const services = createServices({ session: loggedInSession() });
    const { container } = renderWithProviders(<Layout><Page /></Layout>, { services });
    const title = await screen.findByRole("heading", { level: 1 });
    expect(title).toHaveTextContent(heading);
    await expectAxeClean(container);
  });

  it("login page", async () => {
    const { container } = renderWithProviders(<Layout><LoginPage /></Layout>, { services: createServices() });
    await screen.findByRole("heading", { level: 1 });
    await expectAxeClean(container);
  });

  it("registration form with an error showing", async () => {
    const user = userEvent.setup();
    const api = createFakeApi({ authStatus: vi.fn(async () => ({ has_users: false, registration_open: true })) });
    const { container } = renderWithProviders(<Layout><LoginPage /></Layout>, { services: createServices({ api }) });
    await screen.findByRole("heading", { name: "Create your account" });
    await user.type(screen.getByLabelText("Username"), "ada");
    await user.type(screen.getByLabelText("Password"), "one password");
    await user.type(screen.getByLabelText("Confirm password"), "other{Enter}");
    await screen.findByRole("alert");
    await expectAxeClean(container);
  });

  it("an empty chat", async () => {
    const services = createServices({ session: loggedInSession() });
    const { container } = renderWithProviders(<Layout><ChatPage /></Layout>, { services });
    await screen.findByRole("heading", { level: 1, name: "New conversation" });
    await expectAxeClean(container);
  });

  it("a chat with history, a code block and a reply being written", async () => {
    const now = new Date().toISOString();
    const api = createFakeApi({
      listConversations: vi.fn(async () => [{ id: 1, session_id: 1, title: "Hash maps", created_at: now, updated_at: now }]),
      listMessages: vi.fn(async () => [
        { id: 1, conversation_id: 1, role: "user", content: "Show me code", created_at: now },
        { id: 2, conversation_id: 1, role: "assistant", content: "Here:\n\n```js\nconst a = 1;\n```\n\n- one\n- two", created_at: now },
      ]),
    });
    const services = createServices({ api, session: loggedInSession() });
    const { container } = renderWithProviders(<Layout><ChatPage /></Layout>, { services });
    await userEvent.setup().click(await screen.findByRole("button", { name: "Hash maps" }));
    await screen.findByText("Show me code");
    const socket = services.sockets.latest();
    await act(async () => {
      socket.emit({ type: "ready", user: "ada" });
      socket.emit({ type: "message_saved", message: { id: 3, conversation_id: 1, role: "user", content: "More", created_at: now } });
      socket.emit({ type: "token", content: "Working on it" });
    });
    await expectAxeClean(container);
  });
});
