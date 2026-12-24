export default function ResourceWarning({ status }) {
  if (!status?.warning) return null;
  const availableGb = (status.available_bytes / 1024 ** 3).toFixed(1);
  return (
    <p role="status" className="border-b border-hud-danger px-4 py-2 text-sm text-hud-danger">
      Memory use is high ({status.used_percent.toFixed(0)}%). {availableGb} GB RAM remains; large model loads may be refused.
    </p>
  );
}
