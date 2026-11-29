"use client";

import { fmtMoney, fmtPct, fmtPrice, fmtQty } from "@/lib/format";
import type { Position } from "@/lib/types";

const tone = (v: number) => (v >= 0 ? "text-up" : "text-down");

export function PositionsTable({ positions, onSelect }: { positions: Position[]; onSelect: (t: string) => void }) {
  return (
    <section data-testid="positions-table" className="flex min-h-0 flex-col">
      <h2 className="panel-title px-3 py-2">Positions</h2>
      <div className="min-h-0 flex-1 overflow-y-auto">
        <table className="w-full">
          <thead className="sticky top-0 bg-panel text-[10px] uppercase tracking-wider text-muted">
            <tr className="border-b border-border">
              <th className="py-1 pl-3 text-left font-normal">Ticker</th>
              <th className="px-2 text-right font-normal">Qty</th>
              <th className="px-2 text-right font-normal">Avg cost</th>
              <th className="px-2 text-right font-normal">Price</th>
              <th className="px-2 text-right font-normal">Unrl P&amp;L</th>
              <th className="pr-3 text-right font-normal">%</th>
            </tr>
          </thead>
          <tbody>
            {positions.length === 0 && (
              <tr>
                <td colSpan={6} className="py-4 text-center text-muted">No positions. Use the trade bar or ask the assistant.</td>
              </tr>
            )}
            {positions.map((p) => (
              <tr
                key={p.ticker}
                data-testid={`position-row-${p.ticker}`}
                onClick={() => onSelect(p.ticker)}
                className="num cursor-pointer border-b border-border/60 hover:bg-panel-2"
              >
                <td className="py-1 pl-3 font-sans font-semibold">{p.ticker}</td>
                <td data-testid={`position-qty-${p.ticker}`} className="px-2 text-right">{fmtQty(p.quantity)}</td>
                <td className="px-2 text-right">{fmtPrice(p.avg_cost)}</td>
                <td className="px-2 text-right">{fmtPrice(p.current_price)}</td>
                <td className={`px-2 text-right ${tone(p.unrealized_pnl)}`}>{fmtMoney(p.unrealized_pnl)}</td>
                <td className={`pr-3 text-right ${tone(p.pnl_percent)}`}>{fmtPct(p.pnl_percent)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
