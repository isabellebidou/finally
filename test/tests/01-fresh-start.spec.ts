import { expect, test } from "@playwright/test";
import { DEFAULT_TICKERS, readMoney } from "./helpers";

// Must run first: it asserts the state of a brand-new database.

test("fresh start: default watchlist, $10k cash, prices streaming", async ({ page }) => {
  await page.goto("/");

  for (const t of DEFAULT_TICKERS) {
    await expect(page.getByTestId(`watchlist-row-${t}`)).toBeVisible();
  }
  await expect(page.locator('[data-testid^="watchlist-row-"]')).toHaveCount(10);

  await expect(page.getByTestId("cash-balance")).toHaveText("$10,000.00");
  await expect(page.getByTestId("total-value")).toHaveText("$10,000.00");
  await expect(page.getByTestId("connection-status")).toHaveAttribute("data-status", "connected");
  await expect(page.getByTestId("positions-table")).toContainText("No positions");

  // Prices arrive and keep changing.
  const price = page.getByTestId("watchlist-price-AAPL");
  await expect(price).not.toHaveText("--");
  const first = await price.textContent();
  await expect(price).not.toHaveText(first!, { timeout: 15_000 });
  expect(await readMoney(price)).toBeGreaterThan(0);
});

test("price cells flash on change", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("watchlist-price-AAPL")).not.toHaveText("--");
  // The flash class is short-lived, so watch for it on every animation frame.
  await page.waitForFunction(
    () => document.querySelector('[data-testid^="watchlist-price-"].flash-up, [data-testid^="watchlist-price-"].flash-down') !== null,
    undefined,
    { polling: "raf", timeout: 10_000 },
  );
});

test("clicking a ticker selects it in the main chart", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("watchlist-row-NVDA").click();
  await expect(page.getByTestId("main-chart-ticker")).toHaveText("NVDA");
  // The chart fills in from the stream: after a few ticks an SVG area appears.
  await expect(page.getByTestId("main-chart").locator(".recharts-area")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByTestId("watchlist-row-NVDA").getByTestId("sparkline")).toBeVisible();
});
