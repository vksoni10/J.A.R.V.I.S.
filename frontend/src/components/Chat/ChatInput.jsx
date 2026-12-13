import { useId, useState } from "react";
import { btnPrimary, btnSecondary, inputClass } from "../../styles/classes.js";

export const MAX_MESSAGE_CHARS = 20000; // the server's limit

/**
 * The message box. Enter sends, Shift+Enter starts a new line, Escape stops a reply that is
 * being written. `onSend` returns false when the message could not be sent (the text is kept).
 */
export default function ChatInput({ onSend, onStop, generating = false, disabledReason = "" }) {
  const [text, setText] = useState("");
  const helpId = useId();
  const trimmed = text.trim();
  const tooLong = text.length > MAX_MESSAGE_CHARS;
  const canSend = trimmed.length > 0 && !tooLong && !generating && !disabledReason;

  function submit(event) {
    event?.preventDefault();
    if (!canSend) return;
    if (onSend(trimmed) !== false) setText("");
  }

  function onKeyDown(event) {
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    } else if (event.key === "Escape" && generating) {
      onStop();
    }
  }

  return (
    <form onSubmit={submit} className="space-y-2 px-4 py-3">
      <label htmlFor={`${helpId}-box`} className="sr-only">
        Message JARVIS
      </label>
      <div className="flex items-end gap-2">
        <textarea
          id={`${helpId}-box`}
          rows={2}
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={onKeyDown}
          aria-describedby={helpId}
          placeholder="Ask JARVIS anything…"
          className={`${inputClass} max-h-48 resize-y`}
        />
        {generating ? (
          <button type="button" onClick={onStop} className={btnSecondary}>
            Stop
          </button>
        ) : (
          <button type="submit" disabled={!canSend} className={btnPrimary}>
            Send
          </button>
        )}
      </div>
      <p id={helpId} className="text-xs text-hud-muted">
        Enter to send, Shift+Enter for a new line{generating ? ", Escape to stop" : ""}.
        {disabledReason && <span> {disabledReason}</span>}
      </p>
      {tooLong && (
        <p role="alert" className="text-sm text-hud-danger">
          That message is too long: {text.length.toLocaleString()} of{" "}
          {MAX_MESSAGE_CHARS.toLocaleString()} characters.
        </p>
      )}
    </form>
  );
}
