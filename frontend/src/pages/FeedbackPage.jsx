import { useCallback, useEffect, useState } from "react";
import { useServices } from "../context/ServicesContext.jsx";
import { usePageTitle } from "../hooks/usePageTitle.js";
import { btnSecondary } from "../styles/classes.js";

export default function FeedbackPage() {
  usePageTitle("Feedback analytics");
  const { api } = useServices();
  const [analytics, setAnalytics] = useState(null);
  const [error, setError] = useState("");
  const [exported, setExported] = useState(false);
  const refresh = useCallback(async () => {
    try { setAnalytics(await api.feedbackAnalytics()); setError(""); }
    catch (cause) { setError(cause.message); }
  }, [api]);
  useEffect(() => { refresh(); }, [refresh]);

  async function download() {
    try {
      const data = await api.exportFeedback();
      const blob = new Blob([JSON.stringify(data.records, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url; anchor.download = "jarvis-feedback.json"; anchor.click();
      URL.revokeObjectURL(url);
      setExported(true); setError("");
    } catch (cause) { setError(cause.message); }
  }

  return <section className="mx-auto max-w-3xl space-y-5 p-4 sm:p-6" aria-labelledby="feedback-title">
    <header><h1 id="feedback-title" className="text-2xl font-semibold">Feedback analytics</h1><p className="mt-1 text-sm text-hud-muted">Your ratings are stored locally and scoped to your account.</p></header>
    {error && <p role="alert">{error}</p>}
    {!analytics ? <p className="text-sm text-hud-muted">Loading feedback…</p> : <>
      <div className="grid gap-3 sm:grid-cols-3"><div className="rounded-lg border border-hud-secondary bg-hud-panel p-4"><p className="text-xs text-hud-muted">Total ratings</p><p className="mt-1 text-2xl font-semibold">{analytics.total}</p></div><div className="rounded-lg border border-hud-secondary bg-hud-panel p-4"><p className="text-xs text-hud-muted">Helpful</p><p className="mt-1 text-2xl font-semibold text-hud-success">{analytics.ratings.up}</p></div><div className="rounded-lg border border-hud-secondary bg-hud-panel p-4"><p className="text-xs text-hud-muted">Not helpful</p><p className="mt-1 text-2xl font-semibold text-hud-danger">{analytics.ratings.down}</p></div></div>
      <section className="rounded-lg border border-hud-secondary bg-hud-panel p-4"><h2 className="font-semibold">Ratings by model</h2>{analytics.by_model.length ? <ul className="mt-3 divide-y divide-hud-secondary">{analytics.by_model.map((item) => <li key={item.model} className="flex justify-between py-2 text-sm"><span>{item.model}</span><span>{item.count}</span></li>)}</ul> : <p className="mt-2 text-sm text-hud-muted">Rate a reply in Chat to start collecting feedback.</p>}</section>
      <button type="button" className={btnSecondary} onClick={download} disabled={analytics.total === 0}>Export my feedback dataset</button>
      {exported && <p role="status" className="text-sm text-hud-success">Feedback dataset downloaded to this device.</p>}
    </>}
  </section>;
}
