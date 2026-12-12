import type { Metadata } from "next";
import Watchlist from "@/components/Watchlist";

export const metadata: Metadata = {
  title: "Watchlist · SEC Financial & Corporate Governance Terminal",
  description: "Your saved companies, with grade, fair value upside and new red flags or insider buys since your last visit.",
};

export default function WatchlistPage() {
  return <Watchlist />;
}
