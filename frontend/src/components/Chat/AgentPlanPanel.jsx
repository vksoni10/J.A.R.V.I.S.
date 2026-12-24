import { useState } from "react";
import { btnPrimary, btnSecondary } from "../../styles/classes.js";

export default function AgentPlanPanel({ plan, api }) {
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState(null);

  if (!plan?.length) return null;

  async function run(step, approvalId = null) {
    setBusy(true);
    setStatus("");
    try {
      const result = await api.executeTool(step.tool, step.arguments, approvalId);
      if (result.status === "approval_required") setPending({ id: result.approval_id, step });
      else {
        setPending(null);
        setStatus(`Completed: ${result.tool}`);
      }
    } catch (error) {
      setStatus(error.message);
    } finally {
      setBusy(false);
    }
  }

  async function decide(decision) {
    setBusy(true);
    try {
      await api.decideApproval(pending.id, decision);
      if (decision === "approved") await run(pending.step, pending.id);
      else {
        setPending(null);
        setStatus("Action rejected.");
      }
    } catch (error) {
      setPending(null);
      setStatus(error.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section aria-labelledby="plan-title" className="mx-4 my-3 rounded-md border border-hud-border p-3">
      <h2 id="plan-title" className="font-semibold">Proposed plan</h2>
      <ol className="my-2 list-decimal space-y-1 pl-6">
        {plan.map((step) => <li key={step.id}>{step.description}</li>)}
      </ol>
      {plan.map((step) => (
        <button key={step.id} type="button" className={btnPrimary} disabled={busy || Boolean(pending)} onClick={() => run(step)}>
          Run: {step.description}
        </button>
      ))}
      {pending && (
        <div role="group" aria-label="Approval required" className="mt-3 rounded border border-hud-danger p-3">
          <p>Approve this exact action? {pending.step.description}</p>
          <div className="mt-2 flex gap-2">
            <button type="button" className={btnPrimary} disabled={busy} onClick={() => decide("approved")}>Approve</button>
            <button type="button" className={btnSecondary} disabled={busy} onClick={() => decide("rejected")}>Reject</button>
          </div>
        </div>
      )}
      {status && <p role="status" className="mt-2">{status}</p>}
    </section>
  );
}
