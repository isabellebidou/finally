"use client";

import { Line, LineChart, YAxis } from "recharts";
import type { PricePoint } from "@/lib/priceState";

export function Sparkline({ points, width = 80, height = 22 }: { points: PricePoint[]; width?: number; height?: number }) {
  const up = points.length < 2 || points[points.length - 1].price >= points[0].price;
  return (
    <div data-testid="sparkline" style={{ width, height }}>
      <LineChart width={width} height={height} data={points} margin={{ top: 1, right: 0, bottom: 1, left: 0 }}>
        <YAxis hide domain={["dataMin", "dataMax"]} />
        <Line
          type="monotone"
          dataKey="price"
          dot={false}
          isAnimationActive={false}
          stroke={up ? "var(--color-up)" : "var(--color-down)"}
          strokeWidth={1.2}
        />
      </LineChart>
    </div>
  );
}
