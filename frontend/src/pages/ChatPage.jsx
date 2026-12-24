import { useEffect, useRef, useState } from "react";
import ChatInput from "../components/Chat/ChatInput.jsx";
import AgentPlanPanel from "../components/Chat/AgentPlanPanel.jsx";
import ChatWindow from "../components/Chat/ChatWindow.jsx";
import ConversationList from "../components/Chat/ConversationList.jsx";
import ConnectionStatus from "../components/common/ConnectionStatus.jsx";
import ErrorBanner from "../components/common/ErrorBanner.jsx";
import LiveRegion from "../components/common/LiveRegion.jsx";
import { usePageTitle } from "../hooks/usePageTitle.js";
import { useChat } from "../hooks/useChat.js";
import ResourceWarning from "../components/common/ResourceWarning.jsx";
import { formatStats } from "../utils/format.js";
import VoiceControls from "../components/Chat/VoiceControls.jsx";

const CONNECTION_HINTS = {
  connecting: "Connecting to JARVIS…",
  reconnecting: "Reconnecting to JARVIS…",
  closed: "Not connected.",
};

export default function ChatPage() {
  usePageTitle("Chat");
  const chat = useChat();
  const [announcement, setAnnouncement] = useState("");
  const [resources, setResources] = useState(null);
  const wasGenerating = useRef(false);

  const active = chat.conversations.find((conversation) => conversation.id === chat.activeId);
  const title = active?.title ?? "New conversation";
  const lastReply = [...chat.messages].reverse().find((message) => message.role === "assistant")?.content ?? "";
  const disabledReason = chat.connection === "open" ? "" : (CONNECTION_HINTS[chat.connection] ?? "");

  // Tell screen reader users when a reply starts and finishes (not every streamed word).
  useEffect(() => {
    if (chat.generating && !wasGenerating.current) setAnnouncement("JARVIS is replying.");
    else if (!chat.generating && wasGenerating.current) setAnnouncement("Reply complete.");
    wasGenerating.current = chat.generating;
  }, [chat.generating]);

  useEffect(() => {
    let active = true;
    const refresh = () => chat.api.resourceStatus().then((status) => {
      if (active) setResources(status);
    }).catch(() => {});
    refresh();
    const timer = setInterval(refresh, 30_000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [chat.api]);

  return (
    <div className="grid h-full grid-rows-[auto_minmax(0,1fr)] md:grid-cols-[18rem_minmax(0,1fr)] md:grid-rows-1">
      <ConversationList
        conversations={chat.conversations}
        activeId={chat.activeId}
        loaded={chat.conversationsLoaded}
        onSelect={chat.select}
        onNew={chat.newChat}
        onDelete={chat.remove}
      />
      <section aria-labelledby="chat-title" className="flex min-h-0 flex-col">
        <div className="flex items-center justify-between gap-3 border-b border-hud-secondary px-4 py-2">
          <h1 id="chat-title" className="truncate text-lg font-semibold">
            {title}
          </h1>
          <ConnectionStatus status={chat.connection} />
        </div>
        <ErrorBanner error={chat.error} onDismiss={chat.dismissError} />
        <ResourceWarning status={resources} />
        <AgentPlanPanel plan={chat.route?.plan} api={chat.api} />
        <ChatWindow
          messages={chat.messages}
          streamingText={chat.streamingText}
          loading={chat.messagesLoading}
        />
        <div className="border-t border-hud-secondary">
          <ChatInput
            onSend={chat.send}
            onStop={chat.stop}
            generating={chat.generating}
            disabledReason={disabledReason}
          />
          <VoiceControls
            api={chat.api}
            onTranscript={chat.send}
            onInterrupt={chat.stop}
            lastReply={lastReply}
            streamingText={chat.streamingText}
            generating={chat.generating}
          />
          {chat.lastStats && (
            <p className="px-4 pb-2 text-xs text-hud-muted">
              Last reply: {formatStats(chat.lastStats)}
            </p>
          )}
        </div>
      </section>
      <LiveRegion message={announcement} />
    </div>
  );
}
