import { describe, it, expect, beforeEach, vi } from "vitest";
import { render, screen, fireEvent, within, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { LangProvider } from "../i18n";
import { ThemeProvider } from "../stores/themeContext";
import { App as AntApp } from "antd";

const mocks = vi.hoisted(() => ({
  apiClient: {
    get: vi.fn(),
    post: vi.fn(),
    put: vi.fn(),
    delete: vi.fn(),
  },
  formatApiError: vi.fn((_e: unknown, fallback: string) => fallback),
}));

vi.mock("../api/client", () => ({
  default: mocks.apiClient,
  formatApiError: mocks.formatApiError,
}));

import AuditQaPage from "./AuditQaPage";

function renderPage(node: React.ReactElement) {
  return render(
    <MemoryRouter initialEntries={["/"]}>
      <LangProvider><ThemeProvider><AntApp>{node}</AntApp></ThemeProvider></LangProvider>
    </MemoryRouter>,
  );
}

/** S4 审计问答页（计划 §10.2 智能体中心·知识与对话）：问数三态（answered/
 * clarify/denied 只走指标注册表）+ 十类模板报告 + 历史报告可重开。 */

describe("审计问答页（S4 B2-01）", () => {
  beforeEach(() => {
    localStorage.setItem("lang", "zh");
    vi.clearAllMocks();
    mocks.apiClient.get.mockImplementation((url: string) => {
      if (url === "/projects") {
        return Promise.resolve({ data: { items: [{ id: "p1", name: "项目一" }] } });
      }
      if (url === "/projects/p1/metric-registry") {
        return Promise.resolve({
          data: { items: [{ name: "alerts_total", footnote: "口径：未关闭" }], custom_names: [] },
        });
      }
      return Promise.resolve({ data: { items: [] } });
    });
    mocks.apiClient.post.mockResolvedValue({ data: {} });
  });

  it("问数卡 + 指标注册表 + 报告空态", async () => {
    renderPage(<AuditQaPage />);
    expect(await screen.findByTestId("ask-question")).toBeInTheDocument();
    expect(await screen.findByText(/注册表指标：/)).toBeInTheDocument();
    expect(screen.getByText(/暂无报告：选择模板生成第一份/)).toBeInTheDocument();
    expect(screen.getByTestId("new-report")).toBeInTheDocument();
  });

  it("问数 answered 态展示指标值与口径脚注", async () => {
    mocks.apiClient.post.mockResolvedValue({
      data: { status: "answered", metric: "alerts_total", value: 7, footnote: "口径：未关闭" },
    });
    renderPage(<AuditQaPage />);
    const input = await screen.findByTestId("ask-question");
    fireEvent.change(input, { target: { value: "本月质量预警有多少" } });
    fireEvent.click(screen.getByTestId("ask-submit"));
    // 结构化断言（不再假设词组全局唯一——指标注册表标签同样含 alerts_total）
    const result = await screen.findByTestId("ask-result");
    expect(within(result).getByText("answered")).toBeInTheDocument();
    expect(within(result).getByText("alerts_total")).toBeInTheDocument();
    expect(within(result).getByText("7")).toBeInTheDocument();
    expect(within(result).getByText(/口径：未关闭/)).toBeInTheDocument();
  });

  it("问数 denied 态如实回显（不编造数值）", async () => {
    mocks.apiClient.post.mockResolvedValue({
      data: { status: "denied", code: "METRIC_NOT_IN_REGISTRY", message: "未命中指标注册表", known_metrics: [] },
    });
    renderPage(<AuditQaPage />);
    const input = await screen.findByTestId("ask-question");
    fireEvent.change(input, { target: { value: "今天午饭吃什么" } });
    fireEvent.click(screen.getByTestId("ask-submit"));
    expect(await screen.findByText("denied")).toBeInTheDocument();
    expect(screen.getByText(/未命中指标注册表/)).toBeInTheDocument();
  });

  // 「生成报告」弹窗里的两个下拉：模板在前、技能在后（页头的项目选择在弹窗外）
  const reportCombobox = (dialog: HTMLElement, index: number) =>
    within(dialog).getAllByRole("combobox")[index];

  // antd Select 的选项渲染在 document.body 的下拉里：按文字点选项
  const pickOption = async (label: string) => {
    await waitFor(() => {
      const option = Array.from(document.querySelectorAll(".ant-select-item-option"))
        .find((node) => node.textContent === label);
      if (!option) throw new Error("option not rendered: " + label);
      fireEvent.click(option);
    });
  };

  const reportGets = () => {
    mocks.apiClient.get.mockImplementation((url: string) => {
      if (url === "/projects") {
        return Promise.resolve({ data: { items: [{ id: "p1", name: "项目一" }] } });
      }
      if (url === "/agent-skills") {
        return Promise.resolve({ data: [
          { id: "sk-1", name: "点焊验收口径", enabled: true },
          { id: "sk-off", name: "已停用技能", enabled: false },
        ] });
      }
      return Promise.resolve({ data: { items: [], custom_names: [] } });
    });
    mocks.apiClient.post.mockResolvedValue({
      data: { id: "r1", template_key: "quality", status: "final",
        content_markdown: "# 审计报告", evidence: [], citation_errors: [] },
    });
  };

  const submitReport = async (dialog: HTMLElement) => {
    fireEvent.mouseDown(reportCombobox(dialog, 0));
    await pickOption("质量总览");
    // antd 两字中文按钮自动插空格：「生成」渲染为「生 成」
    fireEvent.click(within(dialog).getByRole("button", { name: /生\s*成/ }));
  };

  it("生成报告默认不带技能，也不自动匹配", async () => {
    reportGets();
    renderPage(<AuditQaPage />);
    fireEvent.click(await screen.findByTestId("new-report"));
    const dialog = await screen.findByRole("dialog");
    await waitFor(() => expect(within(dialog).getByText(/不会自动匹配/)).toBeInTheDocument());
    // 缺省不选：技能下拉自身没有任何已选标签，显示的是占位「不使用技能」
    const skillsSelect = within(dialog).getByTestId("report-skills");
    expect(skillsSelect.querySelector(".ant-select-selection-item")).toBeNull();
    expect(within(skillsSelect).getByText("不使用技能")).toBeInTheDocument();

    await submitReport(dialog);
    await waitFor(() => expect(mocks.apiClient.post).toHaveBeenCalledWith(
      "/projects/p1/audit-reports", { template_key: "quality", params: {} },
      { timeout: 180_000 },
    ));
  });

  it("生成报告带上手选的技能；停用的技能不在选项里", async () => {
    reportGets();
    renderPage(<AuditQaPage />);
    fireEvent.click(await screen.findByTestId("new-report"));
    const dialog = await screen.findByRole("dialog");
    await waitFor(() => expect(within(dialog).getByText(/不会自动匹配/)).toBeInTheDocument());

    fireEvent.mouseDown(reportCombobox(dialog, 1));
    await waitFor(() => {
      expect(document.querySelectorAll(".ant-select-item-option").length).toBeGreaterThan(0);
    });
    expect(Array.from(document.querySelectorAll(".ant-select-item-option"))
      .map((node) => node.textContent)).toEqual(["点焊验收口径"]);
    await pickOption("点焊验收口径");

    await submitReport(dialog);
    await waitFor(() => expect(mocks.apiClient.post).toHaveBeenCalledWith(
      "/projects/p1/audit-reports", { template_key: "quality", params: {}, skill_ids: ["sk-1"] },
      { timeout: 180_000 },
    ));
  });

  it("生成报告单独放宽超时；真等到超时给中文提示并保留弹窗", async () => {
    // 服务端叙述生成失败会重试一次，两次都卡住最长约 130s——全局 30s 超时等不到结果
    reportGets();
    mocks.apiClient.post.mockRejectedValue(
      { code: "ECONNABORTED", message: "timeout of 180000ms exceeded" });
    renderPage(<AuditQaPage />);
    fireEvent.click(await screen.findByTestId("new-report"));
    const dialog = await screen.findByRole("dialog");
    await waitFor(() => expect(within(dialog).getByText(/不会自动匹配/)).toBeInTheDocument());
    await submitReport(dialog);
    expect(await screen.findByText(/生成超时：模型响应过慢/)).toBeInTheDocument();
    // 不弹成功提示、不关弹窗：报告可能稍后出现在列表里
    expect(screen.queryByText("报告已生成")).toBeNull();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });
});
