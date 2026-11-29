import { expect, Page, test } from "@playwright/test";
import { closePosition, readMoney, waitForPrice } from "./helpers";

async function trade(page: Page, ticker: string, qty: string, side: "buy" | "sell") {
  await page.getByTestId("trade-ticker").fill(ticker);
  await page.getByTestId("trade-quantity").fill(qty);
  await page.getByTestId(`trade-${side}`).click();
}

test.beforeEach(async ({ request }) => {
  await waitForPrice(request, "TSLA");
  await closePosition(request, "TSLA");
});

test("buy shares: cash decreases, position appears", async ({ page }) => {
  await page.goto("/");
  const cash = page.getByTestId("cash-balance");
  await expect(cash).not.toHaveText("--");
  const before = await readMoney(cash);

  await trade(page, "TSLA", "3", "buy");
  await expect(page.getByTestId("trade-success")).toBeVisible();
  await expect(page.getByTestId("position-row-TSLA")).toBeVisible();
  await expect(page.getByTestId("position-qty-TSLA")).toHaveText("3");
  await expect.poll(() => readMoney(cash)).toBeLessThan(before);
});

test("sell shares: cash increases, position updates then disappears", async ({ page }) => {
  await page.goto("/");
  const cash = page.getByTestId("cash-balance");
  await expect(cash).not.toHaveText("--");

  await trade(page, "TSLA", "3", "buy");
  await expect(page.getByTestId("position-qty-TSLA")).toHaveText("3");
  const afterBuy = await readMoney(cash);

  await trade(page, "TSLA", "1", "sell");
  await expect(page.getByTestId("position-qty-TSLA")).toHaveText("2");
  await expect.poll(() => readMoney(cash)).toBeGreaterThan(afterBuy);
  const afterSell = await readMoney(cash);

  await trade(page, "TSLA", "2", "sell");
  await expect(page.getByTestId("position-row-TSLA")).toHaveCount(0);
  await expect.poll(() => readMoney(cash)).toBeGreaterThan(afterSell);
});

test("rejected trades show an error and change nothing", async ({ page }) => {
  await page.goto("/");
  const cash = page.getByTestId("cash-balance");
  await expect(cash).not.toHaveText("--");
  const before = await cash.textContent();

  await trade(page, "TSLA", "1", "sell");
  await expect(page.getByTestId("trade-error")).toBeVisible();

  await trade(page, "TSLA", "1000000", "buy");
  await expect(page.getByTestId("trade-error")).toBeVisible();
  await expect(page.getByTestId("position-row-TSLA")).toHaveCount(0);
  await expect(cash).toHaveText(before!);
});
