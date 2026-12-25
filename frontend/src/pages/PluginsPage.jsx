import { useCallback, useEffect, useState } from "react";
import { useAuth } from "../context/AuthContext.jsx";
import { useServices } from "../context/ServicesContext.jsx";
import { usePageTitle } from "../hooks/usePageTitle.js";
import { btnPrimary, btnSecondary } from "../styles/classes.js";

function PluginToolRunner({ api, plugin, tool, onMessage }) {
  const [argumentsText, setArgumentsText] = useState("{}");
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState(null);
  async function run() {
    setBusy(true);
    try {
      if (!pending) {
        let arguments_;
        try { arguments_ = JSON.parse(argumentsText); }
        catch { onMessage("Arguments must be valid JSON.", true); return; }
        if (!arguments_ || Array.isArray(arguments_) || typeof arguments_ !== "object") {
          onMessage("Arguments must be a JSON object.", true); return;
        }
        const approval = await api.executePlugin(plugin, tool.name, { arguments: arguments_ });
        if (approval.status !== "approval_required") throw new Error("JARVIS did not create an approval request.");
        setPending({ id: approval.approval_id, arguments: arguments_ });
        onMessage(`Review the exact tool and JSON arguments above, then explicitly approve request ${approval.approval_id}.`, false);
        return;
      }
      const decision = await api.decideApproval(pending.id, "approved");
      if (decision.status !== "approved") throw new Error("Approval was not recorded.");
      const result = await api.executePlugin(plugin, tool.name, { arguments: pending.arguments, approval_id: pending.id });
      onMessage(JSON.stringify(result.result ?? result, null, 2), false);
      setPending(null);
    } catch (error) { onMessage(error.message, true); }
    finally { setBusy(false); }
  }
  async function reject() {
    setBusy(true);
    try { await api.decideApproval(pending.id, "rejected"); setPending(null); onMessage("Plugin action rejected.", false); }
    catch (error) { onMessage(error.message, true); }
    finally { setBusy(false); }
  }
  return <div className="mt-3 space-y-2 rounded border border-hud-border p-3">
    <p className="text-sm font-medium">{tool.name} <span className="text-xs text-hud-muted">requires {tool.permission}</span></p>
    <p className="text-xs text-hud-muted">{tool.description}</p>
    <label className="block text-xs">JSON arguments<textarea disabled={!!pending} className="mt-1 block min-h-16 w-full rounded border border-hud-border bg-hud-bg p-2 font-mono disabled:opacity-60" value={argumentsText} onChange={(event) => setArgumentsText(event.target.value)} /></label>
    <div className="flex gap-2"><button type="button" className={btnSecondary} disabled={busy} onClick={run}>{busy ? "Working…" : pending ? "Approve and execute" : "Request approval"}</button>{pending && <button type="button" className={btnSecondary} disabled={busy} onClick={reject}>Reject</button>}</div>
  </div>;
}

export default function PluginsPage() {
  usePageTitle("Plugins");
  const { api } = useServices();
  const { user } = useAuth();
  const [data, setData] = useState(null);
  const [grants, setGrants] = useState({});
  const [tools, setTools] = useState({});
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const refresh = useCallback(async () => {
    try { setData(await api.listPlugins()); setError(""); }
    catch (cause) { setError(cause.message); }
  }, [api]);
  useEffect(() => { refresh(); }, [refresh]);

  async function review(plugin, enabled) {
    setBusy(true); setError(""); setMessage("");
    try {
      await api.reviewPlugin(plugin.name, { enabled, permissions: grants[plugin.name] ?? plugin.reviewed_permissions ?? [] });
      await refresh();
      if (enabled) setTools((current) => ({ ...current, [plugin.name]: plugin.tools }));
      else setTools((current) => ({ ...current, [plugin.name]: [] }));
      setMessage(`${plugin.name} review saved.`);
    } catch (cause) { setError(cause.message); }
    finally { setBusy(false); }
  }
  async function loadTools(plugin) {
    try {
      const loaded = await api.pluginTools(plugin.name);
      setTools((current) => ({ ...current, [plugin.name]: loaded }));
    }
    catch (cause) { setError(cause.message); }
  }
  function setMessageFromTool(text, failed) { if (failed) setError(text); else setMessage(text); }

  return <section className="mx-auto max-w-4xl space-y-5 overflow-y-auto p-4 sm:p-6" aria-labelledby="plugins-title">
    <header><h1 id="plugins-title" className="text-2xl font-semibold">Local plugins</h1><p className="mt-1 text-sm text-hud-muted">Plugins run as separate local MCP processes. JARVIS checks their manifest, checksum and granted permissions, then requires an exact-action approval for every tool call. This is permission mediation, not an operating-system sandbox: install only plugins you trust.</p></header>
    {!data?.enabled_by_config && <p className="rounded border border-yellow-500 p-3 text-sm" role="status">Plugin support is disabled. Review the risk, then set ENABLE_PLUGINS=true in backend/.env and restart JARVIS.</p>}
    {message && <p className="text-sm text-hud-success" role="status">{message}</p>}{error && <p className="text-sm text-hud-danger" role="alert">{error}</p>}
    {data?.plugins?.length ? data.plugins.map((plugin) => <article key={plugin.name} className="space-y-3 rounded-xl border border-hud-secondary bg-hud-panel p-4">
      <header className="flex flex-wrap items-start justify-between gap-3"><div><h2 className="font-semibold">{plugin.name} <span className="font-mono text-xs text-hud-muted">v{plugin.version ?? "?"}</span></h2><p className="text-sm text-hud-muted">{plugin.description}</p></div><span className="text-xs">{plugin.error ? "Invalid" : plugin.enabled ? "Enabled" : plugin.review_required ? "Review required" : "Disabled"}</span></header>
      {plugin.error ? <p className="text-sm text-hud-danger">{plugin.error}</p> : <>
        <fieldset className="space-y-1"><legend className="text-sm font-medium">Requested permissions</legend>{plugin.requested_permissions.map((permission) => <label key={permission} className="flex items-center gap-2 text-sm"><input type="checkbox" checked={(grants[plugin.name] ?? plugin.reviewed_permissions ?? []).includes(permission)} onChange={(event) => setGrants((current) => { const old = current[plugin.name] ?? plugin.reviewed_permissions ?? []; return { ...current, [plugin.name]: event.target.checked ? [...old, permission] : old.filter((item) => item !== permission) }; })} />{permission}</label>)}</fieldset>
        <div className="flex flex-wrap gap-2"><button className={btnPrimary} disabled={busy || !data?.enabled_by_config || !user || user.role !== "admin"} onClick={() => review(plugin, true)}>Review and enable</button>{plugin.enabled && <button className={btnSecondary} disabled={busy} onClick={() => review(plugin, false)}>Disable</button>}{plugin.enabled && <button className={btnSecondary} onClick={() => loadTools(plugin)}>Refresh tools</button>}</div>
        {plugin.enabled && (tools[plugin.name] ?? []).map((tool) => <PluginToolRunner key={tool.name} api={api} plugin={plugin.name} tool={tool} onMessage={setMessageFromTool} />)}
      </>}
    </article>) : !error && <p className="rounded border border-hud-secondary p-4 text-sm text-hud-muted">No valid local plugins found. Place each reviewed plugin in its own folder under backend/plugins.</p>}
  </section>;
}
