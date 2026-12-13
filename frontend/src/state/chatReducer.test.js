import { describe, expect, it } from "vitest";
import { chatReducer, initialChatState, visibleStreamingText } from "./chatReducer.js";

const frame = (state, f) => chatReducer(state, { type: "frame", frame: f });
const run = (state, ...frames) => frames.reduce(frame, state);

const conversation = (id, title = "Chat", updated_at = "2026-12-11T10:00:00Z") => ({
  id, session_id: 1, title, created_at: updated_at, updated_at,
});
const message = (id, conversation_id, role, content, created_at = "2026-12-11T10:05:00Z") => ({
  id, conversation_id, role, content, created_at, token_count: null, agent_name: null,
});

describe("a new chat, start to finish", () => {
  it("builds up the conversation as the server's frames arrive", () => {
    let state = chatReducer(initialChatState, { type: "newChat" });
    state = run(
      state,
      { type: "ready", user: "ada" },
      { type: "conversation", conversation: conversation(7, "Explain hash maps") },
      { type: "message_saved", message: message(1, 7, "user", "Explain hash maps") },
    );
    expect(state.connection).toBe("open");
    expect(state.activeId).toBe(7);
    expect(state.conversations.map((c) => c.id)).toEqual([7]);
    expect(state.messages).toHaveLength(1);
    expect(state.streaming).toEqual({ conversationId: 7, text: "" });

    state = run(state, { type: "token", content: "A hash" }, { type: "token", content: " map" });
    expect(visibleStreamingText(state)).toBe("A hash map");

    state = frame(state, {
      type: "done",
      message: message(2, 7, "assistant", "A hash map stores pairs."),
      stats: { model: "qwen2.5:3b", tokens_per_second: 78.3 },
    });
    expect(state.streaming).toBeNull();
    expect(state.messages.map((m) => m.role)).toEqual(["user", "assistant"]);
    expect(state.lastStats.tokens_per_second).toBe(78.3);
    expect(visibleStreamingText(state)).toBeNull();
  });

  it("moves the conversation with new activity to the top of the list", () => {
    let state = { ...initialChatState, conversations: [conversation(2, "Newer"), conversation(1, "Older")], activeId: 1 };
    state = run(
      state,
      { type: "message_saved", message: message(5, 1, "user", "hi") },
      { type: "done", message: message(6, 1, "assistant", "hello", "2026-12-11T11:00:00Z"), stats: null },
    );
    expect(state.conversations.map((c) => c.id)).toEqual([1, 2]);
    expect(state.conversations[0].updated_at).toBe("2026-12-11T11:00:00Z");
  });
});

describe("streaming rules", () => {
  it("ignores tokens when nothing is being generated", () => {
    expect(frame(initialChatState, { type: "token", content: "x" })).toBe(initialChatState);
  });

  it("does not show another conversation's messages or reply", () => {
    let state = { ...initialChatState, activeId: 1, conversations: [conversation(1), conversation(2)] };
    state = run(
      state,
      { type: "message_saved", message: message(9, 2, "user", "elsewhere") },
      { type: "token", content: "partial" },
    );
    expect(state.messages).toEqual([]);
    expect(state.streaming.conversationId).toBe(2);
    expect(visibleStreamingText(state)).toBeNull();
    state = frame(state, { type: "done", message: message(10, 2, "assistant", "full"), stats: null });
    expect(state.messages).toEqual([]);
    expect(state.streaming).toBeNull();
  });

  it("keeps the partial reply on cancel, or nothing if there was none", () => {
    const base = { ...initialChatState, activeId: 3, conversations: [conversation(3)], streaming: { conversationId: 3, text: "par" } };
    const kept = frame(base, { type: "cancelled", message: message(4, 3, "assistant", "par") });
    expect(kept.messages.map((m) => m.content)).toEqual(["par"]);
    expect(kept.streaming).toBeNull();
    const none = frame(base, { type: "cancelled", message: null });
    expect(none.messages).toEqual([]);
    expect(none.streaming).toBeNull();
  });

  it("stops streaming on an error but not on 'busy'", () => {
    const base = { ...initialChatState, streaming: { conversationId: 1, text: "so far" } };
    const failed = frame(base, { type: "error", code: "llm_unavailable", message: "Cannot reach Ollama" });
    expect(failed.streaming).toBeNull();
    expect(failed.error).toEqual({ code: "llm_unavailable", message: "Cannot reach Ollama" });
    const busy = frame(base, { type: "error", code: "busy", message: "Wait." });
    expect(busy.streaming).toEqual({ conversationId: 1, text: "so far" });
  });

  it("clears an old error when a new question is saved", () => {
    const state = frame({ ...initialChatState, error: { code: "x", message: "old" }, activeId: 1 }, {
      type: "message_saved", message: message(1, 1, "user", "again"),
    });
    expect(state.error).toBeNull();
  });
});

describe("choosing conversations", () => {
  it("loads the messages of the selected conversation", () => {
    let state = chatReducer(initialChatState, { type: "conversation/selected", id: 4 });
    expect(state).toMatchObject({ activeId: 4, messages: [], messagesLoading: true });
    state = chatReducer(state, { type: "messages/loaded", conversationId: 4, messages: [message(1, 4, "user", "hi")] });
    expect(state.messages).toHaveLength(1);
    expect(state.messagesLoading).toBe(false);
  });

  it("drops late results for a conversation the user has already left", () => {
    let state = chatReducer(initialChatState, { type: "conversation/selected", id: 4 });
    state = chatReducer(state, { type: "conversation/selected", id: 5 });
    const after = chatReducer(state, { type: "messages/loaded", conversationId: 4, messages: [message(1, 4, "user", "old")] });
    expect(after.messages).toEqual([]);
    expect(after.messagesLoading).toBe(true);
  });

  it("does not hijack the screen when a conversation is created while another is open", () => {
    const state = frame({ ...initialChatState, activeId: 4 }, { type: "conversation", conversation: conversation(9) });
    expect(state.activeId).toBe(4);
    expect(state.conversations.map((c) => c.id)).toEqual([9]);
  });

  it("starts a blank chat", () => {
    const state = chatReducer({ ...initialChatState, activeId: 4, messages: [message(1, 4, "user", "x")], error: { code: "e", message: "m" } }, { type: "newChat" });
    expect(state).toMatchObject({ activeId: null, messages: [], error: null });
  });

  it("removes a conversation, and returns to a blank chat if it was open", () => {
    const base = { ...initialChatState, conversations: [conversation(1), conversation(2)], activeId: 2, messages: [message(1, 2, "user", "x")] };
    const other = chatReducer(base, { type: "conversation/removed", id: 1 });
    expect(other.activeId).toBe(2);
    expect(other.conversations.map((c) => c.id)).toEqual([2]);
    const open = chatReducer(base, { type: "conversation/removed", id: 2 });
    expect(open).toMatchObject({ activeId: null, messages: [] });
  });

  it("renames in the list", () => {
    const state = chatReducer({ ...initialChatState, conversations: [conversation(1, "Old")] }, { type: "conversation/renamed", id: 1, title: "New" });
    expect(state.conversations[0].title).toBe("New");
  });
});

describe("housekeeping", () => {
  it("tracks the connection and loaded conversations", () => {
    let state = chatReducer(initialChatState, { type: "connection", status: "reconnecting" });
    expect(state.connection).toBe("reconnecting");
    state = chatReducer(state, { type: "conversations/loaded", conversations: [conversation(1)] });
    expect(state.conversationsLoaded).toBe(true);
  });

  it("sets and dismisses errors", () => {
    let state = chatReducer(initialChatState, { type: "error", error: { code: "c", message: "m" } });
    expect(state.error.message).toBe("m");
    state = chatReducer(state, { type: "error/dismiss" });
    expect(state.error).toBeNull();
  });

  it("ignores pongs and unknown frames", () => {
    expect(frame(initialChatState, { type: "pong" })).toBe(initialChatState);
    expect(frame(initialChatState, { type: "something_new" })).toBe(initialChatState);
  });
});
