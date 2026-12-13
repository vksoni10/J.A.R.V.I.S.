import { btnSecondary } from "../../styles/classes.js";

export default function ErrorBanner({ error, onDismiss }) {
  if (!error) return null;
  return (
    <div
      role="alert"
      className="mx-4 mt-3 flex items-start justify-between gap-3 rounded-md border border-hud-danger px-3 py-2 text-hud-danger"
    >
      <p>{error.message}</p>
      <button type="button" onClick={onDismiss} className={btnSecondary}>
        Dismiss
      </button>
    </div>
  );
}
