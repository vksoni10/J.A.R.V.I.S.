import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { createFakeApi, createServices } from "../test/fakes.js";
import { renderWithProviders } from "../test/utils.jsx";
import LoginPage from "./LoginPage.jsx";

const failure = (message, extra = {}) => Object.assign(new Error(message), { status: 400, ...extra });

async function setup(apiOverrides = {}) {
  const api = createFakeApi(apiOverrides);
  const services = createServices({ api });
  renderWithProviders(<LoginPage />, { services });
  await waitFor(() => expect(api.authStatus).toHaveBeenCalled());
  return { api, services, user: userEvent.setup() };
}

describe("logging in", () => {
  it("shows a labelled form with a clear heading", async () => {
    await setup();
    expect(await screen.findByRole("heading", { level: 1, name: "Log in to JARVIS" })).toBeInTheDocument();
    expect(screen.getByLabelText("Username")).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toHaveAttribute("type", "password");
  });

  it("keeps the button off until both fields are filled", async () => {
    const { user } = await setup();
    const button = screen.getByRole("button", { name: "Log in" });
    expect(button).toBeDisabled();
    await user.type(screen.getByLabelText("Username"), "ada");
    expect(button).toBeDisabled();
    await user.type(screen.getByLabelText("Password"), "x");
    expect(button).toBeEnabled();
  });

  it("logs in with the trimmed username and saves the session", async () => {
    const { api, services, user } = await setup();
    await user.type(screen.getByLabelText("Username"), " ada ");
    await user.type(screen.getByLabelText("Password"), "a long secret{Enter}");
    await waitFor(() => expect(api.login).toHaveBeenCalledWith("ada", "a long secret"));
    await waitFor(() => expect(services.sessionStore.load()?.token).toBe("jv_new"));
  });

  it("shows the server's reason when login fails, and stays on the page", async () => {
    const { user } = await setup({
      login: vi.fn(async () => {
        throw failure("Invalid username or password.", { status: 401 });
      }),
    });
    await user.type(screen.getByLabelText("Username"), "ada");
    await user.type(screen.getByLabelText("Password"), "wrong{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid username or password.");
    expect(screen.getByRole("heading", { name: "Log in to JARVIS" })).toBeInTheDocument();
  });

  it("explains an unreachable server", async () => {
    const api = createFakeApi({
      authStatus: vi.fn(async () => {
        throw failure("Cannot reach the JARVIS server. Is it running?", { status: 0 });
      }),
    });
    renderWithProviders(<LoginPage />, { services: createServices({ api }) });
    expect(await screen.findByRole("alert")).toHaveTextContent("Is it running");
  });
});

describe("creating an account", () => {
  it("is offered only when the server allows it", async () => {
    await setup();
    expect(await screen.findByText(/New accounts are turned off/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Create an account" })).not.toBeInTheDocument();
  });

  it("switches to the registration form when allowed, and checks the password twice", async () => {
    const { api, user } = await setup({
      authStatus: vi.fn(async () => ({ has_users: true, registration_open: true })),
    });
    await user.click(await screen.findByRole("button", { name: "Create an account" }));
    expect(screen.getByRole("heading", { name: "Create your account" })).toBeInTheDocument();
    await user.type(screen.getByLabelText("Username"), "bob");
    await user.type(screen.getByLabelText("Password"), "first password 1");
    await user.type(screen.getByLabelText("Confirm password"), "different 2{Enter}");
    expect(await screen.findByRole("alert")).toHaveTextContent("do not match");
    expect(api.register).not.toHaveBeenCalled();
    await user.clear(screen.getByLabelText("Confirm password"));
    await user.type(screen.getByLabelText("Confirm password"), "first password 1{Enter}");
    await waitFor(() => expect(api.register).toHaveBeenCalledWith("bob", "first password 1"));
  });

  it("goes straight to registration on a fresh install, as the administrator", async () => {
    await setup({ authStatus: vi.fn(async () => ({ has_users: false, registration_open: true })) });
    expect(await screen.findByRole("heading", { name: "Create your account" })).toBeInTheDocument();
    expect(screen.getByText(/becomes the administrator/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "I already have an account" })).not.toBeInTheDocument();
  });

  it("lists every problem with a rejected password", async () => {
    const { user } = await setup({
      authStatus: vi.fn(async () => ({ has_users: false, registration_open: true })),
      register: vi.fn(async () => {
        throw failure("The password does not meet the requirements.", {
          status: 422,
          details: { problems: ["Use at least 10 characters.", "This password is too common."] },
        });
      }),
    });
    await screen.findByRole("heading", { name: "Create your account" });
    await user.type(screen.getByLabelText("Username"), "ada");
    await user.type(screen.getByLabelText("Password"), "password123");
    await user.type(screen.getByLabelText("Confirm password"), "password123{Enter}");
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("does not meet the requirements");
    expect(screen.getByText("Use at least 10 characters.")).toBeInTheDocument();
    expect(screen.getByText("This password is too common.")).toBeInTheDocument();
  });
});
