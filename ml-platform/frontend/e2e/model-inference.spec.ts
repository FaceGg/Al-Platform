import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";
import path from "node:path";
import { resolveE2ePython } from "./pythonExecutable";

type SeededInferenceSources = {
  model_library_ids: string[];
  model_library_names: string[];
};

type RolloutFixtureResult = {
  state: string;
  current_step: number;
};

const fixtureDatabaseUrl = process.env.DATABASE_URL?.trim() || `sqlite:///${path
  .resolve(import.meta.dirname, "../../../temp_test/playwright_e2e.db")
  .replaceAll("\\", "/")}`;

// 播种夹具的存储根必须与后端 webServer 一致：后端根=ARTIFACT_STORAGE_DIR
// （playwright.config 的 standardArtifactDir=仓库根/temp_test/playwright-artifacts）。
// 夹具在 frontend/e2e 目录下，须三层 .. 才到仓库根——两层会多出 ml-platform
// 一层，与后端根错位，local 存储的根包含校验（17370ef8）在注册物化时拒之
// 门外（run 49730619813：409 MODEL_REGISTRY_FAILED 掩盖真因）。
const fixtureArtifactDir = process.env.ARTIFACT_STORAGE_DIR?.trim()
  || path.join(path.resolve(import.meta.dirname, "../../../temp_test"), "playwright-artifacts");

function runInferenceFixture<T>(name: string, ...args: string[]): T {
  const script = path.resolve(import.meta.dirname, "fixtures", name);
  return JSON.parse(execFileSync(resolveE2ePython(), [script, ...args], {
    encoding: "utf-8",
    env: {
      ...process.env,
      DATABASE_URL: fixtureDatabaseUrl,
      ARTIFACT_STORAGE_BACKEND: process.env.RUN_WEEK12_BROWSER_ACCEPTANCE === "1"
        ? process.env.ARTIFACT_STORAGE_BACKEND || "local"
        : "local",
      ARTIFACT_STORAGE_DIR: fixtureArtifactDir,
      INFERENCE_RUNTIME_URL: "http://127.0.0.1:7000",
      INFERENCE_INTERNAL_SECRET: "playwright-inference-secret-at-least-32-bytes",
    },
  })) as T;
}

// ModelLibraryPage v2 重写（2026-11-05）：发布运维抽屉仍暴露 dialog role
// （标题 `发布运维: <name>` 不变）；访问令牌链路重命名（创建 API 密钥→
// 创建访问令牌 / 密钥明文→令牌明文 / 关闭已创建密钥→关闭已创建令牌）；
// 新建发布表单新增策略 Select（默认 canary 无需交互）；部署行动作新增
// 「部署信息」；其余流程（注册/批准/启动/新建发布/暂停恢复回滚/在线测试/
// viewer 只读断言）与原生命周期一致。后端级 release lifecycle 回归由
// production-integration job 覆盖。
test("model registry production release lifecycle", async ({ page, browser }) => {
  const unique = Date.now();
  // 临时诊断（提交后移除）
  page.on("response", (response) => {
    if (response.status() >= 400) {
      console.log(`[diag] HTTP ${response.status()} ${response.request().method()} ${response.url()}`);
      response.text().then((body) => console.log(`[diag] body: ${body.slice(0, 300)}`)).catch(() => {});
    }
  });
  const projectName = `Inference E2E ${unique}`;
  const modelName = `Weld fault ${unique}`;
  const deploymentName = `line-${unique}`;
  const viewer = {
    username: `inference-viewer-${unique}`,
    password: ["viewer-e2e", "pass"].join("-"),
  };

  await page.goto("/login");
  await page.getByPlaceholder("用户名").fill("admin");
  await page.getByPlaceholder("密码").fill("admin123");
  // Wait out the SPA re-render right after goto: clicking on a remounted form
  // silently loses the submit on slow machines.
  await page.waitForTimeout(500);
  await page.locator('button[type="submit"]').click();
  await expect(page).toHaveURL(/\/$/);

  const viewerRegistration = await page.evaluate(async (candidate) => {
    const response = await fetch("/api/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(candidate),
    });
    return { status: response.status, body: await response.json() };
  }, viewer);
  expect(viewerRegistration.status).toBe(200);

  const projectResponse = await page.evaluate(async (name) => {
    const token = localStorage.getItem("token") || "";
    const response = await fetch("/api/projects", {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify({ name, description: "Inference browser acceptance" }),
    });
    return { status: response.status, body: await response.json() };
  }, projectName);
  expect(projectResponse.status).toBe(201);
  const projectId = String(projectResponse.body.id);

  const membershipStatus = await page.evaluate(async ({ projectId, username }) => {
    const token = localStorage.getItem("token") || "";
    const response = await fetch(`/api/projects/${projectId}/members`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: JSON.stringify({ username, role: "viewer" }),
    });
    return response.status;
  }, { projectId, username: viewer.username });
  expect(membershipStatus).toBe(201);

  const sources = runInferenceFixture<SeededInferenceSources>("seed_inference_model.py", projectId);
  expect(sources.model_library_ids).toHaveLength(2);
  const [v1SourceName, v2SourceName] = sources.model_library_names;

  await page.goto("/models");
  await page.getByRole("combobox", { name: "项目" }).click();
  await page.getByText(new RegExp(projectName)).click();
  await page.getByRole("button", { name: "新建注册模型" }).click();
  const modelDialog = page.getByRole("dialog", { name: "新建注册模型" });
  await modelDialog.getByLabel("名称").fill(modelName);
  await modelDialog.getByRole("button", { name: "创建" }).click();

  const modelRow = page.getByRole("row", { name: new RegExp(modelName) });
  await expect(modelRow).toBeVisible();

  const registerAndApprove = async (sourceLabel: string, versionNumber: number) => {
    await modelRow.getByRole("button", { name: `注册版本 ${modelName}` }).click();
    const registerDialog = page.getByRole("dialog", { name: "注册版本" });
    // 来源训练模型是本项目模型库条目下拉，选项显示「名称（版本）」。
    // 不用 getByRole("option")：antd 的隐藏无障碍选项文本是原始 ID 且
    // 不可见，会 120s 超时；getByText 直接命中可见下拉项（week12 同款）。
    await registerDialog.getByRole("combobox", { name: /来源训练模型/ }).click();
    await page.getByText(new RegExp(sourceLabel)).click();
    await registerDialog.getByRole("button", { name: "注册版本" }).click();

    await modelRow.getByRole("button", { name: `版本 ${modelName}`, exact: true }).click();
    const versionDrawer = page.getByRole("dialog", { name: `${modelName} 版本` });
    await versionDrawer.getByRole("button", { name: `批准 版本 ${versionNumber}` }).click();
    const versionRow = versionDrawer.getByRole("row").filter({ hasText: `v${versionNumber}` });
    await expect(versionRow.getByText("已批准")).toBeVisible();
    await versionDrawer.getByRole("button", { name: /^(Close|关闭)$/ }).click();
  };

  await registerAndApprove(v1SourceName, 1);
  await registerAndApprove(v2SourceName, 2);

  await page.getByRole("tab", { name: "推理部署" }).click();
  await page.getByRole("button", { name: "新建部署" }).click();
  const deploymentDialog = page.getByRole("dialog", { name: "新建部署" });
  await deploymentDialog.locator("input#name").fill(deploymentName);
  await deploymentDialog.getByRole("combobox", { name: "* 版本" }).click();
  await page.getByText(`${modelName} v1`, { exact: true }).click();
  const deploymentResponsePromise = page.waitForResponse((response) =>
    response.request().method() === "POST"
    && response.url().includes(`/api/projects/${projectId}/inference-deployments`),
  );
  await deploymentDialog.getByRole("button", { name: "创建" }).click();
  const deploymentResponse = await deploymentResponsePromise;
  expect(deploymentResponse.status()).toBe(201);
  const deployment = await deploymentResponse.json() as { id: string };

  const deploymentRow = page.getByRole("row", { name: new RegExp(deploymentName) });
  await deploymentRow.getByRole("button", { name: `启动 ${deploymentName}` }).click();
  await expect(deploymentRow.getByText("运行中")).toHaveCount(2);

  const openOperations = async () => {
    await deploymentRow.getByRole("button", { name: `发布运维 ${deploymentName}` }).click();
    const drawer = page.getByRole("dialog", { name: `发布运维: ${deploymentName}` });
    await expect(drawer).toBeVisible();
    return drawer;
  };

  let operationsDrawer = await openOperations();
  await operationsDrawer.getByRole("button", { name: "新建发布" }).click();
  const rolloutDialog = page.getByRole("dialog", { name: "新建发布" });
  await rolloutDialog.getByRole("combobox", { name: "目标版本" }).click();
  await page.getByText(`${modelName} v2`, { exact: true }).click();
  const rolloutResponsePromise = page.waitForResponse((response) =>
    response.request().method() === "POST"
    && response.url().endsWith(`/api/inference-deployments/${deployment.id}/rollouts`),
  );
  await rolloutDialog.getByRole("button", { name: "创建" }).click();
  const rolloutResponse = await rolloutResponsePromise;
  expect(rolloutResponse.status()).toBe(201);
  const rollout = await rolloutResponse.json() as {
    id: string;
    state: string;
    targets: Array<{ weight_bps: number }>;
  };
  expect(rollout.state).toBe("pending");
  expect(rollout.targets).toEqual([expect.objectContaining({ weight_bps: 10000 })]);
  const pendingReleaseRow = operationsDrawer.getByRole("row").filter({ hasText: "待发布" });
  await expect(pendingReleaseRow).toContainText("100%");

  const preloaded = runInferenceFixture<RolloutFixtureResult>(
    "advance_inference_rollout.py",
    rollout.id,
    "preload",
  );
  expect(preloaded.state).toBe("progressing");
  await operationsDrawer.getByRole("button", { name: /^(Close|关闭)$/ }).click();
  operationsDrawer = await openOperations();

  await operationsDrawer.getByRole("button", { name: /^(Close|关闭)$/ }).click();

  // 访问令牌统一在 API 市场发放（41f0414f：外部调用收口，运维抽屉旧入口退役）。
  // 走真实用户路径：点侧边栏「API 市场」进页（/api-marketplace 以 /api 开头，
  // goto 整页加载会被 vite/nginx 的 /api 前缀代理吞成后端 404）。
  await page.getByRole("button", { name: /API\s*市场/ }).click();
  const apiRow = page.getByRole("row").filter({ hasText: deploymentName });
  await apiRow.getByRole("button", { name: "访问令牌" }).click();
  const keysModal = page.getByRole("dialog", { name: new RegExp(`访问令牌：${deploymentName}`) });
  await keysModal.getByRole("button", { name: "新建令牌" }).click();
  // 明文在告警与表格中各渲染一处——first() 避开 strict mode 撞名
  await expect(keysModal.getByText(/^mli_/).first()).toBeVisible();
  await keysModal.getByRole("button", { name: /^(Close|关闭)$/ }).click();
  await expect(keysModal).toBeHidden();
  // 返回部署页重开发布运维抽屉：整页加载后模型页状态重置（项目选择/选中
  // 模型丢失、页签未渲染）——按原始流程重进：选项目→点模型行→页签出现
  await page.goto("/models");
  await page.getByRole("combobox", { name: "项目" }).click();
  await page.getByText(new RegExp(projectName)).click();
  await page.getByRole("row", { name: new RegExp(modelName) }).click();
  await page.getByRole("tab", { name: "推理部署" }).click();
  operationsDrawer = await openOperations();

  const progressingReleaseRow = operationsDrawer.getByRole("row").filter({ hasText: "进行中" });
  await progressingReleaseRow.getByRole("button", { name: /^暂停 发布 / }).click();
  await page.getByRole("button", { name: "确认暂停" }).click();
  const pausedReleaseRow = operationsDrawer.getByRole("row").filter({ hasText: "已暂停" });
  await expect(pausedReleaseRow).toBeVisible();
  await pausedReleaseRow.getByRole("button", { name: /^恢复 发布 / }).click();
  await page.getByRole("button", { name: "确认恢复" }).click();
  await expect(operationsDrawer.getByRole("row").filter({ hasText: "进行中" })).toBeVisible();

  const completed = runInferenceFixture<RolloutFixtureResult>(
    "advance_inference_rollout.py",
    rollout.id,
    "complete",
  );
  expect(completed).toMatchObject({ state: "completed", current_step: 10000 });
  await operationsDrawer.getByRole("button", { name: /^(Close|关闭)$/ }).click();
  operationsDrawer = await openOperations();
  await expect(operationsDrawer.getByRole("row").filter({ hasText: "已完成" })).toContainText("100%");
  await operationsDrawer.getByRole("button", { name: /^(Close|关闭)$/ }).click();

  await deploymentRow.getByRole("button", { name: `在线测试 ${deploymentName}` }).click();
  const onlineTest = page.getByRole("dialog", { name: `在线测试: ${deploymentName}` });
  await onlineTest.getByLabel("JSON records").fill('[{"current":0,"voltage":0},{"current":9,"voltage":9}]');
  await onlineTest.getByRole("button", { name: "推理" }).click();
  await expect(onlineTest.getByText("v2", { exact: true })).toBeVisible();
  await onlineTest.getByRole("button", { name: /^(Close|关闭)$/ }).click();

  operationsDrawer = await openOperations();
  const completedReleaseRow = operationsDrawer.getByRole("row").filter({ hasText: "已完成" });
  await completedReleaseRow.getByRole("button", { name: /^回滚 发布 / }).click();
  await page.getByRole("button", { name: "确认回滚" }).click();
  await expect(operationsDrawer.getByRole("row").filter({ hasText: "已回滚" })).toBeVisible();
  await operationsDrawer.getByRole("button", { name: /^(Close|关闭)$/ }).click();

  await deploymentRow.getByRole("button", { name: `在线测试 ${deploymentName}` }).click();
  const rollbackPrediction = page.getByRole("dialog", { name: `在线测试: ${deploymentName}` });
  await rollbackPrediction.getByLabel("JSON records").fill('[{"current":0,"voltage":0}]');
  await rollbackPrediction.getByRole("button", { name: "推理" }).click();
  await expect(rollbackPrediction.getByText("v1", { exact: true })).toBeVisible();
  await rollbackPrediction.getByRole("button", { name: /^(Close|关闭)$/ }).click();

  const applicationOrigin = new URL(page.url()).origin;
  const viewerContext = await browser.newContext();
  try {
    const viewerPage = await viewerContext.newPage();
    await viewerPage.goto(`${applicationOrigin}/login`);
    await viewerPage.getByPlaceholder("用户名").fill(viewer.username);
    await viewerPage.getByPlaceholder("密码").fill(viewer.password);
    await viewerPage.locator('button[type="submit"]').click();
    await expect(viewerPage).toHaveURL(/\/$/);
    await viewerPage.goto(`${applicationOrigin}/models`);
    await viewerPage.getByRole("combobox", { name: "项目" }).click();
    await viewerPage.getByText(new RegExp(projectName)).click();
    await viewerPage.getByRole("tab", { name: "推理部署" }).click();
    const viewerDeploymentRow = viewerPage.getByRole("row", { name: new RegExp(deploymentName) });
    await expect(viewerDeploymentRow).toBeVisible();
    await expect(viewerDeploymentRow.getByRole("button", { name: `启动 ${deploymentName}` })).toHaveCount(0);
    await expect(viewerDeploymentRow.getByRole("button", { name: `停止 ${deploymentName}` })).toHaveCount(0);
    await viewerDeploymentRow.getByRole("button", { name: `发布运维 ${deploymentName}` }).click();
    const viewerOperations = viewerPage.getByRole("dialog", { name: `发布运维: ${deploymentName}` });
    await expect(viewerOperations).toBeVisible();
    await expect(viewerOperations.getByRole("button", { name: "新建发布" })).toHaveCount(0);
    await expect(viewerOperations.getByRole("button", { name: "创建访问令牌" })).toHaveCount(0);
    await expect(viewerOperations.getByRole("button", { name: /^回滚 发布 / })).toHaveCount(0);
  } finally {
    await viewerContext.close();
  }
});
