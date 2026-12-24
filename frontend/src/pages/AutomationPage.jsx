import { useState } from "react";
import { useServices } from "../context/ServicesContext.jsx";
import { usePageTitle } from "../hooks/usePageTitle.js";
import { btnPrimary, btnSecondary } from "../styles/classes.js";

export default function AutomationPage() {
  usePageTitle("Automation");
  const { api } = useServices();
  const [root, setRoot] = useState("");
  const [plan, setPlan] = useState(null);
  const [approval, setApproval] = useState(null);
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  async function preview(event) {
    event.preventDefault(); setBusy(true); setStatus(""); setApproval(null);
    try { setPlan(await api.previewOrganize(root)); } catch (error) { setStatus(error.message); }
    finally { setBusy(false); }
  }
  async function run(approvalId = null) {
    setBusy(true);
    try {
      const response = await api.executeTool(plan.tool, plan.arguments, approvalId);
      if (response.status === "approval_required") setApproval(response.approval_id);
      else { setApproval(null); setStatus(`Moved ${response.result.moved} files.`); setPlan(null); }
    } catch (error) { setStatus(error.message); }
    finally { setBusy(false); }
  }
  async function decide(approved) {
    setBusy(true);
    try {
      await api.decideApproval(approval, approved ? "approved" : "rejected");
      if (approved) await run(approval);
      else { setApproval(null); setStatus("Plan cancelled."); }
    } catch (error) { setApproval(null); setStatus(error.message); }
    finally { setBusy(false); }
  }
  return <section className="mx-auto max-w-4xl space-y-5 p-4" aria-labelledby="automation-title">
    <header><h1 id="automation-title" className="text-xl font-semibold">Coding and automation</h1><p className="mt-1 text-sm text-hud-muted">Organize files only in an allowed folder. JARVIS previews moves and asks for approval before changing files.</p></header>
    <form onSubmit={preview} className="flex gap-2"><label className="sr-only" htmlFor="organize-root">Allowed folder path</label><input id="organize-root" className="min-w-0 flex-1 rounded border border-hud-border bg-hud-panel px-3 py-2" value={root} onChange={(event) => setRoot(event.target.value)} placeholder="Allowed Downloads folder path" required /><button className={btnPrimary} disabled={busy}>Preview organize</button></form>
    {plan && <div className="space-y-3 rounded border border-hud-secondary p-4"><h2 className="font-semibold">Proposed moves ({plan.moves.length})</h2><ul className="max-h-72 list-inside list-disc overflow-y-auto text-sm">{plan.moves.map((move) => <li key={move.source}>{move.source} → {move.destination}</li>)}</ul>{plan.moves.length > 0 && <button className={btnPrimary} disabled={busy} onClick={() => run()}>Run plan</button>}</div>}
    {approval && <div role="group" aria-label="Approval required" className="rounded border border-hud-danger p-4"><p>Approve these exact file moves?</p><div className="mt-2 flex gap-2"><button className={btnPrimary} disabled={busy} onClick={() => decide(true)}>Approve</button><button className={btnSecondary} disabled={busy} onClick={() => decide(false)}>Reject / cancel</button></div></div>}
    {status && <p role="status">{status}</p>}
    <p className="text-xs text-hud-muted">Python snippets are available only through the restricted sandbox tool and require tool permission plus approval. GUI automation remains disabled.</p>
  </section>;
}
