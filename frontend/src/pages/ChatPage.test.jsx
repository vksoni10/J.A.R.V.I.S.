
import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { createFakeApi, createServices } from "../test/fakes.js";
import { renderWithProviders } from "../test/utils.jsx";
import ChatPage from "./ChatPage.jsx";

const NOW = new Date().toISOString();

const conv = (id, title) => ({
  id,
  session_id: 1,
  title,
  created_at: NOW,
  updated_at: NOW,
});

const msg = (id, conversation_id, role, content) => ({
  id,
  conversation_id,
  role,
  content,
  created_at: NOW,
  token_count: null,
  agent_name: null,
});

async function setup(apiOverrides = {}) {
  const api = createFakeApi(apiOverrides);
  const services = createServices({ api });
  const view = renderWithProviders(<ChatPage />, { services });
  const socket = services.sockets.latest();

  return {
    api,
    services,
    socket,
    user: userEvent.setup(),
    ...view,
  };
}

const play = (socket, ...frames) =>
  act(async () => {
    frames.forEach((frame) => socket.emit(frame));
  });

const goOnline = (socket) =>
  act(async () => {
    socket.setStatus("open");
    socket.emit({ type: "ready", user: "ada" });
  });

const messageBox = () =>
  screen.getByRole("textbox", { name: "Message JARVIS" });

describe("the conversation list", () => {
  it("lists past conversations and opens one with its messages", async () => {
    const { user, api } = await setup({
      listConversations: vi.fn(async () => [
        conv(1, "Hash maps"),
      ]),
      listMessages: vi.fn(async () => [
        msg(1, 1, "user", "What is a hash map?"),
        msg(2, 1, "assistant", "A hash map stores key-value pairs."),
      ]),
    });

    await user.click(
      await screen.findByRole("button", { name: "Hash maps" })
    );

    expect(
      await screen.findByText("What is a hash map?")
    ).toBeInTheDocument();

    expect(
      screen.getByText("A hash map stores key-value pairs.")
    ).toBeInTheDocument();

    expect(api.listMessages).toHaveBeenCalledWith(1);

    expect(
      screen.getByRole("heading", {
        level: 1,
        name: "Hash maps",
      })
    ).toBeInTheDocument();
  });

  it("starts a blank chat from the New chat button", async () => {
    const { user } = await setup({
      listConversations: vi.fn(async () => [
        conv(1, "Hash maps"),
      ]),
    });

    await user.click(
      await screen.findByRole("button", { name: "Hash maps" })
    );

    await user.click(
      screen.getByRole("button", { name: "New chat" })
    );

    expect(
      screen.getByRole("heading", {
        level: 1,
        name: "New conversation",
      })
    ).toBeInTheDocument();

    expect(screen.getByText("How can I help?")).toBeInTheDocument();
  });

  it("deletes a conversation after confirmation", async () => {
    const { user, api } = await setup({
      listConversations: vi.fn(async () => [
        conv(1, "Hash maps"),
      ]),
    });

    await screen.findByRole("button", { name: "Hash maps" });

    await user.click(
      screen.getByRole("button", {
        name: "Delete conversation: Hash maps",
      })
    );

    await user.click(
      screen.getByRole("button", { name: "Yes, delete" })
    );

    await waitFor(() =>
      expect(api.deleteConversation).toHaveBeenCalledWith(1)
    );

    await waitFor(() =>
      expect(
        screen.queryByRole("button", { name: "Hash maps" })
      ).not.toBeInTheDocument()
    );
  });

  it("reports a problem loading conversations", async () => {
    await setup({
      listConversations: vi.fn(async () => {
        throw Object.assign(
          new Error("Cannot reach the JARVIS server. Is it running?"),
          { code: "network_error" }
        );
      }),
    });

    expect(
      await screen.findByRole("alert")
    ).toHaveTextContent("Is it running");
  });
});

describe("chatting", () => {
  it("cannot send until the live connection is ready", async () => {
    const { user, socket } = await setup();

    await user.type(messageBox(), "hi");

    expect(
      screen.getByRole("button", { name: "Send" })
    ).toBeDisabled();

    expect(
      screen.getByText(/Connecting to JARVIS/)
    ).toBeInTheDocument();

    await goOnline(socket);

    expect(
      screen.getByRole("button", { name: "Send" })
    ).toBeEnabled();

    expect(screen.getByText("Connected")).toBeInTheDocument();
  });

  it("sends a question and streams the answer word by word", async () => {
    const { user, socket } = await setup();

    await goOnline(socket);

    await user.type(messageBox(), "hello{Enter}");

    expect(socket.sendMessage).toHaveBeenCalledWith("hello", null);
    expect(messageBox()).toHaveValue("");

    await play(
      socket,
      {
        type: "conversation",
        conversation: conv(7, "Greeting"),
      },
      {
        type: "message_saved",
        message: msg(1, 7, "user", "hello"),
      }
    );

    expect(screen.getByText("hello")).toBeInTheDocument();

    expect(
      screen.getByRole("heading", {
        level: 1,
        name: "Greeting",
      })
    ).toBeInTheDocument();

    expect(
      screen.getByRole("button", { name: "Stop" })
    ).toBeInTheDocument();

    expect(
      screen.getByText("JARVIS is replying.")
    ).toBeInTheDocument();

    await play(
      socket,
      { type: "token", content: "Hi" },
      { type: "token", content: " there" }
    );

    expect(screen.getByText("Hi there")).toBeInTheDocument();

    await play(socket, {
      type: "done",
      message: msg(2, 7, "assistant", "Hi there"),
      stats: {
        model: "qwen2.5:3b",
        tokens_per_second: 78.3,
        first_token_ms: 77,
      },
    });

    expect(screen.getAllByText("Hi there")).toHaveLength(1);

    expect(
      screen.queryByRole("button", { name: "Stop" })
    ).not.toBeInTheDocument();

    expect(
      screen.getByRole("button", { name: "Send" })
    ).toBeInTheDocument();

    expect(screen.getByText("Reply complete.")).toBeInTheDocument();

    expect(
      screen.getByText(/qwen2\.5:3b · 78\.3 tokens\/s/)
    ).toBeInTheDocument();
  });

  it("continues the open conversation instead of starting a new one", async () => {
    const { user, socket } = await setup({
      listConversations: vi.fn(async () => [
        conv(1, "Hash maps"),
      ]),
      listMessages: vi.fn(async () => [
        msg(1, 1, "user", "first"),
      ]),
    });

    await goOnline(socket);

    await user.click(
      await screen.findByRole("button", { name: "Hash maps" })
    );

    await screen.findByText("first");

    await user.type(messageBox(), "follow up{Enter}");

    expect(socket.sendMessage).toHaveBeenCalledWith("follow up", 1);
  });

  it("asks the server to stop when you press Stop", async () => {
    const { user, socket } = await setup();

    await goOnline(socket);

    await play(
      socket,
      {
        type: "conversation",
        conversation: conv(7, "Greeting"),
      },
      {
        type: "message_saved",
        message: msg(1, 7, "user", "tell me a story"),
      }
    );

    await user.click(
      screen.getByRole("button", { name: "Stop" })
    );

    expect(socket.cancel).toHaveBeenCalledTimes(1);
  });

  it("keeps a cancelled partial reply", async () => {
    const { socket } = await setup();

    await goOnline(socket);

    await play(
      socket,
      { type: "conversation", conversation: conv(7, "Story") },
      {
        type: "message_saved",
        message: msg(1, 7, "user", "tell me a story"),
      },
      { type: "token", content: "Once upon" },
      {
        type: "cancelled",
        message: msg(2, 7, "assistant", "Once upon"),
      }
    );

    expect(screen.getByText("Once upon")).toBeInTheDocument();

    expect(
      screen.queryByRole("button", { name: "Stop" })
    ).not.toBeInTheDocument();
  });

  it("shows server errors in an alert that can be dismissed", async () => {
    const { user, socket } = await setup();

    await goOnline(socket);

    await play(socket, {
      type: "error",
      code: "llm_unavailable",
      message:
        "Cannot reach Ollama at http://127.0.0.1:11434. Start the Ollama app and try again.",
    });

    expect(
      screen.getByRole("alert")
    ).toHaveTextContent("Cannot reach Ollama");

    await user.click(
      screen.getByRole("button", { name: "Dismiss" })
    );

    expect(
      screen.queryByRole("alert")
    ).not.toBeInTheDocument();
  });

  it("keeps your text and says so when the message could not be sent", async () => {
    const { user, socket } = await setup();

    await goOnline(socket);

    socket.sendMessage.mockReturnValue(false);

    await user.type(messageBox(), "will not go{Enter}");

    expect(
      await screen.findByRole("alert")
    ).toHaveTextContent("Not connected to JARVIS yet");

    expect(messageBox()).toHaveValue("will not go");
  });

  it("closes the live connection when you leave the page", async () => {
    const { socket, unmount } = await setup();

    expect(socket.connect).toHaveBeenCalledTimes(1);

    unmount();

    expect(socket.close).toHaveBeenCalled();
  });
});
