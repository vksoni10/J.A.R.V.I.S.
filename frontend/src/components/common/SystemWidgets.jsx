export function Panel({ title, children, className = "" }) {
  return (
    <section className={`rounded-xl border border-hud-secondary bg-hud-panel/90 p-4 ${className}`}>
      <h2 className="mb-3 text-sm font-semibold uppercase tracking-wider text-hud-muted">{title}</h2>
      {children}
    </section>
  );
}

export function Gauge({ label, value, detail }) {
  const amount = Math.max(0, Math.min(100, Number(value) || 0));
  return (
    <div className="flex items-center gap-3">
      <div
        className="hud-gauge grid size-20 shrink-0 place-items-center rounded-full"
        style={{ "--gauge-value": `${amount}%` }}
        role="img"
        aria-label={`${label}: ${amount.toFixed(0)} percent`}
      >
        <span className="grid size-14 place-items-center rounded-full bg-hud-panel font-mono text-lg">
          {amount.toFixed(0)}%
        </span>
      </div>
      <div><p className="font-medium">{label}</p><p className="text-xs text-hud-muted">{detail}</p></div>
    </div>
  );
}

export function formatBytes(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) return "Unknown";
  const units = ["B", "KB", "GB", "TB"];
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < units.length - 1) { value /= 1024; unit += 1; }
  return `${value.toFixed(unit === 0 ? 0 : 1)} ${units[unit]}`;
}

export function Status({ value }) {
  const good = value === "online" || value === "ready";
  return <span className={`rounded-full border px-2 py-1 text-xs ${good ? "border-hud-success text-hud-success" : "border-hud-danger text-hud-danger"}`}>{value}</span>;
}

export function ActivityList({ traces = [] }) {
  if (!traces.length) return <p className="text-sm text-hud-muted">No assistant activity recorded yet.</p>;
  return (
    <ol className="space-y-3">
      {traces.slice(0, 8).map((trace) => (
        <li key={trace.id} className="border-l border-hud-border pl-3">
          <p className="text-sm">{trace.agents?.length ? trace.agents.join(" → ") : "Chat response"}</p>
          <p className="text-xs text-hud-muted">
            {new Date(trace.created_at).toLocaleString()} · {trace.model || "local model"}
            {Number.isFinite(trace.latency_ms) ? ` · ${(trace.latency_ms / 1000).toFixed(1)} s` : ""}
            {trace.tools?.length ? ` · ${trace.tools.length} tool${trace.tools.length === 1 ? "" : "s"}` : ""}
          </p>
        </li>
      ))}
    </ol>
  );
}
