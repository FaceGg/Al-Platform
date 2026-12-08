import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useParams } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import AgentCenterPage from "./AgentCenterPage";

function DetailProbe() {
  const { runId } = useParams();
  return <div>DETAIL:{runId}</div>;
}

const agentCenterMocks = vi.hoisted(() => ({
  listAgentRuns: vi.fn(),
  listPipelineRecipes: vi.fn(),
  getAgentRun: vi.fn(),
  createAgentRun: vi.fn(),
  resumeAgentRun: vi.fn().mockResolvedValue({}),
  fetchDatasetProfile: vi.fn().mockResolvedValue({
    row_count: 0,
    column_count: 0,
    columns: [],
    mutual_info_top: [],
    target: null,
  }),
  fixateRecipe: vi.fn(),
  listRecipeVersions: vi.fn().mockResolvedValue([]),
  rollbackRecipe: vi.fn(),
}));
const datasetMocks = vi.hoisted(() => ({
  listDatasets: vi.fn(),
  getDatasetPreview: vi.fn(),
}));

vi.mock("../api/agentCenter", () => agentCenterMocks);
vi.mock("../api/datasets", () => datasetMocks);
vi.mock("../api/knowledgeCenter", () => ({
  listBindings: vi.fn().mockResolvedValue([]),
  listExperience: vi.fn().mockResolvedValue([]),
  patchBinding: vi.fn(),
  retireExperience: vi.fn(),
  annotateExperience: vi.fn(),
}));
vi.mock("../components/AppLayout", () => ({ default: ({ children }: any) => <>{children}</> }));

describe("AgentCenterPage (design four-tab agent center)", () => {
  beforeEach(() => {
    localStorage.clear();
    agentCenterMocks.listAgentRuns.mockReset().mockResolvedValue([
      {
        id: "aaaabbbb-cccc-dddd-eeee-ffff00001111", project_name: "拧紧产线", target_column: "DECIDE",
        status: "waiting_escalate", current_stage: "s4", round_count: 1, token_used: 9588,
        error_code: "AGENT_REVIEW_ESCALATE", created_at: "2026-10-23T00:00:00Z", updated_at: "2026-10-23T00:01:00Z",
      },
    ]);
    agentCenterMocks.getAgentRun.mockReset().mockResolvedValue({
      id: "aaaabbbb-cccc-dddd-eeee-ffff00001111", project_name: "拧紧产线", target_column: "DECIDE",
      status: "waiting_escalate", current_stage: "s4", round_count: 1, token_used: 9588, token_budget: 120000,
      llm_model_id: "deepseek-chat", error_code: "AGENT_REVIEW_ESCALATE",
      created_at: "2026-10-23T00:00:00Z", updated_at: "2026-10-23T00:01:00Z",
      guidance_json: null, result_json: {},
      memory_json: { rounds: [{
        round: 1,
        s2_attempts: [{ attempt: 1, ok: true }],
        verdict: "escalate",
        hints: ["剔除判定列后重训"],
      }] },
    });
    agentCenterMocks.listPipelineRecipes.mockReset().mockResolvedValue([
      {
        id: "11112222-3333-4444-5555-666677778888", project_name: "拧紧产线", name: "tightening-v1",
        domain: "tightening", target_column: "DECIDE", current_version: 1, version_status: "current",
        change_note: "验收通过固化", created_at: "2026-10-23T00:00:00Z", updated_at: "2026-10-23T00:00:00Z",
      },
    ]);
    datasetMocks.listDatasets.mockReset().mockResolvedValue([]);
    datasetMocks.getDatasetPreview.mockReset().mockResolvedValue({ columns: [] });
  });

  it("defaults to the wizard page with the design step rail", async () => {
    render(<MemoryRouter><AgentCenterPage /></MemoryRouter>);

    expect(await screen.findByText(/新建任务/)).toBeInTheDocument();
    expect(screen.getAllByText(/数据分析/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/启动与服务化/).length).toBeGreaterThan(0);
    // 逐步确认开关已退役（默认开启）：不再渲染 switch
    expect(screen.queryAllByRole("switch", { name: /逐步确认模式/ }).length).toBe(0);
  });

  it("shows the tasks page with agent runs and live metadata", async () => {
    render(<MemoryRouter initialEntries={["/agent?tab=tasks"]}><AgentCenterPage /></MemoryRouter>);

    expect(await screen.findByText(/AGENT_REVIEW_ESCALATE/)).toBeInTheDocument();
    expect(screen.getByText("拧紧产线")).toBeInTheDocument();
    expect(agentCenterMocks.listAgentRuns).toHaveBeenCalled();
  });

  it("navigates to the run detail page from the row action button", async () => {
    render(
      <MemoryRouter initialEntries={["/agent?tab=tasks"]}>
        <Routes>
          <Route path="/agent" element={<AgentCenterPage />} />
          <Route path="/agent/task/:runId" element={<DetailProbe />} />
        </Routes>
      </MemoryRouter>
    );
    fireEvent.click(await screen.findByRole("button", { name: /详情/ }));
    expect(await screen.findByText(/DETAIL:aaaabbbb-cccc-dddd-eeee-ffff00001111/)).toBeInTheDocument();
    // 行内展开已移除：任务列表页不再触发档案加载
    expect(agentCenterMocks.getAgentRun).not.toHaveBeenCalled();
  });

  it("no longer offers the AutoML jobs source (engine jobs live in AutoMLPage only)", async () => {
    // 用户裁定 2026-12-08：任务列表只展示 Agent 运行记录——智能体 S3 验收
    // 训练不落 TrainingJob 表（结果在运行详情档案），平台引擎作业（算法
    // 平台 AutoML 任务/闭环重训铸造/服务化铸造）混排在此只会误导。
    render(<MemoryRouter initialEntries={["/agent?tab=tasks"]}><AgentCenterPage /></MemoryRouter>);

    expect(await screen.findByText(/AGENT_REVIEW_ESCALATE/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /AutoML/ })).not.toBeInTheDocument();
    expect(agentCenterMocks.listAgentRuns).toHaveBeenCalled();
  });

  it("switches to the recipes tab with real rows", async () => {
    render(<MemoryRouter initialEntries={["/agent?tab=recipes"]}><AgentCenterPage /></MemoryRouter>);
    expect(await screen.findByText("tightening-v1")).toBeInTheDocument();
    expect(screen.getByText("验收通过固化")).toBeInTheDocument();
  });

  it("switches to the knowledge tab with the embedded center", async () => {
    render(<MemoryRouter initialEntries={["/agent?tab=knowledge"]}><AgentCenterPage /></MemoryRouter>);
    // §16.1 合并呈现：知识中心直接内嵌（绑定配置表标题来自同一 i18n 节）
    const matches = await screen.findAllByText(/绑定配置|知识中心|Knowledge/);
    expect(matches.length).toBeGreaterThan(1);
  });
});
