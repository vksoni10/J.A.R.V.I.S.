import { describe, expect, it } from "vitest";
import {
  applyPreferences, DEFAULT_PREFERENCES, loadPreferences, motionIsReduced,
  sanitizePreferences, savePreferences,
} from "./preferences.js";

const storageWith = (value) => ({
  value,
  getItem() { return this.value ?? null; },
  setItem(_key, v) { this.value = v; },
});

describe("sanitizePreferences", () => {
  it("keeps valid values", () => {
    const prefs = { motion: "reduce", contrast: "high", textScale: 130 };
    expect(sanitizePreferences(prefs)).toEqual(prefs);
  });
  it("replaces anything unknown with the default", () => {
    expect(sanitizePreferences({ motion: "wild", contrast: 5, textScale: 999 })).toEqual(DEFAULT_PREFERENCES);
    expect(sanitizePreferences(null)).toEqual(DEFAULT_PREFERENCES);
    expect(sanitizePreferences("text")).toEqual(DEFAULT_PREFERENCES);
  });
});

describe("saving and loading", () => {
  it("round-trips", () => {
    const storage = storageWith();
    savePreferences({ motion: "reduce", contrast: "high", textScale: 115 }, storage);
    expect(loadPreferences(storage)).toEqual({ motion: "reduce", contrast: "high", textScale: 115 });
  });
  it("falls back to defaults for missing or corrupted data", () => {
    expect(loadPreferences(storageWith())).toEqual(DEFAULT_PREFERENCES);
    expect(loadPreferences(storageWith("{broken"))).toEqual(DEFAULT_PREFERENCES);
  });
  it("survives blocked storage", () => {
    const blocked = { getItem() { throw new Error("no"); }, setItem() { throw new Error("no"); } };
    expect(loadPreferences(blocked)).toEqual(DEFAULT_PREFERENCES);
    savePreferences(DEFAULT_PREFERENCES, blocked); // must not throw
  });
});

describe("applying", () => {
  it("sets the attributes the stylesheet reads", () => {
    const root = { dataset: {}, style: {} };
    applyPreferences(root, { motion: "reduce", contrast: "high", textScale: 130 });
    expect(root.dataset.motion).toBe("reduce");
    expect(root.dataset.contrast).toBe("high");
    expect(root.style.fontSize).toBe("130%");
  });
});

describe("motionIsReduced", () => {
  it("follows the system setting unless overridden", () => {
    expect(motionIsReduced({ motion: "system" }, true)).toBe(true);
    expect(motionIsReduced({ motion: "system" }, false)).toBe(false);
    expect(motionIsReduced({ motion: "reduce" }, false)).toBe(true);
    expect(motionIsReduced({ motion: "allow" }, true)).toBe(false);
  });
});
