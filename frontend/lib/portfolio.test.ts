import { liveTotals } from "./portfolio";
import type { Portfolio, PriceMap } from "./types";

const portfolio: Portfolio = {
  cash_balance: 1000,
  total_value: 0,
  unrealized_pnl: 0,
  positions: [
    { ticker: "AAPL", quantity: 10, avg_cost: 100, current_price: 100, market_value: 1000, unrealized_pnl: 0, pnl_percent: 0 },
    { ticker: "ZZZ", quantity: 2, avg_cost: 50, current_price: null, market_value: 100, unrealized_pnl: 0, pnl_percent: 0 },
  ],
};

const prices = {
  AAPL: { ticker: "AAPL", price: 90, previous_price: 100, timestamp: 1, change: -10, change_percent: -10, direction: "down" },
} as PriceMap;

describe("liveTotals", () => {
  it("re-prices from SSE and values unpriced holdings at avg cost", () => {
    const t = liveTotals(portfolio, prices);
    expect(t.totalValue).toBe(1000 + 900 + 100);
    expect(t.unrealizedPnl).toBe(-100);
    const aapl = t.positions[0];
    expect(aapl.current_price).toBe(90);
    expect(aapl.pnl_percent).toBeCloseTo(-10);
    expect(t.positions[1].current_price).toBeNull();
  });
});
