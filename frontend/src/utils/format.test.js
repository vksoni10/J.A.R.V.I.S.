import { describe, expect, it } from "vitest";
import { formatRelativeTime, formatStats, truncate } from "./format.js";

const now = new Date("2026-12-11T12:00:00Z");
const ago = (ms) => new Date(now.getTime() - ms).toISOString();

describe("formatRelativeTime", () => {
  it("describes recent times in words", () => {
    expect(formatRelativeTime(ago(10_000), now)).toBe("just now");
    expect(formatRelativeTime(ago(5 * 60_000), now)).toBe("5 min ago");
    expect(formatRelativeTime(ago(3 * 3600_000), now)).toBe("3 h ago");
    expect(formatRelativeTime(ago(26 * 3600_000), now)).toBe("yesterday");
    expect(formatRelativeTime(ago(3 * 86400_000), now)).toBe("3 days ago");
  });

  it("shows a date for older times, with the year only when it differs", () => {
    const sameYear = formatRelativeTime("2026-03-02T10:00:00Z", now);
    const otherYear = formatRelativeTime("2024-03-02T10:00:00Z", now);
    expect(sameYear).not.toContain("2026");
    expect(otherYear).toContain("2024");
  });

  it("returns an empty string for nonsense", () => {
    expect(formatRelativeTime("not a date", now)).toBe("");
  });
});

describe("formatStats", () => {
  it("joins the available numbers", () => {
    expect(formatStats({ model: "qwen2.5:3b", tokens_per_second: 78.26, first_token_ms: 77.4 })).toBe(
      "qwen2.5:3b · 78.3 tokens/s · first word 77 ms",
    );
  });
  it("copes with missing values", () => {
    expect(formatStats(null)).toBe("");
    expect(formatStats({ model: "m" })).toBe("m");
    expect(formatStats({ model: "m", first_token_ms: null })).toBe("m");
  });
});

describe("truncate", () => {
  it("shortens only when needed", () => {
    expect(truncate("short", 10)).toBe("short");
    expect(truncate("a long sentence here", 10)).toBe("a long se…");
    expect(truncate("abc", 0)).toBe("…");
  });
});
