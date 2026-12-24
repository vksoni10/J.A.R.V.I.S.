import { useCallback, useEffect, useState } from "react";
import { useServices } from "../context/ServicesContext.jsx";
import { usePageTitle } from "../hooks/usePageTitle.js";
import { btnPrimary, btnSecondary } from "../styles/classes.js";

export default function MemoryPage() {
  usePageTitle("Memory");
  const { api } = useServices();
  const [items, setItems] = useState([]);
  const [draft, setDraft] = useState("");
  const [disabled, setDisabled] = useState(false);
  const [error, setError] = useState("");
  const refresh = useCallback(() => api.listMemories().then(setItems).catch((e) => setError(e.message)), [api]);
  useEffect(() => {
    refresh();
    api.getMemoryEnabled().then((value) => setDisabled(!value.enabled)).catch((e) => setError(e.message));
  }, [api, refresh]);
  async function add(event) {
    event.preventDefault();
    try { await api.createMemory(draft); setDraft(""); await refresh(); } catch (e) { setError(e.message); }
  }
  async function edit(item) {
    const content = window.prompt("Edit this memory", item.content);
    if (content === null || !content.trim()) return;
    try { await api.updateMemory(item.id, content); await refresh(); } catch (e) { setError(e.message); }
  }
  async function remove(item) {
    try { await api.deleteMemory(item.id); await refresh(); } catch (e) { setError(e.message); }
  }
  async function toggle() {
    try { await api.setMemoryEnabled(disabled); setDisabled(!disabled); } catch (e) { setError(e.message); }
  }
  async function clear() {
    if (!window.confirm("Delete all saved memories?")) return;
    try { await api.clearMemories(); setItems([]); } catch (e) { setError(e.message); }
  }
  return <section className="mx-auto max-w-3xl space-y-5 p-4" aria-labelledby="memory-title">
    <header><h1 id="memory-title" className="text-xl font-semibold">Long-term memory</h1><p className="mt-1 text-sm text-hud-muted">JARVIS only stores facts you explicitly save here. Document content is never added automatically.</p></header>
    <label className="flex items-center gap-2"><input type="checkbox" checked={!disabled} onChange={toggle} /> Use saved memories in future chats</label>
    <form onSubmit={add} className="flex flex-wrap gap-2"><label className="sr-only" htmlFor="memory-draft">Memory to save</label><input id="memory-draft" className="min-w-0 flex-1 rounded border border-hud-border bg-hud-panel px-3 py-2" value={draft} onChange={(e) => setDraft(e.target.value)} maxLength={1000} placeholder="A preference or fact to remember" /><button className={btnPrimary} disabled={!draft.trim()}>Save memory</button></form>
    {error && <p role="alert">{error}</p>}
    <ul className="divide-y divide-hud-secondary rounded border border-hud-secondary">{items.map((item) => <li key={item.id} className="flex items-center justify-between gap-3 p-3"><span className="break-words">{item.content}</span><span className="flex gap-2"><button className={btnSecondary} onClick={() => edit(item)}>Edit</button><button className={btnSecondary} onClick={() => remove(item)}>Delete</button></span></li>)}</ul>
    <button className={btnSecondary} onClick={clear} disabled={!items.length}>Clear all memories</button>
  </section>;
}
