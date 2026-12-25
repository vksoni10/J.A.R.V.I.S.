// @vitest-environment node
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";

const css = readFileSync(new URL("./index.css", import.meta.url), "utf8");

function palette(block) {
  return Object.fromEntries([...block.matchAll(/--color-hud-([\w-]+):\s*(#[\da-fA-F]{6})/g)]
    .map(([, name, value]) => [name, value]));
}

function luminance(hex) {
  const channels = hex.slice(1).match(/.{2}/g).map((part) => parseInt(part, 16) / 255)
    .map((value) => value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4);
  return channels[0] * 0.2126 + channels[1] * 0.7152 + channels[2] * 0.0722;
}

function contrast(first, second) {
  const values = [luminance(first), luminance(second)].sort((a, b) => b - a);
  return (values[0] + 0.05) / (values[1] + 0.05);
}

describe("HUD palette WCAG contrast", () => {
  const theme = palette(css.match(/@theme\s*\{([^}]+)\}/s)?.[1] ?? "");
  const highContrast = palette(css.match(/\[data-contrast="high"\]\s*\{([^}]+)\}/s)?.[1] ?? "");
  const normalText = ["text", "muted", "accent", "danger", "success"];

  it("keeps normal text colors at 4.5:1 against both page surfaces", () => {
    for (const name of normalText) {
      for (const surface of ["bg", "panel"]) {
        expect(contrast(theme[name], theme[surface]), `${name} on ${surface}`).toBeGreaterThanOrEqual(4.5);
      }
    }
    expect(contrast(theme.bg, theme.primary), "button text on primary").toBeGreaterThanOrEqual(4.5);
  });

  it("keeps high contrast text at 4.5:1 and visible controls at 3:1", () => {
    const high = { ...theme, ...highContrast };
    for (const name of ["text", "muted", "accent", "danger", "success"]) {
      for (const surface of ["bg", "panel"]) {
        expect(contrast(high[name], high[surface]), `${name} on high contrast ${surface}`).toBeGreaterThanOrEqual(4.5);
      }
    }
    for (const surface of ["bg", "panel"]) {
      expect(contrast(high.border, high[surface]), `control border on high contrast ${surface}`).toBeGreaterThanOrEqual(3);
      expect(contrast(high.accent, high[surface]), `focus ring on high contrast ${surface}`).toBeGreaterThanOrEqual(3);
    }
  });
});
