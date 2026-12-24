import { useCallback, useEffect, useRef, useState } from "react";
import { useServices } from "../context/ServicesContext.jsx";
import { usePageTitle } from "../hooks/usePageTitle.js";
import { btnPrimary, btnSecondary } from "../styles/classes.js";

const ACCEPTED = ".pdf,.docx,.txt,.md";

export default function DocumentsPage() {
  usePageTitle("Documents");
  const { api } = useServices();
  const [documents, setDocuments] = useState([]);
  const [busy, setBusy] = useState(false);
  const [selected, setSelected] = useState(false);
  const [error, setError] = useState("");
  const input = useRef(null);

  const refresh = useCallback(async () => setDocuments(await api.listDocuments()), [api]);
  useEffect(() => { refresh().catch((reason) => setError(reason.message)); }, [refresh]);

  async function upload(file) {
    if (!file) return;
    setBusy(true);
    setError("");
    try {
      await api.uploadDocument(file);
      await refresh();
    } catch (reason) {
      setError(reason.message);
    } finally {
      setBusy(false);
      if (input.current) input.current.value = "";
      setSelected(false);
    }
  }

  async function remove(document) {
    setBusy(true);
    setError("");
    try {
      await api.deleteDocument(document.id);
      setDocuments((current) => current.filter((item) => item.id !== document.id));
    } catch (reason) {
      setError(reason.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="mx-auto max-w-4xl space-y-5 overflow-y-auto p-4" aria-labelledby="documents-title">
      <header>
        <h1 id="documents-title" className="text-xl font-semibold">Your documents</h1>
        <p className="mt-1 text-sm text-hud-muted">Files are indexed locally and used to ground JARVIS answers.</p>
      </header>
      <div className="flex flex-wrap items-center gap-3 rounded-lg border border-hud-secondary bg-hud-panel p-4">
        <input ref={input} type="file" accept={ACCEPTED} disabled={busy} onChange={(event) => setSelected(Boolean(event.target.files?.length))} aria-label="Choose a document to upload" />
        <button type="button" className={btnPrimary} disabled={busy || !selected} onClick={() => upload(input.current?.files?.[0])}>
          {busy ? "Working…" : "Upload document"}
        </button>
        <p className="w-full text-xs text-hud-muted">PDF, DOCX, TXT or Markdown. Scanned PDFs use local OCR.</p>
      </div>
      {error && <p role="alert" className="text-sm text-red-400">{error}</p>}
      {documents.length === 0 ? (
        <p className="rounded-lg border border-hud-secondary p-4 text-hud-muted">No documents indexed yet.</p>
      ) : (
        <ul className="divide-y divide-hud-secondary rounded-lg border border-hud-secondary">
          {documents.map((document) => (
            <li key={document.id} className="flex flex-wrap items-center justify-between gap-3 p-4">
              <div className="min-w-0">
                <p className="break-all font-medium">{document.filename}</p>
                <p className="text-xs text-hud-muted">{document.page_count} pages · {document.chunk_count} chunks · {document.status}</p>
              </div>
              <button type="button" className={btnSecondary} disabled={busy} onClick={() => remove(document)}>Delete</button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
