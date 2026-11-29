import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";

// A real disconnect: restart the app container (data persists in its volume).
// Browser offline emulation does not cut an open localhost EventSource.
const CONTAINER = process.env.E2E_CONTAINER;

test("SSE resilience: disconnect and reconnect", async ({ page }) => {
  test.skip(!CONTAINER, "E2E_CONTAINER not set (run via run_e2e.sh)");
  test.setTimeout(60_000);
  await page.goto("/");
  const status = page.getByTestId("connection-status");
  await expect(status).toHaveAttribute("data-status", "connected");

  execFileSync("docker", ["stop", "-t", "1", CONTAINER!]);
  await expect(status).not.toHaveAttribute("data-status", "connected");

  execFileSync("docker", ["start", CONTAINER!]);
  await expect(status).toHaveAttribute("data-status", "connected", { timeout: 30_000 });

  // Prices keep streaming after the reconnect.
  const price = page.getByTestId("watchlist-price-AAPL");
  const now = await price.textContent();
  await expect(price).not.toHaveText(now!, { timeout: 15_000 });
});
