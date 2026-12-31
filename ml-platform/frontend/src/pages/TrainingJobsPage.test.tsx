import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import TrainingJobsPage from "./TrainingJobsPage";

const mocks = vi.hoisted(() => ({
  createExperiment: vi.fn(),
  deleteExperiment: vi.fn(),
  listExperiments: vi.fn(),
  listExperimentRuns: vi.fn(),
  compareExperimentRuns: vi.fn(),
  listTrainingJobs: vi.fn(),
  getTrainingJob: vi.fn(),
  createTrainingJob: vi.fn(),
  deleteTrainingJob: vi.fn(),
  listTrainingCheckpoints: vi.fn(),
  stopTrainingJob: vi.fn(),
  resumeTrainingJob: vi.fn(),
  createTensorBoardSession: vi.fn(),
}));
const dashboardEvents = vi.hoisted(() => ({ notifyDashboardStatsChanged: vi.fn() }));

vi.mock("../components/AppLayout", () => ({ default: ({ children }: any) => <>{children}</> }));
vi.mock("../i18n", () => ({
  useI18n: () => ({
    lang: "en",
    t: {
      common: { create: "Create", error: "Error", no_data: "No data", refresh: "Refresh", confirm: "Confirm", cancel: "Cancel", delete: "Delete", success: "Success" },
      training: {
        title: "Training operations", experiments: "Experiments", jobs: "Training jobs",
        new_experiment: "New experiment", experiment_name: "Experiment name", description: "Description",
        runs: "Runs", compare: "Compare", new_job: "New training", details: "Details",
        dataset_artifact: "Dataset artifact", model_artifact: "Model artifact", model_library: "Model library",
        status: "Status", metrics: "Metrics", operator: "Operator", started: "Started", stop: "Stop",
        confirm_stop: "Confirm stop", resume: "Resume", tensorboard: "TensorBoard", checkpoints: "Checkpoints",
        epoch: "Epoch", progress: "Progress", name: "Name", project: "Project", creator: "Creator", all_projects: "All projects", target_column: "Target column",
        all_jobs: "All jobs", source: "Source", source_automl: "AutoML", source_manual: "Manual training",
        experiment_deleted: "Experiment deleted", run_count_unit: "runs", runs_unavailable: "Runs unavailable",
        empty_experiment_jobs: "No training jobs under this experiment",
      },
      model: { actions: "Actions" },
    },
  }),
}));
vi.mock("../api/experiments", () => ({
  createExperiment: mocks.createExperiment,
  deleteExperiment: mocks.deleteExperiment,
  listExperiments: mocks.listExperiments,
  listExperimentRuns: mocks.listExperimentRuns,
  compareExperimentRuns: mocks.compareExperimentRuns,
}));
vi.mock("../api/training", () => ({
  listTrainingJobs: mocks.listTrainingJobs,
  getTrainingJob: mocks.getTrainingJob,
  createTrainingJob: mocks.createTrainingJob,
  deleteTrainingJob: mocks.deleteTrainingJob,
  listTrainingCheckpoints: mocks.listTrainingCheckpoints,
  stopTrainingJob: mocks.stopTrainingJob,
  resumeTrainingJob: mocks.resumeTrainingJob,
  createTensorBoardSession: mocks.createTensorBoardSession,
}));
vi.mock("../api/client", () => ({
  default: {
    get: vi.fn().mockImplementation((url: string) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [{ id: "p1", name: "Weld line" }, { id: "p2", name: "Body shop" }] } });
      if (url === "/projects/p1/datasets") return Promise.resolve({ data: { items: [{ artifact_id: "d1", name: "weld.csv" }] } });
      if (url === "/datasets/d1/preview") return Promise.resolve({ data: { columns: ["torque", "quality"] } });
      return Promise.resolve({ data: { items: [] } });
    }),
  },
  formatApiError: (_error: unknown, fallback: string) => fallback,
}));
vi.mock("echarts-for-react", () => ({ default: () => <div data-testid="metric-chart" /> }));
vi.mock("../events/dashboardStats", () => dashboardEvents);

const experiment = (id: string, projectId: string, name: string, runCount: number | null = 0) => ({
  id, project_id: projectId, project_name: projectId === "p1" ? "Weld line" : "Body shop", created_by: "u1", created_by_name: "alice",
  name, description: "", mlflow_experiment_id: `m-${id}`, created_at: "2026-07-17", updated_at: "2026-07-17", run_count: runCount,
});

const activeNavButton = () => document.querySelector(".training-experiment-nav__item-btn--active");
/** 左栏实验导航：任务表归属列的实验名按钮与左栏实验按钮同名，定位左栏须限定范围。 */
const nav = () => within(document.querySelector(".training-experiment-nav") as HTMLElement);

/** antd Select 的选项渲染在 document.body 的下拉层里：返回当前打开的下拉里全部可点击选项。 */
async function openedOptions(): Promise<HTMLElement[]> {
  return waitFor(() => {
    const opened = Array.from(document.querySelectorAll<HTMLElement>(".ant-select-dropdown"))
      .filter((node) => !node.classList.contains("ant-select-dropdown-hidden"));
    const options = opened
      .flatMap((dropdown) => Array.from(dropdown.querySelectorAll<HTMLElement>(".ant-select-item-option")));
    if (options.length === 0) throw new Error("no select options opened");
    return options;
  });
}

async function openSelect(select: Element | null) {
  if (!select) throw new Error("select not rendered");
  fireEvent.mouseDown(select.querySelector(".ant-select-selector") as HTMLElement);
}

/** 打开表单字段对应的下拉并按选项 title 点选。 */
async function pickSelectOption(formLabel: string, optionTitle: string, scope: Pick<typeof screen, "getByLabelText"> = screen) {
  await openSelect(scope.getByLabelText(formLabel).closest(".ant-select"));
  // antd Select 的 aria-label 同时挂在外层与 input 上：表单字段靠 label 的 htmlFor 只命中 input
  const option = (await openedOptions()).find((node) => node.getAttribute("title") === optionTitle);
  if (!option) throw new Error(`option ${optionTitle} not found`);
  fireEvent.click(option);
}

describe("TrainingJobsPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.listExperiments.mockResolvedValue([experiment("e1", "p1", "Weld baseline", 2)]);
    mocks.listExperimentRuns.mockResolvedValue({ items: [
      { run_id: "run-a", experiment_id: "m-e1", run_name: "A", status: "FINISHED", start_time: 1, end_time: 2, artifact_uri: null, params: {}, metrics: { val_accuracy: 0.91 }, tags: {}, parent_run_id: null },
      { run_id: "run-b", experiment_id: "m-e1", run_name: "B", status: "FINISHED", start_time: 1, end_time: 2, artifact_uri: null, params: {}, metrics: { val_accuracy: 0.94 }, tags: {}, parent_run_id: null },
    ], total: 2 });
    mocks.compareExperimentRuns.mockResolvedValue({
      run_ids: ["run-a", "run-b"], param_names: [], metric_names: ["val_accuracy"],
      runs: [
        { run_id: "run-a", metrics: { val_accuracy: 0.91 }, params: {}, metric_history: { val_accuracy: [{ key: "val_accuracy", value: 0.91, timestamp: 1, step: 1 }] }, missing: { params: [], metrics: [] } },
        { run_id: "run-b", metrics: { val_accuracy: 0.94 }, params: {}, metric_history: { val_accuracy: [{ key: "val_accuracy", value: 0.94, timestamp: 1, step: 1 }] }, missing: { params: [], metrics: [] } },
      ],
    });
    mocks.listTrainingJobs.mockResolvedValue([
      { id: "job-1", experiment_id: "e1", name: "running-job", project_id: "p1", project_name: "Weld line", created_by_name: "alice", status: "running", current_epoch: 2, total_epochs: 10, operator_id: "incremental_sgd" },
      { id: "job-2", experiment_id: "e1", name: "completed-job", project_id: "p1", project_name: "Weld line", created_by_name: "alice", status: "completed", current_epoch: 10, total_epochs: 10, mlflow_run_id: "run-b" },
    ]);
    mocks.listTrainingCheckpoints.mockResolvedValue([
      { path: "checkpoints/best.joblib", uri: "mlflow-artifacts:/best", is_dir: false, file_size: 128 },
    ]);
    mocks.createTensorBoardSession.mockResolvedValue({ url: "/api/training/tensorboard/token/" });
    mocks.stopTrainingJob.mockResolvedValue({});
    mocks.resumeTrainingJob.mockResolvedValue({});
    mocks.createExperiment.mockResolvedValue(experiment("e2", "p1", "New baseline"));
    mocks.createTrainingJob.mockResolvedValue({ job_id: "job-3", status: "queued", task_id: "t3" });
    dashboardEvents.notifyDashboardStatsChanged.mockReset();
  });

  it("opens on all jobs with the experiment navigator and source/experiment columns", async () => {
    render(<TrainingJobsPage />);

    // 默认「全部任务」：跨实验的全局视图，等价于合并前的训练任务页签
    expect(await screen.findByText("running-job")).toBeInTheDocument();
    expect(activeNavButton()).toHaveTextContent("All jobs");
    expect(screen.getByRole("columnheader", { name: "Source" })).toBeInTheDocument();
    // 实验与项目两级归属合成一列：主行实验名（可点下钻）、副行项目名
    expect(screen.getByRole("columnheader", { name: "Experiments" })).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Project" })).not.toBeInTheDocument();
    expect(screen.getByRole("columnheader", { name: "Creator" })).toBeInTheDocument();
    expect(screen.getByText("Manual training")).toBeInTheDocument();
    const owner = screen.getAllByRole("button", { name: "Weld baseline" })[0];
    expect(owner).toHaveClass("training-job-owner__name");
    expect(owner.closest("td")).toHaveTextContent("Weld line");
    expect(screen.getAllByText("Weld line").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("alice").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("All projects")).toBeInTheDocument();
    // 页签已合并：不再有两个并列页签，实验与任务同屏
    expect(screen.queryByRole("tab")).not.toBeInTheDocument();

    // 左栏实验行显示实测运行记录数（不再恒为 0）与全部项目下的项目名
    // （限定在左栏内查找：任务表归属列的实验名按钮与它同名）
    const experimentButton = nav().getByRole("button", { name: /^Weld baseline/ });
    expect(experimentButton).toHaveTextContent("2 runs");
    expect(experimentButton).toHaveTextContent("Weld line");

    const actionsHeader = screen.getByRole("columnheader", { name: "Actions" });
    expect(actionsHeader).toHaveStyle({ textAlign: "right" });
    expect(actionsHeader).toHaveClass("training-operation-column");
    // 右栏比合并前的全宽页签窄：操作列固定右侧，列多时横向滚动也不丢操作入口
    expect(actionsHeader).toHaveClass("ant-table-cell-fix-right");
    const actionsCell = screen.getAllByRole("button", { name: "Details" })[0].closest("td");
    expect(actionsCell).toHaveStyle({ textAlign: "right" });
    expect(actionsCell).toHaveClass("training-operation-column");
  });

  it("shows unknown run counts as unavailable instead of zero", async () => {
    mocks.listExperiments.mockResolvedValue([experiment("e1", "p1", "Weld baseline", null)]);
    render(<TrainingJobsPage />);

    // 追踪服务不可用时后端返回 null：不能显示成「0 runs」
    // （左栏实验行的副行是「运行记录数 · 项目名」，按子串断言）
    expect(await nav().findByRole("button", { name: /^Weld baseline/ })).toHaveTextContent("Runs unavailable");
    expect(screen.queryByText("0 runs")).not.toBeInTheDocument();
  });

  it("filters jobs to the selected experiment and files a new job into it", async () => {
    mocks.listExperiments.mockResolvedValue([experiment("e1", "p1", "Weld baseline", 2), experiment("e2", "p1", "Body baseline")]);
    mocks.listTrainingJobs.mockResolvedValue([
      { id: "job-1", experiment_id: "e1", name: "running-job", project_name: "Weld line", created_by_name: "alice", status: "running", current_epoch: 2, total_epochs: 10, operator_id: "incremental_sgd" },
      { id: "job-9", experiment_id: "e2", name: "other-job", project_name: "Weld line", created_by_name: "alice", status: "completed", current_epoch: 5, total_epochs: 5 },
    ]);
    render(<TrainingJobsPage />);
    await screen.findByText("other-job");

    fireEvent.click(nav().getByRole("button", { name: /^Weld baseline/ }));

    await waitFor(() => expect(screen.queryByText("other-job")).not.toBeInTheDocument());
    expect(screen.getByText("running-job")).toBeInTheDocument();
    expect(activeNavButton()).toHaveTextContent("Weld baseline");
    // 项目与实验由右栏信息条承载，任务表不再重复归属列
    expect(screen.queryByRole("columnheader", { name: "Experiments" })).not.toBeInTheDocument();
    expect(screen.getByText("2 runs")).toBeInTheDocument();

    // 新建任务直接归入当前实验：项目与实验预填，实验选项按该项目单独拉取
    fireEvent.click(screen.getByRole("button", { name: "New training" }));
    await waitFor(() => expect(mocks.listExperiments).toHaveBeenCalledWith("p1"));
    const dialog = within(document.querySelector(".ant-modal") as HTMLElement);
    expect(await dialog.findByText("Weld baseline")).toBeInTheDocument();
    expect(dialog.queryByText("Body baseline")).not.toBeInTheDocument();

    fireEvent.change(dialog.getByLabelText("Name"), { target: { value: "weld-rerun" } });
    await pickSelectOption("Dataset artifact", "weld.csv", dialog);
    await pickSelectOption("Target column", "quality", dialog);
    fireEvent.click(dialog.getByRole("button", { name: "Create" }));

    await waitFor(() => expect(mocks.createTrainingJob).toHaveBeenCalledWith(expect.objectContaining({
      project_id: "p1", experiment_id: "e1", dataset_artifact_id: "d1", target_column: "quality", name: "weld-rerun",
    })));
  }, 20_000);

  it("drills into an Experiment from the owner column of all jobs", async () => {
    render(<TrainingJobsPage />);
    await screen.findByText("running-job");

    // 「全部任务」里点任务所属的实验名，等价于在左栏选中该实验
    fireEvent.click(screen.getAllByRole("button", { name: "Weld baseline" })[0]);

    await waitFor(() => expect(activeNavButton()).toHaveTextContent("Weld baseline"));
    expect(screen.queryByRole("columnheader", { name: "Experiments" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Runs$/ })).toBeInTheDocument();
  });

  it("labels jobs by their source", async () => {
    mocks.listTrainingJobs.mockResolvedValueOnce([
      { id: "automl-job", experiment_id: "e1", name: "automl-job", status: "completed", operator_id: "automl", mlflow_run_id: "automl-run" },
      { id: "legacy-job", experiment_id: null, name: "legacy-job", status: "completed" },
    ]);
    render(<TrainingJobsPage />);
    expect(await screen.findByText("automl-job")).toBeInTheDocument();

    // 自动建模产出的任务与手动训练同表展示，靠来源标签区分
    expect(screen.getByText("AutoML")).toBeInTheDocument();
    // 实验被删除后任务仍在，所属实验如实标注而不是消失
    expect(screen.getByText("Experiment deleted")).toBeInTheDocument();
  });

  it("lists only the experiments of the project picked in the new-job dialog", async () => {
    mocks.listExperiments.mockImplementation(async (projectId?: string) => (projectId === "p2"
      ? [experiment("e2", "p2", "Body baseline")]
      : [experiment("e1", "p1", "Weld baseline", 2), experiment("e2", "p2", "Body baseline")]));
    render(<TrainingJobsPage />);
    await screen.findByText("running-job");

    // 「全部项目」下打开：左栏是两个项目的实验，弹窗必须按所选项目过滤
    fireEvent.click(screen.getByRole("button", { name: "New training" }));
    const dialog = within(document.querySelector(".ant-modal") as HTMLElement);
    await dialog.findByText("New training");
    await pickSelectOption("Project", "Body shop", dialog);

    // 选项只在下拉打开时渲染：打开实验下拉，按项目 p2 单独拉取后只应有该项目的实验
    await waitFor(() => expect(mocks.listExperiments).toHaveBeenCalledWith("p2"));
    await openSelect(dialog.getByLabelText("Experiment name").closest(".ant-select"));
    const titles = (await openedOptions()).map((node) => node.getAttribute("title"));
    expect(titles).toEqual(["Body baseline"]);
  }, 20_000);

  it("creates an Experiment in the project chosen by the header filter", async () => {
    render(<TrainingJobsPage />);
    await screen.findByText("running-job");

    // 页头筛选选到第二个项目：新建实验必须落在该项目，而不是固定的项目列表第一项
    // （页头筛选只有 aria-label，antd 同时挂在外层与 input 上，改按当前显示值定位）
    await openSelect(screen.getByText("All projects").closest(".ant-select"));
    fireEvent.click((await openedOptions()).find((node) => node.getAttribute("title") === "Body shop") as HTMLElement);
    await waitFor(() => expect(mocks.listExperiments).toHaveBeenCalledWith("p2"));

    fireEvent.click(screen.getByRole("button", { name: "New experiment" }));
    const dialog = within(document.querySelector(".ant-modal") as HTMLElement);
    // 弹窗项目字段预填为页头筛选的项目
    expect(await dialog.findByText("Body shop")).toBeInTheDocument();
    fireEvent.change(dialog.getByLabelText("Experiment name"), { target: { value: "New baseline" } });
    fireEvent.click(dialog.getByRole("button", { name: "Create" }));

    await waitFor(() => expect(mocks.createExperiment).toHaveBeenCalledWith({
      project_id: "p2", name: "New baseline", description: "",
    }));
  }, 20_000);

  it("opens the runs of the selected Experiment and compares two Runs", async () => {
    render(<TrainingJobsPage />);
    fireEvent.click(await nav().findByRole("button", { name: /^Weld baseline/ }));

    // 运行记录入口随实验走：在右栏信息条上，不必回到独立的实验页签
    // （按钮带图标，可访问名是「图标名 + 文案」，按结尾匹配）
    fireEvent.click(screen.getByRole("button", { name: /Runs$/ }));
    fireEvent.click(await screen.findByRole("checkbox", { name: "run-a" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "run-b" }));
    fireEvent.click(screen.getByRole("button", { name: "Compare" }));

    expect(await screen.findByText("val_accuracy")).toBeInTheDocument();
    expect(screen.getByText("0.94")).toBeInTheDocument();
    expect(screen.getByTestId("metric-chart")).toBeInTheDocument();
  }, 10_000);

  it("stops, resumes, and opens TensorBoard through platform actions", async () => {
    const open = vi.spyOn(window, "open").mockImplementation(() => null);
    render(<TrainingJobsPage />);
    expect(await screen.findByText("running-job")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Stop running-job" }));
    fireEvent.click(await screen.findByText("Confirm stop"));
    await waitFor(() => expect(mocks.stopTrainingJob).toHaveBeenCalledWith("job-1"));

    fireEvent.click(screen.getByRole("button", { name: "Resume" }));
    fireEvent.click(await screen.findByRole("button", { name: "Resume checkpoints/best.joblib" }));
    await waitFor(() => expect(mocks.resumeTrainingJob).toHaveBeenCalledWith("job-2", "checkpoints/best.joblib"));

    fireEvent.click(screen.getByRole("button", { name: "TensorBoard" }));
    await waitFor(() => expect(open).toHaveBeenCalledWith("/api/training/tensorboard/token/", "_blank", "noopener,noreferrer"));
  }, 20_000);

  it("keeps AutoML resume and TensorBoard actions visible but disabled", async () => {
    mocks.listTrainingJobs.mockResolvedValueOnce([
      { id: "automl-job", name: "automl-job", status: "completed", operator_id: "automl", mlflow_run_id: "automl-run" },
    ]);
    render(<TrainingJobsPage />);

    const resume = await screen.findByRole("button", { name: "Resume" });
    const tensorboard = screen.getByRole("button", { name: "TensorBoard" });
    expect(screen.getByRole("button", { name: "Details" })).toBeInTheDocument();
    expect(resume).toBeDisabled();
    expect(tensorboard).toBeDisabled();
    fireEvent.click(resume);
    fireEvent.click(tensorboard);
    expect(mocks.listTrainingCheckpoints).not.toHaveBeenCalled();
    expect(mocks.createTensorBoardSession).not.toHaveBeenCalled();
  });

  it("deletes terminal jobs and selected idle Experiments, then returns to all jobs", async () => {
    // 首次加载两个实验；删除成功后的刷新只剩未被删除的那个
    const kept = experiment("e1", "p1", "Weld baseline");
    mocks.listExperiments.mockResolvedValueOnce([kept, experiment("e3", "p1", "Idle baseline")]).mockResolvedValue([kept]);
    mocks.deleteExperiment.mockResolvedValue(undefined);
    mocks.deleteTrainingJob.mockResolvedValue({ deleted: 1 });
    render(<TrainingJobsPage />);
    await screen.findByText("running-job");

    // 运行中的任务不可删；有运行中任务的实验同样不给删除
    expect(screen.queryByRole("button", { name: "Delete running-job" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Delete Weld baseline" })).not.toBeInTheDocument();
    fireEvent.click(await screen.findByRole("button", { name: "Delete completed-job" }));
    fireEvent.click(await screen.findByRole("button", { name: "Delete" }));
    await waitFor(() => expect(mocks.deleteTrainingJob).toHaveBeenCalledWith("job-2"));
    expect(dashboardEvents.notifyDashboardStatsChanged).toHaveBeenCalled();

    // 选中无活跃任务的实验后删除它：右栏回到「全部任务」，不留悬空的实验信息条
    fireEvent.click(nav().getByRole("button", { name: /^Idle baseline/ }));
    expect(await screen.findByRole("button", { name: /Runs$/ })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Delete Idle baseline" }));
    fireEvent.click(await screen.findByRole("button", { name: "Delete" }));
    await waitFor(() => expect(mocks.deleteExperiment).toHaveBeenCalledWith("e3"));
    await waitFor(() => expect(activeNavButton()).toHaveTextContent("All jobs"));
    expect(screen.queryByRole("button", { name: /Runs$/ })).not.toBeInTheDocument();
  }, 20_000);

  it("hides deletion for Experiments with active training", async () => {
    mocks.listExperiments.mockResolvedValue([experiment("e-active", "p1", "Active baseline")]);
    mocks.listTrainingJobs.mockResolvedValue([
      { id: "pending-job", experiment_id: "e-active", name: "pending-job", status: "pending" },
    ]);
    render(<TrainingJobsPage />);

    // 合并后实验名同时出现在左栏与任务表的「所属实验」列
    expect((await screen.findAllByText("Active baseline")).length).toBeGreaterThanOrEqual(1);
    expect(screen.queryByRole("button", { name: "Delete Active baseline" })).not.toBeInTheDocument();
    expect(await screen.findByText("pending-job")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Delete pending-job" })).not.toBeInTheDocument();
  });
});
