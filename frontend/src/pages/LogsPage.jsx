import { useCallback, useEffect, useState } from "react";
import { useServices } from "../context/ServicesContext.jsx";
import { usePageTitle } from "../hooks/usePageTitle.js";

export default function LogsPage() {
  usePageTitle("Logs");
  const { api } = useServices();
  const [level, setLevel] = useState("ALL");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const refresh = useCallback(async () => {
    try { setData(await api.systemLogs({ limit: 100, level })); setError(""); }
    catch (cause) { setError(cause.message); }
  }, [api, level]);
  useEffect(() => {
    refresh();
    const timer = window.setInterval(refresh, 10000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  return <section className="mx-auto max-w-6xl space-y-4 p-4 sm:p-6" aria-labelledby="logs-title">
    <header className="flex flex-wrap items-end justify-between gap-3"><div><h1 id="logs-title" className="text-2xl font-semibold">Application logs</h1><p className="mt-1 text-sm text-hud-muted">Recent redacted local server events. Refreshes every ten seconds.</p></div><label className="text-sm">Level <select className="ml-2 rounded border border-hud-border bg-hud-panel px-2 py-1" value={level} onChange={(event) => setLevel(event.target.value)}>{["ALL", "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"].map((item) => <option key={item}>{item}</option>)}</select></label></header>
    {error && <p role="alert">{error} <button className="underline" onClick={refresh}>Retry</button></p>}
    {!error && !data && <p className="text-sm text-hud-muted">Loading local logs…</p>}
    {data && !data.enabled && <p className="rounded border border-hud-secondary p-4 text-sm text-hud-muted">File logging is disabled or no log has been written in this run.</p>}
    {data?.enabled && data.entries.length === 0 && <p className="rounded border border-hud-secondary p-4 text-sm text-hud-muted">No entries match this filter.</p>}
    {data?.entries.length > 0 && <ol className="divide-y divide-hud-secondary rounded-xl border border-hud-secondary bg-hud-panel">{data.entries.slice().reverse().map((entry, index) => <li key={`${entry.time}-${entry.request_id}-${index}`} className="grid gap-1 p-3 sm:grid-cols-[12rem_5rem_1fr]"><time className="font-mono text-xs text-hud-muted" dateTime={entry.time}>{new Date(entry.time).toLocaleString()}</time><span className={entry.level === "ERROR" || entry.level === "CRITICAL" ? "text-hud-danger" : entry.level === "WARNING" ? "text-yellow-300" : "text-hud-accent"}>{entry.level}</span><div className="min-w-0"><p className="break-words text-sm">{entry.message}</p><p className="mt-1 font-mono text-xs text-hud-muted">{entry.logger} · request {entry.request_id}</p></div></li>)}</ol>}
  </section>;
}
