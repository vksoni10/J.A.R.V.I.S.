import { useMemo } from "react";
import { Gauge, Panel, formatBytes } from "../components/common/SystemWidgets.jsx";
import { useSystemOverview } from "../hooks/useSystemOverview.js";
import { usePageTitle } from "../hooks/usePageTitle.js";

function LatencyChart({ traces }) {
  const points = useMemo(() => traces.slice().reverse().filter((item) => Number.isFinite(item.latency_ms)), [traces]);
  if (!points.length) return <p className="text-sm text-hud-muted">Latency appears after an assistant response completes.</p>;
  const max = Math.max(1, ...points.map((item) => item.latency_ms));
  const coordinates = points.map((item, index) => `${points.length === 1 ? 300 : 16 + index * 568 / (points.length - 1)},${184 - item.latency_ms / max * 160}`).join(" ");
  return <>
    <svg className="h-52 w-full" viewBox="0 0 600 200" role="img" aria-label="Recent answer latency in milliseconds">
      <line x1="16" x2="584" y1="184" y2="184" stroke="currentColor" opacity=".4" />
      <polyline points={coordinates} fill="none" stroke="var(--color-hud-accent)" strokeWidth="3" />
      {points.map((item, index) => <circle key={item.id} cx={points.length === 1 ? 300 : 16 + index * 568 / (points.length - 1)} cy={184 - item.latency_ms / max * 160} r="4" fill="var(--color-hud-primary)" />)}
    </svg>
    <ul className="sr-only">{points.map((item) => <li key={item.id}>{new Date(item.created_at).toLocaleString()}: {item.latency_ms.toFixed(0)} milliseconds</li>)}</ul>
  </>;
}

export default function SystemMonitorPage() {
  usePageTitle("System monitor");
  const { data, error, refresh } = useSystemOverview();
  const metrics = data?.metrics;
  return <section className="mx-auto max-w-6xl space-y-5 p-4 sm:p-6" aria-labelledby="monitor-title">
    <header><h1 id="monitor-title" className="text-2xl font-semibold">System monitor</h1><p className="mt-1 text-sm text-hud-muted">Host resource gauges and response timing, refreshed every five seconds.</p></header>
    {error && <p role="alert">{error} <button className="underline" onClick={refresh}>Retry</button></p>}
    {metrics ? <div className="grid gap-4 sm:grid-cols-3"><Panel title="Processor"><Gauge label="CPU load" value={metrics.cpu_percent} detail="Current host utilization" /></Panel><Panel title="Memory"><Gauge label="RAM used" value={metrics.memory_percent} detail={`${formatBytes(metrics.memory_used_bytes)} / ${formatBytes(metrics.memory_total_bytes)}`} /></Panel><Panel title="Storage"><Gauge label="Disk used" value={metrics.disk_percent} detail={`${formatBytes(metrics.disk_used_bytes)} / ${formatBytes(metrics.disk_total_bytes)}`} /></Panel></div> : data && <p className="rounded-lg border border-hud-secondary p-4 text-sm text-hud-muted">Host gauges and process-wide model timings are limited to the local administrator. This account can still view its own response latency below.</p>}
    <div className="grid gap-4 lg:grid-cols-[1.3fr_1fr]"><Panel title="Recent answer latency"><LatencyChart traces={data?.traces || []} /></Panel><Panel title="Model timing summary">
      {Object.keys(data?.model_stats || {}).length ? <dl className="space-y-3 text-sm">{Object.entries(data.model_stats).map(([name, stats]) => <div key={name} className="rounded border border-hud-secondary p-3"><dt className="font-mono text-hud-accent">{name}</dt><dd className="mt-1">{stats.requests} measured request(s)</dd><dd>Median first token: {stats.median_first_token_ms ?? "—"} ms</dd><dd>Median full reply: {stats.median_total_ms} ms</dd><dd>Median generation: {stats.median_tokens_per_second} tokens/s</dd></div>)}</dl> : <p className="text-sm text-hud-muted">No model timings in this server session yet.</p>}
    </Panel></div>
  </section>;
}
