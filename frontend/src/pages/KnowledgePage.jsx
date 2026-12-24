import { useCallback, useEffect, useState } from "react";
import { useServices } from "../context/ServicesContext.jsx";
import { usePageTitle } from "../hooks/usePageTitle.js";
import { btnPrimary, btnSecondary } from "../styles/classes.js";

const EXPORT_OPTIONS = ["conversations", "research", "memories", "documents", "tasks", "decisions"];

function saveBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

export default function KnowledgePage() {
  usePageTitle("Knowledge tools");
  const { api } = useServices();
  const [query, setQuery] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [results, setResults] = useState([]);
  const [scopes, setScopes] = useState(["conversations", "research", "memories"]);
  const [format, setFormat] = useState("markdown");
  const [decisions, setDecisions] = useState([]);
  const [topic, setTopic] = useState("");
  const [content, setContent] = useState("");
  const [source, setSource] = useState("");
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const refreshDecisions = useCallback(async () => {
    try { setDecisions((await api.listDecisions()).decisions); }
    catch (cause) { setError(cause.message); }
  }, [api]);
  useEffect(() => { refreshDecisions(); }, [refreshDecisions]);

  async function search(event) {
    event.preventDefault(); setBusy(true); setError(""); setMessage("");
    try { setResults((await api.searchAll({ q: query, startDate, endDate })).results); }
    catch (cause) { setError(cause.message); }
    finally { setBusy(false); }
  }
  async function exportSelected() {
    setBusy(true); setError(""); setMessage("");
    try {
      const blob = await api.exportData({ format, scopes, startDate, endDate });
      saveBlob(blob, `jarvis-export.${format === "pdf" ? "pdf" : "md"}`);
      setMessage("Local export downloaded.");
    } catch (cause) { setError(cause.message); }
    finally { setBusy(false); }
  }
  async function importFolder(event) {
    const files = [...(event.target.files ?? [])];
    if (!files.length) return;
    setBusy(true); setError(""); setMessage("");
    try {
      const result = await api.importNotes(files);
      setMessage(`Imported ${result.imported.length} note(s); ${result.errors.length} failed.`);
      if (result.errors.length) setError(result.errors.map((item) => `${item.path}: ${item.error}`).join("; "));
    } catch (cause) { setError(cause.message); }
    finally { event.target.value = ""; setBusy(false); }
  }
  async function saveDecision(event) {
    event.preventDefault(); setBusy(true); setError(""); setMessage("");
    try {
      await api.createDecision({ topic, content, source: source || null, consent });
      setTopic(""); setContent(""); setSource(""); setConsent(false);
      await refreshDecisions(); setMessage("Decision saved with your consent.");
    } catch (cause) { setError(cause.message); }
    finally { setBusy(false); }
  }

  return <section className="mx-auto max-w-5xl space-y-6 overflow-y-auto p-4 sm:p-6" aria-labelledby="knowledge-title">
    <header><h1 id="knowledge-title" className="text-2xl font-semibold">Knowledge tools</h1><p className="mt-1 text-sm text-hud-muted">Search local sources, import Markdown notes, export selected data, and save decisions only with your consent.</p></header>
    {message && <p role="status" className="text-hud-success">{message}</p>}{error && <p role="alert" className="text-hud-danger">{error}</p>}

    <section className="space-y-3 rounded-xl border border-hud-secondary bg-hud-panel p-4" aria-labelledby="unified-search-title">
      <h2 id="unified-search-title" className="font-semibold">Unified search</h2>
      <form onSubmit={search} className="space-y-3">
        <label className="block text-sm">Search chats, documents, tasks, memories, research and decisions<input aria-label="Search all sources" className="mt-1 block w-full rounded border border-hud-border bg-hud-bg px-3 py-2" value={query} onChange={(event) => setQuery(event.target.value)} required maxLength={500} /></label>
        <div className="grid gap-3 sm:grid-cols-[1fr_1fr_auto]"><label className="text-sm">From<input aria-label="Search from date" type="date" className="mt-1 block w-full rounded border border-hud-border bg-hud-bg px-2 py-2" value={startDate} onChange={(event) => setStartDate(event.target.value)} /></label><label className="text-sm">To<input aria-label="Search to date" type="date" className="mt-1 block w-full rounded border border-hud-border bg-hud-bg px-2 py-2" value={endDate} onChange={(event) => setEndDate(event.target.value)} /></label><button className={`${btnPrimary} self-end`} disabled={busy}>{busy ? "Working…" : "Search"}</button></div>
      </form>
      {results.length ? <ul className="divide-y divide-hud-secondary" aria-label="Search results">{results.map((item) => <li key={`${item.type}-${item.id}-${item.item_id ?? ""}`} className="py-3"><a className="font-medium text-hud-accent underline" href={item.source}>{item.title} <span className="text-xs text-hud-muted">{item.type} · {item.created_at ? new Date(item.created_at).toLocaleDateString() : ""}</span></a><p className="mt-1 text-sm text-hud-muted">{item.snippet}</p></li>)}</ul> : query && <p className="text-sm text-hud-muted">No matching sources.</p>}
    </section>

    <section className="space-y-3 rounded-xl border border-hud-secondary bg-hud-panel p-4" aria-labelledby="export-title">
      <h2 id="export-title" className="font-semibold">Export local data</h2>
      <fieldset><legend className="mb-2 text-sm">Include</legend><div className="grid gap-2 sm:grid-cols-3">{EXPORT_OPTIONS.map((scope) => <label key={scope} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={scopes.includes(scope)} onChange={(event) => setScopes((current) => event.target.checked ? [...current, scope] : current.filter((item) => item !== scope))} />{scope}</label>)}</div></fieldset>
      <label className="block text-sm">Format<select aria-label="Export format" className="mt-1 block rounded border border-hud-border bg-hud-bg px-3 py-2" value={format} onChange={(event) => setFormat(event.target.value)}><option value="markdown">Markdown</option><option value="pdf">PDF</option></select></label>
      <p className="text-xs text-hud-muted">Exports stay on this computer and omit secrets, tokens, and system prompts.</p><button type="button" className={btnPrimary} disabled={busy || scopes.length === 0} onClick={exportSelected}>Download export</button>
    </section>

    <section className="space-y-3 rounded-xl border border-hud-secondary bg-hud-panel p-4" aria-labelledby="note-import-title">
      <h2 id="note-import-title" className="font-semibold">Import a Markdown notes folder</h2><p className="text-sm text-hud-muted">Select a folder. Notes use the existing local document index; front matter, tags, wikilinks and backlinks are retained as metadata.</p>
      <label className={`${btnSecondary} inline-flex cursor-pointer`}>Choose notes folder<input aria-label="Choose notes folder" className="sr-only" type="file" multiple webkitdirectory="" onChange={importFolder} disabled={busy} /></label>
    </section>

    <section className="space-y-4 rounded-xl border border-hud-secondary bg-hud-panel p-4" aria-labelledby="decision-title">
      <h2 id="decision-title" className="font-semibold">Decision log</h2><p className="text-sm text-hud-muted">Only decisions you explicitly approve are saved and included in retrieval.</p>
      <form onSubmit={saveDecision} className="space-y-3"><label className="block text-sm">Topic<input className="mt-1 block w-full rounded border border-hud-border bg-hud-bg px-3 py-2" value={topic} onChange={(event) => setTopic(event.target.value)} maxLength={200} required /></label><label className="block text-sm">Decision<textarea className="mt-1 block min-h-20 w-full rounded border border-hud-border bg-hud-bg px-3 py-2" value={content} onChange={(event) => setContent(event.target.value)} maxLength={5000} required /></label><label className="block text-sm">Source (optional)<input className="mt-1 block w-full rounded border border-hud-border bg-hud-bg px-3 py-2" value={source} onChange={(event) => setSource(event.target.value)} maxLength={500} /></label><label className="flex items-start gap-2 text-sm"><input type="checkbox" checked={consent} onChange={(event) => setConsent(event.target.checked)} required /><span>I consent to saving this decision in my local decision log.</span></label><button className={btnPrimary} disabled={busy || !consent}>Save decision</button></form>
      {decisions.length > 0 && <ul className="divide-y divide-hud-secondary">{decisions.map((item) => <li key={item.id} className="flex items-start justify-between gap-3 py-3"><div><h3 className="font-medium">{item.topic}</h3><p className="text-sm">{item.content}</p><p className="text-xs text-hud-muted">Saved {new Date(item.created_at).toLocaleDateString()}{item.source ? ` · ${item.source}` : ""}</p></div><button type="button" className={btnSecondary} onClick={async () => { await api.deleteDecision(item.id); await refreshDecisions(); }}>Delete</button></li>)}</ul>}
    </section>
  </section>;
}
