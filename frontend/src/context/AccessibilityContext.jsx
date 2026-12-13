import { createContext, useContext, useEffect, useMemo, useState } from "react";
import {
  applyPreferences,
  loadPreferences,
  motionIsReduced,
  sanitizePreferences,
  savePreferences,
} from "../utils/preferences.js";

const AccessibilityContext = createContext(null);
const REDUCED_MOTION_QUERY = "(prefers-reduced-motion: reduce)";

export function AccessibilityProvider({ children, storage }) {
  const [preferences, setPreferences] = useState(() => loadPreferences(storage));
  const [systemReduced, setSystemReduced] = useState(
    () => globalThis.matchMedia?.(REDUCED_MOTION_QUERY).matches ?? false,
  );

  useEffect(() => {
    applyPreferences(document.documentElement, preferences);
    savePreferences(preferences, storage);
  }, [preferences, storage]);

  useEffect(() => {
    const query = globalThis.matchMedia?.(REDUCED_MOTION_QUERY);
    if (!query) return undefined;
    const onChange = (event) => setSystemReduced(event.matches);
    query.addEventListener("change", onChange);
    return () => query.removeEventListener("change", onChange);
  }, []);

  const value = useMemo(
    () => ({
      preferences,
      reducedMotion: motionIsReduced(preferences, systemReduced),
      setPreference: (key, next) =>
        setPreferences((current) => sanitizePreferences({ ...current, [key]: next })),
    }),
    [preferences, systemReduced],
  );

  return <AccessibilityContext.Provider value={value}>{children}</AccessibilityContext.Provider>;
}

export function useAccessibility() {
  const value = useContext(AccessibilityContext);
  if (!value) throw new Error("useAccessibility must be used inside <AccessibilityProvider>");
  return value;
}
