import { useState } from "react";
import { useAuth } from "../context/AuthContext.jsx";
import { useServices } from "../context/ServicesContext.jsx";
import { usePageTitle } from "../hooks/usePageTitle.js";
import { btnPrimary } from "../styles/classes.js";

function saveBundle(blob) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "jarvis-data-bundle.zip";
  link.click();
  URL.revokeObjectURL(url);
}

export default function DataPrivacyPage() {
  usePageTitle("Data and privacy");
  const { api } = useServices();
  const { user, logout } = useAuth();
  const [password, setPassword] = useState("");
  const [restoreFile, setRestoreFile] = useState(null);
  const [confirmUsername, setConfirmUsername] = useState("");
  const [removeAudit, setRemoveAudit] = useState(false);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [report, setReport] = useState(null);

  async function exportAll() {
    setBusy(true); setError(""); setMessage("");
    try { saveBundle(await api.exportFullData(password)); setMessage("Full local data bundle downloaded."); }
    catch (cause) { setError(cause.message); }
    finally { setBusy(false); }
  }
  async function deleteAll(event) {
    event.preventDefault(); setBusy(true); setError(""); setMessage(""); setReport(null);
    try {
      const result = await api.deleteAccountData({ password, confirm_username: confirmUsername, remove_audit: removeAudit });
      setReport(result);
      setMessage(result.verified ? "Account data deletion verified." : "Account deletion ran, but the verification report lists remaining items.");
    } catch (cause) { setError(cause.message); }
    finally { setBusy(false); }
  }
  async function restoreAll() {
    if (!restoreFile) return;
    setBusy(true); setError(""); setMessage(""); setReport(null);
    try {
      const result = await api.restoreFullData(password, restoreFile);
      setMessage(`Restore complete: ${result.records} records, ${result.documents} documents, and ${result.memories} memories.`);
      setRestoreFile(null);
    } catch (cause) { setError(cause.message); }
    finally { setBusy(false); }
  }

  return <section className="mx-auto max-w-3xl space-y-6 overflow-y-auto p-4 sm:p-6" aria-labelledby="privacy-title">
    <header><h1 id="privacy-title" className="text-2xl font-semibold">Data and privacy</h1><p className="mt-1 text-sm text-hud-muted">Export or remove your local JARVIS account data. Both operations ask for your password again.</p></header>
    {message && <p role="status" className="text-sm text-hud-success">{message}</p>}{error && <p role="alert" className="text-sm text-hud-danger">{error}</p>}
    <section className="space-y-3 rounded-xl border border-hud-secondary bg-hud-panel p-4" aria-labelledby="bundle-title">
      <h2 id="bundle-title" className="font-semibold">Full data export</h2>
      <p className="text-sm text-hud-muted">Downloads a ZIP with account-scoped table data, original indexed documents, saved research reports, checksums, and instructions to rebuild local vectors. Password hashes, login token hashes, and Chroma database files are excluded. The bundle is not encrypted.</p>
      <label className="block text-sm">Confirm password<input autoComplete="current-password" type="password" className="mt-1 block w-full rounded border border-hud-border bg-hud-bg px-3 py-2" value={password} onChange={(event) => setPassword(event.target.value)} /></label>
      <button type="button" className={btnPrimary} disabled={busy || !password} onClick={exportAll}>Download complete export</button>
    </section>
    <section className="space-y-3 rounded-xl border border-hud-secondary bg-hud-panel p-4" aria-labelledby="restore-title">
      <h2 id="restore-title" className="font-semibold">Restore a full data export</h2>
      <p className="text-sm text-hud-muted">Restores a verified JARVIS ZIP into this empty account. Existing account data is never overwritten. Your current login and permissions stay in place; document and memory indexes are rebuilt locally. Old watched-folder paths and pending tool approvals are not restored.</p>
      <label className="block text-sm">JARVIS export ZIP<input type="file" accept=".zip,application/zip" className="mt-1 block w-full text-sm" onChange={(event) => setRestoreFile(event.target.files?.[0] ?? null)} /></label>
      <button type="button" className={btnPrimary} disabled={busy || !password || !restoreFile} onClick={restoreAll}>Validate and restore export</button>
    </section>
    <section className="space-y-3 rounded-xl border border-red-700 bg-hud-panel p-4" aria-labelledby="delete-title">
      <h2 id="delete-title" className="font-semibold text-red-300">Delete my account and data</h2>
      <p className="text-sm">This removes your account, sessions, chats, traces, documents, vectors, memories, tasks, suggestions, decisions, graph data, watched-folder records, and saved research files. Backups made outside JARVIS cannot be removed by this action.</p>
      <form onSubmit={deleteAll} className="space-y-3">
        <label className="block text-sm">Confirm password<input autoComplete="current-password" type="password" className="mt-1 block w-full rounded border border-hud-border bg-hud-bg px-3 py-2" value={password} onChange={(event) => setPassword(event.target.value)} required /></label>
        <label className="block text-sm">Type <strong>{user?.username}</strong> to confirm<input className="mt-1 block w-full rounded border border-hud-border bg-hud-bg px-3 py-2" value={confirmUsername} onChange={(event) => setConfirmUsername(event.target.value)} required /></label>
        <label className="flex items-start gap-2 text-sm"><input type="checkbox" checked={removeAudit} onChange={(event) => setRemoveAudit(event.target.checked)} /><span>Also remove the anonymized account-deletion audit record.</span></label>
        <button type="submit" className="rounded border border-red-600 px-3 py-2 text-sm text-red-200" disabled={busy || !password || confirmUsername !== user?.username}>Delete account data</button>
      </form>
      {report && <div className="space-y-2 rounded border border-hud-border p-3"><h3 className="font-medium">Deletion verification report</h3><pre className="overflow-auto whitespace-pre-wrap text-xs">{JSON.stringify(report, null, 2)}</pre>{report.verified && <button className={btnPrimary} onClick={logout}>Sign out</button>}</div>}
    </section>
  </section>;
}
