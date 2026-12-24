// The chat screen's state, as a pure function: (state, action) -> new state.
// Frames from the server (conversation, message_saved, token, done, ...) arrive as
// { type: "frame", frame }.

export const initialChatState = {
  connection: "connecting", // connecting | open | reconnecting | closed
  conversations: [], // newest activity first
  conversationsLoaded: false,
  activeId: null, // null means a new chat that has not been saved yet
  messages: [], // messages of the active conversation, oldest first
  messagesLoading: false,
  streaming: null, // { conversationId, text } while a reply is arriving
  lastStats: null, // speed numbers of the most recent reply
  error: null, // { code, message }
  route: null,
};

function moveToTop(conversations, conversation) {
  return [conversation, ...conversations.filter((c) => c.id !== conversation.id)];
}

function bump(conversations, conversationId, when) {
  const found = conversations.find((c) => c.id === conversationId);
  if (!found) return conversations;
  return moveToTop(conversations, { ...found, updated_at: when ?? found.updated_at });
}

function applyFrame(state, frame) {
  switch (frame.type) {
    case "ready":
      return { ...state, connection: "open" };

    case "conversation":
      return {
        ...state,
        conversations: moveToTop(state.conversations, frame.conversation),
        // Only adopt the new conversation if the user is still looking at the blank new chat.
        activeId: state.activeId === null ? frame.conversation.id : state.activeId,
        messagesLoading: false,
      };

    case "message_saved": {
      const message = frame.message;
      const visible = message.conversation_id === state.activeId;
      return {
        ...state,
        messages: visible ? [...state.messages, message] : state.messages,
        streaming: { conversationId: message.conversation_id, text: "" },
        error: null,
        route: null,
      };
    }

    case "route":
      return { ...state, route: frame };

    case "token":
      if (!state.streaming) return state;
      return { ...state, streaming: { ...state.streaming, text: state.streaming.text + frame.content } };

    case "done":
    case "cancelled": {
      const message = frame.message;
      const conversationId = message?.conversation_id ?? state.streaming?.conversationId;
      const visible = message && message.conversation_id === state.activeId;
      return {
        ...state,
        messages: visible ? [...state.messages, message] : state.messages,
        conversations: bump(state.conversations, conversationId, message?.created_at),
        streaming: null,
        lastStats: frame.stats ?? state.lastStats,
      };
    }

    case "error":
      return {
        ...state,
        // "busy" means a reply is already running; that reply carries on.
        streaming: frame.code === "busy" ? state.streaming : null,
        error: { code: frame.code, message: frame.message },
      };

    default:
      return state; // pong and anything unknown
  }
}

export function chatReducer(state, action) {
  switch (action.type) {
    case "connection":
      return { ...state, connection: action.status };

    case "conversations/loaded":
      return { ...state, conversations: action.conversations, conversationsLoaded: true };

    case "conversation/selected":
      return { ...state, activeId: action.id, messages: [], messagesLoading: true, error: null };

    case "newChat":
      return { ...state, activeId: null, messages: [], messagesLoading: false, error: null };

    case "messages/loaded":
      if (action.conversationId !== state.activeId) return state; // the user moved on
      return { ...state, messages: action.messages, messagesLoading: false };

    case "conversation/removed": {
      const conversations = state.conversations.filter((c) => c.id !== action.id);
      if (state.activeId !== action.id) return { ...state, conversations };
      return { ...state, conversations, activeId: null, messages: [], messagesLoading: false };
    }

    case "conversation/renamed":
      return {
        ...state,
        conversations: state.conversations.map((c) =>
          c.id === action.id ? { ...c, title: action.title } : c,
        ),
      };

    case "error":
      return { ...state, error: action.error, messagesLoading: false };

    case "error/dismiss":
      return { ...state, error: null };

    case "frame":
      return applyFrame(state, action.frame);

    default:
      return state;
  }
}

/** The text of the reply being written, but only if it belongs to the conversation on screen. */
export function visibleStreamingText(state) {
  return state.streaming && state.streaming.conversationId === state.activeId
    ? state.streaming.text
    : null;
}
