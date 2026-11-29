import { fmtPrice, fmtQty } from "@/lib/format";
import type { ChatAction } from "@/lib/types";

export function describeAction(a: ChatAction): string {
  if (a.type === "trade") {
    const verb = a.side === "sell" ? "SELL" : "BUY";
    const qty = a.quantity != null ? fmtQty(a.quantity) : "?";
    const at = a.price != null ? ` @ ${fmtPrice(a.price)}` : "";
    return `${verb} ${qty} ${a.ticker}${at}`;
  }
  return `${a.action === "remove" ? "Removed" : "Added"} ${a.ticker} ${a.action === "remove" ? "from" : "to"} watchlist`;
}

export function ChatActionItem({ action }: { action: ChatAction }) {
  const ok = action.status === "ok";
  return (
    <div
      data-testid="chat-action"
      data-status={action.status}
      className={`num mt-1 rounded border px-2 py-1 text-[11px] ${ok ? "border-up/40 bg-up/10 text-up" : "border-down/40 bg-down/10 text-down"}`}
    >
      {ok ? "OK" : "FAILED"} {describeAction(action)}
      {!ok && action.error && <span className="block font-sans text-down/90">{action.error}</span>}
    </div>
  );
}
