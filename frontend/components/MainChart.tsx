"use client";

import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { fmtPct, fmtPrice } from "@/lib/format";
import type { PricePoint } from "@/lib/priceState";

const timeLabel = (t: number) => new Date(t * 1000).toLocaleTimeString("en-US", { hour12: false });

export function MainChart({ ticker, points, changePct }: { ticker: string | null; points: PricePoint[]; changePct: number | null }) {
  const last = points.at(-1)?.price ?? null;
  const up = (changePct ?? 0) >= 0;
  const color = up ? "#22c55e" : "#ef4444";
  return (
    <section data-testid="main-chart" className="flex h-full min-h-0 flex-col">
      <div className="flex items-baseline gap-3 px-3 py-2">
        <h2 className="panel-title">Chart</h2>
        <span data-testid="main-chart-ticker" className="text-base font-bold text-accent">{ticker ?? "--"}</span>
        <span className="num text-base">{fmtPrice(last)}</span>
        <span className={`num ${up ? "text-up" : "text-down"}`}>{fmtPct(changePct)}</span>
        <span className="text-[10px] text-muted">since page load</span>
      </div>
      <div className="min-h-0 flex-1 px-1 pb-1">
        {points.length < 2 ? (
          <div className="flex h-full items-center justify-center text-muted">Waiting for price data...</div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={points} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
              <defs>
                <linearGradient id="mainFill" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={color} stopOpacity={0.35} />
                  <stop offset="100%" stopColor={color} stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid stroke="#2a3341" strokeDasharray="2 4" vertical={false} />
              <XAxis dataKey="time" tickFormatter={timeLabel} stroke="#7d8796" fontSize={10} minTickGap={60} />
              <YAxis domain={["auto", "auto"]} stroke="#7d8796" fontSize={10} width={56} tickFormatter={(v) => fmtPrice(v)} orientation="right" />
              <Tooltip
                contentStyle={{ background: "#131a24", border: "1px solid #2a3341", fontSize: 11 }}
                labelFormatter={(t) => timeLabel(Number(t))}
                formatter={(v) => [fmtPrice(Number(v)), "Price"]}
              />
              <Area type="monotone" dataKey="price" stroke={color} strokeWidth={1.5} fill="url(#mainFill)" isAnimationActive={false} />
            </AreaChart>
          </ResponsiveContainer>
        )}
      </div>
    </section>
  );
}
