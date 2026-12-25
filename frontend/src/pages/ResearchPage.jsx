import { useState } from "react";
import ReactMarkdown from "react-markdown";
import { useServices } from "../context/ServicesContext.jsx";
import { usePageTitle } from "../hooks/usePageTitle.js";
import { btnPrimary } from "../styles/classes.js";

export default function ResearchPage() {
  usePageTitle("Research");
  const { api } = useServices();
  const [query, setQuery] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [news, setNews] = useState([]);
  async function submit(event) {
    event.preventDefault();
    setBusy(true); setError(""); setResult(null);
    try { setResult(await api.research(query)); } catch (reason) { setError(reason.message); }
    finally { setBusy(false); }
  }
  async function loadNews() {
    setBusy(true); setError("");
    try { setNews(await api.latestNews()); } catch (reason) { setError(reason.message); }
    finally { setBusy(false); }
  }
  return <section className="mx-auto max-w-4xl space-y-5 overflow-y-auto p-4" aria-labelledby="research-title">
    <header><h1 id="research-title" className="text-xl font-semibold">Web research</h1><p className="mt-1 text-sm text-hud-muted">Free public search; sources are fetched safely and synthesized by your local model.</p></header>
    <form onSubmit={submit} className="flex gap-2"><label className="sr-only" htmlFor="research-query">Research question</label><input id="research-query" className="min-w-0 flex-1 rounded border border-hud-border bg-hud-panel px-3 py-2" value={query} onChange={(e) => setQuery(e.target.value)} minLength={3} maxLength={500} required /><button className={btnPrimary} disabled={busy}>{busy ? "Researching…" : "Research"}</button></form>
    {error && <p role="alert">{error}</p>}
    <section aria-labelledby="news-title" className="space-y-3 rounded border border-hud-secondary bg-hud-panel p-4">
      <div className="flex items-center justify-between gap-3"><h2 id="news-title" className="font-semibold">Latest news</h2><button type="button" className={btnPrimary} disabled={busy} onClick={loadNews}>Refresh news</button></div>
      <ul className="space-y-3">{news.map((item) => <li key={item.url}><a className="text-hud-accent underline" href={item.url} target="_blank" rel="noreferrer noopener">{item.title}</a><p className="text-xs text-hud-muted">{item.source}{item.published_at ? ` · ${new Date(item.published_at).toLocaleString()}` : ""}</p>{item.summary && <p className="text-sm">{item.summary}</p>}</li>)}</ul>
    </section>
    {result && <article className="space-y-4 rounded border border-hud-secondary bg-hud-panel p-4"><div className="markdown"><ReactMarkdown>{result.report}</ReactMarkdown></div><h2 className="font-semibold">Sources</h2><ol className="list-inside list-decimal">{result.sources.map((source, index) => <li key={source.url}><a className="text-hud-accent underline" href={source.url} target="_blank" rel="noreferrer noopener">[{index + 1}] {source.title}</a></li>)}</ol><p className="text-xs text-hud-muted">Saved locally: {result.saved_to}</p></article>}
  </section>;
}
