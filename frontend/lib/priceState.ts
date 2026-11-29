import type { PriceMap } from "./types";

export const HISTORY_CAP = 300;

export type PricePoint = { time: number; price: number };

export type PriceState = {
  prices: PriceMap;
  /** First price seen per ticker since page load. */
  baseline: Record<string, number>;
  history: Record<string, PricePoint[]>;
};

export const emptyPriceState: PriceState = { prices: {}, baseline: {}, history: {} };

export function applyTick(state: PriceState, payload: PriceMap): PriceState {
  const prices = { ...state.prices };
  const baseline = { ...state.baseline };
  const history = { ...state.history };
  for (const [ticker, u] of Object.entries(payload)) {
    if (typeof u?.price !== "number") continue;
    const prev = state.prices[ticker];
    prices[ticker] = u;
    if (baseline[ticker] === undefined) baseline[ticker] = u.price;
    if (prev && prev.timestamp === u.timestamp && prev.price === u.price) continue;
    const series = [...(history[ticker] ?? []), { time: u.timestamp, price: u.price }];
    history[ticker] = series.length > HISTORY_CAP ? series.slice(-HISTORY_CAP) : series;
  }
  return { prices, baseline, history };
}

export function changeSinceLoad(state: PriceState, ticker: string): number | null {
  const base = state.baseline[ticker];
  const cur = state.prices[ticker]?.price;
  if (base === undefined || cur === undefined || base === 0) return null;
  return ((cur - base) / base) * 100;
}
