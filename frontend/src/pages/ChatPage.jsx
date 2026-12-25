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
import ImageQuestion from "../components/Chat/ImageQuestion.jsx";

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
  const [personas, setPersonas] = useState([]);
  const [activePersona, setActivePersona] = useState(null);
  const [personaError, setPersonaError] = useState("");
  const [trace, setTrace] = useState(null);
  const [traceError, setTraceError] = useState("");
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

  useEffect(() => {
    let mounted = true;
    chat.api.listPersonas().then((data) => {
      if (!mounted) return;
      setPersonas(data.personas);
      setActivePersona(data.personas.find((item) => item.id === data.active_id) ?? null);
    }).catch((error) => { if (mounted) setPersonaError(error.message); });
    return () => { mounted = false; };
  }, [chat.api]);

  async function choosePersona(event) {
    try {
      const selected = await chat.api.setActivePersona(Number(event.target.value));
      setActivePersona(selected);
      setPersonaError("");
    } catch (error) { setPersonaError(error.message); }
  }

  async function showTrace(messageId) {
    try { setTrace(await chat.api.messageTrace(messageId)); setTraceError(""); }
    catch (error) { setTrace(null); setTraceError(error.message); }
  }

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
          <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
            <h1 id="chat-title" className="truncate text-lg font-semibold">{title}</h1>
            {personas.length > 0 && <label className="flex items-center gap-2 text-xs text-hud-muted">Persona<select aria-label="Persona" className="max-w-52 rounded border border-hud-border bg-hud-panel px-2 py-1 text-hud-text" value={activePersona?.id ?? ""} onChange={choosePersona}>{personas.map((persona) => <option key={persona.id} value={persona.id}>{persona.name} · {persona.model_name}</option>)}</select></label>}
          </div>
          <ConnectionStatus status={chat.connection} />
        </div>
        {personaError && <p className="px-4 py-1 text-xs text-hud-danger" role="status">Persona: {personaError}</p>}
        <ErrorBanner error={chat.error} onDismiss={chat.dismissError} />
        <ResourceWarning status={resources} />
        <AgentPlanPanel plan={chat.route?.plan} api={chat.api} />
        <ChatWindow
          messages={chat.messages}
          streamingText={chat.streamingText}
          loading={chat.messagesLoading}
          onExplain={showTrace}
          onRate={(messageId, rating) => chat.api.rateMessage(messageId, { rating })}
        />
        <div className="border-t border-hud-secondary">
          <ImageQuestion api={chat.api} />
          <ChatInput
            onSend={chat.send}
            onStop={chat.stop}
            generating={chat.generating}
            persona={activePersona}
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
      {(trace || traceError) && <div className="fixed inset-0 z-30 grid place-items-center bg-black/70 p-4"><section role="dialog" aria-modal="true" aria-labelledby="trace-title" className="max-h-[85dvh] w-full max-w-2xl overflow-y-auto rounded-xl border border-hud-border bg-hud-panel p-5"><div className="flex items-center justify-between gap-3"><h2 id="trace-title" className="text-lg font-semibold">Answer trace</h2><button type="button" className="rounded border border-hud-border px-3 py-1" onClick={() => { setTrace(null); setTraceError(""); }}>Close</button></div>{traceError ? <p className="mt-4" role="alert">{traceError}</p> : trace && <dl className="mt-4 space-y-3 text-sm"><div><dt className="font-semibold text-hud-muted">Model and persona</dt><dd>{trace.model} · {trace.persona_name || "JARVIS"}</dd></div><div><dt className="font-semibold text-hud-muted">Route</dt><dd>{trace.route?.intent || "chat"} via {trace.agents.join(" → ")}</dd></div><div><dt className="font-semibold text-hud-muted">Timing</dt><dd>Total {trace.latency_ms ?? "not recorded"} ms · first token {trace.first_token_ms ?? "not recorded"} ms</dd></div><div><dt className="font-semibold text-hud-muted">Tools</dt><dd>{trace.tools.length ? trace.tools.map((tool) => tool.name || String(tool)).join(", ") : "None"}</dd></div><div><dt className="font-semibold text-hud-muted">Retrieved document chunks</dt><dd>{trace.chunks.length ? trace.chunks.map((chunk) => `${chunk.filename}${chunk.page ? `, page ${chunk.page}` : ""}`).join("; ") : "None"}</dd></div><div><dt className="font-semibold text-hud-muted">Retrieved memories</dt><dd>{trace.memory_count}</dd></div><p className="text-xs text-hud-muted">Trace metadata is read from the stored answer record; message text and private memory contents are not copied into this panel.</p></dl>}</section></div>}
    </div>
  );
}
