import ReactMarkdown from "react-markdown";
import { formatRelativeTime } from "../../utils/format.js";

/* eslint-disable jsx-a11y/no-noninteractive-tabindex -- Keyboard focus is required for horizontally scrollable code. */

// Replies are Markdown. react-markdown never renders raw HTML, so a model (or a web page it
// read) cannot inject scripts or images through a reply.
const markdownComponents = {
    a: ({ node, children, ...props }) => (
    <a
      {...props}
      target="_blank"
      rel="noreferrer noopener"
      className="text-hud-accent underline"
    >
      {children}
    </a>
  ),
  // Code blocks can be wider than the screen: make them scrollable *and* reachable by keyboard.
    pre: ({ node, ...props }) => (
    <pre
      {...props}
      // Keyboard access is intentional for horizontally scrollable code blocks.
      // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
      tabIndex={0}
      className="overflow-x-auto rounded-md bg-hud-bg p-3 text-sm"
    />
  ),
};

export default function MessageBubble({ messageRole, content, createdAt, citations = [], streaming = false }) {
  const isUser = messageRole === "user";
  const label = isUser ? "You" : "JARVIS";
  const time = createdAt ? formatRelativeTime(createdAt) : "";

  return (
    <article
      aria-label={`${label} said`}
      className={`flex ${isUser ? "justify-end" : "justify-start"}`}
    >
      <div
        className={`max-w-[85%] rounded-lg border px-4 py-3 ${
          isUser ? "border-hud-border bg-hud-secondary" : "border-hud-secondary bg-hud-panel"
        }`}
      >
        <p className="mb-1 text-xs font-medium text-hud-muted">
          {label}
          {time && <span> · {time}</span>}
        </p>
        {isUser ? (
          <p className="whitespace-pre-wrap break-words">{content}</p>
        ) : content ? (
          <div className="markdown break-words">
            <ReactMarkdown components={markdownComponents}>{content}</ReactMarkdown>
            {citations.length > 0 && (
              <aside className="mt-3 border-t border-hud-border pt-2 text-xs text-hud-muted" aria-label="Sources">
                <p className="font-semibold">Sources</p>
                <ul className="list-inside list-disc">
                  {citations.map((source, index) => (
                    <li key={`${source.document_id}-${index}`}>{source.filename}{source.page ? `, page ${source.page}` : ""}</li>
                  ))}
                </ul>
              </aside>
            )}
          </div>
        ) : (
          streaming && (
            <p className="typing" aria-hidden="true">
              <span />
              <span />
              <span />
            </p>
          )
        )}
      </div>
    </article>
  );
}
