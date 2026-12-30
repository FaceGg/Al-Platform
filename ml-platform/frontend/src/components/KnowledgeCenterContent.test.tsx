import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import KnowledgeCenterContent from "./KnowledgeCenterContent";

const { get, post, navigate } = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), navigate: vi.fn() }));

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
    { id: "pf-1", name: "档案A", enabled: true, provider_group: "DeepSeek", model_id: "deepseek-v4-pro", is_default: false, api_url: "https://api.deepseek.com/v1", temperature: 0.5 },
  ])),
}));
vi.mock("react-router-dom", () => ({ useNavigate: () => navigate }));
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
        ? [{ id: "api-1", source_kind: "chat", source_id: "kb-1", status: kbStatus, kb_ids: ["kb-1"], kb_names: ["工艺知识库"], total_calls: 5 }]
        : [] } });
    }
    return Promise.resolve({ data: { items: [] } });
  });
};

describe("KnowledgeCenterContent 对话 API 发布入口", () => {
  beforeEach(() => {
    get.mockReset();
    post.mockReset();
    navigate.mockReset();
  });

  it("右上角「发布 API」打开弹窗（空预选）→ 选库提交调多库发布端点", async () => {
    baseGets("");
    post.mockResolvedValue({ data: { id: "api-new", name: "联合 对话" } });
    render(<KnowledgeCenterContent t={tStub} />);

    // 右上角入口（2026-12-24 用户裁定重设计：行内不再放发布/下线按钮）
    expect(screen.queryByRole("button", { name: /kb_publish_short/ })).not.toBeInTheDocument();
    fireEvent.click(await screen.findByRole("button", { name: /kb_publish_header/ }));
    const dialog = await screen.findByRole("dialog");
    // 空预选时确认禁用；选库后提交
    const ok = within(dialog).getByRole("button", { name: /kb_publish_short/ });
    expect(ok).toBeDisabled();
    fireEvent.mouseDown(within(dialog).getAllByRole("combobox")[0]);
    await waitFor(() => {
      const option = Array.from(document.querySelectorAll(".ant-select-item-option"))
        .find((node) => node.textContent === "工艺知识库");
      if (!option) throw new Error("option not rendered");
      fireEvent.click(option);
    });
    fireEvent.click(ok);
    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/platform/apis/publish/chat",
      {
        kb_ids: ["kb-1"],
        gen_params: { thinking_level: null, temperature: null, max_tokens: null },
        skill_ids: [],
      },
    ));
    expect(await screen.findByText(/kb_publish_ok/)).toBeInTheDocument();
  });

  // antd Select 的选项渲染在 document.body 的下拉里：按文字点选项
  const pickOption = async (label: string) => {
    await waitFor(() => {
      const option = Array.from(document.querySelectorAll(".ant-select-item-option"))
        .find((node) => node.textContent === label);
      if (!option) throw new Error("option not rendered: " + label);
      fireEvent.click(option);
    });
  };

  // kb-1 已发布为「工艺知识库 对话」，带模型档案/生成参数/技能；kb-2 未发布
  const getsWithPublishedBinding = () => {
    get.mockImplementation((url: string) => {
      if (url === "/knowledge/bases") {
        return Promise.resolve({ data: { items: [
          { id: "kb-1", name: "工艺知识库", description: "点焊", document_count: 3 },
          { id: "kb-2", name: "标准知识库", description: "", document_count: 1 },
        ] } });
      }
      if (url === "/platform/apis") {
        return Promise.resolve({ data: { items: [
          { id: "api-1", name: "工艺知识库 对话", source_kind: "chat", source_id: "kb-1", status: "published",
            kb_ids: ["kb-1"], llm_profile_id: "pf-1",
            gen_params: { thinking_level: "low", temperature: 0.3, max_tokens: 512 }, skill_ids: ["sk-1"] },
        ] } });
      }
      if (url === "/agent-skills") {
        return Promise.resolve({ data: [{ id: "sk-1", name: "点焊口径", enabled: true }] });
      }
      return Promise.resolve({ data: { items: [] } });
    });
    post.mockResolvedValue({ data: { id: "api-1", name: "工艺知识库 对话" } });
  };

  it("所选知识库已有发布条目时回显当前绑定，不改直接发布=按弹窗配置原样覆盖", async () => {
    // 2026-12-30 用户拍板：弹窗此前每次都是空的，再次发布不重选等于把原绑定清空
    getsWithPublishedBinding();
    render(<KnowledgeCenterContent t={tStub} />);

    fireEvent.click(await screen.findByRole("button", { name: /kb_publish_header/ }));
    const dialog = await screen.findByRole("dialog");
    // 未选库时不提示（空组合没有条目）
    expect(within(dialog).queryByTestId("kb-publish-loaded")).toBeNull();
    fireEvent.mouseDown(within(dialog).getAllByRole("combobox")[0]);
    await pickOption("工艺知识库");

    expect(await within(dialog).findByText(/已载入「工艺知识库 对话」的当前绑定/)).toBeInTheDocument();
    fireEvent.click(within(dialog).getByRole("button", { name: /kb_publish_short/ }));
    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/platform/apis/publish/chat",
      {
        kb_ids: ["kb-1"],
        llm_profile_id: "pf-1",
        gen_params: { thinking_level: "low", temperature: 0.3, max_tokens: 512 },
        skill_ids: ["sk-1"],
      },
    ));
  });

  it("组合与已发布条目不一致时不回显，已载入的值也不被抹掉", async () => {
    getsWithPublishedBinding();
    render(<KnowledgeCenterContent t={tStub} />);

    fireEvent.click(await screen.findByRole("button", { name: /kb_publish_header/ }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.mouseDown(within(dialog).getAllByRole("combobox")[0]);
    await pickOption("工艺知识库");
    await within(dialog).findByText(/已载入「工艺知识库 对话」的当前绑定/);

    // 再加一个库 → 组合 [kb-1, kb-2] 没有条目：提示消失；模型/参数/技能保持已载入值
    fireEvent.mouseDown(within(dialog).getAllByRole("combobox")[0]);
    await pickOption("标准知识库");
    await waitFor(() => expect(within(dialog).queryByTestId("kb-publish-loaded")).toBeNull());
    fireEvent.click(within(dialog).getByRole("button", { name: /kb_publish_short/ }));
    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/platform/apis/publish/chat",
      {
        kb_ids: ["kb-1", "kb-2"],
        llm_profile_id: "pf-1",
        gen_params: { thinking_level: "low", temperature: 0.3, max_tokens: 512 },
        skill_ids: ["sk-1"],
      },
    ));
  });

  it("已发布参与显示绿标（组合参与带后缀+悬停条目名）与「管理 API」跳转", async () => {
    baseGets("published");
    render(<KnowledgeCenterContent t={tStub} />);

    expect(await screen.findByText("工艺知识库")).toBeInTheDocument();
    expect(await screen.findByText("kb_api_published")).toBeInTheDocument();
    // 发布条目数（2026-12-24 用户澄清）：绿标旁灰字显示已被发布成 API 的数量
    expect(await screen.findByText("已发布 1 个 API")).toBeInTheDocument();
    // 行内不再有发布/下线按钮；「管理 API」跳转 API 市场
    expect(screen.queryByRole("button", { name: /kb_publish_short/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /kb_offline_short/ })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /kb_manage_api/ }));
    await waitFor(() => expect(navigate).toHaveBeenCalledWith("/api-marketplace"));
  });

  it("模型下拉选项按「供应商·模型名称」展示（域名解析供应商）", async () => {
    baseGets("");
    render(<KnowledgeCenterContent t={tStub} />);

    fireEvent.click(await screen.findByRole("button", { name: /kb_publish_header/ }));
    const dialog = await screen.findByRole("dialog");
    const combos = within(dialog).getAllByRole("combobox");
    // 顺序：知识库多选 → 模型选择 → 思考档位（生成参数组）
    fireEvent.mouseDown(combos[1]);
    await waitFor(() => {
      const option = Array.from(document.querySelectorAll(".ant-select-item-option"))
        .find((node) => node.textContent === "DeepSeek·deepseek-v4-pro");
      if (!option) {
        const dropdowns = Array.from(document.querySelectorAll(".ant-select-dropdown"))
          .map((node) => ({ hidden: node.className.includes("hidden"), options: Array.from(node.querySelectorAll(".ant-select-item-option")).map(o => o.textContent) }));
        throw new Error("vendor·model option not rendered; dropdowns=" + JSON.stringify(dropdowns));
      }
    });
    // 停用档案（档案B）不进下拉
    const all = Array.from(document.querySelectorAll(".ant-select-dropdown:not(.ant-select-dropdown-hidden) .ant-select-item-option"))
      .map((node) => node.textContent);
    expect(all.some((text) => text.includes("档案B"))).toBe(false);
  });
});
