import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { Modal } from "antd";
import { describe, expect, it, vi, beforeEach, afterEach } from "vitest";

import ExtractionActions from "./ExtractionActions";
import ExtractionStatus from "./ExtractionStatus";
import FusionPanel from "./FusionPanel";
import OntologyModal from "./OntologyModal";
import { useKgExtraction, type KgExtractSummary, type KgJobInfo } from "./useKgExtraction";

const { get, post } = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }));

vi.mock("../../api/client", () => ({ default: { get, post } }));
vi.mock("../../i18n", () => ({
  useI18n: () => ({ t: { common: { error: "Error", loading: "No data" } }, lang: "zh" }),
}));

const EXTRACT_URL = "/knowledge/bases/kb-1/graph/extract";
const SUMMARY_URL = `${EXTRACT_URL}/summary`;
const JOB_URL = `${EXTRACT_URL}/jobs/job-1`;

// 已安装技能清单（确认框里技能多选的数据源）：三个启用 + 一个停用——停用的不应
// 出现在选项里。技能一律手选、缺省不选（2026-12-30 用户裁定不自动匹配）
const SKILLS = [
  { id: "skill-weld", name: "点焊工艺术语", enabled: true },
  { id: "skill-std", name: "焊接标准参考", enabled: true },
  { id: "skill-torque", name: "拧紧扭矩参考", enabled: true },
  { id: "skill-off", name: "已停用技能", enabled: false },
];

const DONE_JOB: KgJobInfo = {
  id: "job-1", status: "succeeded", total_units: 8, done_units: 8, progress: 100,
  entities_found: 24, relations_found: 22,
};

function summaryOf(overrides: {
  current?: KgExtractSummary["current"];
  graph?: { entities: number; relations: number };
  llm?: Partial<KgExtractSummary["llm"]>;
} = {}): KgExtractSummary {
  const current = overrides.current ?? null;
  return {
    chunks: 8,
    current,
    graph: overrides.graph ?? { entities: 0, relations: 0 },
    rules: {
      extracted: current === "rules",
      entities: current === "rules" ? (overrides.graph?.entities ?? 0) : 0,
    },
    llm: {
      extracted: current === "llm",
      pending_chunks: current === "llm" ? 0 : 8,
      cached_chunks: current === "llm" ? 8 : 0,
      latest_job: current === "llm" ? DONE_JOB : null,
      active_job: null,
      ...overrides.llm,
    },
  };
}

// 按路由应答：摘要 / 任务进度 / 已安装技能清单；其它路由报错，暴露意外的请求。
// 返回的 state.summary 可在用例中改写，模拟「抽取之后摘要变了」
function mockApi(initial: {
  summary: KgExtractSummary;
  job?: KgJobInfo;
  skills?: unknown[] | Error;
}) {
  const state = { summary: initial.summary };
  get.mockImplementation((url: string) => {
    if (url === SUMMARY_URL) return Promise.resolve({ data: state.summary });
    if (url === JOB_URL) return Promise.resolve({ data: initial.job });
    if (url === "/agent-skills") {
      if (initial.skills instanceof Error) return Promise.reject(initial.skills);
      return Promise.resolve({ data: initial.skills ?? SKILLS });
    }
    return Promise.reject(new Error(`Unexpected URL: ${url}`));
  });
  return state;
}

// 与页面一致：同一个 hook 实例同时交给动作按钮和状态行
function Harness({ onExtracted }: { onExtracted: () => void }) {
  const extraction = useKgExtraction({ kbId: "kb-1", onExtracted });
  return (
    <>
      <ExtractionActions extraction={extraction} />
      <ExtractionStatus extraction={extraction} />
    </>
  );
}

describe("extraction actions and status", () => {
  let confirmMock: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    get.mockReset();
    post.mockReset();
    post.mockResolvedValue({ data: {} });
    confirmMock = vi
      .spyOn(Modal, "confirm")
      .mockImplementation(() => ({ destroy: vi.fn(), update: vi.fn() }) as never);
  });

  afterEach(() => {
    confirmMock.mockRestore();
  });

  // 按钮处理是异步的（点击后先确保摘要就绪）：确认框在下一个微任务才弹出
  const openedConfirm = async () => {
    await waitFor(() => expect(confirmMock).toHaveBeenCalledTimes(1));
    return confirmMock.mock.calls[0][0];
  };

  // 确认框正文是静态节点：渲染出来再操作里面的技能多选
  const renderContent = (config: { content: unknown }) => render(config.content as React.ReactElement);

  // 确认框里的技能多选（页面上只有这一个 combobox：确认框正文不含别的下拉）
  const openSkillSelect = () => fireEvent.mouseDown(screen.getByRole("combobox"));

  // antd Select 的选项渲染在 document.body 的下拉里：按文字点选项
  const pickOption = async (label: string) => {
    await waitFor(() => {
      const option = Array.from(document.querySelectorAll(".ant-select-item-option"))
        .find((node) => node.textContent === label);
      if (!option) throw new Error("option not rendered: " + label);
      fireEvent.click(option);
    });
  };

  it("quick extract runs directly when the KB was never extracted", async () => {
    const state = mockApi({ summary: summaryOf() });
    post.mockResolvedValue({ data: { entities_created: 3, relations_created: 2 } });
    const onExtracted = vi.fn();
    render(<Harness onExtracted={onExtracted} />);
    await screen.findAllByText("未抽取"); // 摘要已加载：当前图谱没有抽取结果
    // 抽取完成后 hook 会刷新摘要：此时服务端的摘要已变成「快速抽取生成」
    state.summary = summaryOf({ current: "rules", graph: { entities: 3, relations: 2 } });

    fireEvent.click(screen.getByRole("button", { name: /快速抽取/ }));
    await waitFor(() => {
      expect(post).toHaveBeenCalledWith(EXTRACT_URL, { mode: "rules" });
    });
    expect(confirmMock).not.toHaveBeenCalled();
    // 状态标注的数字取摘要里的图谱规模
    await waitFor(() => {
      expect(screen.getByTestId("kg-quick-current").textContent).toBe("当前图谱 · 实体 3 · 关系 2");
    });
    expect(onExtracted).toHaveBeenCalled();
  });

  it("quick extract asks before re-running on a quick-extracted KB", async () => {
    mockApi({ summary: summaryOf({ current: "rules", graph: { entities: 387, relations: 6018 } }) });
    render(<Harness onExtracted={vi.fn()} />);
    // 标注与画布标题栏是同一组数字（实体 + 关系，千分位一致）
    expect((await screen.findByTestId("kg-quick-current")).textContent).toBe("当前图谱 · 实体 387 · 关系 6,018");

    fireEvent.click(screen.getByRole("button", { name: /快速抽取/ }));
    const config = await openedConfirm();
    expect(post).not.toHaveBeenCalled(); // 确认前不执行
    expect(config.okText).toBe("重新抽取");
    expect(String(config.content)).toContain("387");

    await config.onOk?.();
    await waitFor(() => {
      expect(post).toHaveBeenCalledWith(EXTRACT_URL, { mode: "rules" });
    });
  });

  it("switching to quick extraction warns that it replaces the deep-extraction graph", async () => {
    mockApi({ summary: summaryOf({ current: "llm", graph: { entities: 24, relations: 22 } }) });
    render(<Harness onExtracted={vi.fn()} />);
    // 深度抽取生成的图谱：深度抽取标「当前图谱」，快速抽取标「未抽取」
    expect((await screen.findByTestId("kg-deep-current")).textContent).toBe("当前图谱 · 实体 24 · 关系 22");
    expect(screen.queryByTestId("kg-quick-current")).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: /快速抽取/ }));
    const config = await openedConfirm();
    expect(config.okText).toBe("改用快速抽取");
    expect(String(config.content)).toContain("深度抽取");
    expect(String(config.content)).toContain("替换");
    expect(post).not.toHaveBeenCalled();

    await config.onOk?.();
    await waitFor(() => {
      expect(post).toHaveBeenCalledWith(EXTRACT_URL, { mode: "rules" });
    });
  });

  it("deep extract asks before the first run and reloads the graph when the job ends", async () => {
    mockApi({ summary: summaryOf(), job: DONE_JOB });
    post.mockResolvedValue({ data: { mode: "llm", job_id: "job-1", channel: "celery" } });
    const onExtracted = vi.fn();
    render(<Harness onExtracted={onExtracted} />);
    await screen.findAllByText("未抽取");

    // 首次抽取也先确认（2026-12-30 用户拍板）：确认前不发请求；正文说明要抽几片，
    // 并带技能手选（缺省不选）
    fireEvent.click(screen.getByRole("button", { name: /深度抽取/ }));
    const config = await openedConfirm();
    expect(post).not.toHaveBeenCalled();
    expect(config.okText).toBe("开始抽取");
    render(config.content as React.ReactElement);
    expect(screen.getByText(/该知识库还没有抽取结果。需调用大模型抽取 8 个分片/)).toBeTruthy();
    expect(screen.getByTestId("kg-deep-skill-picker")).toBeTruthy();

    // 缺省不选技能：请求体不带 skill_ids
    await config.onOk?.();
    await waitFor(() => expect(post).toHaveBeenCalledWith(EXTRACT_URL, { mode: "llm" }));
    // 轮询间隔 2s（真实定时器），首次轮询即终态：图谱重新拉取
    await waitFor(() => {
      expect(get).toHaveBeenCalledWith(JOB_URL);
    }, { timeout: 5000 });
    await waitFor(() => {
      expect(onExtracted).toHaveBeenCalled();
    }, { timeout: 5000 });
  }, 15000);

  it("the first-run dialog honors picked skills and offers re-extracting everything when chunks are cached", async () => {
    // 图谱被清空但分片缓存还在：3 片直接恢复，其余 5 片调用大模型
    mockApi({ summary: summaryOf({ llm: { pending_chunks: 5, cached_chunks: 3 } }) });
    render(<Harness onExtracted={vi.fn()} />);
    await screen.findAllByText("未抽取");

    fireEvent.click(screen.getByRole("button", { name: /深度抽取/ }));
    const config = await openedConfirm();
    renderContent(config);
    expect(screen.getByText(/此前抽取过的 3 个分片直接恢复，其余 5 个分片调用大模型抽取/)).toBeTruthy();

    // 选一枚技能后点「全部重新抽取」：作废缓存，带上所选技能
    openSkillSelect();
    await pickOption("点焊工艺术语");
    fireEvent.click(screen.getByRole("button", { name: "全部重新抽取" }));
    await waitFor(() => {
      expect(post).toHaveBeenCalledWith(EXTRACT_URL, { mode: "llm", force: true, skill_ids: ["skill-weld"] });
    });

    // 主按钮（恢复缓存 + 抽其余分片）同样带所选技能
    post.mockClear();
    await config.onOk?.();
    await waitFor(() => {
      expect(post).toHaveBeenCalledWith(EXTRACT_URL, { mode: "llm", skill_ids: ["skill-weld"] });
    });
  });

  it("a KB with nothing to extract skips the confirm and lets the server reject it", async () => {
    mockApi({ summary: summaryOf({ llm: { pending_chunks: 0, cached_chunks: 0 } }) });
    post.mockRejectedValue({ response: { status: 422, data: { detail: "No chunks available for LLM extraction" } } });
    render(<Harness onExtracted={vi.fn()} />);
    await screen.findAllByText("未抽取");

    // 没有可抽的分片时弹确认框没有意义（确认了也只会失败）：直接发请求，由服务端报错
    fireEvent.click(screen.getByRole("button", { name: /深度抽取/ }));
    await waitFor(() => expect(post).toHaveBeenCalledWith(EXTRACT_URL, { mode: "llm" }));
    expect(confirmMock).not.toHaveBeenCalled();
  });

  it("deep extract on a deep-extracted KB with everything done asks before re-extracting all", async () => {
    mockApi({ summary: summaryOf({ current: "llm", graph: { entities: 24, relations: 22 } }) });
    render(<Harness onExtracted={vi.fn()} />);
    await screen.findByTestId("kg-deep-current");

    fireEvent.click(screen.getByRole("button", { name: /深度抽取/ }));
    const config = await openedConfirm();
    expect(post).not.toHaveBeenCalled();
    expect(config.okText).toBe("重新抽取");
    // 正文带技能手选（2026-12-30）：是 React 节点，渲染出来再断言文字
    render(config.content as React.ReactElement);
    expect(screen.getByText(/实体 24、关系 22/)).toBeTruthy();
    expect(screen.getByTestId("kg-deep-skill-picker")).toBeTruthy();

    await config.onOk?.();
    await waitFor(() => {
      expect(post).toHaveBeenCalledWith(EXTRACT_URL, { mode: "llm", force: true });
    });
  });

  it("the deep extraction dialog defaults to no skills and only sends what you pick", async () => {
    mockApi({ summary: summaryOf({ current: "llm", graph: { entities: 24, relations: 22 } }) });
    render(<Harness onExtracted={vi.fn()} />);
    await screen.findByTestId("kg-deep-current");

    fireEvent.click(screen.getByRole("button", { name: /深度抽取/ }));
    const config = await openedConfirm();
    renderContent(config);
    expect(screen.getByText("技能（可选；最多 2 个）")).toBeTruthy();
    expect(screen.getByText(/不会自动匹配/)).toBeTruthy();
    // 缺省不选：下拉里没有任何已选标签
    expect(document.querySelector(".ant-select-selection-item")).toBeNull();

    // 不选 = 请求体不带 skill_ids（与旧后端兼容，既有精确断言也依赖这一点）
    await config.onOk?.();
    await waitFor(() => {
      expect(post).toHaveBeenCalledWith(EXTRACT_URL, { mode: "llm", force: true });
    });

    // 选项只列已启用的技能；选一枚后请求体原样带上它
    openSkillSelect();
    await waitFor(() => {
      expect(document.querySelectorAll(".ant-select-item-option").length).toBeGreaterThan(0);
    });
    const offered = Array.from(document.querySelectorAll(".ant-select-item-option"))
      .map((node) => node.textContent);
    expect(offered).toEqual(["点焊工艺术语", "焊接标准参考", "拧紧扭矩参考"]);
    await pickOption("点焊工艺术语");

    post.mockClear();
    await config.onOk?.();
    await waitFor(() => {
      expect(post).toHaveBeenCalledWith(EXTRACT_URL, { mode: "llm", force: true, skill_ids: ["skill-weld"] });
    });
  });

  it("the re-extract-everything link honors picked skills", async () => {
    mockApi({
      summary: summaryOf({
        current: "llm", graph: { entities: 24, relations: 22 },
        llm: { pending_chunks: 5, cached_chunks: 3 },
      }),
    });
    render(<Harness onExtracted={vi.fn()} />);
    await screen.findByTestId("kg-deep-current");

    fireEvent.click(screen.getByRole("button", { name: /深度抽取/ }));
    const config = await openedConfirm();
    renderContent(config);
    openSkillSelect();
    await pickOption("拧紧扭矩参考");
    fireEvent.click(screen.getByRole("button", { name: "全部重新抽取" }));
    await waitFor(() => {
      expect(post).toHaveBeenCalledWith(EXTRACT_URL, { mode: "llm", force: true, skill_ids: ["skill-torque"] });
    });

    // 主按钮（只补未完成分片）同样带上所选技能
    post.mockClear();
    await config.onOk?.();
    await waitFor(() => {
      expect(post).toHaveBeenCalledWith(EXTRACT_URL, { mode: "llm", skill_ids: ["skill-torque"] });
    });
  });

  it("a failed skills load leaves the picker empty and does not block extraction", async () => {
    mockApi({ summary: summaryOf(), job: DONE_JOB, skills: new Error("boom") });
    post.mockResolvedValue({ data: { mode: "llm", job_id: "job-1", channel: "celery" } });
    render(<Harness onExtracted={vi.fn()} />);
    await screen.findAllByText("未抽取");

    fireEvent.click(screen.getByRole("button", { name: /深度抽取/ }));
    const config = await openedConfirm();
    renderContent(config);
    expect(screen.getByText("没有可用的已安装技能")).toBeTruthy();
    expect((screen.getByRole("combobox") as HTMLInputElement).disabled).toBe(true);

    // 技能清单拉不到不影响抽取：照常不带技能启动
    await config.onOk?.();
    await waitFor(() => expect(post).toHaveBeenCalledWith(EXTRACT_URL, { mode: "llm" }));
  });

  it("deep extract with unfinished chunks defaults to extracting only those", async () => {
    mockApi({
      summary: summaryOf({
        current: "llm", graph: { entities: 24, relations: 22 },
        llm: { pending_chunks: 5, cached_chunks: 3 },
      }),
    });
    render(<Harness onExtracted={vi.fn()} />);
    await screen.findByTestId("kg-deep-current");

    fireEvent.click(screen.getByRole("button", { name: /深度抽取/ }));
    const config = await openedConfirm();
    // 主按钮只补未完成的分片（省掉全部大模型调用）
    expect(config.okText).toBe("抽取未完成的 5 片");

    await config.onOk?.();
    await waitFor(() => {
      expect(post).toHaveBeenCalledWith(EXTRACT_URL, { mode: "llm" });
    });
    expect(post).not.toHaveBeenCalledWith(EXTRACT_URL, { mode: "llm", force: true });
  });

  it("says how many chunks one run covers when more are pending than the per-job cap", async () => {
    // 成本护栏：单个任务最多处理 120 片。待抽 158 片时不能承诺一次抽完——
    // 状态行与确认框都写清「本次 120 片，其余 38 片下次继续」
    mockApi({
      summary: summaryOf({
        current: "llm", graph: { entities: 566, relations: 609 },
        llm: { pending_chunks: 158, cached_chunks: 120, max_chunks_per_job: 120 },
      }),
    });
    render(<Harness onExtracted={vi.fn()} />);
    await screen.findByTestId("kg-deep-current");
    expect(screen.getByTestId("kg-deep-resume").textContent).toBe("补抽 120 片（共 158 片未完成）");

    fireEvent.click(screen.getByRole("button", { name: /深度抽取/ }));
    const config = await openedConfirm();
    expect(config.okText).toBe("抽取未完成的 120 片");
    render(config.content as React.ReactElement);
    expect(screen.getByText(/本次抽取 120 片，其余 38 片下次继续/)).toBeTruthy();

    await config.onOk?.();
    await waitFor(() => {
      expect(post).toHaveBeenCalledWith(EXTRACT_URL, { mode: "llm" });
    });
  });

  it("the dialog offers re-extracting everything as the secondary action", async () => {
    mockApi({
      summary: summaryOf({
        current: "llm", graph: { entities: 24, relations: 22 },
        llm: { pending_chunks: 5, cached_chunks: 3 },
      }),
    });
    render(<Harness onExtracted={vi.fn()} />);
    await screen.findByTestId("kg-deep-current");

    fireEvent.click(screen.getByRole("button", { name: /深度抽取/ }));
    const config = await openedConfirm();
    const destroy = (confirmMock.mock.results[0].value as { destroy: ReturnType<typeof vi.fn> }).destroy;
    // 静态确认框被 mock 掉了：把正文渲染出来，验证次要动作确实触发全部重抽
    render(config.content as React.ReactElement);

    fireEvent.click(screen.getByRole("button", { name: "全部重新抽取" }));
    await waitFor(() => {
      expect(post).toHaveBeenCalledWith(EXTRACT_URL, { mode: "llm", force: true });
    });
    expect(destroy).toHaveBeenCalled();
  });

  it("switching to deep extraction says what gets restored and what calls the LLM", async () => {
    mockApi({
      summary: summaryOf({
        current: "rules", graph: { entities: 387, relations: 6018 },
        llm: { pending_chunks: 5, cached_chunks: 3 },
      }),
    });
    render(<Harness onExtracted={vi.fn()} />);
    await screen.findByTestId("kg-quick-current");

    fireEvent.click(screen.getByRole("button", { name: /深度抽取/ }));
    const config = await openedConfirm();
    expect(config.okText).toBe("改用深度抽取");
    render(config.content as React.ReactElement);
    expect(screen.getByText(/快速抽取与深度抽取不并存/)).toBeTruthy();
    expect(screen.getByText(/此前抽取过的 3 个分片直接恢复，其余 5 个分片调用大模型抽取/)).toBeTruthy();

    await config.onOk?.();
    await waitFor(() => {
      expect(post).toHaveBeenCalledWith(EXTRACT_URL, { mode: "llm" });
    });
    expect(post).not.toHaveBeenCalledWith(EXTRACT_URL, { mode: "llm", force: true });
  });

  it("switching back to deep extraction with everything cached needs no LLM call", async () => {
    // 当前图谱是快速抽取结果，但 8 片都深度抽过（有缓存）
    get.mockImplementation((url: string) => {
      if (url === SUMMARY_URL) {
        return Promise.resolve({
          data: summaryOf({ current: "rules", llm: { pending_chunks: 0, cached_chunks: 8 } }),
        });
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`));
    });
    render(<Harness onExtracted={vi.fn()} />);
    await screen.findByTestId("kg-quick-current");

    fireEvent.click(screen.getByRole("button", { name: /深度抽取/ }));
    const config = await openedConfirm();
    render(config.content as React.ReactElement);
    expect(screen.getByText(/此前抽取过的 8 个分片将直接恢复，不再调用大模型/)).toBeTruthy();
    // 有缓存才给「全部重新抽取」：它才是要花大模型调用的那条路
    expect(screen.getByRole("button", { name: "全部重新抽取" })).toBeTruthy();

    await config.onOk?.();
    await waitFor(() => {
      expect(post).toHaveBeenCalledWith(EXTRACT_URL, { mode: "llm" });
    });
  });

  it("status line offers a resume link for an unfinished job", async () => {
    mockApi({
      summary: summaryOf({
        current: "llm", graph: { entities: 25, relations: 24 },
        llm: {
          pending_chunks: 15,
          latest_job: {
            ...DONE_JOB, status: "failed", done_units: 3, progress: 16.7,
            entities_found: 25, relations_found: 24,
            error: "interrupted before finishing (3/18 chunk attempts done)",
          },
        },
      }),
    });
    render(<Harness onExtracted={vi.fn()} />);
    // 提前结束的任务不能显示成「当前图谱」已完成的样子
    expect((await screen.findByTestId("kg-deep-incomplete")).textContent).toBe("未完成 · 已抽出实体 25");
    expect(screen.queryByTestId("kg-deep-current")).toBeNull();

    fireEvent.click(screen.getByTestId("kg-deep-resume"));
    await waitFor(() => {
      expect(post).toHaveBeenCalledWith(EXTRACT_URL, { mode: "llm" });
    });
    expect(confirmMock).not.toHaveBeenCalled(); // 「继续抽取」是明确意图，不再确认
  });

  it("a job that failed after the last chunk offers a retry that needs no LLM call", async () => {
    // 分片都抽过了、任务在收尾（归并/同步）失败：不该只剩「全部重新抽取」这一条
    // 要重花全部大模型调用的路
    mockApi({
      summary: summaryOf({
        current: "llm", graph: { entities: 109, relations: 126 },
        llm: {
          pending_chunks: 0, cached_chunks: 8,
          latest_job: {
            ...DONE_JOB, status: "failed",
            error: "ValueError: winner resolved into the loser chain; skip merge",
          },
        },
      }),
    });
    render(<Harness onExtracted={vi.fn()} />);
    expect((await screen.findByTestId("kg-deep-incomplete")).textContent).toBe("未完成 · 已抽出实体 109");
    // 状态行给「重试」：直接续建（只重做收尾），不经确认框
    expect(screen.getByTestId("kg-deep-resume").textContent).toBe("重试");

    fireEvent.click(screen.getByRole("button", { name: /深度抽取/ }));
    const config = await openedConfirm();
    expect(config.okText).toBe("重试");
    render(config.content as React.ReactElement);
    expect(screen.getByText(/不调用大模型/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "全部重新抽取" })).toBeTruthy(); // 次要动作才是全部重做

    await config.onOk?.();
    await waitFor(() => {
      expect(post).toHaveBeenCalledWith(EXTRACT_URL, { mode: "llm" });
    });
    expect(post).not.toHaveBeenCalledWith(EXTRACT_URL, { mode: "llm", force: true });
  });

  it("restores an active job on mount and keeps polling it", async () => {
    const running: KgJobInfo = {
      ...DONE_JOB, status: "running", total_units: 18, done_units: 3, progress: 16.7,
      entities_found: 25, relations_found: 24,
    };
    mockApi({
      summary: summaryOf({
        current: "rules", graph: { entities: 387, relations: 6018 },
        llm: { pending_chunks: 15, cached_chunks: 3, latest_job: running, active_job: running },
      }),
      job: running,
    });
    render(<Harness onExtracted={vi.fn()} />);

    expect(await screen.findByTestId("kg-deep-progress")).toBeTruthy();
    expect(screen.getByText(/3\/18 片 · 实体 25 · 关系 24/)).toBeTruthy();
    // 深度抽取按钮在任务进行中禁用（防重复派发）
    expect(screen.getByRole("button", { name: /深度抽取/ })).toBeDisabled();
    // 任务一启动就在替换上一轮的快速抽取结果：不再把它标成「当前图谱」
    expect(screen.queryByTestId("kg-quick-current")).toBeNull();
    await waitFor(() => {
      expect(get).toHaveBeenCalledWith(JOB_URL);
    }, { timeout: 5000 });
  }, 15000);

  it("reports a legacy KB that still holds both extraction results", async () => {
    mockApi({ summary: summaryOf({ current: "mixed", graph: { entities: 405, relations: 6018 } }) });
    render(<Harness onExtracted={vi.fn()} />);
    expect(await screen.findAllByTestId("kg-mixed")).toHaveLength(2);
    expect(screen.queryByTestId("kg-deep-current")).toBeNull();
  });

  it("loads the extraction summary on demand before deciding", async () => {
    // 摘要首次加载失败：点按钮时补拉一次，再按补拉到的状态走确认流程
    let attempts = 0;
    get.mockImplementation((url: string) => {
      if (url === SUMMARY_URL) {
        attempts += 1;
        return attempts === 1
          ? Promise.reject(new Error("boom"))
          : Promise.resolve({
              data: summaryOf({ current: "rules", graph: { entities: 387, relations: 6018 } }),
            });
      }
      return Promise.reject(new Error(`Unexpected URL: ${url}`));
    });
    render(<Harness onExtracted={vi.fn()} />);
    fireEvent.click(await screen.findByRole("button", { name: /快速抽取/ }));

    await waitFor(() => expect(confirmMock).toHaveBeenCalledTimes(1));
    expect(confirmMock.mock.calls[0][0].okText).toBe("重新抽取");
    expect(post).not.toHaveBeenCalled();
  });
});

describe("FusionPanel", () => {
  beforeEach(() => {
    get.mockReset();
    post.mockReset();
  });

  it("lists pending suggestions and accepts a merge", async () => {
    get.mockResolvedValue({
      data: [
        {
          id: "s-1", type: "merge_entity", status: "pending", method: "llm",
          similarity: 0.95, canonical_name: null,
          entity_a: { id: "a", name: "点焊", type: "工艺" },
          entity_b: { id: "b", name: "spot welding", type: "工艺" },
          payload: { reason: "同义" },
        },
      ],
    });
    post.mockResolvedValue({ data: { status: "accepted" } });
    const onChanged = vi.fn();
    render(<FusionPanel kbId="kb-1" onChanged={onChanged} />);

    await screen.findByTestId("kg-fusion-item");
    expect(screen.getByText("点焊")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /确认/ }));
    await waitFor(() => {
      expect(post).toHaveBeenCalledWith("/knowledge/bases/kb-1/graph/fusion/suggestions/s-1/accept", {});
    });
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
  });

  it("resolves attribute conflicts with the chosen value", async () => {
    get.mockResolvedValue({
      data: [
        {
          id: "s-2", type: "attribute_conflict", status: "pending", method: "auto",
          similarity: null, canonical_name: null,
          entity_a: { id: "a", name: "电流", type: "指标" }, entity_b: null,
          payload: { attribute: "典型值", values: [{ value: "8kA" }, { value: "10kA" }] },
        },
      ],
    });
    post.mockResolvedValue({ data: { status: "accepted" } });
    render(<FusionPanel kbId="kb-1" />);

    await screen.findByTestId("kg-conflict-radio");
    fireEvent.click(screen.getByLabelText("10kA"));
    fireEvent.click(screen.getByRole("button", { name: /确认/ }));
    await waitFor(() => {
      expect(post).toHaveBeenCalledWith(
        "/knowledge/bases/kb-1/graph/fusion/suggestions/s-2/accept",
        { resolved: { value: "10kA" } },
      );
    });
  });
});

describe("OntologyModal", () => {
  beforeEach(() => {
    get.mockReset();
    post.mockReset();
  });

  it("loads the ontology and saves edits", async () => {
    get.mockResolvedValue({
      data: {
        ontology: { entity_types: ["工艺", "缺陷"], relation_types: ["导致缺陷"] },
        custom: false,
      },
    });
    const put = vi.fn().mockResolvedValue({ data: {} });
    (await import("../../api/client")).default.put = put;
    render(<OntologyModal kbId="kb-1" open onClose={() => {}} />);

    await screen.findByText("工艺");
    expect(get).toHaveBeenCalledWith("/knowledge/bases/kb-1/graph/ontology");
    expect(screen.getByText("工艺")).toBeInTheDocument();
    expect(screen.getByText("导致缺陷")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /保\s*存/ }));
    await waitFor(() => {
      expect(put).toHaveBeenCalledWith("/knowledge/bases/kb-1/graph/ontology", {
        entity_types: ["工艺", "缺陷"],
        relation_types: ["导致缺陷"],
        kg_llm_profile_id: null,
      });
    });
  });
});
