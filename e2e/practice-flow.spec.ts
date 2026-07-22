import { expect, test } from "@playwright/test";

test("問題選択 → 攻防 → 感想戦", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "問題一覧" })).toBeVisible();

  // 先頭の問題カードを開始
  await page.getByRole("button", { name: /#\d+ (攻め|守り)/ }).first().click();
  await expect(page.getByRole("heading", { name: /攻防練習/ })).toBeVisible();

  // 練習中は評価が表示されないことを確認
  await expect(page.getByText(/評価は決着後の感想戦で/)).toBeVisible();

  // 空点に着手(B2 = 出題領域内の空点)。KataGo の応手で 2 手進む
  await page.locator('[data-vertex="B2"]').click();
  await expect(page.getByText(/第 2 手/)).toBeVisible({ timeout: 150_000 });
  await expect(page.getByText(/損/)).toHaveCount(0); // 即時評価なし

  // 「終了して感想戦へ」→ 結果スタンプ演出 → 感想戦
  await page.getByRole("button", { name: "終了して感想戦へ" }).click();
  const splash = page.locator(".result-splash");
  await expect(splash).toBeVisible({ timeout: 60_000 });
  await expect(splash.locator(".splash-label")).toHaveText(/最善|許容|失敗/);
  await expect(splash).toBeHidden({ timeout: 10_000 }); // 自動で閉じる
  await expect(page.getByRole("heading", { name: /感想戦/ }))
    .toBeVisible({ timeout: 60_000 });
  await expect(page.getByText(/結果:/)).toBeVisible();
  const firstMove = page.locator("ol.move-list li").first();
  await expect(firstMove).toContainText("あなた B2");
  await expect(firstMove).toContainText("損");
  await expect(page.locator("svg.board")).toBeVisible();

  // 局面を選ぶと候補手マークが盤上に表示される(検討モードの候補手 GUI)
  await firstMove.click();
  await expect(page.locator("g.candidate").first()).toBeVisible();

  // 練習ページをリロードしても復元される(遷移バグの回帰確認)
  const reviewUrl = page.url();
  const sessionId = reviewUrl.split("/review/")[1];
  await page.goto(`/practice/${sessionId}`);
  // 終了済みセッションは感想戦へ自動リダイレクト
  await expect(page.getByRole("heading", { name: /感想戦/ }))
    .toBeVisible({ timeout: 30_000 });
});
