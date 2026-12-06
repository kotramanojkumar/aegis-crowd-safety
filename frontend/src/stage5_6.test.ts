import { describe, expect, it } from "vitest";

function computePeakAtzri(zones: Array<{ atzri_score?: number; atzri_level?: string }>) {
  if (zones.length === 0) return { hasZoneAtzri: false, score: 0, level: "LOW" };
  const mapped = zones.map((z) => ({
    score: Number(z.atzri_score ?? 0),
    level: String(z.atzri_level ?? "LOW"),
  }));
  const best = mapped.reduce((a, b) => (b.score > a.score ? b : a), mapped[0]);
  return {
    hasZoneAtzri: true,
    score: Math.round(Math.max(0, Math.min(100, best.score))),
    level: best.level,
  };
}

function computeWsBackoffMs(attempt: number): number {
  return Math.min(15000, 1000 * Math.pow(2, Math.min(attempt, 4)));
}

describe("Stage 5.6 Dashboard & UX Logic Tests", () => {
  it("computes ATZRI Peak from backend zone scores without synthetic heuristics", () => {
    expect(computePeakAtzri([])).toEqual({ hasZoneAtzri: false, score: 0, level: "LOW" });
    expect(
      computePeakAtzri([
        { atzri_score: 22.4, atzri_level: "LOW" },
        { atzri_score: 78.6, atzri_level: "CRITICAL" },
      ])
    ).toEqual({ hasZoneAtzri: true, score: 79, level: "CRITICAL" });
  });

  it("caps WebSocket exponential backoff at 15 seconds", () => {
    expect(computeWsBackoffMs(0)).toBe(1000);
    expect(computeWsBackoffMs(1)).toBe(2000);
    expect(computeWsBackoffMs(2)).toBe(4000);
    expect(computeWsBackoffMs(3)).toBe(8000);
    expect(computeWsBackoffMs(4)).toBe(15000);
    expect(computeWsBackoffMs(10)).toBe(15000);
  });

  it("orders prioritized alerts by priority_score descending", () => {
    const alerts = [
      { id: "a1", priority_band: "P3", priority_score: 30 },
      { id: "a2", priority_band: "P1", priority_score: 85 },
      { id: "a3", priority_band: "P2", priority_score: 60 },
    ];
    const sorted = [...alerts].sort((a, b) => b.priority_score - a.priority_score);
    expect(sorted.map((a) => a.id)).toEqual(["a2", "a3", "a1"]);
  });
});
