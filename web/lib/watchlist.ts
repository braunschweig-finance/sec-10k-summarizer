// Saved companies, kept in this browser only (localStorage): no account, nothing sent anywhere.
// { "CAT": "2026-12-11" } = ticker -> the day the user last marked its news as seen.

const KEY = "sec-terminal-watchlist";
export const WATCHLIST_MAX = 20;

export type Watchlist = Record<string, string>;

export function readWatchlist(): Watchlist {
  if (typeof window === "undefined") return {};
  try {
    const v = JSON.parse(window.localStorage.getItem(KEY) || "{}");
    return v && typeof v === "object" && !Array.isArray(v) ? v : {};
  } catch {
    return {};
  }
}

function write(w: Watchlist) {
  window.localStorage.setItem(KEY, JSON.stringify(w));
  window.dispatchEvent(new Event("watchlist"));
}

const today = () => new Date().toISOString().slice(0, 10);

export function toggleWatch(ticker: string): boolean {
  const w = readWatchlist();
  if (w[ticker]) {
    delete w[ticker];
    write(w);
    return false;
  }
  if (Object.keys(w).length >= WATCHLIST_MAX) return false;
  w[ticker] = today();
  write(w);
  return true;
}

export function markSeen(tickers: string[]) {
  const w = readWatchlist();
  for (const t of tickers) if (w[t]) w[t] = today();
  write(w);
}
