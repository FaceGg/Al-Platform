import { expect, test } from "@playwright/test";

async function login(page: import("@playwright/test").Page) {
  await page.goto("/login");
  await page.getByPlaceholder("用户名").fill("admin");
  await page.getByPlaceholder("密码").fill("admin123");
  // Wait out the SPA re-render right after goto: clicking on a remounted form
  // silently loses the submit on slow machines.
  await page.waitForTimeout(500);
  await page.locator('button[type="submit"]').click();
  await expect(page).toHaveURL(/\/$/);
}

test("loads every core authenticated route without redirecting or blank rendering", async ({ page }) => {
  const duplicateApiRequests: string[] = [];
  page.on("response", (response) => {
    if (response.status() >= 400 && response.url().includes("/api/api/")) {
      duplicateApiRequests.push(`${response.status()} ${response.url()}`);
    }
  });
  await login(page);

  for (const route of [
    "/", "/projects", "/data", "/automl", "/training", "/models",
    "/knowledge", "/knowledge-graph", "/monitor", "/chat", "/compute",
    // /api-marketplace 单列并锁整页加载（2026-12-17）：vite 代理 key 曾为裸
    // '/api'，前缀匹配把本路由吞进后端代理 → 整页加载/F5 404；r21 门禁 e2e
    // 因此被迫绕行侧边栏导航。修复后整页 goto 必须直达页面。
    "/api-marketplace",
  ]) {
    await page.goto(route);
    await expect(page).toHaveURL(new RegExp(`${route === "/" ? "" : route}$`));
    await expect(page).toHaveTitle("灵工 Linkraft");
    await expect(page.locator("#root")).toContainText("灵工");
    await expect(page.locator("#root")).not.toContainText("Something went wrong");
  }

  expect(duplicateApiRequests).toEqual([]);
});
