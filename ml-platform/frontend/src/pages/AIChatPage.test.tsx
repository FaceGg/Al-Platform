import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import AIChatPage from "./AIChatPage";
const apiClient = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  put: vi.fn(),
  delete: vi.fn(),
}));

vi.mock("../api/client", () => ({ default: apiClient }));
vi.mock("../components/AppLayout", () => ({
  default: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));
vi.mock("../i18n", () => ({
  useI18n: () => ({
    t: { ai_chat: { title: "AI 对话", not_configured: "未配置", clear: "清空", send: "发送" } },
    lang: "zh",
  }),
}));

const KB = { id: "kb-1", name: "焊接工艺知识库", document_count: 2 };
const PROFILE = { id: "p-1", name: "DeepSeek", model_id: "deepseek-chat", is_default: true };

// SSE 流响应构造：send() 已改走 /api/chat/stream2（fetch ReadableStream）
function sseResponse(events: Array<Record<string, unknown>>): Response {
  const text = events.map((e) => `data: ${JSON.stringify(e)}\n\n`).join("") + "data: [DONE]\n\n";
  return new Response(text, { status: 200, headers: { "Content-Type": "text/event-stream" } });
}

function renderPage() {
  return render(
    <MemoryRouter>
      <AIChatPage />
    </MemoryRouter>,
  );
}

describe("AIChatPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
    sessionStorage.clear();
    localStorage.setItem("chat.kbId", KB.id);
    apiClient.get.mockImplementation((url: string) => {
      if (url === "/knowledge/bases") return Promise.resolve({ data: [KB] });
      if (url === "/llm-profiles") return Promise.resolve({ data: [PROFILE] });
      if (url === "/chat-sessions") return Promise.resolve({ data: [] });
      if (url === "/projects") return Promise.resolve({ data: [] });
      return Promise.reject(new Error("unexpected get " + url));
    });
    apiClient.post.mockResolvedValue({ data: {} });
    apiClient.put.mockResolvedValue({ data: {} });
    apiClient.delete.mockResolvedValue({ data: {} });
  });

  it("shows the bound knowledge base tag", async () => {
    renderPage();
    await waitFor(() => expect(apiClient.get).toHaveBeenCalledWith("/knowledge/bases"));
    expect(await screen.findByText(/知识库: 焊接工艺知识库/)).toBeInTheDocument();
    // 顶部按钮组已精简（新建对话/会话/对话设置移至输入框左侧会话栏与 + 菜单）
    expect(screen.queryByText(/新建对话/)).not.toBeInTheDocument();
    expect(screen.queryByText(/对话设置/)).not.toBeInTheDocument();
    expect(screen.queryByText(/发布为 API/)).not.toBeInTheDocument();
    // 会话栏：新建会话按钮 + 会话列表（夹具无会话 → 空态提示）
    expect(await screen.findByText(/新建会话/)).toBeInTheDocument();
    expect(await screen.findByText(/暂无会话/)).toBeInTheDocument();
  });

  it("sends chat messages with kb_id, thinking level and history", async () => {
    apiClient.post.mockImplementation((url: string) => {
      if (url === "/chat-sessions") return Promise.resolve({ data: { id: "s-new", title: "新对话" } });
      return Promise.reject(new Error("unexpected post " + url));
    });
    const fetchMock = vi.fn().mockResolvedValue(sseResponse([
      { type: "sources", sources: [{ index: 1, chunk_id: "c1", doc_id: "d1", filename: "process.txt", score: 0.83, content: "点焊质量取决于焊接电流。" }] },
      { type: "delta", text: "点焊质量取决于" },
      { type: "delta", text: "焊接电流 [1]。" },
      { type: "done", usage: { prompt_tokens: 40, completion_tokens: 12 } },
    ]));
    vi.stubGlobal("fetch", fetchMock);
    renderPage();
    const input = await screen.findByPlaceholderText("输入消息，Enter 发送…");
    fireEvent.change(input, { target: { value: "点焊质量取决于什么？" } });
    fireEvent.click(screen.getByRole("button", { name: /发送/ }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/chat/stream2");
    const body = JSON.parse((init as RequestInit).body as string);
    expect(body).toMatchObject({
      message: "点焊质量取决于什么？",
      kb_id: KB.id,
      thinking_level: "off",
      history: [],
    });
    // 流式增量拼接出的完整回答 + 引用折叠面板
    expect(await screen.findByText(/点焊质量取决于焊接电流/)).toBeInTheDocument();
    const citations = await screen.findByText(/引用来源 \(1\)/);
    fireEvent.click(citations);
    expect(await screen.findByText(/process\.txt/)).toBeInTheDocument();
    vi.unstubAllGlobals();
  });

  it("keeps publish flow removed from the header", () => {
    renderPage();
    expect(screen.queryByText(/发布为 API/)).not.toBeInTheDocument();
  });

  it("binds a knowledge base through the + menu settings entry", async () => {
    localStorage.removeItem("chat.kbId");
    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: /添加/ }));
    // + 弹层菜单：点「知识库」打开独立配置弹窗（rc-select 下拉交互在
    // jsdom 不稳定，此处验证配置入口链路；绑定持久化由保存逻辑覆盖）
    await waitFor(() => expect(screen.getByText("知识库")).toBeInTheDocument());
    fireEvent.click(screen.getByText("知识库"));
    await waitFor(() => {
      const inModal = screen.getAllByRole("combobox")
        .find((el) => el.closest(".ant-modal"));
      if (!inModal) throw new Error("modal KB select not found");
      expect(inModal.closest(".ant-modal")).toBeTruthy();
    });
  });

  it("persists thinking level and context window choices", async () => {
    renderPage();
    await waitFor(() => expect(localStorage.getItem("chat.thinkingLevel")).toBe("off"));
    await waitFor(() => expect(localStorage.getItem("chat.contextWindow")).toBe("8"));
    // 输入框内嵌控件：模型按钮与上下文容量圆圈
    expect(await screen.findByText(/deepseek-chat/)).toBeInTheDocument();
    expect(await screen.findByTitle(/上下文/)).toBeInTheDocument();
  });

  it("sends skill_ids and renders referenced skills from the skills event", async () => {
    // 已安装技能（2026-12-15 运行时接入）：选用存 localStorage；流式 skills
    // 事件在气泡下渲染「参考技能」标签
    localStorage.setItem("chat.skillIds", JSON.stringify(["sk-1"]));
    localStorage.setItem("chat.kbId", "");
    apiClient.post.mockImplementation((url: string) => {
      if (url === "/chat-sessions") return Promise.resolve({ data: { id: "s-new", title: "新对话" } });
      return Promise.reject(new Error("unexpected post " + url));
    });
    const fetchMock = vi.fn().mockResolvedValue(sseResponse([
      { type: "skills", skills: [
        { id: "sk-0", name: "dep-base", version: "v1.0.0", source: "dependency" },
        { id: "sk-1", name: "tightening-spec", version: "v2.0.0", source: "selected" },
      ] },
      { type: "delta", text: "按技能方法回答" },
      { type: "done", usage: { prompt_tokens: 30, completion_tokens: 8 } },
    ]));
    vi.stubGlobal("fetch", fetchMock);
    renderPage();
    // 输入框上方「技能 ×N」徽标
    expect(await screen.findByTestId("chat-skill-badge")).toHaveTextContent(/技能 ×1/);
    const input = await screen.findByPlaceholderText("输入消息，Enter 发送…");
    fireEvent.change(input, { target: { value: "怎么分析拧紧质量？" } });
    fireEvent.click(screen.getByRole("button", { name: /发送/ }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    const body = JSON.parse((fetchMock.mock.calls[0][1] as RequestInit).body as string);
    expect(body.skill_ids).toEqual(["sk-1"]);
    expect(body).not.toHaveProperty("skill_auto");
    // 「参考技能」标签：依赖 + 选用都显示
    expect(await screen.findByTestId("used-skills")).toBeInTheDocument();
    expect(screen.getByText("tightening-spec")).toBeInTheDocument();
    expect(screen.getByText("dep-base")).toBeInTheDocument();
    vi.unstubAllGlobals();
  });

  it("keeps skill params absent from payload when nothing is selected", async () => {
    apiClient.post.mockImplementation((url: string) => {
      if (url === "/chat-sessions") return Promise.resolve({ data: { id: "s-new", title: "新对话" } });
      return Promise.reject(new Error("unexpected post " + url));
    });
    const fetchMock = vi.fn().mockResolvedValue(sseResponse([
      { type: "delta", text: "好" },
      { type: "done", usage: { prompt_tokens: 5, completion_tokens: 1 } },
    ]));
    vi.stubGlobal("fetch", fetchMock);
    renderPage();
    const input = await screen.findByPlaceholderText("输入消息，Enter 发送…");
    fireEvent.change(input, { target: { value: "纯聊天" } });
    fireEvent.click(screen.getByRole("button", { name: /发送/ }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    const body = JSON.parse((fetchMock.mock.calls[0][1] as RequestInit).body as string);
    expect(body).not.toHaveProperty("skill_ids");
    expect(body).not.toHaveProperty("skill_auto");
    expect(screen.queryByTestId("chat-skill-badge")).toBeNull();
    vi.unstubAllGlobals();
  });

  it("auto-match flag rides the payload and shows the auto badge", async () => {
    localStorage.setItem("chat.kbId", "");
    localStorage.setItem("chat.skillAuto", "1");
    apiClient.post.mockImplementation((url: string) => {
      if (url === "/chat-sessions") return Promise.resolve({ data: { id: "s-new", title: "新对话" } });
      return Promise.reject(new Error("unexpected post " + url));
    });
    const fetchMock = vi.fn().mockResolvedValue(sseResponse([
      { type: "skills", skills: [{ id: "sk-9", name: "auto-skill", version: "v1.0.0", source: "auto" }] },
      { type: "delta", text: "回答" },
      { type: "done", usage: {} },
    ]));
    vi.stubGlobal("fetch", fetchMock);
    renderPage();
    expect(await screen.findByTestId("chat-skill-badge")).toHaveTextContent(/自动匹配技能/);
    const input = await screen.findByPlaceholderText("输入消息，Enter 发送…");
    fireEvent.change(input, { target: { value: "拧紧" } });
    fireEvent.click(screen.getByRole("button", { name: /发送/ }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    const body = JSON.parse((fetchMock.mock.calls[0][1] as RequestInit).body as string);
    expect(body.skill_auto).toBe(true);
    expect(await screen.findByTestId("used-skills")).toBeInTheDocument();
    vi.unstubAllGlobals();
  });

  it("enables a skill from the ?skill= deep link and clears the param", async () => {
    localStorage.setItem("chat.kbId", "");
    apiClient.post.mockResolvedValue({ data: {} });
    render(
      <MemoryRouter initialEntries={["/chat?skill=sk-deep"]}>
        <AIChatPage />
      </MemoryRouter>,
    );
    // 徽标出现（技能被启用）；URL 参数被清掉（避免刷新重复添加）
    expect(await screen.findByTestId("chat-skill-badge")).toHaveTextContent(/技能 ×1/);
    await waitFor(() => {
      const path = (window.location as unknown as { href: string }).href;
      expect(path).not.toContain("skill=");
    });
  });

  it("persists the ?skill= deep link selection across remounts", async () => {
    // 复审 C2：直达启用的技能必须写进 localStorage——此前只改内存状态，
    // 刷新或切页再回来选择就丢了
    localStorage.setItem("chat.kbId", "");
    const first = render(
      <MemoryRouter initialEntries={["/chat?skill=sk-deep"]}>
        <AIChatPage />
      </MemoryRouter>,
    );
    expect(await screen.findByTestId("chat-skill-badge")).toHaveTextContent(/技能 ×1/);
    expect(JSON.parse(localStorage.getItem("chat.skillIds") || "[]")).toEqual(["sk-deep"]);
    first.unmount();
    // 重新挂载（等价于刷新）：徽标仍在，且参数已被清掉不会重复添加
    renderPage();
    expect(await screen.findByTestId("chat-skill-badge")).toHaveTextContent(/技能 ×1/);
    expect(JSON.parse(localStorage.getItem("chat.skillIds") || "[]")).toEqual(["sk-deep"]);
  });

  it("commits skill modal drafts only on save and discards them on cancel", async () => {
    // 复审 C2：弹窗里改的是草稿——点「保存」才生效并持久化，取消即丢弃
    localStorage.setItem("chat.kbId", "");
    localStorage.setItem("chat.skillIds", JSON.stringify(["sk-1"]));
    renderPage();
    fireEvent.click(await screen.findByTestId("chat-skill-badge"));
    fireEvent.click(await screen.findByTestId("chat-skill-auto"));
    // 保存之前：徽标与存储都不变
    expect(screen.getByTestId("chat-skill-badge")).toHaveTextContent(/技能 ×1$/);
    expect(localStorage.getItem("chat.skillAuto")).toBeNull();
    // 测试环境里组件库默认语言可能是英文：取消按钮两种文案都认
    fireEvent.click(screen.getByRole("button", { name: /取\s*消|^Cancel$/ }));
    expect(screen.getByTestId("chat-skill-badge")).toHaveTextContent(/技能 ×1$/);
    // 重新打开：上次勾选没有留下来（取消丢弃了草稿）
    fireEvent.click(screen.getByTestId("chat-skill-badge"));
    await waitFor(() => expect(screen.getByTestId("chat-skill-auto")).not.toBeChecked());
    fireEvent.click(screen.getByTestId("chat-skill-auto"));
    fireEvent.click(screen.getByRole("button", { name: /保\s*存/ }));
    await waitFor(() => expect(screen.getByTestId("chat-skill-badge")).toHaveTextContent(/技能 ×1 \+自动/));
    expect(localStorage.getItem("chat.skillAuto")).toBe("1");
    expect(JSON.parse(localStorage.getItem("chat.skillIds") || "[]")).toEqual(["sk-1"]);
    // 再打开：已保存的开关状态回显
    fireEvent.click(screen.getByTestId("chat-skill-badge"));
    await waitFor(() => expect(screen.getByTestId("chat-skill-auto")).toBeChecked());
  });

  it("drops uninstalled skills from the selection when the page loads", async () => {
    // 已被卸载/停用的技能不该一直挂在徽标里：进入对话页时按最新清单对账一次
    localStorage.setItem("chat.kbId", "");
    localStorage.setItem("chat.skillIds", JSON.stringify(["sk-1", "sk-gone"]));
    const baseGet = apiClient.get.getMockImplementation()!;
    apiClient.get.mockImplementation((url: string) => {
      if (url === "/agent-skills") {
        return Promise.resolve({ data: [{ id: "sk-1", name: "tightening-spec", version: "v2.0.0", enabled: true }] });
      }
      return baseGet(url);
    });
    renderPage();
    await waitFor(() => expect(screen.getByTestId("chat-skill-badge")).toHaveTextContent(/技能 ×1$/));
    expect(JSON.parse(localStorage.getItem("chat.skillIds") || "[]")).toEqual(["sk-1"]);
  });

  it("drops a skill uninstalled while the page stays open when the skill modal opens", async () => {
    // 页面停留期间技能被卸载：下次打开技能弹窗时按最新清单清掉
    localStorage.setItem("chat.kbId", "");
    localStorage.setItem("chat.skillIds", JSON.stringify(["sk-1", "sk-gone"]));
    let installed = [
      { id: "sk-1", name: "tightening-spec", version: "v2.0.0", enabled: true },
      { id: "sk-gone", name: "old-skill", version: "v1.0.0", enabled: true },
    ];
    const baseGet = apiClient.get.getMockImplementation()!;
    apiClient.get.mockImplementation((url: string) => {
      if (url === "/agent-skills") return Promise.resolve({ data: installed });
      return baseGet(url);
    });
    renderPage();
    expect(await screen.findByTestId("chat-skill-badge")).toHaveTextContent(/技能 ×2/);
    installed = installed.filter((s) => s.id !== "sk-gone");
    fireEvent.click(screen.getByTestId("chat-skill-badge"));
    await waitFor(() => expect(screen.getByTestId("chat-skill-badge")).toHaveTextContent(/技能 ×1$/));
    expect(JSON.parse(localStorage.getItem("chat.skillIds") || "[]")).toEqual(["sk-1"]);
  });

  it("does not request the skill list when no skill is selected", async () => {
    localStorage.setItem("chat.kbId", "");
    renderPage();
    await screen.findByPlaceholderText("输入消息，Enter 发送…");
    expect(apiClient.get).not.toHaveBeenCalledWith("/agent-skills");
  });

  it("shows the skills warning as a system note after the answer", async () => {
    // 复审 C5：依赖未安装/超限被截断时，后端下发 skills_warning——回答后提示「少注入了什么」
    localStorage.setItem("chat.kbId", "");
    localStorage.setItem("chat.skillIds", JSON.stringify(["sk-1"]));
    apiClient.post.mockImplementation((url: string) => {
      if (url === "/chat-sessions") return Promise.resolve({ data: { id: "s-new", title: "新对话" } });
      return Promise.reject(new Error("unexpected post " + url));
    });
    const fetchMock = vi.fn().mockResolvedValue(sseResponse([
      { type: "skills", skills: [{ id: "sk-1", name: "tightening-spec", version: "v2.0.0", source: "selected" }] },
      { type: "skills_warning", message: "技能 tightening-spec 声明的依赖 missing-dep 未安装或已停用，已跳过" },
      { type: "delta", text: "回答" },
      { type: "done", usage: {} },
    ]));
    vi.stubGlobal("fetch", fetchMock);
    renderPage();
    const input = await screen.findByPlaceholderText("输入消息，Enter 发送…");
    fireEvent.change(input, { target: { value: "拧紧" } });
    fireEvent.click(screen.getByRole("button", { name: /发送/ }));
    expect(await screen.findByText(/技能提示：.*missing-dep/)).toBeInTheDocument();
    expect(await screen.findByText("回答")).toBeInTheDocument();
    vi.unstubAllGlobals();
  });
});
