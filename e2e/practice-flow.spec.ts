import { expect, test } from "@playwright/test";

test("問題選択 → 攻防 → 振り返り", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "問題一覧" })).toBeVisible();

  // シード済み問題を開始
  await page.getByRole("button", { name: /#\d+ 隅の/ }).first().click();
  await expect(page.getByRole("heading", { name: /攻防練習/ })).toBeVisible();

  // 空点に着手(B2 = 出題領域内の空点)し KataGo の評価を待つ
  await page.locator('[data-vertex="B2"]').click();
  await expect(page.locator("ol li").first()).toContainText("B2", {
    timeout: 150_000,
  });

  // 振り返りページで手順と盤面を確認
  const url = page.url();
  const sessionId = url.split("/practice/")[1];
  await page.goto(`/review/${sessionId}`);
  await expect(page.getByRole("heading", { name: /振り返り/ })).toBeVisible();
  await expect(page.locator("ol li").first()).toContainText("あなた B2");
  await expect(page.locator("svg.board")).toBeVisible();
});
