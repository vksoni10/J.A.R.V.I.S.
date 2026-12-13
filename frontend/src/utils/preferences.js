// Display preferences: motion, contrast and text size. Saved in this browser only.

export const DEFAULT_PREFERENCES = { motion: "system", contrast: "normal", textScale: 100 };

export const MOTION_OPTIONS = ["system", "reduce", "allow"];
export const CONTRAST_OPTIONS = ["normal", "high"];
export const TEXT_SCALES = [100, 115, 130];

const KEY = "jarvis.preferences";

/** Accept only known values, so a damaged or hand-edited saved value cannot break the page. */
export function sanitizePreferences(value) {
  const input = value && typeof value === "object" ? value : {};
  return {
    motion: MOTION_OPTIONS.includes(input.motion) ? input.motion : DEFAULT_PREFERENCES.motion,
    contrast: CONTRAST_OPTIONS.includes(input.contrast) ? input.contrast : DEFAULT_PREFERENCES.contrast,
    textScale: TEXT_SCALES.includes(input.textScale) ? input.textScale : DEFAULT_PREFERENCES.textScale,
  };
}

export function loadPreferences(storage = globalThis.localStorage) {
  try {
    return sanitizePreferences(JSON.parse(storage?.getItem(KEY) ?? "null"));
  } catch {
    return { ...DEFAULT_PREFERENCES };
  }
}

export function savePreferences(preferences, storage = globalThis.localStorage) {
  try {
    storage?.setItem(KEY, JSON.stringify(preferences));
  } catch {
    /* not saved; still applied for this visit */
  }
}

/** Put the preferences on the page: the stylesheet reads these attributes. */
export function applyPreferences(root, preferences) {
  root.dataset.motion = preferences.motion;
  root.dataset.contrast = preferences.contrast;
  root.style.fontSize = `${preferences.textScale}%`;
}

export function motionIsReduced(preferences, systemPrefersReduced) {
  return preferences.motion === "reduce" || (preferences.motion === "system" && systemPrefersReduced);
}
