import { useEffect, useRef } from "react";
import MessageBubble from "./MessageBubble.jsx";

/* eslint-disable jsx-a11y/no-noninteractive-tabindex -- Keyboard focus is required for conversation scrolling. */

/**
 * The conversation. It is a scrollable region you can reach with the keyboard. It is *not* a
 * live region: announcing every streamed word would be unbearable, so the page announces
 * "JARVIS is replying" and "Reply complete" instead.
 */
export default function ChatWindow({ messages, streamingText, loading }) {
  const bottomRef = useRef(null);
  const stuckToBottom = useRef(true);
  const streaming = streamingText !== null;

  useEffect(() => {
    if (stuckToBottom.current) bottomRef.current?.scrollIntoView?.({ block: "end" });
  }, [messages, streamingText]);

  function onScroll(event) {
    const el = event.currentTarget;
    // If the reader has scrolled up, leave them there instead of jumping to the newest text.
    stuckToBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
  }

  const empty = messages.length === 0 && !streaming && !loading;

  return (
    <section
      aria-label="Conversation"
      aria-live="off"
      aria-busy={loading}
      // Keyboard access is intentional: this container must be scrollable without a mouse.
      // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
      tabIndex={0}
      onScroll={onScroll}
      className="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 py-4"
    >
      {loading && <p className="text-hud-muted">Loading messages…</p>}
      {empty && (
        <div className="py-16 text-center">
          <h2 className="text-xl font-semibold">How can I help?</h2>
          <p className="mt-2 text-hud-muted">
            Ask a question below. Everything stays on this computer.
          </p>
        </div>
      )}
      {messages.map((message) => (
        <MessageBubble
          key={message.id}
          messageRole={message.role}
          content={message.content}
          createdAt={message.created_at}
          citations={message.citations}
        />
      ))}
      {streaming && <MessageBubble messageRole="assistant" content={streamingText} streaming />}
      <div ref={bottomRef} />
    </section>
  );
}
