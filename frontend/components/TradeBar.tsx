"use client";

import { useEffect, useState } from "react";

type Props = {
  defaultTicker: string | null;
  onTrade: (ticker: string, quantity: number, side: "buy" | "sell") => Promise<void>;
};

export function TradeBar({ defaultTicker, onTrade }: Props) {
  const [ticker, setTicker] = useState(defaultTicker ?? "");
  const [qty, setQty] = useState("1");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    if (defaultTicker) setTicker(defaultTicker);
  }, [defaultTicker]);

  async function trade(side: "buy" | "sell") {
    const t = ticker.trim().toUpperCase();
    const q = Number(qty);
    if (!/^[A-Z]{1,5}$/.test(t)) return setMsg({ ok: false, text: "Ticker must be 1-5 letters" });
    if (!(q > 0)) return setMsg({ ok: false, text: "Quantity must be positive" });
    setBusy(true);
    try {
      await onTrade(t, q, side);
      setMsg({ ok: true, text: `${side === "buy" ? "Bought" : "Sold"} ${q} ${t}` });
    } catch (err) {
      setMsg({ ok: false, text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  }

  const input = "num rounded border border-border bg-bg px-2 py-1 outline-none focus:border-primary";
  return (
    <section data-testid="trade-bar" className="flex flex-wrap items-center gap-2 px-3 py-2">
      <h2 className="panel-title mr-1">Trade</h2>
      <input data-testid="trade-ticker" aria-label="Ticker" value={ticker} maxLength={5} onChange={(e) => setTicker(e.target.value)} placeholder="TICKER" className={`${input} w-24 uppercase`} />
      <input data-testid="trade-quantity" aria-label="Quantity" value={qty} type="number" min="0" step="any" onChange={(e) => setQty(e.target.value)} className={`${input} w-24`} />
      <button data-testid="trade-buy" disabled={busy} onClick={() => trade("buy")} className="rounded bg-up/85 px-4 py-1 font-bold text-bg hover:bg-up disabled:opacity-50">
        BUY
      </button>
      <button data-testid="trade-sell" disabled={busy} onClick={() => trade("sell")} className="rounded bg-down/85 px-4 py-1 font-bold text-bg hover:bg-down disabled:opacity-50">
        SELL
      </button>
      {msg && (
        <span data-testid={msg.ok ? "trade-success" : "trade-error"} className={msg.ok ? "text-up" : "text-down"}>
          {msg.text}
        </span>
      )}
    </section>
  );
}
