import { describe, expect, it, vi } from "vitest";
import { barColor, fetchUsage, usageUrl, type Usage } from "../lib/usage";

const sample: Usage = {
  from_iso: "2026-12-01T00:00:00+00:00",
  to_iso: "2026-12-14T00:00:00+00:00",
  source: "account",
  cu_hours: 12.5,
  storage_gb: 0.1,
  limits: { cu_hours: 50, storage_gb: 0.5 },
  percent: { cu_hours: 25, storage_gb: 20 },
  near_limit: { cu_hours: false, storage_gb: false },
  note: null,
};

describe("usageUrl", () => {
  it("uses a relative path when no base is set", () => {
    expect(usageUrl(undefined)).toBe("/billing/usage");
    expect(usageUrl("")).toBe("/billing/usage");
  });

  it("trims trailing slashes from the base", () => {
    expect(usageUrl("http://localhost:8000/")).toBe("http://localhost:8000/billing/usage");
  });
});

describe("fetchUsage", () => {
  it("sends the admin token as a Bearer header and returns the JSON", async () => {
    const fetchImpl = vi.fn(async () => new Response(JSON.stringify(sample), { status: 200 }));
    const data = await fetchUsage("http://api", " secret ", fetchImpl);
    expect(data).toEqual(sample);
    expect(fetchImpl).toHaveBeenCalledWith("http://api/billing/usage", {
      headers: { Authorization: "Bearer secret" },
      cache: "no-store",
    });
  });

  it("refuses to call the API without a token", async () => {
    const fetchImpl = vi.fn();
    await expect(fetchUsage("http://api", "  ", fetchImpl)).rejects.toThrow(/admin token/);
    expect(fetchImpl).not.toHaveBeenCalled();
  });

  it("surfaces the status and body of an error reply", async () => {
    const fetchImpl = vi.fn(async () => new Response('{"detail":"Unauthorized"}', { status: 401 }));
    await expect(fetchUsage("http://api", "wrong", fetchImpl)).rejects.toThrow('HTTP 401: {"detail":"Unauthorized"}');
  });
});

describe("barColor", () => {
  it("turns red at 90%", () => {
    expect(barColor(89.9)).toBe("#0a7");
    expect(barColor(90)).toBe("#e11");
  });
});
