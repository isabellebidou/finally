import type { Portfolio, Position, PriceMap } from "./types";

/** Re-price positions with live SSE prices; fall back to server price, then avg cost. */
export function livePositions(positions: Position[], prices: PriceMap): Position[] {
  return positions.map((p) => {
    const price = prices[p.ticker]?.price ?? p.current_price ?? p.avg_cost;
    const market_value = p.quantity * price;
    const cost = p.quantity * p.avg_cost;
    const unrealized_pnl = market_value - cost;
    return {
      ...p,
      current_price: prices[p.ticker]?.price ?? p.current_price,
      market_value,
      unrealized_pnl,
      pnl_percent: cost ? (unrealized_pnl / cost) * 100 : 0,
    };
  });
}

export function liveTotals(portfolio: Portfolio, prices: PriceMap) {
  const positions = livePositions(portfolio.positions, prices);
  const invested = positions.reduce((s, p) => s + p.market_value, 0);
  const pnl = positions.reduce((s, p) => s + p.unrealized_pnl, 0);
  return { positions, totalValue: portfolio.cash_balance + invested, unrealizedPnl: pnl };
}
