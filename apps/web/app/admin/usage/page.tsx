"use client";
import { FormEvent, useEffect, useState } from "react";
import { barColor, fetchUsage, type Usage } from "../../../lib/usage";

const TOKEN_KEY = "aether-admin-token";

export default function UsagePage() {
  const [token, setToken] = useState("");
  const [data, setData] = useState<Usage | null>(null);
  const [err, setErr] = useState<string>("");
  const [loading, setLoading] = useState(false);

  const load = async (t: string) => {
    setLoading(true);
    setErr("");
    try {
      // Use NEXT_PUBLIC_API_BASE if set, else a relative path
      setData(await fetchUsage(process.env.NEXT_PUBLIC_API_BASE, t));
    } catch (e) {
      setData(null);
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    // The token stays in this browser tab only (sessionStorage), never in the bundle.
    const saved = sessionStorage.getItem(TOKEN_KEY) ?? "";
    if (saved) {
      setToken(saved);
      void load(saved);
    }
  }, []);

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    sessionStorage.setItem(TOKEN_KEY, token.trim());
    void load(token);
  };

  const bar = (pct: number) => (
    <div style={{ border: "1px solid #ccc", width: 300 }}>
      <div style={{ height: 10, width: `${Math.min(pct, 100)}%`, background: barColor(pct) }} />
    </div>
  );

  return (
    <div style={{ fontFamily: "ui-sans-serif", padding: 24 }}>
      <h1>Neon Usage</h1>
      <form onSubmit={onSubmit} style={{ marginBottom: 16 }}>
        <label>
          Admin token{" "}
          <input type="password" value={token} onChange={e => setToken(e.target.value)} autoComplete="off" />
        </label>{" "}
        <button type="submit" disabled={loading}>Load</button>
      </form>
      {err && <pre style={{ color: "crimson" }}>{err}</pre>}
      {loading && <p>Loading…</p>}
      {data && (
        <>
          <p><b>Window:</b> {new Date(data.from_iso).toLocaleString()} → {new Date(data.to_iso).toLocaleString()}</p>
          <p><b>Source:</b> {data.source} {data.note ? `— ${data.note}` : ""}</p>
          <h3>CU-hours: {data.cu_hours} / {data.limits.cu_hours} ({data.percent.cu_hours}%)</h3>
          {bar(data.percent.cu_hours)}
          {data.storage_gb != null && (
            <>
              <h3 style={{ marginTop: 16 }}>Storage: {data.storage_gb} GB / {data.limits.storage_gb} GB ({data.percent.storage_gb}%)</h3>
              {bar(data.percent.storage_gb)}
            </>
          )}
        </>
      )}
    </div>
  );
}
