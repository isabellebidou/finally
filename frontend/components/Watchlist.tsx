"use client";

import { useState } from "react";
import { changeSinceLoad, type PriceState } from "@/lib/priceState";
import type { WatchItem } from "@/lib/types";
import { WatchlistRow } from "./WatchlistRow";

type Props = {
  items: WatchItem[];
  prices: PriceState;
  selected: string | null;
  onSelect: (t: string) => void;
  onAdd: (t: string) => Promise<void>;
  onRemove: (t: string) => Promise<void>;
};

export function Watchlist({ items, prices, selected, onSelect, onAdd, onRemove }: Props) {
  const [input, setInput] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const t = input.trim().toUpperCase();
    if (!/^[A-Z]{1,5}$/.test(t)) {
      setError("Ticker must be 1-5 letters");
      return;
    }
    try {
      await onAdd(t);
      setInput("");
      setError(null);
    } catch (err) {
      setError((err as Error).message);
    }
  }

  return (
    <section data-testid="watchlist" className="flex min-h-0 flex-col">
      <div className="flex items-center justify-between px-3 py-2">
        <h2 className="panel-title">Watchlist</h2>
        <span className="text-[10px] text-muted">chg % since page load</span>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto">
        <table className="w-full">
          <tbody>
            {items.map((w) => (
              <WatchlistRow
                key={w.ticker}
                ticker={w.ticker}
                price={prices.prices[w.ticker]?.price ?? w.price}
                changePct={changeSinceLoad(prices, w.ticker)}
                points={prices.history[w.ticker] ?? []}
                selected={selected === w.ticker}
                onSelect={onSelect}
                onRemove={(t) => void onRemove(t)}
              />
            ))}
          </tbody>
        </table>
      </div>
      <form onSubmit={submit} className="flex gap-1 border-t border-border p-2">
        <input
          data-testid="watchlist-add-input"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Add ticker"
          maxLength={5}
          className="num min-w-0 flex-1 rounded border border-border bg-bg px-2 py-1 uppercase outline-none focus:border-primary"
        />
        <button
          data-testid="watchlist-add-button"
          type="submit"
          className="rounded bg-primary/90 px-3 py-1 font-semibold text-bg hover:bg-primary"
        >
          Add
        </button>
      </form>
      {error && (
        <p data-testid="watchlist-error" className="px-3 pb-2 text-down">
          {error}
        </p>
      )}
    </section>
  );
}
