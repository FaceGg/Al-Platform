import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { describe, expect, it } from "vitest";
import { translations } from "./i18n";

// Numeric keys are development weeks; string keys ("p1".."p6") are AutoML
// Agent phases, mirroring the backend PHASE_TEST_MODULES registry.
const weekTestFiles: Record<number | string, string[]> = {
  1: [
    "./api/auth.test.ts",
    "./api/client.test.ts",
    "./components/AppLayout.test.tsx",
    "./moduleImports.test.ts",
    "./weekAcceptance.test.ts",
  ],
  2: [
    "./api/workflowVersions.test.ts",
    "./pages/WorkspacePage.test.tsx",
    "./stores/workflowStore.test.ts",
  ],
  3: [
    "./api/datasets.test.ts",
    "./api/training.test.ts",
    "./pages/DataManagePage.test.tsx",
    "./pages/TrainingJobsPage.test.tsx",
  ],
  4: [
    "./api/templates.test.ts",
    "./components/workspace/CustomNode.test.ts",
    "./components/workspace/NodeConfigPanel.test.tsx",
    "./pages/TemplateWizardPage.test.tsx",
  ],
  6: [
    "./api/experiments.test.ts",
  ],
  8: [
    "./api/modelRegistry.test.ts",
    "./pages/ModelLibraryPage.test.tsx",
  ],
  10: [
    "./api/agentSkills.test.ts",
    "./api/securityNotifications.test.ts",
    "./components/NotificationCenter.test.tsx",
    "./pages/AgentSkillsPage.test.tsx",
    "./pages/AgentSkillReposPage.test.tsx",
    "./pages/NotificationManagementPage.test.tsx",
    "./pages/ProjectDetailPage.test.tsx",
    "./pages/ProjectGovernanceTabs.test.tsx",
    "./utils/agentSkillFiles.test.ts",
    "./utils/safeHtml.test.ts",
  ],
  12: [
    "./api/spotWeldQuality.test.ts",
    "./components/AppLayoutUsername.test.tsx",
    "./components/ClusterPreviewPanel.test.tsx",
    "./components/DeleteConfirmation.test.tsx",
    "./components/LabelSchemaEditor.test.tsx",
    "./components/PageErrorBoundary.test.tsx",
    "./components/PreviewDrawer.test.tsx",
    "./components/TableRowAction.test.tsx",
    "./components/TypeToDeleteModal.test.tsx",
    "./components/spotWeld/WaveformPanel.test.tsx",
    "./components/workspace/CustomNode.test.tsx",
    "./components/workspace/NodeConfigPanel.export.test.tsx",
    "./components/workspace/NodeConfigPanel.join.test.tsx",
    "./components/workspace/NodeConfigPanel.required.test.tsx",
    "./components/workspace/OperatorPanel.test.tsx",
    "./components/workspace/workflowExport.test.ts",
    "./pages/AnnotationPage.test.tsx",
    "./pages/APIMarketplacePage.test.tsx",
    "./pages/AutoMLPage.test.tsx",
    "./pages/AutoMLTaskPage.progress.test.tsx",
    "./pages/ComputeResourcePage.test.tsx",
    "./pages/DashboardPage.test.tsx",
    "./pages/DataAnnotationPage.test.tsx",
    "./pages/KnowledgeBasePage.test.tsx",
    "./pages/KnowledgeGraphPage.test.tsx",
    "./components/kg/kg.test.tsx",
    "./pages/AutoMLTaskPage.test.tsx",
    "./pages/LoginPage.test.tsx",
    "./pages/MonitorPage.test.tsx",
    "./pages/OrchestrationPage.test.tsx",
    "./pages/ProjectListPage.test.tsx",
    "./pages/RegisterPage.test.tsx",
    "./pages/UserManagementPage.test.tsx",
    "./stores/themeContext.test.tsx",
  ],
  13: [
    "./pages/KubernetesPage.test.tsx",
  ],
  14: [
    "./pages/JobRunsPage.test.tsx",
  ],
  15: [
    "./pages/NotebookPage.test.tsx",
    "./pages/ImageCatalogPage.test.tsx",
  ],
  16: [
    "./pages/ClusterGovernancePage.test.tsx",
  ],
  17: [
    "./api/annotationReturns.test.ts",
    "./api/annotatorAssignments.test.ts",
    "./api/annotationTasks.test.ts",
    "./api/labelSchemas.test.ts",
    "./api/models.test.ts",
    "./api/modelExports.test.ts",
    "./components/loop/FleetShardPanel.test.tsx",
    "./components/model/AnomalyRecalibrationPanels.test.tsx",
    "./pages/DemoLoopPage.test.tsx",
    "./pages/DemoLoopDetailPage.test.tsx",
    "./pages/AIChatPage.test.tsx",
    "./components/AssignmentDialog.test.tsx",
    "./components/AutomaticAnnotationStrategyEditor.test.tsx",
    "./components/ReturnAcceptancePanel.test.tsx",
    "./components/AnnotationCommentModerationPanel.test.tsx",
    "./components/ReturnBatchList.test.tsx",
    "./utils/time.test.ts",
    "./utils/uuid.test.ts",
  ],
  p1: [
    "./api/llmProfiles.test.ts",
    "./pages/LLMGatewayPage.test.tsx",
    // Tokens 用量页按用途展示翻译（2026-12-23 用户反馈：原始标识不可读）
    "./pages/LLMUsageStatsPage.test.tsx",
  ],
  p6: [
    "./pages/KnowledgeCenterPage.test.tsx",
    "./pages/PromptTemplatesPage.test.tsx",
    "./i18n/parity.test.ts",
    // 知识中心表格的对话 API 发布入口（2026-12-23 问答 API 访问令牌批次）
    "./components/KnowledgeCenterContent.test.tsx",
    // 平台级关闭浏览器输入历史下拉（2026-12-28 任务名称弹以往记录报障）
    "./utils/formAutocomplete.test.ts",
  ],
  frontend_v2: [
    "./pages/PortalPage.test.tsx",
    "./pages/AgentCenterPage.test.tsx",
    "./pages/AgentRunDetailPage.test.tsx",
    "./pages/AlgoOverviewPage.test.tsx",
    "./pages/InfraOverviewPage.test.tsx",
    "./pages/SystemSettingsPage.test.tsx",
    "./components/AgentModelingWizard.test.tsx",
    "./components/ChatToolsPanel.test.tsx",
    "./components/PageHeading.test.tsx",
    "./hooks/useAdaptivePolling.test.tsx",
  ],
  // 补齐路线第一批 F1（2026-11-25）：质量管理板块三页 + 帮助中心
  gap_batch_f1: [
    "./pages/QualityPages.test.tsx",
  ],
  // 补齐路线第一批 F2（2026-11-26）：预警中心 / 处置工作台 / SOP 维护 / 闭环证据总览；
  // F3：质量驾驶舱 / 实时生产监控 / 趋势与帕累托；F4：SPC 过程控制 / 漂移监控
  gap_batch_f2a: [
    "./pages/QualityAlertPages.test.tsx",
    "./components/evidence/EvidenceOverviewDrawer.test.tsx",
    "./pages/QualityMonitorPages.test.tsx",
    "./pages/QualitySpcDriftPages.test.tsx",
  ],
  // 补齐路线第二批 S1（2026-11-26）：审批中心 + 动作审计（AppLayout 顶栏
  // 审批入口的断言并入其既有登记组，本组只登记两个新页面测试）
  gap_batch_s1: [
    "./pages/ApprovalCenterPage.test.tsx",
    "./pages/AgentActionAuditPage.test.tsx",
  ],
  // 补齐路线第三批 T1–T3（2026-11-26/27）：质量体系十页骨架与空态引导
  gap_batch_b3: [
    "./pages/QualityQmsPages.test.tsx",
  ],
  // V2PageFrame 标题防重（2026-11-27 用户实测：质量管理板块 20 页双重标题）
  fix_v2_frame_heading: [
    "./components/V2PageFrame.test.tsx",
  ],
  // 补齐路线第四波前端三阶段（2026-11-28）：S2b 发布治理面板 /
  // S4 审计问答页 + B2-04 可信度面板 / S3 标注质量面板（标注页内页签）
  gap_wave4_frontends: [
    "./pages/ReleaseGovernancePage.test.tsx",
    "./pages/AuditQaPage.test.tsx",
    "./components/ModelTrustPanel.test.tsx",
    "./components/annotation/LabelQualityPanel.test.tsx",
  ],
};

const discoveredTestFiles = Object.keys(
  import.meta.glob("./**/*.test.{ts,tsx}"),
).concat("./weekAcceptance.test.ts").sort();

describe("frontend acceptance manifest", () => {
  it("assigns every test file to exactly one development week", () => {
    const assigned = Object.values(weekTestFiles).flat();
    expect(new Set(assigned).size).toBe(assigned.length);
    expect(assigned.sort()).toEqual(discoveredTestFiles);
  });

  it("keeps every completed week represented", () => {
    for (const week of [1, 2, 3, 4, 6, 8, 10]) {
      expect(weekTestFiles[week].length).toBeGreaterThan(0);
    }
  });

  it("keeps security notification and project governance translations symmetric", () => {
    const paths = (value: Record<string, unknown>, prefix = ""): string[] => Object.entries(value)
      .flatMap(([key, child]) => {
        const path = prefix ? `${prefix}.${key}` : key;
        return child && typeof child === "object" && !Array.isArray(child)
          ? paths(child as Record<string, unknown>, path)
          : [path];
      })
      .sort();

    for (const section of ["securityNotifications", "projectGovernance"] as const) {
      expect(translations.zh[section]).toBeDefined();
      expect(paths(translations.zh[section])).toEqual(paths(translations.en[section]));
    }
  });

  it("uses an explicit, overrideable Python command for browser acceptance", () => {
    const config = readFileSync(resolve(process.cwd(), "playwright.config.ts"), "utf-8");
    const resolver = readFileSync(
      resolve(process.cwd(), "e2e", "pythonExecutable.ts"),
      "utf-8",
    );

    expect(resolver).toContain("ML_PLATFORM_PYTHON");
    expect(config).toContain("const pythonCommand");
    expect(config).toContain("`${pythonCommand} -m uvicorn app.main:app");
    expect(config).toContain("`${pythonCommand} -m uvicorn app.inference_runtime.app");
  });

  it("uses one overrideable Python resolver for browser services and fixtures", () => {
    const config = readFileSync(resolve(process.cwd(), "playwright.config.ts"), "utf-8");
    const fixture = readFileSync(
      resolve(process.cwd(), "e2e", "model-inference.spec.ts"),
      "utf-8",
    );

    expect(config).toContain('from "./e2e/pythonExecutable"');
    expect(fixture).toContain('from "./pythonExecutable"');
    expect(fixture).toContain("resolveE2ePython()");
    expect(fixture).not.toContain('execFileSync("python"');
  });

  it("uses an explicit external Week 12 stack without starting local browser services", () => {
    const config = readFileSync(resolve(process.cwd(), "playwright.config.ts"), "utf-8");
    const spec = readFileSync(
      resolve(process.cwd(), "e2e", "week12-acceptance.spec.ts"),
      "utf-8",
    );

    expect(config).toContain(
      'const externalAcceptanceBaseUrl = process.env.WEEK12_ACCEPTANCE_BASE_URL?.trim();',
    );
    expect(config).toContain(
      'const useExternalAcceptanceStack = process.env.RUN_WEEK12_BROWSER_ACCEPTANCE === "1"',
    );
    expect(config).toContain("webServer: useExternalAcceptanceStack ? undefined : [");
    expect(config).toContain('outputDir: externalAcceptanceEvidenceDir');
    expect(config).toContain('trace: useExternalAcceptanceStack ? "on" : "on-first-retry"');
    expect(config).toContain('const externalAcceptanceReportPath = path.join(');
    expect(config).toContain('["json", { outputFile: externalAcceptanceReportPath }]');
    expect(spec).toContain('fixtureMinioEndpoint: environmentValue("WEEK12_FIXTURE_MINIO_ENDPOINT")');
    expect(spec).toContain('MINIO_ENDPOINT: required(');
    expect(spec).toContain('"WEEK12_FIXTURE_MINIO_ENDPOINT",');
  });

  it("keeps every secondary notification role context on the configured acceptance stack", () => {
    const spec = readFileSync(
      resolve(process.cwd(), "e2e", "security-notifications.spec.ts"),
      "utf-8",
    );

    expect(spec).not.toContain("http://127.0.0.1:5173");
    expect(spec).toContain("const acceptanceBaseUrl = new URL(page.url()).origin;");
    expect(spec).toContain(
      "const viewerContext = await browser.newContext({ baseURL: acceptanceBaseUrl });",
    );
    expect(spec).toContain(
      "const outsiderContext = await browser.newContext({ baseURL: acceptanceBaseUrl });",
    );
  });
});
