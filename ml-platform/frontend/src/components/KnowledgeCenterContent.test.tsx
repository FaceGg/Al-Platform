import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import KnowledgeCenterContent from "./KnowledgeCenterContent";

const { get, post } = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));

vi.mock("../api/client", () => ({ default: { get, post, patch: vi.fn(), delete: vi.fn() } }));
vi.mock("../api/knowledgeCenter", () => ({
  listBindings: vi.fn(() => Promise.resolve([])),
  listExperience: vi.fn(() => Promise.resolve([])),
  patchBinding: vi.fn(),
  annotateExperience: vi.fn(),
  retireExperience: vi.fn(),
}));
vi.mock("../api/llmProfiles", () => ({
  listLlmProfiles: vi.fn(() => Promise.resolve([
    { id: "pf-1", name: "档案A", enabled: true },
    { id: "pf-2", name: "档案B", enabled: false },
  ])),
}));
vi.mock("react-router-dom", () => ({ useNavigate: () => vi.fn() }));
vi.mock("../i18n", () => ({
  useI18n: () => ({
    lang: "zh",
    t: {
      common: { cancel: "取消" },
      kbcenter: new Proxy({}, { get: (_t, key: string) => (key === "systemPartitionName" ? "系统分区" : String(key)) }),
    },
  }),
}));

// i18n mock 用 Proxy 回键名——断言按键名走，不写中文文案
const tStub = { common: { cancel: "取消" }, kbcenter: new Proxy({}, { get: (_t: any, key: string) => (key === "systemPartitionName" ? "系统分区" : String(key)) }) } as any;

const baseGets = (kbStatus = "published") => {
  get.mockImplementation((url: string) => {
    if (url === "/knowledge/bases") {
      return Promise.resolve({ data: { items: [{ id: "kb-1", name: "工艺知识库", description: "点焊", document_count: 3 }] } });
    }
    if (url === "/platform/apis") {
      return Promise.resolve({ data: { items: kbStatus
        ? [{ id: "api-1", source_kind: "chat", source_id: "kb-1", status: kbStatus }]
        : [] } });
    }
    return Promise.resolve({ data: { items: [] } });
  });
};

describe("KnowledgeCenterContent 对话 API 发布入口", () => {
  beforeEach(() => {
    get.mockReset();
    post.mockReset();
  });

  it("已发布的知识库显示发布标签与「下线 API」，点击调 offline", async () => {
    baseGets("published");
    post.mockResolvedValue({ data: {} });
    render(<KnowledgeCenterContent t={tStub} />);

    expect(await screen.findByText("工艺知识库")).toBeInTheDocument();
    expect(await screen.findByText("kb_api_published")).toBeInTheDocument();
    // 2026-12-24 操作列短标签（悬停 Tooltip 见全名）
    fireEvent.click(await screen.findByRole("button", { name: /kb_offline_short/ }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/platform/apis/publish/chat/kb-1/offline"));
  });

  it("未发布的知识库经发布弹窗（多选库+模型档案）联合发布", async () => {
    baseGets("");
    post.mockResolvedValue({ data: { id: "api-new", name: "联合 对话" } });
    render(<KnowledgeCenterContent t={tStub} />);

    // 点行按钮（短标签）→ 打开发布弹窗（当前库预选）→ 提交 → 调多库发布端点
    fireEvent.click(await screen.findByRole("button", { name: /kb_publish_short/ }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.click(within(dialog).getByRole("button", { name: /kb_publish_short/ }));
    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/platform/apis/publish/chat",
      {
        kb_ids: ["kb-1"],
        gen_params: { thinking_level: null, temperature: null, max_tokens: null },
      },
    ));
    expect(await screen.findByText(/kb_publish_ok/)).toBeInTheDocument();
  });
});
