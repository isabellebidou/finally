import { expect, test } from "@playwright/test";
import { closePosition, getPortfolio, waitForPrice } from "./helpers";

// Direct checks of the REST contract in PLAN.md section 8.
// Runs last: earlier UI specs assume the fresh-start state.

test("health", async ({ request }) => {
  const res = await request.get("/api/health");
  expect(res.status()).toBe(200);
  expect(await res.json()).toEqual({ status: "ok" });
});

test("portfolio shape", async ({ request }) => {
  const body = await getPortfolio(request);
  expect(Object.keys(body).sort()).toEqual(["cash_balance", "positions", "total_value", "unrealized_pnl"]);
  expect(typeof body.cash_balance).toBe("number");
  expect(typeof body.total_value).toBe("number");
  expect(Array.isArray(body.positions)).toBe(true);
});

test("buy then sell round trip", async ({ request }) => {
  await waitForPrice(request, "MSFT");
  await closePosition(request, "MSFT");
  const before = await getPortfolio(request);

  const buy = await request.post("/api/portfolio/trade", { data: { ticker: "MSFT", quantity: 2, side: "buy" } });
  expect(buy.status()).toBe(200);
  const buyBody = await buy.json();
  expect(Object.keys(buyBody.trade).sort()).toEqual(["executed_at", "id", "price", "quantity", "side", "ticker"]);
  expect(buyBody.trade).toMatchObject({ ticker: "MSFT", side: "buy", quantity: 2 });
  expect(buyBody.trade.price).toBeGreaterThan(0);
  const pos = buyBody.portfolio.positions.find((p: { ticker: string }) => p.ticker === "MSFT");
  expect(Object.keys(pos).sort()).toEqual(
    ["avg_cost", "current_price", "market_value", "pnl_percent", "quantity", "ticker", "unrealized_pnl"],
  );
  expect(pos.quantity).toBe(2);
  expect(buyBody.portfolio.cash_balance).toBeCloseTo(before.cash_balance - 2 * buyBody.trade.price, 4);

  const sell = await request.post("/api/portfolio/trade", { data: { ticker: "MSFT", quantity: 2, side: "sell" } });
  expect(sell.status()).toBe(200);
  const sellBody = await sell.json();
  expect(sellBody.portfolio.positions.find((p: { ticker: string }) => p.ticker === "MSFT")).toBeUndefined();
  expect(sellBody.portfolio.cash_balance).toBeGreaterThan(buyBody.portfolio.cash_balance);
});

test("ticker is uppercased on trade", async ({ request }) => {
  await waitForPrice(request, "JPM");
  const res = await request.post("/api/portfolio/trade", { data: { ticker: "jpm", quantity: 1, side: "buy" } });
  expect(res.status()).toBe(200);
  expect((await res.json()).trade.ticker).toBe("JPM");
  await closePosition(request, "JPM");
});

test("business rule errors are 400", async ({ request }) => {
  await waitForPrice(request, "NFLX");
  await closePosition(request, "NFLX");

  const tooMuch = await request.post("/api/portfolio/trade", { data: { ticker: "NFLX", quantity: 1_000_000, side: "buy" } });
  expect(tooMuch.status()).toBe(400);
  expect(await tooMuch.json()).toHaveProperty("detail");

  const noShares = await request.post("/api/portfolio/trade", { data: { ticker: "NFLX", quantity: 1, side: "sell" } });
  expect(noShares.status()).toBe(400);
  expect(await noShares.json()).toHaveProperty("detail");
});

test("invalid input is 422", async ({ request }) => {
  const cases = [
    { ticker: "AAPL", quantity: -1, side: "buy" },
    { ticker: "AAPL", quantity: 0, side: "buy" },
    { ticker: "AAPL", quantity: 1, side: "hold" },
    { ticker: "TOOLONG", quantity: 1, side: "buy" },
    { ticker: "AB1", quantity: 1, side: "buy" },
    { ticker: "AAPL", side: "buy" },
  ];
  for (const data of cases) {
    const res = await request.post("/api/portfolio/trade", { data });
    expect(res.status(), JSON.stringify(data)).toBe(422);
  }
  const badWatch = await request.post("/api/watchlist", { data: { ticker: "12345" } });
  expect(badWatch.status()).toBe(422);
});

test("watchlist add and remove are idempotent", async ({ request }) => {
  const add1 = await request.post("/api/watchlist", { data: { ticker: "ibm" } });
  expect(add1.status()).toBe(200);
  const added = await add1.json();
  expect(added.ticker).toBe("IBM");
  expect(added).toHaveProperty("price");

  const add2 = await request.post("/api/watchlist", { data: { ticker: "IBM" } });
  expect(add2.status()).toBe(200);
  const list = await (await request.get("/api/watchlist")).json();
  expect(list.filter((w: { ticker: string }) => w.ticker === "IBM")).toHaveLength(1);

  expect((await request.delete("/api/watchlist/IBM")).status()).toBe(204);
  expect((await request.delete("/api/watchlist/IBM")).status()).toBe(204);
  const after = await (await request.get("/api/watchlist")).json();
  expect(after.find((w: { ticker: string }) => w.ticker === "IBM")).toBeUndefined();
});

test("history has snapshots after a trade, oldest first", async ({ request }) => {
  await waitForPrice(request, "V");
  const res = await request.post("/api/portfolio/trade", { data: { ticker: "V", quantity: 1, side: "buy" } });
  expect(res.status()).toBe(200);
  await closePosition(request, "V");

  const history = await (await request.get("/api/portfolio/history")).json();
  expect(history.length).toBeGreaterThanOrEqual(2);
  expect(Object.keys(history[0]).sort()).toEqual(["recorded_at", "total_value"]);
  const times = history.map((h: { recorded_at: string }) => Date.parse(h.recorded_at));
  expect([...times].sort((a, b) => a - b)).toEqual(times);
});

test("chat mock: plain message and history", async ({ request }) => {
  const res = await request.post("/api/chat", { data: { message: "hello there" } });
  expect(res.status()).toBe(200);
  const body = await res.json();
  expect(typeof body.message).toBe("string");
  expect(body.message.length).toBeGreaterThan(0);
  expect(body.actions).toEqual([]);

  const history = await (await request.get("/api/chat")).json();
  expect(history.length).toBeGreaterThanOrEqual(2);
  const last = history.at(-1);
  expect(Object.keys(last).sort()).toEqual(["actions", "content", "created_at", "id", "role"]);
  expect(last.role).toBe("assistant");
  expect(history.at(-2)).toMatchObject({ role: "user", content: "hello there", actions: null });
});

test("chat mock: add and remove watchlist actions", async ({ request }) => {
  const add = await (await request.post("/api/chat", { data: { message: "please add it" } })).json();
  expect(add.actions).toHaveLength(1);
  expect(add.actions[0]).toMatchObject({
    type: "watchlist", ticker: "PYPL", status: "ok", error: null, action: "add",
    side: null, quantity: null, price: null,
  });
  let list = await (await request.get("/api/watchlist")).json();
  expect(list.map((w: { ticker: string }) => w.ticker)).toContain("PYPL");

  const rm = await (await request.post("/api/chat", { data: { message: "remove it" } })).json();
  expect(rm.actions[0]).toMatchObject({ type: "watchlist", ticker: "PYPL", status: "ok", action: "remove" });
  list = await (await request.get("/api/watchlist")).json();
  expect(list.map((w: { ticker: string }) => w.ticker)).not.toContain("PYPL");
});

test("chat mock: failed sell is reported as an error action", async ({ request }) => {
  await closePosition(request, "AAPL");
  const body = await (await request.post("/api/chat", { data: { message: "sell" } })).json();
  expect(body.actions).toHaveLength(1);
  expect(body.actions[0]).toMatchObject({ type: "trade", ticker: "AAPL", side: "sell", status: "error", action: null });
  expect(typeof body.actions[0].error).toBe("string");
});

test("SSE stream sends price events for tracked tickers", async ({ baseURL }) => {
  const controller = new AbortController();
  const res = await fetch(`${baseURL}/api/stream/prices`, { signal: controller.signal });
  expect(res.status).toBe(200);
  expect(res.headers.get("content-type")).toContain("text/event-stream");

  const reader = res.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let event: Record<string, Record<string, unknown>> | null = null;
  while (!event) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const match = buffer.match(/^data: (.+)$/m);
    if (match) event = JSON.parse(match[1]);
  }
  controller.abort();

  expect(event).not.toBeNull();
  const aapl = event!["AAPL"];
  for (const key of ["ticker", "price", "previous_price", "timestamp", "change", "change_percent", "direction"]) {
    expect(aapl, key).toHaveProperty(key);
  }
  expect(typeof aapl.price).toBe("number");
  // timestamp is Unix seconds, not milliseconds
  expect(aapl.timestamp as number).toBeLessThan(1e11);
});
