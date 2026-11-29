"use client";

import { fmtMoney } from "@/lib/format";
import type { ConnectionStatus } from "@/lib/types";

const DOT: Record<ConnectionStatus, string> = {
  connected: "bg-up",
  connecting: "bg-accent dot-pulse",
  reconnecting: "bg-accent dot-pulse",
  disconnected: "bg-down",
};

type Props = { totalValue: number | null; cash: number | null; pnl: number | null; status: ConnectionStatus };

export function Header({ totalValue, cash, pnl, status }: Props) {
  return (
    <header className="flex items-center gap-6 border-b border-border bg-panel px-4 py-2">
      <div className="flex items-baseline gap-1">
        <span className="text-lg font-black tracking-tight text-accent">Fin</span>
        <span className="text-lg font-black tracking-tight">Ally</span>
        <span className="ml-2 text-[10px] uppercase tracking-[0.2em] text-muted">AI trading workstation</span>
      </div>
      <div className="ml-auto flex items-center gap-6">
        <Stat label="Total value" testId="total-value" value={fmtMoney(totalValue)} />
        <Stat label="Cash" testId="cash-balance" value={fmtMoney(cash)} />
        <Stat label="Unrealized P&L" testId="unrealized-pnl" value={fmtMoney(pnl)} tone={pnl == null ? "" : pnl >= 0 ? "text-up" : "text-down"} />
        <div data-testid="connection-status" data-status={status} title={status} className="flex items-center gap-2 text-[10px] uppercase tracking-wider text-muted">
          <span className={`h-2.5 w-2.5 rounded-full ${DOT[status]}`} />
          {status}
        </div>
      </div>
    </header>
  );
}

function Stat({ label, value, testId, tone = "" }: { label: string; value: string; testId: string; tone?: string }) {
  return (
    <div className="text-right">
      <div className="text-[9px] uppercase tracking-[0.16em] text-muted">{label}</div>
      <div data-testid={testId} className={`num text-sm font-semibold ${tone}`}>
        {value}
      </div>
    </div>
  );
}
