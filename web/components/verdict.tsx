"use client";

import type { Report } from "@/lib/types";
import { LETTER_STYLE, useGrade } from "./grade";

// The answer first: one card that puts the grade, value vs peers, red flags and insider trading side by side.
// Every figure comes straight from /api/grade (api/grade.py); nothing is computed here. Each line opens its tab.

const usd = (v: number) => {
  const a = Math.abs(v);
  const s = a >= 1e9 ? `$${(a / 1e9).toFixed(2)}B` : a >= 1e6 ? `$${(a / 1e6).toFixed(1)}M` : `$${Math.round(a).toLocaleString("en-US")}`;
  return v < 0 ? `-${s}` : s;
};

type Go = (tab: "grade" | "value" | "alerts" | "tone") => void;

function Line({ label, value, note, tone, onClick }: { label: string; value: string; note?: string; tone?: string; onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} className="flex flex-col items-start gap-1 rounded-xl border border-line p-3 text-left transition-colors hover:border-brass">
      <span className="eyebrow">{label}</span>
      <span className={`tnum font-mono text-lg font-bold ${tone ?? "text-paper"}`}>{value}</span>
      {note && <span className="text-xs text-muted">{note}</span>}
    </button>
  );
}

export function VerdictCard({ report, go }: { report: Report; go: Go }) {
  const { data, error } = useGrade(report);
  if (report.sample) return null;
  if (error) return <p className="rounded-xl border border-rose/30 bg-rose/10 px-4 py-3 text-sm text-rose">Verdict: {error}</p>;
  if (!data)
    return (
      <div className="flex animate-pulse items-center gap-3 rounded-2xl border border-line bg-panel p-5 text-sm text-muted">
        <span className="h-2 w-2 rounded-full bg-brass" /> Putting the verdict together from governance, red flags, insider trades and peer value…
      </div>
    );

  const part = (k: string) => data.components.find((c) => c.part === k)?.details;
  const why = (k: string) => data.missing.find((m) => m.part === k)?.why;
  const val = part("valuation");
  const rf = part("red_flags");
  const ins = part("insiders");

  return (
    <section aria-label="Verdict" className="grid gap-4 rounded-2xl border border-line bg-panel p-5 md:grid-cols-[auto_1fr]">
      <button type="button" onClick={() => go("grade")} className="flex items-center gap-4 text-left">
        {data.available ? (
          <span className={`flex h-24 w-24 shrink-0 flex-col items-center justify-center rounded-2xl border-2 ${LETTER_STYLE[data.letter!]}`}>
            <span className="font-mono text-4xl font-bold">{data.letter}</span>
            <span className="tnum font-mono text-xs text-muted">{data.score!.toFixed(0)} / 100</span>
          </span>
        ) : (
          <span className="max-w-48 text-sm text-muted">{data.reason}</span>
        )}
        <span className="flex flex-col gap-1 md:hidden">
          <span className="eyebrow">Verdict</span>
          <span className="text-sm text-muted">Overall grade from SEC filings</span>
        </span>
      </button>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Line
          label="Value vs peers"
          value={val ? `${val.upside_pct > 0 ? "+" : ""}${val.upside_pct.toFixed(0)}%` : "N/A"}
          tone={val ? (val.upside_pct >= 0 ? "text-teal" : "text-rose") : "text-muted"}
          note={val ? `Fair $${val.fair_value.toFixed(0)} vs price $${val.price.toFixed(2)} · ${val.verdict}` : why("valuation")}
          onClick={() => go("value")}
        />
        <Line
          label="Red flags"
          value={rf ? `${rf.high + rf.medium + rf.low}` : "N/A"}
          tone={rf ? (rf.high ? "text-rose" : rf.medium ? "text-brass" : "text-teal") : "text-muted"}
          note={rf ? `${rf.high} serious, ${rf.medium} watch, ${rf.low} note · since ${rf.since}` : why("red_flags")}
          onClick={() => go("alerts")}
        />
        <Line
          label="Insiders"
          value={ins ? `${usd(ins.buys_value)} bought` : "N/A"}
          tone={ins ? (ins.buys_value > 0 ? "text-teal" : "text-paper") : "text-muted"}
          note={ins ? `${usd(ins.sells_value)} sold, of which ${usd(ins.planned_sells_value)} under preset plans · ${ins.from} to ${ins.to}` : why("insiders")}
          onClick={() => go("alerts")}
        />
        <Line label="Earnings tone" value="Run →" tone="text-brass" note="AI reads the latest two earnings releases" onClick={() => go("tone")} />
      </div>
      <p className="text-xs text-muted md:col-span-2">{data.disclaimer} Tap any box for the details and the filings behind it.</p>
    </section>
  );
}
