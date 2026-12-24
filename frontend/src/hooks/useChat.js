import { useCallback, useEffect, useReducer, useRef } from "react";
import { useServices } from "../context/ServicesContext.jsx";
import { chatReducer, initialChatState, visibleStreamingText } from "../state/chatReducer.js";

const toError = (error) => ({
  code: error?.code ?? "error",
  message: error?.message ?? "Something went wrong.",
});

/** Everything the chat screen needs: state, the live socket, and the actions. */
export function useChat() {
  const { api, sessionStore, createChatSocket } = useServices();
  const [state, dispatch] = useReducer(chatReducer, initialChatState);
  const socketRef = useRef(null);
  const activeIdRef = useRef(state.activeId);

  useEffect(() => {
    activeIdRef.current = state.activeId;
  }, [state.activeId]);

  // Open the live connection while this screen is shown.
  useEffect(() => {
    const socket = createChatSocket({
      getTicket: async () => (await api.wsTicket()).ticket,
      onFrame: (frame) => dispatch({ type: "frame", frame }),
      onStatus: (status) => dispatch({ type: "connection", status }),
      onAuthFailure: () => sessionStore.clear(),
    });
    socketRef.current = socket;
    socket.connect();
    return () => {
      socket.close();
      if (socketRef.current === socket) socketRef.current = null;
    };
  }, [api, sessionStore, createChatSocket]);

  useEffect(() => {
    let cancelled = false;
    api
      .listConversations()
      .then((conversations) => {
        if (!cancelled) dispatch({ type: "conversations/loaded", conversations });
      })
      .catch((error) => {
        if (!cancelled) dispatch({ type: "error", error: toError(error) });
      });
    return () => {
      cancelled = true;
    };
  }, [api]);

  const select = useCallback(
    async (id) => {
      dispatch({ type: "conversation/selected", id });
      try {
        const messages = await api.listMessages(id);
        dispatch({ type: "messages/loaded", conversationId: id, messages });
      } catch (error) {
        dispatch({ type: "error", error: toError(error) });
      }
    },
    [api],
  );

  const newChat = useCallback(() => dispatch({ type: "newChat" }), []);

  const send = useCallback((text) => {
    const sent = socketRef.current?.sendMessage(text, activeIdRef.current) ?? false;
    if (!sent) {
      dispatch({
        type: "error",
        error: {
          code: "not_connected",
          message: "Not connected to JARVIS yet. Please wait a moment and try again.",
        },
      });
    }
    return sent;
  }, []);

  const stop = useCallback(() => socketRef.current?.cancel(), []);

  const remove = useCallback(
    async (id) => {
      try {
        await api.deleteConversation(id);
        dispatch({ type: "conversation/removed", id });
      } catch (error) {
        dispatch({ type: "error", error: toError(error) });
      }
    },
    [api],
  );

  const dismissError = useCallback(() => dispatch({ type: "error/dismiss" }), []);

  return {
    ...state,
    api,
    generating: Boolean(state.streaming),
    streamingText: visibleStreamingText(state),
    select,
    newChat,
    send,
    stop,
    remove,
    dismissError,
  };
}
