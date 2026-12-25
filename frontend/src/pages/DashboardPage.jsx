import { Link } from "react-router-dom";
import { ActivityList, Gauge, Panel, Status, formatBytes } from "../components/common/SystemWidgets.jsx";
import { useAuth } from "../context/AuthContext.jsx";
import { useSystemOverview } from "../hooks/useSystemOverview.js";
import { usePageTitle } from "../hooks/usePageTitle.js";
import SuggestionInbox from "../components/common/SuggestionInbox.jsx";

export default function DashboardPage() {
  usePageTitle("Dashboard");
  const { user } = useAuth();
  const { data, error, refresh } = useSystemOverview();
  if (error) return <section className="mx-auto max-w-6xl space-y-4 p-5" aria-labelledby="dashboard-title"><h1 id="dashboard-title" className="text-2xl font-semibold">JARVIS system dashboard</h1><p role="alert">{error}</p><button className="rounded border border-hud-border px-3 py-2" onClick={refresh}>Retry</button></section>;
  const metrics = data?.metrics;
  return (
    <section className="mx-auto max-w-6xl space-y-5 p-4 sm:p-6" aria-labelledby="dashboard-title">
      <header className="hud-header flex flex-wrap items-end justify-between gap-3 rounded-xl border border-hud-secondary p-5">
        <div><p className="font-mono text-xs uppercase tracking-[0.3em] text-hud-accent">Local assistant · system overview</p><h1 id="dashboard-title" className="mt-2 text-2xl font-semibold sm:text-3xl">Welcome, {user?.username}</h1><p className="mt-1 text-sm text-hud-muted">Live status from the running JARVIS services.</p></div>
        <p className="font-mono text-sm text-hud-muted">Uptime {data ? `${Math.floor(data.uptime_seconds / 3600)}h ${Math.floor(data.uptime_seconds % 3600 / 60)}m` : "…"}</p>
      </header>
      {metrics ? <div className="grid gap-4 sm:grid-cols-3">
        <Panel title="Processor"><Gauge label="CPU load" value={metrics?.cpu_percent} detail="Current host utilization" /></Panel>
        <Panel title="Memory"><Gauge label="RAM used" value={metrics?.memory_percent} detail={metrics ? `${formatBytes(metrics.memory_used_bytes)} / ${formatBytes(metrics.memory_total_bytes)}` : "Reading system state"} /></Panel>
        <Panel title="Storage"><Gauge label="Disk used" value={metrics?.disk_percent} detail={metrics ? `${formatBytes(metrics.disk_used_bytes)} / ${formatBytes(metrics.disk_total_bytes)}` : "Reading system state"} /></Panel>
      </div> : <p className="rounded-lg border border-hud-secondary p-4 text-sm text-hud-muted">Host resource gauges are available to the local administrator. Your personal assistant activity remains visible below.</p>}
      {data?.resource_warning && <p className="rounded-lg border border-yellow-400 px-4 py-3 text-sm text-yellow-200" role="status">System memory is above the configured {data.resource_warning_threshold_percent}% warning threshold. Heavy model loads may be refused.</p>}
      <SuggestionInbox />
      <div className="grid gap-4 lg:grid-cols-[1fr_1.4fr]">
        <Panel title="Service status">
          {!data ? <p className="text-sm text-hud-muted">Reading live services…</p> : data.health ? <dl className="space-y-3 text-sm"><div className="flex justify-between gap-3"><dt>Database</dt><dd><Status value={data.health.database} /></dd></div><div className="flex justify-between gap-3"><dt>Local model service</dt><dd><Status value={data.health.model_service} /></dd></div><div className="flex justify-between gap-3"><dt>Selected model</dt><dd className="font-mono text-hud-accent">{data.health.model}</dd></div><div className="flex justify-between gap-3"><dt>Model installed</dt><dd>{data.health.model_installed ? "Yes" : "No"}</dd></div></dl> : <p className="text-sm text-hud-muted">System service details are limited to the local administrator.</p>}
          <div className="mt-4 flex flex-wrap gap-2"><Link className="rounded border border-hud-border px-3 py-2 text-sm" to="/system">System monitor</Link><Link className="rounded border border-hud-border px-3 py-2 text-sm" to="/chat">Open chat</Link></div>
        </Panel>
        <Panel title="Recent agent activity"><ActivityList traces={data?.traces} /></Panel>
      </div>
    </section>
  );
}
