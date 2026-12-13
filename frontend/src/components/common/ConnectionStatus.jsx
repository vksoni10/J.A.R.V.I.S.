const LABELS = {
  open: "Connected",
  connecting: "Connecting…",
  reconnecting: "Reconnecting…",
  closed: "Offline",
};

/** The dot is only decoration: the state is always spelled out in words. */
export default function ConnectionStatus({ status }) {
  const connected = status === "open";
  return (
    <p role="status" className="flex shrink-0 items-center gap-2 text-sm text-hud-muted">
      <span
        aria-hidden="true"
        className={`inline-block h-2.5 w-2.5 rounded-full ${connected ? "bg-hud-success" : "bg-hud-danger"}`}
      />
      <span>{LABELS[status] ?? "Offline"}</span>
    </p>
  );
}
