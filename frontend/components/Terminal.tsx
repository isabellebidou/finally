"use client";

import { useState } from "react";
import { liveTotals } from "@/lib/portfolio";
import { changeSinceLoad } from "@/lib/priceState";
import { useAppData } from "@/lib/useAppData";
import { usePriceStream } from "@/lib/usePriceStream";
import { ChatPanel } from "./ChatPanel";
import { Header } from "./Header";
import { Heatmap } from "./Heatmap";
import { MainChart } from "./MainChart";
import { PnlChart } from "./PnlChart";
import { PositionsTable } from "./PositionsTable";
import { TradeBar } from "./TradeBar";
import { Watchlist } from "./Watchlist";

const panel = "min-h-0 rounded border border-border bg-panel";

export function Terminal() {
  const { state: prices, status } = usePriceStream();
  const data = useAppData();
  const [picked, setPicked] = useState<string | null>(null);
  const selected = picked ?? data.watchlist[0]?.ticker ?? null;

  const totals = data.portfolio ? liveTotals(data.portfolio, prices.prices) : null;

  return (
    <div className="flex h-screen flex-col">
      <Header
        totalValue={totals?.totalValue ?? null}
        cash={data.portfolio?.cash_balance ?? null}
        pnl={totals?.unrealizedPnl ?? null}
        status={status}
      />
      <div className="flex min-h-0 flex-1">
        <main className="grid min-h-0 flex-1 grid-cols-[300px_1fr] gap-2 p-2 max-lg:grid-cols-1 max-lg:overflow-y-auto">
          <div className={`${panel} flex flex-col max-lg:h-96`}>
            <Watchlist
              items={data.watchlist}
              prices={prices}
              selected={selected}
              onSelect={setPicked}
              onAdd={data.addTicker}
              onRemove={data.removeTicker}
            />
          </div>
          <div className="grid min-h-0 grid-rows-[minmax(220px,1.3fr)_auto_minmax(180px,1fr)_minmax(140px,0.8fr)] gap-2">
            <div className={panel}>
              <MainChart ticker={selected} points={selected ? prices.history[selected] ?? [] : []} changePct={selected ? changeSinceLoad(prices, selected) : null} />
            </div>
            <div className={panel}>
              <TradeBar defaultTicker={selected} onTrade={data.trade} />
            </div>
            <div className="grid min-h-0 grid-cols-2 gap-2 max-md:grid-cols-1">
              <div className={panel}>
                <Heatmap positions={totals?.positions ?? []} />
              </div>
              <div className={panel}>
                <PnlChart history={data.history} />
              </div>
            </div>
            <div className={`${panel} flex flex-col`}>
              <PositionsTable positions={totals?.positions ?? []} onSelect={setPicked} />
            </div>
          </div>
        </main>
        <ChatPanel messages={data.messages} loading={data.chatLoading} onSend={data.sendChat} />
      </div>
    </div>
  );
}
