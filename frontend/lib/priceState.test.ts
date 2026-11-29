import { HISTORY_CAP, applyTick, changeSinceLoad, emptyPriceState } from "./priceState";
import type { PriceMap } from "./types";

const tick = (ticker: string, price: number, timestamp: number): PriceMap => ({
  [ticker]: {
    ticker,
    price,
    previous_price: price,
    timestamp,
    change: 0,
    change_percent: 0,
    direction: "flat",
  },
});

describe("applyTick", () => {
  it("records baseline, latest price and history", () => {
    let s = applyTick(emptyPriceState, tick("AAPL", 100, 1));
    s = applyTick(s, tick("AAPL", 110, 2));
    expect(s.baseline.AAPL).toBe(100);
    expect(s.prices.AAPL.price).toBe(110);
    expect(s.history.AAPL.map((p) => p.price)).toEqual([100, 110]);
    expect(changeSinceLoad(s, "AAPL")).toBeCloseTo(10);
  });

  it("skips duplicate ticks", () => {
    let s = applyTick(emptyPriceState, tick("AAPL", 100, 1));
    s = applyTick(s, tick("AAPL", 100, 1));
    expect(s.history.AAPL).toHaveLength(1);
  });

  it("caps history", () => {
    let s = emptyPriceState;
    for (let i = 0; i < HISTORY_CAP + 20; i++) s = applyTick(s, tick("X", 100 + i, i));
    expect(s.history.X).toHaveLength(HISTORY_CAP);
    expect(s.history.X.at(-1)?.price).toBe(100 + HISTORY_CAP + 19);
  });

  it("returns null change for unknown ticker", () => {
    expect(changeSinceLoad(emptyPriceState, "ZZZ")).toBeNull();
  });
});
