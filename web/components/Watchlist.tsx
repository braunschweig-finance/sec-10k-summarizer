"use client";

import { useEffect, useState } from "react";
import { API_URL, callApi } from "@/lib/api";
import { fetchScreener, type ScreenerRow } from "@/lib/screener";
import { markSeen, readWatchlist, toggleWatch, type Watchlist as WL } from "@/lib/watchlist";
import type { InsiderTrade, Insiders, RedFlag, RedFlags } from "./alerts";

// Saved companies with their grade and fair value upside (cached screener snapshot), plus what's new since the user
// last looked: red flags from 8-Ks and open-market insider buys (Form 4), from the same lookups as the Red Flags tab.

type News = { ticker: string; flags: RedFlag[]; buys: InsiderTrade[]; error?: string };

async function getJson<T>(path: string): Promise<T> {
  const res = await callApi(path);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

const usd = (v: number) => (v >= 1e6 ? `$${(v / 1e6).toFixed(1)}M` : `$${Math.round(v).toLocaleString("en-US")}`);

export default function Watchlist() {
  const [list, setList] = useState<WL>({});
  const [rows, setRows] = useState<Record<string, ScreenerRow>>({});
  const [news, setNews] = useState<Record<string, News>>({});
  const [error, setError] = useState<string | null>(null);
  const tickers = Object.keys(list).sort();

  useEffect(() => {
    const sync = () => setList(readWatchlist());
    sync();
    window.addEventListener("watchlist", sync);
    return () => window.removeEventListener("watchlist", sync);
  }, []);

  const key = tickers.join(",");
  useEffect(() => {
    if (!API_URL || !tickers.length) return;
    let live = true;
    // The screener compares up to four tickers per call
    (async () => {
      try {
        for (let i = 0; i < tickers.length; i += 4) {
          const d = await fetchScreener({ compare: tickers.slice(i, i + 4).join(","), limit: 1 });
          if (!live) return;
          setRows((prev) => ({ ...prev, ...Object.fromEntries((d.comparison?.rows ?? []).map((r) => [r.ticker, r])) }));
        }
      } catch (e) {
        if (live) setError((e as Error).message);
      }
    })();
    // One company at a time: the free server reads filings one by one anyway
    (async () => {
      for (const t of tickers) {
        if (!live) return;
        const item: News = { ticker: t, flags: [], buys: [] };
        try {
          const [rf, ins] = await Promise.all([
            getJson<RedFlags>(`/api/red-flags/${encodeURIComponent(t)}`),
            getJson<Insiders>(`/api/insiders/${encodeURIComponent(t)}`),
          ]);
          item.flags = rf.flags;
          item.buys = ins.purchases;
        } catch (e) {
          item.error = (e as Error).message;
        }
        if (live) setNews((prev) => ({ ...prev, [t]: item }));
      }
    })();
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  const fresh = (t: string) => {
    const n = news[t];
    const since = list[t];
    if (!n || !since) return { flags: [], buys: [] };
    return { flags: n.flags.filter((f) => f.filed > since), buys: n.buys.filter((b) => b.filed > since) };
  };
  const newCount = tickers.reduce((s, t) => s + fresh(t).flags.length + fresh(t).buys.length, 0);

  return (
    <main className="gutter mx-auto flex min-h-screen max-w-6xl flex-col gap-8 py-14">
      <div className="flex flex-col gap-2">
        <span className="eyebrow">Watchlist</span>
        <h1 className="text-4xl font-extrabold tracking-tight">Your companies</h1>
        <p className="max-w-2xl text-sm text-muted">
          Saved in this browser only. Star a company on the Analyze page to add it (up to 20). &quot;New&quot; means filed after the day you
          added it or last marked it seen.
        </p>
      </div>

      {!API_URL && <p className="text-sm text-muted">The watchlist turns on once the API is online.</p>}
      {error && <p className="text-sm text-rose">Watchlist: {error}</p>}
      {API_URL && tickers.length === 0 && (
        <p className="rounded-2xl border border-line bg-panel p-5 text-sm text-muted">
          Nothing saved yet. <a href="/" className="text-brass hover:underline">Analyze a company</a> and press ☆ Watch.
        </p>
      )}

      {tickers.length > 0 && (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm">{newCount ? `${newCount} new item${newCount === 1 ? "" : "s"} since your last look.` : "Nothing new since your last look."}</p>
            <button type="button" onClick={() => markSeen(tickers)} className="rounded-full border border-line px-4 py-2 text-sm hover:border-brass">
              Mark all as seen
            </button>
          </div>
          <div className="overflow-x-auto rounded-2xl border border-line">
            <table className="w-full min-w-[640px] text-sm">
              <thead className="bg-panel text-muted">
                <tr>
                  {["Company", "Grade", "Value vs peers", "New red flags", "New insider buys", ""].map((h, i) => (
                    <th key={i} className={`px-3 py-2 font-medium ${i ? "text-right" : "text-left"}`}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {tickers.map((t) => {
                  const r = rows[t];
                  const f = fresh(t);
                  const n = news[t];
                  return (
                    <tr key={t} className="border-t border-line align-top">
                      <td className="px-3 py-2">
                        <a href={`/?ticker=${encodeURIComponent(t)}`} className="font-mono text-brass hover:underline">{t}</a>
                        <div className="text-xs text-muted">{r?.name ?? ""}</div>
                      </td>
                      <td className="tnum px-3 py-2 text-right font-mono">{r?.grade ? `${r.grade} (${r.grade_score?.toFixed(0)})` : "N/A"}</td>
                      <td className={`tnum px-3 py-2 text-right font-mono ${r?.upside_pct == null ? "text-muted" : r.upside_pct >= 0 ? "text-teal" : "text-rose"}`}>
                        {r?.upside_pct == null ? "N/A" : `${r.upside_pct > 0 ? "+" : ""}${r.upside_pct.toFixed(0)}%`}
                        {r?.valuation_confidence === "low" && <div className="text-xs text-muted">low confidence</div>}
                      </td>
                      <td className="px-3 py-2 text-right">
                        {!n ? <span className="text-muted">…</span> : n.error ? <span className="text-xs text-rose">unavailable</span> : f.flags.length === 0 ? "0" : (
                          <ul className="flex flex-col gap-1">
                            {f.flags.map((x, i) => (
                              <li key={i}><a href={x.url} target="_blank" rel="noreferrer" className={x.severity === "high" ? "text-rose hover:underline" : "text-brass hover:underline"}>{x.flag} · {x.filed} ↗</a></li>
                            ))}
                          </ul>
                        )}
                      </td>
                      <td className="px-3 py-2 text-right">
                        {!n ? <span className="text-muted">…</span> : n.error ? <span className="text-xs text-rose">unavailable</span> : f.buys.length === 0 ? "0" : (
                          <ul className="flex flex-col gap-1">
                            {f.buys.map((b, i) => (
                              <li key={i}><a href={b.url} target="_blank" rel="noreferrer" className="text-teal hover:underline">{b.insider} {usd(b.value)} · {b.filed} ↗</a></li>
                            ))}
                          </ul>
                        )}
                      </td>
                      <td className="px-3 py-2 text-right">
                        <button type="button" onClick={() => toggleWatch(t)} className="text-xs text-muted hover:text-rose" aria-label={`Remove ${t}`}>Remove</button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="text-xs text-muted">Grade and value vs peers come from the weekly data build. Red flags are read from 8-K filings and insider buys from Form 4 open-market purchases.</p>
        </>
      )}
    </main>
  );
}
