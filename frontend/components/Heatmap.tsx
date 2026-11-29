"use client";

import { ResponsiveContainer, Treemap } from "recharts";
import { fmtPct } from "@/lib/format";
import type { Position } from "@/lib/types";

/** Map P&L % to a red/green fill; saturates at +/-5%. */
export function pnlColor(pct: number): string {
  const k = Math.min(Math.abs(pct) / 5, 1);
  const alpha = (0.25 + 0.65 * k).toFixed(2);
  return pct >= 0 ? `rgba(34,197,94,${alpha})` : `rgba(239,68,68,${alpha})`;
}

type CellProps = { x?: number; y?: number; width?: number; height?: number; name?: string; pnl?: number };

function Cell({ x = 0, y = 0, width = 0, height = 0, name, pnl = 0 }: CellProps) {
  if (!name) return null;
  const big = width > 60 && height > 34;
  return (
    <g data-testid={`heatmap-cell-${name}`} data-pnl={pnl >= 0 ? "up" : "down"}>
      <rect x={x} y={y} width={width} height={height} fill={pnlColor(pnl)} stroke="#0d1117" strokeWidth={2} />
      {width > 34 && height > 16 && (
        <text x={x + 6} y={y + 15} fill="#fff" fontSize={11} fontWeight={700}>
          {name}
        </text>
      )}
      {big && (
        <text x={x + 6} y={y + 29} fill="#e6edf3" fontSize={10} fontFamily="monospace">
          {fmtPct(pnl)}
        </text>
      )}
    </g>
  );
}

export function Heatmap({ positions }: { positions: Position[] }) {
  const data = positions
    .filter((p) => p.market_value > 0)
    .map((p) => ({ name: p.ticker, size: p.market_value, pnl: p.pnl_percent }));
  return (
    <section data-testid="heatmap" className="flex h-full min-h-0 flex-col">
      <h2 className="panel-title px-3 py-2">Positions heatmap</h2>
      <div className="min-h-0 flex-1 px-2 pb-2">
        {data.length === 0 ? (
          <div className="flex h-full items-center justify-center text-muted">No positions</div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <Treemap data={data} dataKey="size" nameKey="name" content={<Cell />} isAnimationActive={false} />
          </ResponsiveContainer>
        )}
      </div>
    </section>
  );
}
