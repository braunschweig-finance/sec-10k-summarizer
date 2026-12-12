"use client";

import { useEffect, useState } from "react";
import type { Report } from "@/lib/types";
import { fetchQuality, type Quality } from "@/lib/api";

// FCF margin, ROIC, debt/EBITDA and buyback yield (api/quality.py). Each card lists the filed lines behind it.

const cache = new Map<string, Quality>();
const usdM = (v: number) => `$${(v / 1e6).toLocaleString("en-US", { maximumFractionDigits: 0 })}M`;

export function QualityCards({ report }: { report: Report }) {
  const [data, setData] = useState<Quality | null>(cache.get(report.ticker) ?? null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (report.sample || cache.has(report.ticker)) return;
    let live = true;
    fetchQuality(report.ticker)
      .then((q) => {
        cache.set(report.ticker, q);
        if (live) setData(q);
      })
      .catch((e) => live && setError((e as Error).message));
    return () => {
      live = false;
    };
  }, [report.ticker, report.sample]);

  if (report.sample) return null;
  if (error) return <p className="text-sm text-rose">Cash quality: {error}</p>;
  if (!data) return <p className="animate-pulse text-sm text-muted">Reading cash flow, tax and buyback lines from the 10-K…</p>;
  if (!data.available) return <p className="text-sm text-muted">Cash quality: {data.reason}</p>;

  return (
    <section className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <span className="eyebrow">Cash quality · FY{data.fiscal_year}</span>
        <p className="text-sm text-muted">
          From the 10-K for the year ended {data.fy_end}. Buyback yield uses the share price ${data.price?.toFixed(2)} ({data.price_date}). {data.price_note}
        </p>
      </div>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {data.metrics!.map((m) => (
          <div key={m.metric} className="flex flex-col gap-2 rounded-2xl border border-line bg-panel p-5">
            <div className="eyebrow">{m.metric}</div>
            <div className="tnum font-display text-3xl font-bold text-brass">
              {m.value === null ? "N/A" : m.unit === "pct" ? `${m.value.toFixed(1)}%` : `${m.value.toFixed(2)}x`}
            </div>
            <div className="font-mono text-xs text-muted">{m.formula}</div>
            {m.tax_rate !== undefined && m.value !== null && <div className="text-xs text-muted">Tax rate used: {(m.tax_rate * 100).toFixed(1)}%</div>}
            {m.note && <div className="text-xs text-brass">{m.note}</div>}
            {m.inputs.length > 0 && (
              <ul className="mt-1 flex flex-col gap-0.5 border-t border-line pt-2 text-xs">
                {m.inputs.map((i) => (
                  <li key={i.name} className="flex justify-between gap-2" title={i.concept}>
                    <span className="text-muted">{i.name}</span>
                    {i.url ? (
                      <a href={i.url} target="_blank" rel="noreferrer" className="tnum font-mono text-teal hover:underline">{usdM(i.value)}</a>
                    ) : (
                      <span className="tnum font-mono">{usdM(i.value)}</span>
                    )}
                  </li>
                ))}
                {m.market_cap !== undefined && (
                  <li className="flex justify-between gap-2">
                    <span className="text-muted">Market value (price × diluted shares)</span>
                    <span className="tnum font-mono">{usdM(m.market_cap)}</span>
                  </li>
                )}
              </ul>
            )}
          </div>
        ))}
      </div>
    </section>
  );
}
