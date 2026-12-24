import { useCallback, useEffect, useState } from "react";
import { useServices } from "../context/ServicesContext.jsx";

export function useSystemOverview(intervalMs = 5000) {
  const { api } = useServices();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const refresh = useCallback(async () => {
    try {
      setData(await api.systemOverview());
      setError("");
    } catch (cause) {
      setError(cause.message);
    }
  }, [api]);

  useEffect(() => {
    refresh();
    const timer = window.setInterval(refresh, intervalMs);
    return () => window.clearInterval(timer);
  }, [intervalMs, refresh]);

  return { data, error, refresh };
}
