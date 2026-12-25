import { useCallback, useEffect, useState } from "react";
import { useServices } from "../context/ServicesContext.jsx";
import { usePageTitle } from "../hooks/usePageTitle.js";
import { btnPrimary, btnSecondary } from "../styles/classes.js";

export default function GraphPage() {
  usePageTitle("Knowledge graph");
  const { api } = useServices();
  const [graph, setGraph] = useState({ entities: [], relations: [], analysis: {} });
  const [watchData, setWatchData] = useState({ enabled: false, approved_roots: [], folders: [] });
  const [mode, setMode] = useState("overview");
  const [folder, setFolder] = useState("");
  const [keepId, setKeepId] = useState("");
  const [mergeId, setMergeId] = useState("");
  const [editingId, setEditingId] = useState(null);
  const [editName, setEditName] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const refresh = useCallback(async () => {
    try {
      const [graphData, watches] = await Promise.all([api.graphData({ mode }), api.listWatchFolders()]);
      setGraph(graphData); setWatchData(watches); setError("");
    } catch (cause) { setError(cause.message); }
  }, [api, mode]);
  useEffect(() => { refresh(); }, [refresh]);

  async function buildGraph() {
    setBusy(true); setError(""); setMessage("");
    try {
      const result = await api.indexGraph();
      setMessage(`Graph updated for ${result.indexed.length} document(s).${result.errors.length ? ` ${result.errors.length} document(s) need attention.` : ""}`);
      if (result.errors.length) setError(result.errors.map((item) => `${item.document_id}: ${item.error}`).join("; "));
      await refresh();
    } catch (cause) { setError(cause.message); }
    finally { setBusy(false); }
  }
  async function addFolder(event) {
    event.preventDefault(); setBusy(true); setError(""); setMessage("");
    try { await api.addWatchFolder(folder); setFolder(""); setMessage("Folder watching enabled for the approved path."); await refresh(); }
    catch (cause) { setError(cause.message); }
    finally { setBusy(false); }
  }
  async function mergeEntities(event) {
    event.preventDefault(); setBusy(true); setError("");
    try { await api.mergeGraphEntities(Number(keepId), Number(mergeId)); setMessage("Entities merged."); await refresh(); }
    catch (cause) { setError(cause.message); }
    finally { setBusy(false); }
  }
  async function saveEntity(event) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      await api.updateGraphEntity(editingId, { name: editName, description: editDescription });
      setEditingId(null); setMessage("Entity updated."); await refresh();
    } catch (cause) { setError(cause.message); }
    finally { setBusy(false); }
  }

  return <section className="mx-auto max-w-5xl space-y-6 overflow-y-auto p-4 sm:p-6" aria-labelledby="graph-title">
    <header><h1 id="graph-title" className="text-2xl font-semibold">Knowledge graph and watched folders</h1><p className="mt-1 text-sm text-hud-muted">Build document-grounded entities and relations, then inspect the connected knowledge.</p></header>
    {message && <p role="status" className="text-hud-success">{message}</p>}{error && <p role="alert" className="text-hud-danger">{error}</p>}

    <section className="space-y-4 rounded-xl border border-hud-secondary bg-hud-panel p-4" aria-labelledby="graph-data-title">
      <div className="flex flex-wrap items-center justify-between gap-3"><div><h2 id="graph-data-title" className="font-semibold">Graph data</h2><p className="text-sm text-hud-muted">Entity extraction uses the configured local Ollama model. Document evidence is removed when its source is deleted.</p></div><button type="button" className={btnPrimary} disabled={busy} onClick={buildGraph}>Build or refresh graph</button></div>
      <div className="flex flex-wrap items-end gap-3"><label className="text-sm">Graph analysis<select className="mt-1 block rounded border border-hud-border bg-hud-bg px-3 py-2" value={mode} onChange={(event) => setMode(event.target.value)}><option value="overview">Overview</option><option value="components">Connected components</option><option value="pagerank">PageRank</option><option value="communities">Communities</option></select></label><pre className="max-w-full overflow-x-auto rounded bg-hud-bg p-3 text-xs" aria-label="Graph analysis result">{JSON.stringify(graph.analysis, null, 2)}</pre></div>
      <p className="text-sm">{graph.entities.length} entities · {graph.relations.length} relations · {graph.entities.filter((item) => item.review).length} need review</p>
      {graph.entities.length > 0 && <><ul className="divide-y divide-hud-secondary">{graph.entities.map((entity) => <li key={entity.id} className="flex flex-wrap items-start justify-between gap-3 py-3"><div className="min-w-0 flex-1"><p className="font-medium">{entity.name} <span className="text-xs text-hud-muted">#{entity.id} · confidence {entity.confidence.toFixed(2)} · {entity.sources} source(s)</span></p><p className="text-sm text-hud-muted">{entity.description || "No description"}</p>{entity.review && <span className="text-xs text-hud-warning">Low confidence: review this entity.</span>}{entity.evidence?.map((source) => <p key={`${source.document}-${source.chunk}`} className="mt-1 text-xs text-hud-muted">{source.document}: {source.chunk}</p>)}{editingId === entity.id && <form onSubmit={saveEntity} className="mt-2 space-y-2"><label className="block text-sm">Entity name<input className="mt-1 block w-full rounded border border-hud-border bg-hud-bg px-2 py-2" value={editName} onChange={(event) => setEditName(event.target.value)} required maxLength={200} /></label><label className="block text-sm">Description<textarea className="mt-1 block w-full rounded border border-hud-border bg-hud-bg px-2 py-2" value={editDescription} onChange={(event) => setEditDescription(event.target.value)} maxLength={2000} /></label><button className={btnPrimary} disabled={busy}>Save entity</button></form>}</div><div className="flex gap-2"><button type="button" className={btnSecondary} onClick={() => { setEditingId(editingId === entity.id ? null : entity.id); setEditName(entity.name); setEditDescription(entity.description); }}>Rename</button><button type="button" className={btnSecondary} onClick={async () => { await api.deleteGraphEntity(entity.id); await refresh(); }}>Delete</button></div></li>)}</ul>
        <form onSubmit={mergeEntities} className="grid gap-2 sm:grid-cols-[1fr_1fr_auto]"><label className="text-sm">Keep entity ID<input type="number" min="1" className="mt-1 block w-full rounded border border-hud-border bg-hud-bg px-2 py-2" value={keepId} onChange={(event) => setKeepId(event.target.value)} required /></label><label className="text-sm">Merge entity ID<input type="number" min="1" className="mt-1 block w-full rounded border border-hud-border bg-hud-bg px-2 py-2" value={mergeId} onChange={(event) => setMergeId(event.target.value)} required /></label><button className={btnSecondary} disabled={busy}>Merge entities</button></form></>}
      {graph.relations.length > 0 && <div><h3 className="font-medium">Relations and source excerpts</h3><ul className="mt-2 space-y-2">{graph.relations.map((relation) => <li key={relation.id} className="rounded border border-hud-secondary p-2 text-sm"><span>{graph.entities.find((item) => item.id === relation.source)?.name ?? "Entity"} —{relation.relation}→ {graph.entities.find((item) => item.id === relation.target)?.name ?? "Entity"}</span><p className="mt-1 text-xs text-hud-muted">{relation.source_chunk}</p></li>)}</ul></div>}
    </section>

    <section className="space-y-4 rounded-xl border border-hud-secondary bg-hud-panel p-4" aria-labelledby="watch-folders-title">
      <h2 id="watch-folders-title" className="font-semibold">Watch folders</h2>
      {!watchData.enabled && <p className="text-sm text-hud-muted">Watching is disabled. It is off by default; enable `ENABLE_WATCH_FOLDERS=true` in the local backend settings to opt in.</p>}
      <div><h3 className="text-sm font-medium">Administrator-approved roots</h3>{watchData.approved_roots.length ? <ul className="mt-1 list-inside list-disc text-xs text-hud-muted">{watchData.approved_roots.map((root) => <li key={root}>{root}</li>)}</ul> : <p className="mt-1 text-xs text-hud-muted">None configured. Set `ALLOWED_DIRECTORIES` before adding a watch.</p>}</div>
      <form onSubmit={addFolder} className="flex flex-wrap gap-2"><label className="sr-only" htmlFor="watch-folder-path">Approved folder path</label><input id="watch-folder-path" className="min-w-64 flex-1 rounded border border-hud-border bg-hud-bg px-3 py-2" placeholder="Path inside an approved root" value={folder} onChange={(event) => setFolder(event.target.value)} required disabled={!watchData.enabled || watchData.approved_roots.length === 0} /><button className={btnPrimary} disabled={busy || !watchData.enabled || watchData.approved_roots.length === 0}>Watch folder</button></form>
      {watchData.folders.map((item) => <article key={item.id} className="rounded border border-hud-secondary p-3"><div className="flex flex-wrap items-center justify-between gap-2"><h3 className="font-medium">{item.path}</h3><div className="flex gap-2"><button type="button" className={btnSecondary} onClick={async () => { const result = await api.retryWatchFolder(item.id); setMessage(`Queued ${result.queued} failed file(s) for retry.`); await refresh(); }}>Retry failed files</button><button type="button" className={btnSecondary} onClick={async () => { await api.deleteWatchFolder(item.id); await refresh(); }}>Stop watching</button></div></div>{item.files.length ? <ul className="mt-2 divide-y divide-hud-secondary">{item.files.map((file) => <li key={file.path} className="py-2 text-sm">{file.path} · {file.status}{file.attempts ? ` · attempts ${file.attempts}` : ""}{file.error && <p className="text-xs text-hud-danger">{file.error}</p>}</li>)}</ul> : <p className="mt-2 text-xs text-hud-muted">No supported files have been indexed yet.</p>}</article>)}
    </section>
  </section>;
}
