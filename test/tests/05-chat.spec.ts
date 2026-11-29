import { expect, test } from "@playwright/test";
import { closePosition, waitForPrice } from "./helpers";

test("mocked AI chat: buy executes and shows inline", async ({ page, request }) => {
  await waitForPrice(request, "AAPL");
  await closePosition(request, "AAPL");
  await page.goto("/");
  await expect(page.getByTestId("chat-panel")).toBeVisible();

  const messages = page.getByTestId("chat-message");
  const startCount = await messages.count();

  await page.getByTestId("chat-input").fill("Please buy some apple");
  await page.getByTestId("chat-send").click();

  await expect(messages.nth(startCount)).toHaveAttribute("data-role", "user");
  const reply = messages.nth(startCount + 1);
  await expect(reply).toHaveAttribute("data-role", "assistant");
  await expect(reply).toContainText("AAPL");
  const action = reply.getByTestId("chat-action");
  await expect(action).toHaveAttribute("data-status", "ok");
  await expect(action).toContainText("BUY 1 AAPL");
  await expect(page.getByTestId("chat-loading")).toHaveCount(0);

  await expect(page.getByTestId("position-qty-AAPL")).toHaveText("1");

  // History is restored after a reload.
  await page.reload();
  await expect(page.getByTestId("chat-action").last()).toContainText("BUY 1 AAPL");
});

test("mocked AI chat: failed trade shows an error inline", async ({ page, request }) => {
  await closePosition(request, "AAPL");
  await page.goto("/");
  await page.getByTestId("chat-input").fill("sell it all");
  await page.getByTestId("chat-send").click();
  const action = page.getByTestId("chat-message").last().getByTestId("chat-action");
  await expect(action).toHaveAttribute("data-status", "error");
  await expect(action).toContainText("FAILED");
});

test("chat panel collapses and reopens", async ({ page }) => {
  await page.goto("/");
  await page.getByTestId("chat-toggle").click();
  await expect(page.getByTestId("chat-panel")).toHaveCount(0);
  await page.getByTestId("chat-toggle").click();
  await expect(page.getByTestId("chat-panel")).toBeVisible();
});
