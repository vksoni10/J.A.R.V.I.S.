
import { useEffect, useRef, useState } from "react";
import { btnPrimary, btnSecondary } from "../../styles/classes.js";
import { formatRelativeTime } from "../../utils/format.js";

export default function ConversationList({
  conversations,
  activeId,
  loaded,
  onSelect,
  onNew,
  onDelete,
}) {
  const [confirmingId, setConfirmingId] = useState(null);
  const cancelRef = useRef(null);

  // Move focus to the safe choice when the confirmation dialog appears.
  useEffect(() => {
    if (confirmingId !== null) {
      cancelRef.current?.focus();
    }
  }, [confirmingId]);

  return (
    <nav
      aria-label="Conversations"
      className="flex max-h-56 min-h-0 flex-col border-b border-hud-secondary md:max-h-none md:border-b-0 md:border-r"
    >
      <div className="p-3">
        <button
          type="button"
          onClick={onNew}
          className={`${btnPrimary} w-full`}
        >
          New chat
        </button>
      </div>

      {!loaded ? (
        <p role="status" className="px-3 text-sm text-hud-muted">
          Loading conversations…
        </p>
      ) : conversations.length === 0 ? (
        <p className="px-3 text-sm text-hud-muted">
          No conversations yet.
        </p>
      ) : (
        <ul className="min-h-0 flex-1 space-y-1 overflow-y-auto px-2 pb-3">
          {conversations.map((conversation) => (
            <li
              key={conversation.id}
              className="flex items-center gap-1"
            >
              {confirmingId === conversation.id ? (
                <div className="flex flex-1 flex-wrap items-center gap-2 rounded-md border border-hud-danger p-2 text-sm">
                  <span className="w-full truncate">
                    Delete “{conversation.title}”?
                  </span>

                  <button
                    type="button"
                    onClick={() => {
                      setConfirmingId(null);
                      onDelete(conversation.id);
                    }}
                    className={btnSecondary}
                  >
                    Yes, delete
                  </button>

                  <button
                    type="button"
                    ref={cancelRef}
                    onClick={() => setConfirmingId(null)}
                    className={btnSecondary}
                  >
                    Cancel
                  </button>
                </div>
              ) : (
                <>
                  <button
                    type="button"
                    onClick={() => onSelect(conversation.id)}
                    aria-label={conversation.title}
                    aria-current={
                      conversation.id === activeId ? "page" : undefined
                    }
                    className={`min-w-0 flex-1 rounded-md px-3 py-2 text-left hover:bg-hud-panel ${
                      conversation.id === activeId
                        ? "bg-hud-panel ring-1 ring-hud-border"
                        : ""
                    }`}
                  >
                    <span className="block truncate">
                      {conversation.title}
                    </span>

                    <span className="block text-xs text-hud-muted">
                      {formatRelativeTime(conversation.updated_at)}
                    </span>
                  </button>

                  <button
                    type="button"
                    onClick={() => setConfirmingId(conversation.id)}
                    aria-label={`Delete conversation: ${conversation.title}`}
                    className="shrink-0 rounded-md px-2 py-1 text-xs text-hud-muted hover:bg-hud-panel hover:text-hud-danger"
                  >
                    Delete
                  </button>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
    </nav>
  );
}
