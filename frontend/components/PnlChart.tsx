"use client";

import { Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { fmtMoney } from "@/lib/format";
import type { Snapshot } from "@/lib/types";

const START_VALUE = 10000;
const timeLabel = (iso: string) => new Date(iso).toLocaleTimeString("en-US", { hour12: false, hour: "2-digit", minute: "2-digit" });

export function PnlChart({ history }: { history: Snapshot[] }) {
  const last = history.at(-1)?.total_value ?? START_VALUE;
  const color = last >= START_VALUE ? "#22c55e" : "#ef4444";
  return (
    <section data-testid="pnl-chart" data-points={history.length} className="flex h-full min-h-0 flex-col">
      <h2 className="panel-title px-3 py-2">Portfolio value</h2>
      <div className="min-h-0 flex-1 px-1 pb-1">
        {history.length === 0 ? (
          <div className="flex h-full items-center justify-center text-muted">No snapshots yet</div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={history} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
              <XAxis dataKey="recorded_at" tickFormatter={timeLabel} stroke="#7d8796" fontSize={10} minTickGap={40} />
              <YAxis domain={["auto", "auto"]} stroke="#7d8796" fontSize={10} width={72} tickFormatter={(v) => `$${Number(v).toFixed(2)}`} />
              <ReferenceLine y={START_VALUE} stroke="#2a3341" strokeDasharray="3 3" />
              <Tooltip
                contentStyle={{ background: "#131a24", border: "1px solid #2a3341", fontSize: 11 }}
                labelFormatter={(t) => new Date(String(t)).toLocaleString()}
                formatter={(v) => [fmtMoney(Number(v)), "Value"]}
              />
              <Line type="monotone" dataKey="total_value" stroke={color} strokeWidth={1.5} dot={history.length < 3} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        )}
      </div>
    </section>
  );
}
