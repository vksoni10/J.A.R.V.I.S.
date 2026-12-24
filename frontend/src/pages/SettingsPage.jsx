import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import { useServices } from "../context/ServicesContext.jsx";
import { usePageTitle } from "../hooks/usePageTitle.js";
import { btnPrimary } from "../styles/classes.js";

export default function SettingsPage() {
  usePageTitle("Settings");
  const { api } = useServices();
  const { user } = useAuth();
  const [models, setModels] = useState(null);
  const [memoryEnabled, setMemoryEnabled] = useState(true);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const refresh = useCallback(async () => {
    try {
      const [modelData, memory] = await Promise.all([api.listModels(), api.getMemoryEnabled()]);
      setModels(modelData);
      setMemoryEnabled(memory.enabled);
      setError("");
    } catch (cause) { setError(cause.message); }
  }, [api]);
  useEffect(() => { refresh(); }, [refresh]);

  async function chooseModel(event) {
    const chosen = event.target.value;
    try { setModels(await api.setCurrentModel(chosen)); setSaved(true); setError(""); }
    catch (cause) { setError(cause.message); }
  }
  async function toggleMemory(event) {
    const enabled = event.target.checked;
    try { await api.setMemoryEnabled(enabled); setMemoryEnabled(enabled); setSaved(true); setError(""); }
    catch (cause) { setError(cause.message); }
  }

  return <section className="mx-auto max-w-3xl space-y-5 p-4 sm:p-6" aria-labelledby="settings-title">
    <header><h1 id="settings-title" className="text-2xl font-semibold">Settings</h1><p className="mt-1 text-sm text-hud-muted">Local model, memory and display preferences.</p></header>
    {error && <p role="alert">{error}</p>}{saved && <p role="status" className="text-hud-success">Setting saved locally.</p>}
    <section className="space-y-4 rounded-xl border border-hud-secondary bg-hud-panel p-4" aria-labelledby="model-title">
      <div><h2 id="model-title" className="font-semibold">Local model</h2><p className="mt-1 text-sm text-hud-muted">The selected Ollama model runs on this computer.</p></div>
      {!models ? <p className="text-sm text-hud-muted">Loading installed models…</p> : <>
        <label htmlFor="current-model" className="block text-sm">Active model</label>
        <select id="current-model" value={models.current} onChange={chooseModel} disabled={user?.role !== "admin" || !models.available || models.models.length === 0} className="w-full rounded border border-hud-border bg-hud-bg px-3 py-2">
          {!models.models.some((item) => item.name === models.current) && <option value={models.current}>{models.current} (not installed)</option>}
          {models.models.map((item) => <option key={item.name} value={item.name}>{item.name} · {item.size_mb} MB</option>)}
        </select>
        {user?.role !== "admin" && <p className="text-xs text-hud-muted">Only the local administrator can change the model.</p>}
        {!models.available && <p className="text-xs text-hud-danger">Ollama is offline. Start the local service to manage models.</p>}
      </>}
    </section>
    <section className="space-y-3 rounded-xl border border-hud-secondary bg-hud-panel p-4" aria-labelledby="memory-settings-title">
      <div><h2 id="memory-settings-title" className="font-semibold">Long-term memory</h2><p className="mt-1 text-sm text-hud-muted">Controls whether your approved memories are included in chat context.</p></div>
      <label className="flex items-center gap-3"><input type="checkbox" checked={memoryEnabled} onChange={toggleMemory} />Use my saved memories in replies</label>
      <Link to="/memory" className="text-sm text-hud-accent underline">Review saved memories</Link>
    </section>
    <section className="rounded-xl border border-hud-secondary bg-hud-panel p-4"><h2 className="font-semibold">Display and accessibility</h2><p className="mt-1 text-sm text-hud-muted">Motion, contrast and text-size settings are available in the header’s Display settings control.</p><Link to="/" className={`${btnPrimary} mt-3 inline-block`}>Return to dashboard</Link></section>
  </section>;
}
