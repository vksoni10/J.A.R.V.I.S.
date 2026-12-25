import { useEffect, useState } from "react";
import { useServices } from "../../context/ServicesContext.jsx";

/** A small cached-status indicator; the backend owns the 60 second probe cache. */
export default function CapabilityBadge() {
  const { api } = useServices();
  const [status, setStatus] = useState(null);
  useEffect(() => {
    let active = true;
    const refresh = () => api.capabilities().then((value) => { if (active) setStatus(value); }).catch(() => {});
    refresh();
    const timer = setInterval(refresh, 60_000);
    return () => { active = false; clearInterval(timer); };
  }, [api]);
  return <span className="rounded border border-hud-border px-2 py-1 text-xs text-hud-muted" role="status" aria-label="Connectivity and model status">
    {status ? `${status.internet_enabled ? (status.internet ? "Online" : "Offline") : "Internet disabled"} · ${status.vision_enabled ? "Vision ready" : "Vision unavailable"}` : "Checking status…"}
  </span>;
}
