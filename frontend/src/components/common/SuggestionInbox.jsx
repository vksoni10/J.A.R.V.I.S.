import { useCallback, useEffect, useState } from "react";
import { useServices } from "../../context/ServicesContext.jsx";

export default function SuggestionInbox() {
  const { api } = useServices();
  const [items, setItems] = useState([]);
  const [enabled, setEnabled] = useState(true);
  const [kinds, setKinds] = useState(["task_due", "daily_summary", "report_finished", "indexing_finished"]);
  const [error, setError] = useState("");
  const refresh = useCallback(async () => {
    try { setItems(await api.listSuggestions()); setError(""); }
    catch (e) { setError(e.message); }
  }, [api]);
  useEffect(() => {
    refresh();
    api.getSuggestionSettings().then((value) => { setEnabled(value.enabled); setKinds(value.kinds); }).catch((e) => setError(e.message));
  }, [api, refresh]);
  async function toggle() {
    try { const value = await api.setSuggestionSettings({ enabled: !enabled, kinds }); setEnabled(value.enabled); }
    catch (e) { setError(e.message); }
  }
  async function toggleKind(kind) {
    const next = kinds.includes(kind) ? kinds.filter((item) => item !== kind) : [...kinds, kind];
    try { const value = await api.setSuggestionSettings({ enabled, kinds: next }); setKinds(value.kinds); }
    catch (e) { setError(e.message); }
  }
  async function update(id, status) {
    try { await api.updateSuggestion(id, status); await refresh(); }
    catch (e) { setError(e.message); }
  }
  return <section className="rounded-xl border border-hud-secondary p-4" aria-labelledby="suggestions-title">
    <div className="flex flex-wrap items-center justify-between gap-2"><h2 id="suggestions-title" className="text-lg font-semibold">Suggestions</h2>
      <button type="button" onClick={toggle} className="rounded border border-hud-border px-3 py-1 text-sm">Suggestions {enabled ? "on" : "off"}</button></div>
    <fieldset className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-hud-muted"><legend className="sr-only">Suggestion types</legend>{[["task_due", "Task due"], ["daily_summary", "Daily summary"], ["report_finished", "Research complete"], ["indexing_finished", "Indexing complete"]].map(([kind, label]) => <label key={kind} className="flex items-center gap-1"><input type="checkbox" checked={kinds.includes(kind)} onChange={() => toggleKind(kind)} />{label}</label>)}</fieldset>
    {error && <p role="alert" className="mt-2 text-sm text-hud-danger">{error}</p>}
    {items.length === 0 ? <p className="mt-2 text-sm text-hud-muted">No suggestions right now.</p> : <ul className="mt-2 space-y-2">{items.map((item) => <li key={item.id} className="rounded border border-hud-border p-3">
      <div className="flex flex-wrap justify-between gap-2"><strong>{item.title}</strong><span className="text-xs text-hud-muted">{item.status}</span></div><p className="mt-1 text-sm">{item.body}</p>
      {item.status !== "dismissed" && item.status !== "acted" && <div className="mt-2 flex gap-2">{item.status === "new" && <button className="text-xs underline" onClick={() => update(item.id, "seen")}>Mark seen</button>}<button className="text-xs underline" onClick={() => update(item.id, "acted")}>Mark acted</button><button className="text-xs underline" onClick={() => update(item.id, "dismissed")}>Dismiss</button></div>}
    </li>)}</ul>}
  </section>;
}
