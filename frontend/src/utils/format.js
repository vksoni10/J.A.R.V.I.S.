// Small text-formatting helpers.

export function formatRelativeTime(iso, now = new Date()) {
  const then = new Date(iso);
  if (Number.isNaN(then.getTime())) return "";
  const seconds = Math.round((now - then) / 1000);
  if (seconds < 45) return "just now";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  if (days === 1) return "yesterday";
  if (days < 7) return `${days} days ago`;
  return then.toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: then.getFullYear() === now.getFullYear() ? undefined : "numeric",
  });
}

export function formatStats(stats) {
  if (!stats) return "";
  const parts = [];
  if (stats.model) parts.push(stats.model);
  if (stats.tokens_per_second) parts.push(`${Number(stats.tokens_per_second).toFixed(1)} tokens/s`);
  if (stats.first_token_ms != null) parts.push(`first word ${Math.round(stats.first_token_ms)} ms`);
  return parts.join(" · ");
}

export function truncate(text, max) {
  return text.length <= max ? text : `${text.slice(0, Math.max(0, max - 1)).trimEnd()}…`;
}
