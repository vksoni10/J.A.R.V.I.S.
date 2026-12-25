import { useState } from "react";

export default function ImageQuestion({ api }) {
  const [image, setImage] = useState(null);
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event) {
    event.preventDefault();
    if (!image || !question.trim()) return;
    setBusy(true); setError(""); setAnswer("");
    try { const result = await api.askImage(image, question.trim()); setAnswer(`${result.answer} (${result.mode})`); }
    catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  return <details className="border-t border-hud-secondary px-4 py-2">
    <summary className="cursor-pointer text-sm text-hud-accent">Ask about an image (local)</summary>
    <form className="mt-2 flex flex-wrap items-end gap-2" onSubmit={submit}>
      <label className="text-xs">Image<input className="mt-1 block max-w-56 text-xs" type="file" accept="image/png,image/jpeg,image/webp,image/gif" onChange={(event) => setImage(event.target.files?.[0] ?? null)} /></label>
      <label className="min-w-48 flex-1 text-xs">Question<input className="mt-1 w-full rounded border border-hud-border bg-hud-panel px-2 py-1 text-sm" maxLength={1000} value={question} onChange={(event) => setQuestion(event.target.value)} /></label>
      <button disabled={busy || !image || !question.trim()} className="rounded border border-hud-border px-3 py-1 text-sm disabled:opacity-50">{busy ? "Analyzing…" : "Ask"}</button>
    </form>
    {error && <p role="alert" className="mt-2 text-sm text-hud-danger">{error}</p>}
    {answer && <p className="mt-2 whitespace-pre-wrap text-sm" role="status">{answer}</p>}
  </details>;
}
