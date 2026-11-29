"use client";

import { fmtPct, fmtPrice } from "@/lib/format";
import type { PricePoint } from "@/lib/priceState";
import { Sparkline } from "./Sparkline";
import { useFlash } from "./useFlash";

type Props = {
  ticker: string;
  price: number | null;
  changePct: number | null;
  points: PricePoint[];
  selected: boolean;
  onSelect: (t: string) => void;
  onRemove: (t: string) => void;
};

export function WatchlistRow({ ticker, price, changePct, points, selected, onSelect, onRemove }: Props) {
  const flash = useFlash(price);
  const tone = changePct == null ? "text-muted" : changePct >= 0 ? "text-up" : "text-down";
  return (
    <tr
      data-testid={`watchlist-row-${ticker}`}
      onClick={() => onSelect(ticker)}
      className={`group cursor-pointer border-b border-border/60 hover:bg-panel-2 ${selected ? "bg-panel-2" : ""}`}
    >
      <td className={`py-1.5 pl-3 font-semibold ${selected ? "text-accent" : ""}`}>{ticker}</td>
      <td data-testid={`watchlist-price-${ticker}`} className={`flash-cell num px-2 text-right ${flash}`}>
        {fmtPrice(price)}
      </td>
      <td data-testid={`watchlist-change-${ticker}`} className={`num px-2 text-right ${tone}`}>
        {fmtPct(changePct)}
      </td>
      <td className="px-1">
        <Sparkline points={points} />
      </td>
      <td className="pr-2 text-right">
        <button
          data-testid={`watchlist-remove-${ticker}`}
          aria-label={`Remove ${ticker}`}
          onClick={(e) => {
            e.stopPropagation();
            onRemove(ticker);
          }}
          className="text-muted opacity-40 hover:text-down group-hover:opacity-100"
        >
          x
        </button>
      </td>
    </tr>
  );
}
