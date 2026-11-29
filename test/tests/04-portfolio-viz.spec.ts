import { expect, test } from "@playwright/test";
import { closePosition, waitForPrice } from "./helpers";

test("heatmap renders positions colored by P&L; P&L chart has data", async ({ page, request }) => {
  for (const t of ["GOOGL", "AMZN"]) {
    await waitForPrice(request, t);
    await closePosition(request, t);
    const res = await request.post("/api/portfolio/trade", { data: { ticker: t, quantity: 2, side: "buy" } });
    expect(res.status()).toBe(200);
  }

  await page.goto("/");
  for (const t of ["GOOGL", "AMZN"]) {
    const cell = page.getByTestId(`heatmap-cell-${t}`);
    await expect(cell).toBeVisible();
    // Color must match the P&L sign the backend reports for this position.
    const portfolio = await (await request.get("/api/portfolio")).json();
    const pos = portfolio.positions.find((p: { ticker: string }) => p.ticker === t);
    const fill = await cell.locator("rect").getAttribute("fill");
    const dir = await cell.getAttribute("data-pnl");
    expect(fill).toMatch(dir === "up" ? /^rgba\(34,197,94/ : /^rgba\(239,68,68/);
    // The sign can flip between the two reads only if P&L is near zero.
    if (Math.abs(pos.pnl_percent) > 0.5) expect(dir).toBe(pos.pnl_percent >= 0 ? "up" : "down");
  }

  const chart = page.getByTestId("pnl-chart");
  await expect.poll(async () => Number(await chart.getAttribute("data-points"))).toBeGreaterThan(0);
  // A flat line has a zero-height box, so check the drawn path instead of visibility.
  await expect(chart.locator(".recharts-line-curve")).toHaveAttribute("d", /^M[\d.]+,[\d.]+[LC]/);

  for (const t of ["GOOGL", "AMZN"]) await closePosition(request, t);
});
