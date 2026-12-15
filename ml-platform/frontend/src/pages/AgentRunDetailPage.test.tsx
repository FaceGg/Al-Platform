import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import AgentRunDetailPage from "./AgentRunDetailPage";

const mocks = vi.hoisted(() => ({
  getAgentRun: vi.fn(),
  resumeAgentRun: vi.fn(),
}));

vi.mock("../api/agentCenter", () => mocks);
vi.mock("../components/AppLayout", () => ({ default: ({ children }: any) => <>{children}</> }));

const RUN_ID = "486ea7f9-f342-49a8-a3d3-41e9ac12aff1";

// 相对当前时间生成夹具时间戳（90 分钟前的 UTC ISO），避免固定时间随真实时间流逝漂移。
const UPDATED_AT = new Date(Date.now() - 90 * 60 * 1000).toISOString().replace(/\.\d{3}Z$/, "Z");
const CREATED_AT = new Date(Date.now() - 92 * 60 * 1000).toISOString().replace(/\.\d{3}Z$/, "Z");

const detailFixture = {
  id: RUN_ID,
  project_id: null,
  project_name: "电焊小样本",
  target_column: "fault",
  status: "waiting_escalate",
  current_stage: "s1",
  round_count: 1,
  token_used: 0,
  token_budget: null,
  llm_model_id: "deepseek-chat",
  error_code: "AGENT_S1_LLM_FAILED",
  created_at: CREATED_AT,
  updated_at: UPDATED_AT,
  dataset_artifact_id: null,
  result_json: {},
  memory_json: {
    rounds: [],
    escalation: {
      code: "AGENT_S1_LLM_FAILED",
      detail: "llm_call_failed: ReadTimeout: timed out",
      round: 1,
    },
  },
};

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/agent/task/:runId" element={<AgentRunDetailPage />} />
        <Route path="/agent" element={<div>BACK-TO-JOBS</div>} />
      </Routes>
    </MemoryRouter>
  );
}

describe("AgentRunDetailPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.getAgentRun.mockResolvedValue(detailFixture);
  });

  it("loads the archive for the routed run id and shows metadata", async () => {
    renderAt(`/agent/task/${RUN_ID}`);

    expect(mocks.getAgentRun).toHaveBeenCalledWith(RUN_ID);
    expect(await screen.findByText(/fault/)).toBeInTheDocument();
    expect(screen.getByText("电焊小样本")).toBeInTheDocument();
    expect(screen.getAllByText(/deepseek-chat/).length).toBeGreaterThan(0);
  });

  it("surfaces the persisted escalation detail (486ea7f9 diagnosability)", async () => {
    renderAt(`/agent/task/${RUN_ID}`);

    expect(await screen.findByText(/待人工决策原因/)).toBeInTheDocument();
    expect(screen.getByText(/ReadTimeout: timed out/)).toBeInTheDocument();
  });

  it("renders relative update time in the correct timezone", async () => {
    renderAt(`/agent/task/${RUN_ID}`);
    const outcome = await screen.findByText(/⏸ 未达验收标准/);
    const finalBlock = outcome.closest(".agent-line");
    // 90 分钟前（UTC 正确解析）必须显示为小时级相对时间；时区 bug 会显示成
    // "负偏移被钳为刚刚"或"十几小时前"级别错位——用区间断言钉住正确区间。
    expect(finalBlock?.textContent).toMatch(/[12] 小时前/);
    expect(finalBlock?.textContent).not.toMatch(/1[0-9] 小时前/);
  });

  it("shows the load failure state for a missing run", async () => {
    mocks.getAgentRun.mockRejectedValue(new Error("404"));
    renderAt(`/agent/task/${RUN_ID}`);

    expect(await screen.findByText(/档案加载失败/)).toBeInTheDocument();
  });

  it("renders the injected skills panel when the run carries skills", async () => {
    // 已安装技能运行时接入（2026-12-15）：名称/版本/字符数/截断/依赖补齐 +
    // 未注入清单；无技能的任务不渲染该面板
    mocks.getAgentRun.mockResolvedValue({
      ...detailFixture,
      memory_json: {
        ...detailFixture.memory_json,
        injected_skills: [
          { id: "sk-1", name: "dep-base", version: "v1.0.0", chars: 1200, truncated: false, source: "dependency" },
          { id: "sk-2", name: "tightening-spec", version: "v2.0.0", chars: 4000, truncated: true, source: "selected" },
          { id: "sk-3", name: "oversized", version: "v1.1.0", source: "selected", skipped: "total_budget" },
        ],
        injected_skills_missing: ["ghost-skill"],
        // 解析说明（复审 C5）：超限截断、依赖未安装——用户据此知道「少注入了什么」
        injected_skills_notes: [
          "技能 tightening-spec 声明的依赖 missing-dep 未安装或已停用，已跳过",
          "含依赖共 6 个技能超出 5 个上限，未注入：oversized",
        ],
      },
    });
    renderAt(`/agent/task/${RUN_ID}`);

    expect(await screen.findByTestId("injected-skills-panel")).toBeInTheDocument();
    expect(screen.getByText(/dep-base/)).toBeInTheDocument();
    expect(screen.getByText(/v2\.0\.0/)).toBeInTheDocument();
    expect(screen.getByText(/4000 字符，已截断/)).toBeInTheDocument();
    expect(screen.getByText(/依赖补齐/)).toBeInTheDocument();
    expect(screen.getByText(/超出合计预算未注入/)).toBeInTheDocument();
    expect(screen.getByText(/未注入：ghost-skill/)).toBeInTheDocument();
    const notes = screen.getByTestId("injected-skills-notes");
    expect(notes).toHaveTextContent(/说明：/);
    expect(notes).toHaveTextContent(/missing-dep 未安装或已停用/);
    expect(notes).toHaveTextContent(/含依赖共 6 个技能超出 5 个上限/);
  });

  it("hides the injected skills notes when the run has none", async () => {
    renderAt(`/agent/task/${RUN_ID}`);
    await screen.findByText(/fault/);
    expect(screen.queryByTestId("injected-skills-notes")).toBeNull();
  });

  it("hides the injected skills panel when the run has no skills", async () => {
    renderAt(`/agent/task/${RUN_ID}`);
    expect(await screen.findByText(/fault/)).toBeInTheDocument();
    expect(screen.queryByTestId("injected-skills-panel")).toBeNull();
  });

  it("lists the injected skills in the modeling-config knowledge row", async () => {
    // 复审清理项：向导第一步「知识源」能选技能，档案「建模配置 → 知识源」行
    // 此前只显示平台经验与知识库——补上实际注入的技能名（超预算跳过的并列出）
    mocks.getAgentRun.mockResolvedValue({
      ...detailFixture,
      status: "accepted",
      guidance_json: { skill_ids: ["sk-1", "sk-2", "sk-3"], max_rounds: 1 },
      memory_json: {
        injected_skills: [
          { id: "sk-1", name: "dep-base", version: "v1.0.0", source: "dependency" },
          { id: "sk-2", name: "tightening-spec", version: "v2.0.0", source: "selected" },
          { id: "sk-3", name: "oversized", version: "v1.1.0", source: "selected", skipped: "total_budget" },
        ],
      },
    });
    renderAt(`/agent/task/${RUN_ID}`);
    expect(await screen.findByTestId("config-skills")).toHaveTextContent("技能：dep-base、tightening-spec");
    expect(screen.getByText(/平台经验：注入/)).toBeInTheDocument();
  });

  it("shows the requested skill count before the injection record exists", async () => {
    mocks.getAgentRun.mockResolvedValue({
      ...detailFixture,
      status: "running",
      guidance_json: { skill_ids: ["sk-1", "sk-2"] },
    });
    renderAt(`/agent/task/${RUN_ID}`);
    expect(await screen.findByTestId("config-skills")).toHaveTextContent("技能：请求 2");
  });

  it("omits the skills line when the run requested no skill", async () => {
    mocks.getAgentRun.mockResolvedValue({
      ...detailFixture,
      guidance_json: { max_rounds: 1 },
    });
    renderAt(`/agent/task/${RUN_ID}`);
    expect(await screen.findByText(/平台经验：注入/)).toBeInTheDocument();
    expect(screen.queryByTestId("config-skills")).toBeNull();
  });
});
