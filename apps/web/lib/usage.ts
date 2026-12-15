export type Usage = {
  from_iso: string;
  to_iso: string;
  source: string;
  cu_hours: number;
  storage_gb?: number | null;
  limits: { cu_hours: number; storage_gb: number };
  percent: { cu_hours: number; storage_gb: number };
  near_limit: { cu_hours: boolean; storage_gb: boolean };
  note?: string | null;
};

type FetchLike = (input: string, init?: RequestInit) => Promise<Response>;

/** Builds the /billing/usage URL from an optional API base (trailing slashes trimmed). */
export function usageUrl(base: string | undefined): string {
  return `${(base ?? "").replace(/\/+$/, "")}/billing/usage`;
}

/**
 * Fetches Neon usage from the API. The endpoint needs the API's ADMIN_TOKEN,
 * sent as a Bearer token. Throws with the server's message on a non-2xx reply.
 */
export async function fetchUsage(
  base: string | undefined,
  token: string,
  fetchImpl: FetchLike = fetch,
): Promise<Usage> {
  if (!token.trim()) throw new Error("Enter the admin token to load usage.");
  const res = await fetchImpl(usageUrl(base), {
    headers: { Authorization: `Bearer ${token.trim()}` },
    cache: "no-store",
  });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`HTTP ${res.status}: ${body}`);
  }
  return (await res.json()) as Usage;
}

/** Bar colour for a usage percentage: red from 90%, green below. */
export function barColor(pct: number): string {
  return pct >= 90 ? "#e11" : "#0a7";
}
