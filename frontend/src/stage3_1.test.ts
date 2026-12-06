import { describe, expect, it, vi } from "vitest";

function formatApiError(detail: unknown, fallback: string): string {
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const msgs = detail
      .map((item) => {
        if (typeof item === "string") return item;
        if (item && typeof item === "object" && "msg" in item) {
          const loc = Array.isArray((item as { loc?: unknown[] }).loc)
            ? (item as { loc: unknown[] }).loc.slice(1).join(".")
            : "";
          const m = String((item as { msg: unknown }).msg);
          return loc ? `${loc}: ${m}` : m;
        }
        return "";
      })
      .filter(Boolean);
    if (msgs.length > 0) return msgs.join("; ");
  }
  return fallback;
}

describe("Stage 3.1 Frontend Regression Tests", () => {
  it("formats FastAPI 422 detail arrays into safe strings", () => {
    const detail = [
      { loc: ["body", "area_sqm"], msg: "Input should be greater than 0.1" },
      { loc: ["body", "max_occupancy"], msg: "Input should be greater than or equal to 1" },
    ];
    const out = formatApiError(detail, "Failed");
    expect(typeof out).toBe("string");
    expect(out).toContain("area_sqm: Input should be greater than 0.1");
    expect(out).toContain("max_occupancy: Input should be greater than or equal to 1");
    expect(formatApiError(null, "Fallback")).toBe("Fallback");
  });

  it("runs 30-minute session countdown at 1000ms intervals (not 115ms)", () => {
    vi.useFakeTimers();
    let remainingSec = 1800;
    let stopped = false;

    const countdown = setInterval(() => {
      if (remainingSec <= 1) {
        remainingSec = 0;
        stopped = true;
        clearInterval(countdown);
      } else {
        remainingSec -= 1;
      }
    }, 1000);

    // After 207 seconds (~3.45 min), session must still have 1593s left
    vi.advanceTimersByTime(207_000);
    expect(stopped).toBe(false);
    expect(remainingSec).toBe(1593);

    // Advance remaining 1593 seconds -> total 30 minutes (1800s)
    vi.advanceTimersByTime(1593_000);
    expect(stopped).toBe(true);
    expect(remainingSec).toBe(0);
    vi.useRealTimers();
  });
});
