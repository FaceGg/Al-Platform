import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { App as AntApp } from "antd";
import { beforeEach, describe, expect, it, vi } from "vitest";
import PromptTemplatesPage from "./PromptTemplatesPage";
import type { PromptTemplate } from "../api/promptTemplates";

const mocks = vi.hoisted(() => ({
  listPromptTemplates: vi.fn(),
  createPromptTemplate: vi.fn(),
  deletePromptTemplate: vi.fn(),
  usePromptTemplate: vi.fn(),
  PROMPT_STAGES: ["analysis", "feature", "modeling", "evaluation"],
  PROMPT_STAGE_LABELS: {
    analysis: { zh: "分析", en: "Analysis" },
    feature: { zh: "特征", en: "Feature" },
    modeling: { zh: "建模", en: "Modeling" },
    evaluation: { zh: "评审", en: "Review" },
  } as Record<string, { zh: string; en: string }>,
  promptStageLabel: (stage: string, zh: boolean) =>
    (mocks.PROMPT_STAGE_LABELS[stage]?.[zh ? "zh" : "en"]) ?? stage,
}));

vi.mock("../components/AppLayout", () => ({ default: ({ children }: any) => <>{children}</> }));
vi.mock("../api/promptTemplates", () => mocks);
vi.mock("../api/client", () => ({
  default: {},
  formatApiError: (_error: unknown, fallback: string) => fallback,
}));
vi.mock("../i18n", () => ({
  useI18n: () => ({
    lang: "zh",
    t: {
      ptpl: {
        title: "提示词模板", refresh: "刷新", create: "新建模板",
        createOk: "模板已创建", createFailed: "创建失败", deleteOk: "已删除",
        loadFailed: "加载失败", deleteConfirm: "确认删除该模板？",
        useOk: "已复制到剪贴板", useFailed: "复制失败",
        use: "使用", del: "删除", save: "保存", cancel: "取消",
        colName: "名称", colStage: "阶段", colContent: "内容",
        colUsage: "使用次数", colActions: "操作", copyFailFallback: "请手动复制",
        namePlaceholder: "模板名称", contentPlaceholder: "提示词内容",
        tabAll: "全部",
      },
      common: { cancel: "取消" },
    },
  }),
}));

const makeTemplate = (overrides: Partial<PromptTemplate> = {}): PromptTemplate => ({
  id: "tpl-1",
  name: "聚焦扭矩偏差",
  stage: "analysis",
  content: "重点关注扭矩-目标偏差与上下裕度",
  project_id: null,
  usage_count: 3,
  ...overrides,
});

beforeEach(() => {
  vi.clearAllMocks();
  mocks.listPromptTemplates.mockResolvedValue([
    makeTemplate(),
    makeTemplate({ id: "tpl-2", name: "补齐缺失列", stage: "feature", usage_count: 1 }),
    makeTemplate({ id: "tpl-3", name: "白名单收敛", stage: "modeling", usage_count: 0 }),
  ]);
});

describe("PromptTemplatesPage", () => {
  it("renders templates with usage count", async () => {
    render(
      <AntApp>
        <PromptTemplatesPage />
      </AntApp>
    );
    expect(await screen.findByText("聚焦扭矩偏差")).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
  });

  it("renders stage tabs with per-stage counts and Chinese stage tag", async () => {
    render(
      <AntApp>
        <PromptTemplatesPage />
      </AntApp>
    );
    const tabs = await screen.findByRole("tablist");
    expect(within(tabs).getByText("全部 (3)")).toBeInTheDocument();
    expect(within(tabs).getByText("分析 (1)")).toBeInTheDocument();
    expect(within(tabs).getByText("特征 (1)")).toBeInTheDocument();
    expect(within(tabs).getByText("建模 (1)")).toBeInTheDocument();
    expect(within(tabs).getByText("评审 (0)")).toBeInTheDocument();
    // 阶段列用共享中文标签而非英文原始值
    expect(await screen.findByText("分析")).toBeInTheDocument();
  });

  it("filters rows by the active stage tab and restores on 全部", async () => {
    render(
      <AntApp>
        <PromptTemplatesPage />
      </AntApp>
    );
    await screen.findByText("聚焦扭矩偏差");
    fireEvent.click(screen.getByRole("tab", { name: "特征 (1)" }));
    await waitFor(() => expect(screen.queryByText("聚焦扭矩偏差")).not.toBeInTheDocument());
    expect(screen.getByText("补齐缺失列")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("tab", { name: "全部 (3)" }));
    await waitFor(() => expect(screen.getByText("聚焦扭矩偏差")).toBeInTheDocument());
    expect(screen.getByText("白名单收敛")).toBeInTheDocument();
  });

  it("loads all templates in one request without a stage param", async () => {
    render(
      <AntApp>
        <PromptTemplatesPage />
      </AntApp>
    );
    await screen.findByText("聚焦扭矩偏差");
    await waitFor(() => expect(mocks.listPromptTemplates).toHaveBeenCalledWith());
  });

  it("use button copies content and bumps counter", async () => {
    mocks.usePromptTemplate.mockResolvedValue(makeTemplate({ usage_count: 4 }));
    Object.assign(navigator, {
      clipboard: { writeText: vi.fn().mockResolvedValue(undefined) },
    });
    render(
      <AntApp>
        <PromptTemplatesPage />
      </AntApp>
    );
    const row = (await screen.findByText("聚焦扭矩偏差")).closest("tr") as HTMLElement;
    fireEvent.click(within(row).getByText("使用"));
    await waitFor(() => expect(mocks.usePromptTemplate).toHaveBeenCalledWith("tpl-1"));
    await waitFor(() =>
      expect(navigator.clipboard.writeText).toHaveBeenCalledWith("重点关注扭矩-目标偏差与上下裕度")
    );
  });

  it("deletes after confirmation", async () => {
    mocks.deletePromptTemplate.mockResolvedValue(undefined);
    render(
      <AntApp>
        <PromptTemplatesPage />
      </AntApp>
    );
    const row = (await screen.findByText("聚焦扭矩偏差")).closest("tr") as HTMLElement;
    fireEvent.click(within(row).getByText("删除"));
    fireEvent.click(await screen.findByRole("button", { name: /^(OK|确\s*定)$/ }));
    await waitFor(() => expect(mocks.deletePromptTemplate).toHaveBeenCalledWith("tpl-1"));
  });
});
