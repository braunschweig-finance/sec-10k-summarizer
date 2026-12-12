"use client";

import { useEffect, useState } from "react";
import { readWatchlist, toggleWatch, WATCHLIST_MAX } from "@/lib/watchlist";

export function WatchButton({ ticker }: { ticker: string }) {
  const [on, setOn] = useState(false);
  const [full, setFull] = useState(false);
  useEffect(() => {
    const sync = () => setOn(Boolean(readWatchlist()[ticker]));
    sync();
    window.addEventListener("watchlist", sync);
    return () => window.removeEventListener("watchlist", sync);
  }, [ticker]);
  return (
    <button
      type="button"
      aria-pressed={on}
      onClick={() => {
        const was = on;
        const now = toggleWatch(ticker);
        setFull(!was && !now && Object.keys(readWatchlist()).length >= WATCHLIST_MAX);
      }}
      className={`rounded-full border px-4 py-2 text-sm transition-colors ${on ? "border-brass text-brass" : "border-line hover:border-brass"}`}
      title={full ? `The watchlist holds up to ${WATCHLIST_MAX} companies` : undefined}
    >
      {on ? "★ On watchlist" : full ? "Watchlist full" : "☆ Watch"}
    </button>
  );
}
