import { expect, test } from "@playwright/test";

test("add and remove a ticker from the watchlist", async ({ page, request }) => {
  await page.goto("/");
  await expect(page.getByTestId("watchlist-row-AAPL")).toBeVisible();

  await page.getByTestId("watchlist-add-input").fill("amd");
  await page.getByTestId("watchlist-add-button").click();
  const row = page.getByTestId("watchlist-row-AMD");
  await expect(row).toBeVisible();
  // The simulator invents a price for a newly tracked ticker.
  await expect(page.getByTestId("watchlist-price-AMD")).not.toHaveText("--", { timeout: 15_000 });
  await expect(page.getByTestId("watchlist-add-input")).toHaveValue("");

  // Persisted on the backend: survives a reload.
  await page.reload();
  await expect(row).toBeVisible();

  await page.getByTestId("watchlist-remove-AMD").click();
  await expect(row).toHaveCount(0);
  const list = await (await request.get("/api/watchlist")).json();
  expect(list.map((w: { ticker: string }) => w.ticker)).not.toContain("AMD");
});

test("invalid ticker shows an error", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("watchlist-add-input").fill("12");
  await page.getByTestId("watchlist-add-button").click();
  await expect(page.getByTestId("watchlist-error")).toBeVisible();
});
