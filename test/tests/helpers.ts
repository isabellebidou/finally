import { APIRequestContext, expect, Locator } from "@playwright/test";

export const DEFAULT_TICKERS = ["AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META", "JPM", "V", "NFLX"];

/** Parse a displayed money/number string like "$10,000.00" or "-1,234.5" into a number. */
export function parseMoney(text: string | null): number {
  const cleaned = (text ?? "").replace(/[^0-9.\-]/g, "");
  const value = Number(cleaned);
  if (cleaned === "" || Number.isNaN(value)) throw new Error(`Not a number: "${text}"`);
  return value;
}

export async function readMoney(locator: Locator): Promise<number> {
  return parseMoney(await locator.textContent());
}

export async function getPortfolio(request: APIRequestContext) {
  const res = await request.get("/api/portfolio");
  expect(res.status()).toBe(200);
  return res.json();
}

/** Wait until the backend has a cached price for a ticker (the simulator needs a tick). */
export async function waitForPrice(request: APIRequestContext, ticker: string) {
  await expect
    .poll(async () => {
      const list = await (await request.get("/api/watchlist")).json();
      return list.find((w: { ticker: string }) => w.ticker === ticker)?.price ?? null;
    })
    .not.toBeNull();
}

/** Sell the whole position in a ticker via the API, if any, so a test starts from a known state. */
export async function closePosition(request: APIRequestContext, ticker: string) {
  const portfolio = await getPortfolio(request);
  const pos = portfolio.positions.find((p: { ticker: string }) => p.ticker === ticker);
  if (pos) {
    const res = await request.post("/api/portfolio/trade", { data: { ticker, quantity: pos.quantity, side: "sell" } });
    expect(res.status()).toBe(200);
  }
}
