import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { App as AntApp } from "antd";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router-dom";

import AutoMLPage from "./AutoMLPage";

const QUALITY_REPORT_COLUMNS = [
  "wld1c", "wld2c", "tipv1", "tipv2", "wres", "energy",
  "wld_spatter_strength", "wld1_spatter_strength", "wld2_spatter_strength",
  "spatterpos_wld", "spatterpos_pre", "spotdiameter", "spotposition", "spattercode",
  "cvei", "cvev", "cver", "cvep",
];

const AUTOML_ALGORITHM_IDS = [
  "lightgbm",
  "xgboost",
  "catboost",
  "gbdt",
  "random_forest",
  "extra_trees",
  "hist_gradient_boosting",
  "mlp",
];

// 无监督工况列过滤样本（技术方案 §3.1 G1 / §6）：
// feature / row_id 采样内去重 300（>200）→ 高基数数值列，必须被过滤；
// device_no 去重 4（≤200）→ 低基数数值列，保留；
// station_code 为非数值列 → 保留。
const ANOMALY_COLUMNS = ["feature", "device_no", "row_id", "station_code"];
const ANOMALY_DTYPES = { feature: "float64", device_no: "int64", row_id: "int64", station_code: "object" };
const ANOMALY_PREVIEW_ROWS = Array.from({ length: 300 }, (_, index) => ({
  feature: index,
  device_no: index % 4,
  row_id: index,
  station_code: "ST-1",
}));

const api = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn(), delete: vi.fn() }));
const datasets = vi.hoisted(() => ({ listDatasets: vi.fn(), getDatasetPreview: vi.fn() }));

// AutoMLPage 合并常规数据+智能体特征表两组请求（特征表直接可选特性）——
// mock 按第二参数分流：特征表请求返回空，常规请求返回夹具数据
function mockListDatasets(items: any[]) {
  datasets.listDatasets.mockImplementation((_projectId?: string, options?: { agentFeatures?: boolean }) =>
    Promise.resolve(options?.agentFeatures ? [] : items));
}
const quality = vi.hoisted(() => ({
  createQualityRun: vi.fn(),
  downloadQualityArtifact: vi.fn(),
  getQualityRun: vi.fn(),
}));
const qualityDomain = vi.hoisted(() => ({ listQualityScenes: vi.fn() }));
const dashboardEvents = vi.hoisted(() => ({ notifyDashboardStatsChanged: vi.fn() }));

vi.mock("../components/AppLayout", () => ({ default: ({ children }: any) => <>{children}</> }));
vi.mock("../api/client", () => ({
  default: api,
  formatApiError: (error: any, fallback: string) => {
    const detail = error?.response?.data?.detail;
    if (detail && typeof detail === "object") {
      return `${detail.code}: ${detail.message}`;
    }
    return String(detail || fallback);
  },
}));
vi.mock("../api/datasets", () => datasets);
vi.mock("../api/spotWeldQuality", () => quality);
vi.mock("../api/qualityDomain", () => ({
  listQualityScenes: qualityDomain.listQualityScenes,
  listQualityStations: vi.fn().mockResolvedValue([]),
  listQualitySpecLimits: vi.fn().mockResolvedValue([]),
  sceneExcludedColumns: (scene: any) =>
    Object.entries(scene?.field_roles || {})
      .filter(([role]) => !["target", "feature"].includes(role))
      .map(([, column]) => column),
  FIELD_ROLE_EXCLUDED: new Set([
    "ignore", "sample_key", "product", "batch", "shift",
    "collected_at", "time", "group", "condition", "waveform",
  ]),
}));
vi.mock("../events/dashboardStats", () => dashboardEvents);
vi.mock("../i18n", () => ({
  useI18n: () => ({
    t: {
      common: { error: "Error", success: "Success", loading: "Loading" },
      automl: {
        title: "AutoML", select_project: "Project", select_dataset: "Dataset",
        target: "Target", task: "Task", budget: "Budget", run: "Run", score: "Score",
      },
      training: { experiments: "Experiment", new_experiment: "New Experiment" },
      knowledge: { name: "Name" },
    },
  }),
}));

describe("AutoMLPage", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  beforeEach(() => {
    api.get.mockReset();
    api.post.mockReset();
    api.delete.mockReset();
    datasets.listDatasets.mockReset();
    datasets.getDatasetPreview.mockReset();
    api.get.mockImplementation((url: string) => {
      if (url === "/training/automl/jobs") {
        return Promise.resolve({ data: [] });
      }
      if (url === "/experiments") {
        return Promise.resolve({ data: { items: [{ id: "experiment-1", name: "Experiment 1" }] } });
      }
      return Promise.resolve({ data: { items: [{ id: "project-1", name: "Weld line", project_role: "owner" }] } });
    });
    mockListDatasets([{ id: "dataset-1", name: "weld.csv", format: "csv" }]);
    datasets.getDatasetPreview.mockResolvedValue({
      columns: ["feature", "force", "quality"],
      dtypes: { feature: "float64", force: "float64", quality: "int64" },
      preview: [],
    });
    quality.createQualityRun.mockReset();
    quality.downloadQualityArtifact.mockReset();
    quality.getQualityRun.mockReset();
    quality.createQualityRun.mockResolvedValue({ id: "run-1", status: "queued" });
    quality.getQualityRun.mockResolvedValue({ id: "run-1", status: "completed" });
    quality.downloadQualityArtifact.mockResolvedValue(new Blob(["report"]));
    qualityDomain.listQualityScenes.mockReset().mockResolvedValue([]);
    dashboardEvents.notifyDashboardStatsChanged.mockReset();
  });

  it.skip("renders generic AutoML controls", async () => {
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    expect(await screen.findByRole("heading", { name: "AutoML" })).toBeInTheDocument();
    expect(screen.getByText("Run")).toBeInTheDocument();
    expect(screen.getByText("最大试验次数")).toBeInTheDocument();
    expect(screen.getByText("总时间上限")).toBeInTheDocument();
  });

  it("keeps the modeling task list visible before a project is selected", async () => {
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    expect(await screen.findByText("建模任务")).toBeInTheDocument();
    expect(await screen.findByRole("columnheader", { name: "实验" })).toBeInTheDocument();
  });

  it("shows the experiment name as the first modeling task column", async () => {
    api.get.mockImplementation((url: string) => {
      if (url === "/training/automl/jobs") return Promise.resolve({ data: [{
        id: "automl-1", project_id: "project-1", name: "task-name",
        experiment_name: "Experiment Alpha", status: "completed",
      }] });
      if (url === "/experiments") return Promise.resolve({ data: { items: [] } });
      return Promise.resolve({ data: { items: [{ id: "project-1", name: "Weld line", project_role: "owner" }] } });
    });

    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    expect(await screen.findByRole("columnheader", { name: "实验" })).toBeInTheDocument();
    expect(await screen.findByText("Experiment Alpha")).toBeInTheDocument();
    expect(screen.queryByText("task-name")).not.toBeInTheDocument();
  });

  it("shows the project column and controls an active AutoML task", async () => {
    let taskFetches = 0;
    api.get.mockImplementation((url: string) => {
      if (url === "/training/automl/jobs") {
        taskFetches += 1;
        return Promise.resolve({ data: [{
          id: "automl-running", project_id: "project-1", project_name: "Weld line", created_by_name: "alice", name: "task-name",
          status: taskFetches > 1 ? "cancel_requested" : "running",
        }] });
      }
      if (url === "/experiments") return Promise.resolve({ data: { items: [] } });
      return Promise.resolve({ data: { items: [{ id: "project-1", name: "Weld line", project_role: "owner" }] } });
    });
    api.post.mockResolvedValue({ data: { status: "cancel_requested" } });

    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    expect(await screen.findByRole("columnheader", { name: "项目" })).toBeInTheDocument();
    expect(await screen.findByRole("columnheader", { name: "创建人" })).toBeInTheDocument();
    expect(await screen.findByText("Weld line")).toBeInTheDocument();
    expect(await screen.findByText("alice")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "查看建模结果 automl-running" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "停止建模任务 automl-running" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/training/jobs/automl-running/stop"));
    const deleteButton = await screen.findByRole("button", { name: "删除建模任务 automl-running" });
    await waitFor(() => expect(deleteButton).toBeEnabled());
    fireEvent.click(deleteButton);
    expect(api.delete).not.toHaveBeenCalledWith("/training/automl/jobs/automl-running");
    fireEvent.click(within(await screen.findByRole("tooltip")).getByRole("button", { name: "Delete" }));
    await waitFor(() => expect(api.delete).toHaveBeenCalledWith("/training/automl/jobs/automl-running"));
    expect(dashboardEvents.notifyDashboardStatsChanged).toHaveBeenCalled();
  });

  it("no longer shows an experiment dropdown (auto-created per run)", async () => {
    // 实验自动创建（用户建议 1）：一实验一任务约束下下拉选择注定撞 409，
    // 配置条不再展示实验选择，也不预取 /experiments。
    api.get.mockImplementation((url: string) => {
      if (url === "/training/automl/jobs") return Promise.resolve({ data: [] });
      if (url === "/experiments") return Promise.resolve({ data: { items: [
        { id: "used", name: "Used Experiment", automl_used: true },
        { id: "unused", name: "Unused Experiment", automl_used: false },
      ] } });
      return Promise.resolve({ data: { items: [{ id: "project-1", name: "Weld line", project_role: "owner" }] } });
    });

    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button", { name: "新建" }));
    fireEvent.click(await screen.findByRole("button", { name: "范式：有监督建模" }));
    const projectSelect = (await screen.findAllByRole("combobox"))[0];
    fireEvent.mouseDown(projectSelect);
    fireEvent.click(await screen.findByText("Weld line"));

    await waitFor(() => expect(screen.queryByRole("combobox", { name: "实验" })).toBeNull());
    expect(screen.queryByRole("button", { name: "New Experiment" })).toBeNull();
  });

  it("auto-creates a dedicated experiment on run and uses its id", async () => {
    api.get.mockImplementation((url: string) => {
      if (url === "/training/automl/jobs") return Promise.resolve({ data: [] });
      return Promise.resolve({ data: { items: [{ id: "project-1", name: "Weld line", project_role: "owner" }] } });
    });
    api.post.mockImplementation((url: string) => {
      if (url === "/experiments") return Promise.resolve({ data: { id: "experiment-new", name: "自动建模-x" } });
      return Promise.reject({ response: { data: { detail: "Error" } } });
    });
    datasets.getDatasetPreview.mockResolvedValue({
      columns: ["feature", "force", "label_a"],
      dtypes: { feature: "float64", force: "float64", label_a: "int64" },
      preview: [],
    });

    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button", { name: "新建" }));
    fireEvent.click(await screen.findByRole("button", { name: "范式：有监督建模" }));
    const comboboxes = await screen.findAllByRole("combobox");
    fireEvent.mouseDown(comboboxes[0]);
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(comboboxes[1]);
    fireEvent.click(await screen.findByText("weld.csv"));
    await waitFor(() => expect(datasets.getDatasetPreview).toHaveBeenCalledWith("dataset-1", expect.objectContaining({ limit: expect.any(Number) })));

    // 范式卡片点「有监督建模」后默认任务子类型即 Classification，无需再选
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "目标列" }));
    fireEvent.click(await screen.findByText("label_a", { selector: ".ant-select-item-option-content" }));
    fireEvent.click(screen.getByRole("button", { name: "thunderbolt Run" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith(
      "/experiments",
      expect.objectContaining({ project_id: "project-1" }),
    ));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith(
      "/training/automl/run",
      expect.objectContaining({ experiment_id: "experiment-new" }),
      expect.objectContaining({ headers: expect.objectContaining({ "Idempotency-Key": expect.any(String) }) }),
    ));
  });

  it.skip("renders the measured training time returned by ordinary AutoML", async () => {
    api.get.mockImplementation((url: string) => {
      if (url === "/training/jobs/job-1") return Promise.resolve({ data: {
        status: "completed",
        metrics: {
          best_model: { name: "LGB_v1", score: 0.91 },
          all_results: [{ name: "LGB_v1", score: 0.91, training_time_seconds: 1.234 }],
        },
      } });
      if (url === "/experiments") return Promise.resolve({ data: { items: [{ id: "experiment-1", name: "Experiment 1" }] } });
      return Promise.resolve({ data: { items: [{ id: "project-1", name: "Weld line", project_role: "owner" }] } });
    });
    api.post.mockResolvedValue({ data: {
      run_id: "job-1",
      best_model: { name: "LGB_v1", score: 0.91 },
      all_results: [{ name: "LGB_v1", score: 0.91, training_time_seconds: 1.234 }],
    } });
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    const comboboxes = await screen.findAllByRole("combobox");
    fireEvent.mouseDown(comboboxes[0]);
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(comboboxes[1]);
    fireEvent.click(await screen.findByText("weld.csv"));
    await waitFor(() => expect(datasets.getDatasetPreview).toHaveBeenCalledWith("dataset-1", expect.objectContaining({ limit: expect.any(Number) })));
    fireEvent.mouseDown(comboboxes[3]);
    fireEvent.click(await screen.findByText("quality", { selector: ".ant-select-item-option-content" }));
    fireEvent.click(screen.getByRole("button", { name: "thunderbolt Run" }));

    expect(await screen.findByText("1.2s", {}, { timeout: 5000 })).toBeInTheDocument();
  });

  it.skip("shows a unified modeling task list with ordinary and point-weld task types", async () => {
    api.get.mockImplementation((url: string) => {
      if (url === "/training/automl/jobs") return Promise.resolve({ data: [{
        id: "automl-1", project_id: "project-1", name: "general", status: "completed",
        metrics: { progress: { completed: 10, total: 10, percent: 100 } },
      }] });
      if (url === "/projects/project-1/spot-weld/runs") return Promise.resolve({ data: { items: [{
        id: "quality-1", status: "running", statistics: { modeling_progress: { completed: 3, total: 10, percent: 30 } },
      }] } });
      if (url === "/experiments") return Promise.resolve({ data: { items: [{ id: "experiment-1", name: "Experiment 1" }] } });
      return Promise.resolve({ data: { items: [{ id: "project-1", name: "Weld line", project_role: "owner" }] } });
    });
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    fireEvent.mouseDown(await screen.findAllByRole("combobox").then((items) => items[0]));
    fireEvent.click(await screen.findByText("Weld line"));

    expect(await screen.findByText("自动建模")).toBeInTheDocument();
    expect(screen.getByText("点焊建模")).toBeInTheDocument();
    expect(screen.getByText("10/10 100%")).toBeInTheDocument();
    expect(screen.getByText("3/10 30%")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "新建" })).toBeInTheDocument();
  });

  it.skip("shows the local worker restart error for a failed point-weld task", async () => {
    api.get.mockImplementation((url: string) => {
      if (url === "/training/automl/jobs") return Promise.resolve({ data: [] });
      if (url === "/projects/project-1/spot-weld/runs") return Promise.resolve({ data: { items: [{
        id: "quality-restarted", status: "failed",
        error_code: "QUALITY_RUN_LOCAL_WORKER_RESTARTED",
        error_details: {
          message: "Local quality worker stopped during service restart; rerun this task.",
        },
      }] } });
      if (url === "/experiments") return Promise.resolve({ data: { items: [] } });
      return Promise.resolve({ data: { items: [{ id: "project-1", name: "Weld line", project_role: "owner" }] } });
    });
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    fireEvent.mouseDown(await screen.findAllByRole("combobox").then((items) => items[0]));
    fireEvent.click(await screen.findByText("Weld line"));

    expect(await screen.findByText("QUALITY_RUN_LOCAL_WORKER_RESTARTED")).toBeInTheDocument();
    expect(screen.getByText("Local quality worker stopped during service restart; rerun this task.")).toBeInTheDocument();
  });

  it.skip("does not render ordinary AutoML jobs returned for another project", async () => {
    api.get.mockImplementation((url: string) => {
      if (url === "/training/automl/jobs") return Promise.resolve({ data: [
        { id: "automl-current", project_id: "project-1", name: "current-project-automl", status: "completed" },
        { id: "automl-other", project_id: "project-2", name: "other-project-automl", status: "completed" },
      ] });
      if (url === "/projects/project-1/spot-weld/runs") return Promise.resolve({ data: { items: [] } });
      if (url === "/experiments") return Promise.resolve({ data: { items: [] } });
      return Promise.resolve({ data: { items: [{ id: "project-1", name: "Weld line", project_role: "owner" }] } });
    });
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    fireEvent.mouseDown(await screen.findAllByRole("combobox").then((items) => items[0]));
    fireEvent.click(await screen.findByText("Weld line"));

    expect(await screen.findByText("current-project-automl")).toBeInTheDocument();
    expect(screen.queryByText("other-project-automl")).not.toBeInTheDocument();
  });

  it.skip("reopens a completed generic AutoML result from the task table", async () => {
    api.get.mockImplementation((url: string) => {
      if (url === "/training/automl/jobs") return Promise.resolve({ data: [{
        id: "automl-1", project_id: "project-1", name: "family-search", status: "completed",
        metrics: { progress: { completed: 10, total: 10, percent: 100 } },
      }] });
      if (url === "/training/jobs/automl-1") return Promise.resolve({ data: {
        status: "completed",
        metrics: {
          search: { method: "bayesian", max_trials: 20, time_budget: 600 },
          best_model: { algorithm_id: "random_forest", name: "Random Forest", score: 0.93, params: { n_estimators: 420 } },
          algorithm_results: [{ algorithm_id: "random_forest", name: "Random Forest", status: "completed", best_score: 0.93, best_params: { n_estimators: 420 }, completed_trials: 20, pruned_trials: 0, failed_trials: 0 }],
          all_results: [{ name: "Random Forest", score: 0.93 }],
        },
      } });
      if (url.includes("/spot-weld/runs")) return Promise.resolve({ data: { items: [] } });
      if (url === "/experiments") return Promise.resolve({ data: { items: [{ id: "experiment-1", name: "Experiment 1" }] } });
      return Promise.resolve({ data: { items: [{ id: "project-1", name: "Weld line", project_role: "owner" }] } });
    });
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    fireEvent.mouseDown((await screen.findAllByRole("combobox"))[0]);
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.click(await screen.findByRole("button", { name: "查看建模结果 automl-1" }));

    expect(await screen.findByText("搜索方法：bayesian")).toBeInTheDocument();
    expect(screen.getAllByText("Random Forest").length).toBeGreaterThan(0);
    expect(screen.getAllByText("n_estimators=420").length).toBeGreaterThanOrEqual(2);
  });

  it.skip("reopens a completed spot-weld result from the task table", async () => {
    api.get.mockImplementation((url: string) => {
      if (url === "/training/automl/jobs") return Promise.resolve({ data: [] });
      if (url.includes("/spot-weld/runs")) return Promise.resolve({ data: { items: [{ id: "quality-1", project_id: "project-1", status: "completed" }] } });
      if (url === "/experiments") return Promise.resolve({ data: { items: [] } });
      return Promise.resolve({ data: { items: [{ id: "project-1", name: "Weld line", project_role: "owner" }] } });
    });
    quality.getQualityRun.mockResolvedValue({ id: "quality-1", status: "completed", automl_results: [{ name: "RF_v1", auc: 0.91, f1: 0.88 }] });
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    fireEvent.mouseDown((await screen.findAllByRole("combobox"))[0]);
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.click(await screen.findByRole("button", { name: "查看建模结果 quality-1" }));

    await waitFor(() => expect(quality.getQualityRun).toHaveBeenCalledWith("project-1", "quality-1"));
    expect(screen.getByRole("tab", { name: "点焊质量感知" })).toHaveAttribute("aria-selected", "true");
    expect(await screen.findByText("RF_v1")).toBeInTheDocument();
  });

  it.skip("submits the selected generic cross-validation configuration without a budget", async () => {
    api.post.mockImplementation((url: string) => url === "/experiments"
      ? Promise.resolve({ data: { id: "experiment-new", name: "自动建模" } })
      : Promise.reject({ response: { data: { detail: "Error" } } }));
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    const comboboxes = await screen.findAllByRole("combobox");
    fireEvent.mouseDown(comboboxes[0]);
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(comboboxes[1]);
    fireEvent.click(await screen.findByText("weld.csv"));
    await waitFor(() => expect(datasets.getDatasetPreview).toHaveBeenCalledWith("dataset-1", expect.objectContaining({ limit: expect.any(Number) })));
    fireEvent.mouseDown(comboboxes[3]);
    fireEvent.click(await screen.findByText("quality", { selector: ".ant-select-item-option-content" }));
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "交叉验证折数" }));
    fireEvent.click(await screen.findByText("3 折"));
    fireEvent.click(screen.getByRole("button", { name: "thunderbolt Run" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/training/automl/run", expect.objectContaining({
      cross_validation_enabled: true,
      cross_validation_folds: 3,
    })));
    expect(api.post.mock.calls[0][1]).toHaveProperty("time_budget", 600);
  });

  it.skip("submits holdout evaluation when generic cross-validation is disabled", async () => {
    api.post.mockImplementation((url: string) => url === "/experiments"
      ? Promise.resolve({ data: { id: "experiment-new", name: "自动建模" } })
      : Promise.reject({ response: { data: { detail: "Error" } } }));
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    const comboboxes = await screen.findAllByRole("combobox");
    fireEvent.mouseDown(comboboxes[0]);
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(comboboxes[1]);
    fireEvent.click(await screen.findByText("weld.csv"));
    await waitFor(() => expect(datasets.getDatasetPreview).toHaveBeenCalledWith("dataset-1", expect.objectContaining({ limit: expect.any(Number) })));
    fireEvent.mouseDown(comboboxes[3]);
    fireEvent.click(await screen.findByText("quality", { selector: ".ant-select-item-option-content" }));
    fireEvent.click(screen.getByRole("switch", { name: "启用交叉验证" }));
    fireEvent.click(screen.getByRole("button", { name: "thunderbolt Run" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/training/automl/run", expect.objectContaining({
      cross_validation_enabled: false,
      cross_validation_folds: null,
    })));
  });

  it.skip("exposes seven algorithm families and five search methods", async () => {
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    fireEvent.mouseDown(await screen.findByRole("combobox", { name: "算法家族" }));

    for (const label of [
      "LightGBM", "XGBoost", "CatBoost", "GBDT",
      "Random Forest", "Extra Trees", "HistGradientBoosting",
    ]) {
      expect(await screen.findByText(label, { selector: ".ant-select-item-option-content" })).toBeInTheDocument();
    }
    expect(screen.queryByText("LGB_v1 · LightGBM")).not.toBeInTheDocument();

    fireEvent.mouseDown(screen.getByRole("combobox", { name: "搜索方法" }));
    for (const label of ["网格搜索", "随机搜索", "贝叶斯优化", "进化算法", "多保真搜索"]) {
      expect(await screen.findByText(label, { selector: ".ant-select-item-option-content" })).toBeInTheDocument();
    }
  });

  it.skip("starts a quality run from the spot-weld quality recipe", async () => {
    datasets.getDatasetPreview.mockResolvedValue({
      columns: QUALITY_REPORT_COLUMNS,
      dtypes: Object.fromEntries(QUALITY_REPORT_COLUMNS.map((column) => [column, "float64"])),
      preview: [],
    });
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    fireEvent.click(await screen.findByRole("tab", { name: "点焊质量感知" }));
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "质量感知项目" }));
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(await screen.findByRole("combobox", { name: "质量感知数据" }));
    fireEvent.click(await screen.findByText("weld.csv"));
    await waitFor(() => expect(datasets.getDatasetPreview).toHaveBeenCalledWith("dataset-1", expect.objectContaining({ limit: expect.any(Number) })));
    fireEvent.click(screen.getByRole("button", { name: "运行质量感知" }));

    await waitFor(() => expect(quality.createQualityRun).toHaveBeenCalledWith("project-1", {
      dataset_artifact_id: "dataset-1",
      field_mapping: {},
      algorithm_ids: [],
      target_column: undefined,
      input_columns: QUALITY_REPORT_COLUMNS,
      cross_validation_enabled: true,
      cross_validation_folds: 3,
    }));
  });

  it.skip("blocks a report-incompatible dataset before it submits a quality run", async () => {
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    fireEvent.click(await screen.findByRole("tab", { name: "点焊质量感知" }));
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "质量感知项目" }));
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(await screen.findByRole("combobox", { name: "质量感知数据" }));
    fireEvent.click(await screen.findByText("weld.csv"));
    await waitFor(() => expect(datasets.getDatasetPreview).toHaveBeenCalledWith("dataset-1", expect.objectContaining({ limit: expect.any(Number) })));

    const runButton = screen.getByRole("button", { name: "运行质量感知" });
    expect(runButton).toBeDisabled();
    fireEvent.click(runButton);
    expect(quality.createQualityRun).not.toHaveBeenCalled();
  });

  it.skip("disables quality runs while the newly selected dataset preview is pending", async () => {
    mockListDatasets([
      { id: "dataset-1", name: "weld.csv", format: "csv" },
      { id: "dataset-2", name: "other.csv", format: "csv" },
    ]);
    let resolveSecondPreview: ((value: unknown) => void) | undefined;
    const secondPreview = new Promise((resolve) => {
      resolveSecondPreview = resolve;
    });
    datasets.getDatasetPreview.mockImplementation((datasetId: string) => {
      if (datasetId === "dataset-1") {
        return Promise.resolve({
          columns: QUALITY_REPORT_COLUMNS,
          dtypes: Object.fromEntries(QUALITY_REPORT_COLUMNS.map((column) => [column, "float64"])),
          preview: [],
        });
      }
      return secondPreview;
    });
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    fireEvent.click(await screen.findByRole("tab", { name: "点焊质量感知" }));
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "质量感知项目" }));
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(await screen.findByRole("combobox", { name: "质量感知数据" }));
    fireEvent.click(await screen.findByText("weld.csv"));
    await waitFor(() => expect(datasets.getDatasetPreview).toHaveBeenCalledWith("dataset-1", expect.objectContaining({ limit: expect.any(Number) })));
    await waitFor(() => expect(screen.getByRole("button", { name: "运行质量感知" })).not.toBeDisabled());

    fireEvent.mouseDown(screen.getByRole("combobox", { name: "质量感知数据" }));
    fireEvent.click(await screen.findByText("other.csv"));

    expect(screen.getByRole("button", { name: "运行质量感知" })).toBeDisabled();
    resolveSecondPreview?.({ columns: [], dtypes: {}, preview: [] });
  });

  it.skip("configures the quality recipe target, inputs, cross-validation, and full report download", async () => {
    datasets.getDatasetPreview.mockResolvedValue({
      columns: [...QUALITY_REPORT_COLUMNS, "quality"],
      dtypes: Object.fromEntries([...QUALITY_REPORT_COLUMNS, "quality"].map((column) => [column, "float64"])),
      preview: [],
    });
    quality.getQualityRun.mockResolvedValue({
      id: "run-1",
      status: "completed",
      target_column: "quality",
      input_columns: ["feature", "force"],
      evaluation: { cross_validation_enabled: true, cross_validation_folds: 4 },
      output_artifacts: { report: "report-artifact-1" },
      automl_results: [{ name: "LGB_v1", auc: 0.91, f1: 0.87 }],
    });
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    fireEvent.click(await screen.findByRole("tab", { name: "点焊质量感知" }));
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "质量感知项目" }));
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(await screen.findByRole("combobox", { name: "质量感知数据" }));
    fireEvent.click(await screen.findByText("weld.csv"));
    await waitFor(() => expect(datasets.getDatasetPreview).toHaveBeenCalledWith("dataset-1", expect.objectContaining({ limit: expect.any(Number) })));
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "质量感知目标列" }));
    expect(screen.queryByText("wld1c", { selector: ".ant-select-item-option-content" })).not.toBeInTheDocument();
    fireEvent.click(await screen.findByText("quality", { selector: ".ant-select-item-option-content" }));
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "质量感知交叉验证折数" }));
    fireEvent.click(await screen.findByText("4 折"));
    fireEvent.click(screen.getByRole("button", { name: "运行质量感知" }));

    await waitFor(() => expect(quality.createQualityRun).toHaveBeenCalledWith("project-1", {
      dataset_artifact_id: "dataset-1",
      field_mapping: {},
      algorithm_ids: [],
      target_column: "quality",
      input_columns: QUALITY_REPORT_COLUMNS,
      cross_validation_enabled: true,
      cross_validation_folds: 4,
    }));
    const download = await screen.findByRole("button", { name: "下载完整报告" });
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
    fireEvent.click(download);
    await waitFor(() => expect(quality.downloadQualityArtifact).toHaveBeenCalledWith("project-1", "run-1", "report"));
  });

  it.skip("submits the selected report candidate IDs in order", async () => {
    datasets.getDatasetPreview.mockResolvedValue({
      columns: QUALITY_REPORT_COLUMNS,
      dtypes: Object.fromEntries(QUALITY_REPORT_COLUMNS.map((column) => [column, "float64"])),
      preview: [],
    });
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    fireEvent.click(await screen.findByRole("tab", { name: "点焊质量感知" }));
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "质量感知项目" }));
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(await screen.findByRole("combobox", { name: "质量感知数据" }));
    fireEvent.click(await screen.findByText("weld.csv"));
    await waitFor(() => expect(datasets.getDatasetPreview).toHaveBeenCalledWith("dataset-1", expect.objectContaining({ limit: expect.any(Number) })));
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "质量感知算法家族" }));
    fireEvent.click(await screen.findByText("Random Forest"));
    fireEvent.click(await screen.findByText("GBDT"));
    fireEvent.click(screen.getByRole("button", { name: "运行质量感知" }));

    await waitFor(() => expect(quality.createQualityRun).toHaveBeenCalledWith("project-1", {
      dataset_artifact_id: "dataset-1",
      field_mapping: {},
      algorithm_ids: ["random_forest", "gbdt"],
      target_column: undefined,
      input_columns: QUALITY_REPORT_COLUMNS,
      cross_validation_enabled: true,
      cross_validation_folds: 3,
    }));
  });

  it.skip("keeps AutoML visible when a structured dispatch error is returned", async () => {
    api.post.mockRejectedValue({
      response: {
        data: {
          detail: {
            code: "TRAINING_DISPATCH_FAILED",
            message: "Training task could not be queued",
          },
        },
      },
    });
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    const comboboxes = await screen.findAllByRole("combobox");
    fireEvent.mouseDown(comboboxes[0]);
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(comboboxes[1]);
    fireEvent.click(await screen.findByText("weld.csv"));
    await waitFor(() => expect(datasets.getDatasetPreview).toHaveBeenCalledWith("dataset-1", expect.objectContaining({ limit: expect.any(Number) })));
    fireEvent.mouseDown(comboboxes[3]);
    fireEvent.click(await screen.findByText("quality", { selector: ".ant-select-item-option-content" }));
    fireEvent.click(screen.getByRole("button", { name: "thunderbolt Run" }));

    expect(await screen.findByText("TRAINING_DISPATCH_FAILED: Training task could not be queued")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "AutoML" })).toBeInTheDocument();
  });

  it.skip("submits the selected algorithm families and search configuration", async () => {
    api.post.mockImplementation((url: string) => url === "/experiments"
      ? Promise.resolve({ data: { id: "experiment-new", name: "自动建模" } })
      : Promise.reject({ response: { data: { detail: "Error" } } }));
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    const comboboxes = await screen.findAllByRole("combobox");
    fireEvent.mouseDown(comboboxes[0]);
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(comboboxes[1]);
    fireEvent.click(await screen.findByText("weld.csv"));
    await waitFor(() => expect(datasets.getDatasetPreview).toHaveBeenCalledWith("dataset-1", expect.objectContaining({ limit: expect.any(Number) })));
    fireEvent.mouseDown(comboboxes[3]);
    fireEvent.click(await screen.findByText("quality", { selector: ".ant-select-item-option-content" }));

    fireEvent.mouseDown(screen.getByRole("combobox", { name: "算法家族" }));
    fireEvent.click(await screen.findByText("Random Forest"));
    fireEvent.click(screen.getByRole("button", { name: "thunderbolt Run" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/training/automl/run", expect.objectContaining({
      algorithm_ids: ["random_forest"],
      search_method: "bayesian",
      max_trials: 20,
      time_budget: 600,
    })));
    expect(api.post.mock.calls[0][1]).not.toHaveProperty("candidate_ids");
  });

  it("exposes the paradigm cards, four supervised subtypes, search controls, and four fold choices", async () => {
    // 范式入口卡片（用户建议 2）：有监督/无监督分开入口；有监督内部再选子类型
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button", { name: "新建" }));

    expect(screen.getByRole("button", { name: "范式：有监督建模" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "范式：无监督异常检测" })).toBeInTheDocument();
    // 未选范式时具体表单不渲染
    expect(screen.queryByRole("combobox", { name: "任务子类型" })).toBeNull();

    fireEvent.click(screen.getByRole("button", { name: "范式：有监督建模" }));
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "任务子类型" }));
    for (const label of ["Classification", "Multi-output Classification", "Regression", "Multi-output Regression"]) {
      expect(await screen.findByText(label, { selector: ".ant-select-item-option-content" })).toBeInTheDocument();
    }
    // 无监督不是子类型选项（范式互斥：卡片入口分开）
    expect(screen.queryByText("异常检测（无监督）", { selector: ".ant-select-item-option-content" })).toBeNull();

    fireEvent.keyDown(screen.getByRole("combobox", { name: "任务子类型" }), { key: "Escape" });
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "搜索强度" }));
    // 监督口径：总量分摊（无监督为「每算法 N 次」，见无监督用例）
    for (const label of ["轻度（共 10 次·各算法分摊）", "中（30 次）", "高（80 次）", "Ultra（200 次）"]) {
      expect(await screen.findByText(label, { selector: ".ant-select-item-option-content" })).toBeInTheDocument();
    }
    fireEvent.keyDown(screen.getByRole("combobox", { name: "搜索强度" }), { key: "Escape" });
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "总时间上限" }));
    for (const label of ["30 分钟", "60 分钟（标准）", "120 分钟", "240 分钟"]) {
      expect(await screen.findByText(label, { selector: ".ant-select-item-option-content" })).toBeInTheDocument();
    }
    fireEvent.keyDown(screen.getByRole("combobox", { name: "总时间上限" }), { key: "Escape" });
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "交叉验证折数" }));
    for (const label of ["2 折", "3 折", "4 折", "5 折"]) {
      expect(await screen.findByText(label, { selector: ".ant-select-item-option-content" })).toBeInTheDocument();
    }
    expect(screen.getByRole("switch", { name: "类别权重" })).toBeInTheDocument();
  });

  it("pins MLP hyper-parameters in the run payload only when customization is enabled", async () => {
    api.post.mockImplementation((url: string) => url === "/experiments"
      ? Promise.resolve({ data: { id: "experiment-new", name: "自动建模" } })
      : Promise.reject({ response: { data: { detail: "Error" } } }));
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    fireEvent.click(await screen.findByRole("button", { name: "新建" }));
    fireEvent.click(await screen.findByRole("button", { name: "范式：有监督建模" }));
    const comboboxes = await screen.findAllByRole("combobox");
    fireEvent.mouseDown(comboboxes[0]);
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(comboboxes[1]);
    fireEvent.click(await screen.findByText("weld.csv"));
    await waitFor(() => expect(datasets.getDatasetPreview).toHaveBeenCalledWith("dataset-1", expect.objectContaining({ limit: expect.any(Number) })));
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "目标列" }));
    fireEvent.click(await screen.findByText("quality", { selector: ".ant-select-item-option-content" }));

    // 默认关闭自定义：表单禁用且 payload 不携带 algorithm_params（超参交给强度缩放搜索）
    expect((await screen.findAllByLabelText("MLP 优化器"))[0]).toHaveClass("ant-select-disabled");
    fireEvent.click(screen.getByRole("button", { name: "thunderbolt Run" }));
    await waitFor(() => expect(api.post).toHaveBeenCalledWith(
      "/training/automl/run",
      expect.not.objectContaining({ algorithm_params: expect.anything() }),
      expect.anything(),
    ));

    // 开启自定义后表单可用，payload 携带固定超参
    fireEvent.click(screen.getAllByRole("switch", { name: "自定义 MLP 超参" })[0]);
    expect(screen.getAllByLabelText("MLP 优化器")[0]).toBeEnabled();
    fireEvent.change(screen.getAllByLabelText("MLP 学习率")[0], { target: { value: "0.01" } });
    fireEvent.click(screen.getAllByRole("button", { name: "thunderbolt Run" })[0]);
    await waitFor(() => expect(api.post).toHaveBeenLastCalledWith(
      "/training/automl/run",
      expect.objectContaining({
        algorithm_params: { mlp: { solver: "adam", learning_rate_init: 0.01, alpha: 0.0001, hidden_layers: "256,128,64" } },
      }),
      expect.anything(),
    ));
  });

  it("submits a single-output classification with the planned defaults", async () => {
    api.post.mockImplementation((url: string) => url === "/experiments"
      ? Promise.resolve({ data: { id: "experiment-new", name: "自动建模" } })
      : Promise.reject({ response: { data: { detail: "Error" } } }));
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    fireEvent.click(await screen.findByRole("button", { name: "新建" }));
    fireEvent.click(await screen.findByRole("button", { name: "范式：有监督建模" }));
    const comboboxes = await screen.findAllByRole("combobox");
    fireEvent.mouseDown(comboboxes[0]);
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(comboboxes[1]);
    fireEvent.click(await screen.findByText("weld.csv"));
    await waitFor(() => expect(datasets.getDatasetPreview).toHaveBeenCalledWith("dataset-1", expect.objectContaining({ limit: expect.any(Number) })));
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "目标列" }));
    fireEvent.click(await screen.findByText("quality", { selector: ".ant-select-item-option-content" }));
    await waitFor(() => expect(screen.getByTitle("feature")).toBeInTheDocument());
    await waitFor(() => expect(screen.getByTitle("force")).toBeInTheDocument());

    fireEvent.click(screen.getByRole("button", { name: "thunderbolt Run" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith(
      "/training/automl/run",
      expect.objectContaining({
        task: "classification",
        target_column: "quality",
        input_columns: ["feature", "force"],
        algorithm_ids: AUTOML_ALGORITHM_IDS,
        search_method: "bayesian",
        search_strength: "medium",
        time_budget: 3600,
        class_weight: true,
        cross_validation_enabled: true,
        cross_validation_folds: 5,
      }),
      expect.objectContaining({
        headers: expect.objectContaining({
          "Idempotency-Key": expect.any(String),
          "X-Request-ID": expect.any(String),
        }),
      }),
    ));
    const payload = api.post.mock.calls[0][1];
    expect(payload).not.toHaveProperty("max_trials");
    expect(payload).not.toHaveProperty("target_columns");
    // 集成学习默认关闭：载荷不携带 ensemble（引擎行为与旧版一致）
    expect(payload).not.toHaveProperty("ensemble");
  });

  it("sends the ensemble config when weighted-voting is enabled for classification", async () => {
    api.post.mockImplementation((url: string) => url === "/experiments"
      ? Promise.resolve({ data: { id: "experiment-new", name: "自动建模" } })
      : Promise.reject({ response: { data: { detail: "Error" } } }));
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    fireEvent.click(await screen.findByRole("button", { name: "新建" }));
    fireEvent.click(await screen.findByRole("button", { name: "范式：有监督建模" }));
    const comboboxes = await screen.findAllByRole("combobox");
    fireEvent.mouseDown(comboboxes[0]);
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(comboboxes[1]);
    fireEvent.click(await screen.findByText("weld.csv"));
    await waitFor(() => expect(datasets.getDatasetPreview).toHaveBeenCalledWith("dataset-1", expect.objectContaining({ limit: expect.any(Number) })));
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "目标列" }));
    fireEvent.click(await screen.findByText("quality", { selector: ".ant-select-item-option-content" }));
    await waitFor(() => expect(screen.getByTitle("feature")).toBeInTheDocument());

    fireEvent.click(screen.getByRole("switch", { name: "启用集成学习" }));
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "集成成员数" }));
    fireEvent.click(await screen.findByText("前 4 名"));
    fireEvent.click(screen.getByRole("button", { name: "thunderbolt Run" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith(
      "/training/automl/run",
      expect.objectContaining({
        task: "classification",
        ensemble: { enabled: true, top_k: 4 },
      }),
      expect.anything(),
    ));
  });

  it("does not expose a user-editable maximum trial count", async () => {
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    fireEvent.click(await screen.findByRole("button", { name: "新建" }));
    expect(screen.queryByText("最大试验次数")).not.toBeInTheDocument();
    expect(screen.queryByRole("spinbutton", { name: "最大试验次数" })).not.toBeInTheDocument();
  });

  it("reuses the idempotency key when an unchanged AutoML request is retried", async () => {
    api.post.mockImplementation((url: string) => url === "/experiments"
      ? Promise.resolve({ data: { id: "experiment-new", name: "自动建模" } })
      : Promise.reject({ response: { data: { detail: "Error" } } }));
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    fireEvent.click(await screen.findByRole("button", { name: "新建" }));
    fireEvent.click(await screen.findByRole("button", { name: "范式：有监督建模" }));
    const comboboxes = await screen.findAllByRole("combobox");
    fireEvent.mouseDown(comboboxes[0]);
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(comboboxes[1]);
    fireEvent.click(await screen.findByText("weld.csv"));
    await waitFor(() => expect(datasets.getDatasetPreview).toHaveBeenCalledWith("dataset-1", expect.objectContaining({ limit: expect.any(Number) })));
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "目标列" }));
    fireEvent.click(await screen.findByText("quality", { selector: ".ant-select-item-option-content" }));
    await waitFor(() => expect(screen.getByTitle("feature")).toBeInTheDocument());

    const run = screen.getByRole("button", { name: "thunderbolt Run" });
    const runCalls = () => api.post.mock.calls.filter(([url]) => url === "/training/automl/run");
    fireEvent.click(run);
    await waitFor(() => expect(runCalls()).toHaveLength(1));
    await waitFor(() => expect(run).toBeEnabled());
    fireEvent.click(run);
    await waitFor(() => expect(runCalls()).toHaveLength(2));

    // 第一次调用是实验自动创建（/experiments），幂等键断言只看 run 接口的两次调用
    const firstHeaders = runCalls()[0][2].headers;
    const retryHeaders = runCalls()[1][2].headers;
    expect(retryHeaders["Idempotency-Key"]).toBe(firstHeaders["Idempotency-Key"]);
    expect(retryHeaders["X-Request-ID"]).toEqual(expect.any(String));
  });

  it("submits multi-output targets separately and excludes every target from inputs", async () => {
    api.post.mockImplementation((url: string) => url === "/experiments"
      ? Promise.resolve({ data: { id: "experiment-new", name: "自动建模" } })
      : Promise.reject({ response: { data: { detail: "Error" } } }));
    datasets.getDatasetPreview.mockResolvedValue({
      columns: ["feature", "force", "label_a", "label_b"],
      dtypes: { feature: "float64", force: "float64", label_a: "float64", label_b: "int64" },
      preview: [],
    });
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    fireEvent.click(await screen.findByRole("button", { name: "新建" }));
    fireEvent.click(await screen.findByRole("button", { name: "范式：有监督建模" }));
    const comboboxes = await screen.findAllByRole("combobox");
    fireEvent.mouseDown(comboboxes[0]);
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(comboboxes[1]);
    fireEvent.click(await screen.findByText("weld.csv"));
    await waitFor(() => expect(datasets.getDatasetPreview).toHaveBeenCalledWith("dataset-1", expect.objectContaining({ limit: expect.any(Number) })));

    fireEvent.mouseDown(screen.getByRole("combobox", { name: "任务子类型" }));
    fireEvent.click(await screen.findByText("Multi-output Regression", { selector: ".ant-select-item-option-content" }));
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "目标列" }));
    fireEvent.click(await screen.findByText("label_a", { selector: ".ant-select-item-option-content" }));
    fireEvent.click(await screen.findByText("label_b", { selector: ".ant-select-item-option-content" }));
    fireEvent.click(screen.getByRole("button", { name: "thunderbolt Run" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith(
      "/training/automl/run",
      expect.objectContaining({
        task: "multioutput_regression",
        target_columns: ["label_a", "label_b"],
        input_columns: ["feature", "force"],
        search_strength: "medium",
        time_budget: 3600,
        class_weight: false,
      }),
      expect.objectContaining({ headers: expect.objectContaining({ "Idempotency-Key": expect.any(String) }) }),
    ));
    expect(api.post.mock.calls[0][1]).not.toHaveProperty("target_column");
  });

  it("sends scene-derived excluded columns when a quality scene is bound (B1-10 P1)", async () => {
    api.post.mockImplementation((url: string) => url === "/experiments"
      ? Promise.resolve({ data: { id: "experiment-new", name: "自动建模" } })
      : Promise.reject({ response: { data: { detail: "Error" } } }));
    datasets.getDatasetPreview.mockResolvedValue({
      columns: ["current", "force", "vin_id", "quality"],
      dtypes: { current: "float64", force: "float64", vin_id: "int64", quality: "int64" },
      preview: [],
    });
    qualityDomain.listQualityScenes.mockResolvedValue([
      { id: "scene-1", code: "SC-1", name: "点焊场景", field_roles: { sample_key: "vin_id", target: "quality" } },
    ]);
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    fireEvent.click(await screen.findByRole("button", { name: "新建" }));
    fireEvent.click(await screen.findByRole("button", { name: "范式：有监督建模" }));
    const comboboxes = await screen.findAllByRole("combobox");
    fireEvent.mouseDown(comboboxes[0]);
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(comboboxes[1]);
    fireEvent.click(await screen.findByText("weld.csv"));
    await waitFor(() => expect(datasets.getDatasetPreview).toHaveBeenCalled());

    // 绑定质量场景：字段角色 sample_key=vin_id → 排除列提示出现
    const sceneSelect = await screen.findByRole("combobox", { name: "质量场景" });
    fireEvent.mouseDown(sceneSelect);
    fireEvent.click(await screen.findByText("点焊场景（SC-1）"));
    await waitFor(() => expect(screen.getByText(/排除列：vin_id/)).toBeInTheDocument());

    // 监督范式需要目标列：选 quality（与场景角色一致）
    const targetSelect = await screen.findByRole("combobox", { name: "目标列" });
    fireEvent.mouseDown(targetSelect);
    fireEvent.click(await screen.findByText("quality", { selector: ".ant-select-item-option-content" }));

    fireEvent.click(screen.getByRole("button", { name: "thunderbolt Run" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith(
      "/training/automl/run",
      expect.objectContaining({ excluded_columns: ["vin_id"] }),
      expect.anything(),
    ));
    // 未绑定场景时该字段整体不出现（默认零变化）
    const payload = api.post.mock.calls[0][1];
    expect(payload).not.toHaveProperty("target_column");
  });

  it("submits an unsupervised anomaly detection task without any target column", async () => {
    api.post.mockImplementation((url: string) => url === "/experiments"
      ? Promise.resolve({ data: { id: "experiment-new", name: "自动建模" } })
      : Promise.reject({ response: { data: { detail: "Error" } } }));
    datasets.getDatasetPreview.mockResolvedValue({
      columns: ["feature", "force", "label_a"],
      dtypes: { feature: "float64", force: "float64", label_a: "int64" },
      preview: [],
    });
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    fireEvent.click(await screen.findByRole("button", { name: "新建" }));
    fireEvent.click(await screen.findByRole("button", { name: "范式：无监督异常检测" }));
    const comboboxes = await screen.findAllByRole("combobox");
    fireEvent.mouseDown(comboboxes[0]);
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(comboboxes[1]);
    fireEvent.click(await screen.findByText("weld.csv"));
    await waitFor(() => expect(datasets.getDatasetPreview).toHaveBeenCalledWith("dataset-1", expect.objectContaining({ limit: expect.any(Number) })));

    // 范式互斥：目标列控件整体隐藏（非置灰），污染率参数出现
    await waitFor(() => expect(screen.queryByRole("combobox", { name: "目标列" })).toBeNull());
    expect(screen.getByRole("spinbutton", { name: "污染率" })).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "thunderbolt Run" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith(
      "/training/automl/run",
      expect.objectContaining({
        task: "anomaly_detection",
        // 三族（二期 M5）：autoencoder 采纳进白名单（默认全勾语义不变）
        algorithm_ids: ["iforest", "ocsvm", "autoencoder"],
        contamination: 0.01,
        cross_validation_enabled: false,
        cross_validation_folds: null,
      }),
      expect.objectContaining({ headers: expect.objectContaining({ "Idempotency-Key": expect.any(String) }) }),
    ));
    const payload = api.post.mock.calls[0][1];
    expect(payload).not.toHaveProperty("target_column");
    expect(payload).not.toHaveProperty("target_columns");
    // 未选工况列：payload 不带分片/机群字段（缺省全量单模型）
    expect(payload).not.toHaveProperty("condition_column");
    expect(payload).not.toHaveProperty("fleet_mode");
  });

  it("submits condition column, and fleet_mode only when fleet shared mode is on", async () => {
    api.post.mockImplementation((url: string) => url === "/experiments"
      ? Promise.resolve({ data: { id: "experiment-new", name: "自动建模" } })
      : Promise.reject({ response: { data: { detail: "Error" } } }));
    datasets.getDatasetPreview.mockResolvedValue({
      columns: ANOMALY_COLUMNS,
      dtypes: ANOMALY_DTYPES,
      preview: ANOMALY_PREVIEW_ROWS,
      total_rows: 1000,
    });
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    fireEvent.click(await screen.findByRole("button", { name: "新建" }));
    fireEvent.click(await screen.findByRole("button", { name: "范式：无监督异常检测" }));
    const comboboxes = await screen.findAllByRole("combobox");
    fireEvent.mouseDown(comboboxes[0]);
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(comboboxes[1]);
    fireEvent.click(await screen.findByText("weld.csv"));

    // 工况列选择（§6.3 分片入口）。机群共享模式开关为 Switch 形态
    // （2026-11-16 移除后同日恢复），随分区布局落在工况列下方。
    const conditionSelect = screen.getByRole("combobox", { name: "工况列" });
    fireEvent.mouseDown(conditionSelect);
    fireEvent.click(await screen.findByText("device_no", { selector: ".ant-select-item-option-content" }));

    // 开关关闭：payload 带 condition_column、不带 fleet_mode
    const fleetSwitch = screen.getByRole("switch", { name: "机群共享模式" });
    expect(fleetSwitch).not.toBeChecked();
    fireEvent.click(screen.getByRole("button", { name: "thunderbolt Run" }));
    await waitFor(() => expect(api.post.mock.calls.some(([url]) => url === "/training/automl/run")).toBe(true));
    let runCall = api.post.mock.calls.find(([url]) => url === "/training/automl/run");
    expect(runCall![1]).toHaveProperty("condition_column", "device_no");
    expect(runCall![1]).not.toHaveProperty("fleet_mode");

    // 开启共享模式：payload 追加 fleet_mode=shared（Idempotency-Key 每次新建）
    fireEvent.click(fleetSwitch);
    expect(fleetSwitch).toBeChecked();
    fireEvent.click(screen.getByRole("button", { name: "thunderbolt Run" }));
    await waitFor(() => expect(api.post.mock.calls.filter(([url]) => url === "/training/automl/run").length).toBeGreaterThanOrEqual(2));
    const runCalls = api.post.mock.calls.filter(([url]) => url === "/training/automl/run");
    runCall = runCalls[runCalls.length - 1];
    expect(runCall![1]).toHaveProperty("condition_column", "device_no");
    expect(runCall![1]).toHaveProperty("fleet_mode", "shared");
  });

  it("keeps high-cardinality numeric columns out of the condition column options", async () => {
    datasets.getDatasetPreview.mockResolvedValue({
      columns: ANOMALY_COLUMNS,
      dtypes: ANOMALY_DTYPES,
      preview: ANOMALY_PREVIEW_ROWS,
      total_rows: 1000,
    });
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    fireEvent.click(await screen.findByRole("button", { name: "新建" }));
    fireEvent.click(await screen.findByRole("button", { name: "范式：无监督异常检测" }));
    const comboboxes = await screen.findAllByRole("combobox");
    fireEvent.mouseDown(comboboxes[0]);
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(comboboxes[1]);
    fireEvent.click(await screen.findByText("weld.csv"));
    await waitFor(() => expect(datasets.getDatasetPreview).toHaveBeenCalledWith("dataset-1", expect.objectContaining({ limit: expect.any(Number) })));

    fireEvent.mouseDown(screen.getByRole("combobox", { name: "工况列" }));
    // 低基数数值列（4 个取值）与非数值列保留
    expect(await screen.findByText("device_no", { selector: ".ant-select-item-option-content" })).toBeInTheDocument();
    expect(await screen.findByText("station_code", { selector: ".ant-select-item-option-content" })).toBeInTheDocument();
    // 采样内去重 >200 的高基数数值列被过滤（否则分片会静默退化）
    expect(screen.queryByText("row_id", { selector: ".ant-select-item-option-content" })).toBeNull();
    expect(screen.queryByText("feature", { selector: ".ant-select-item-option-content" })).toBeNull();
    // 规则说明小字
    expect(screen.getByText(/基数 ≤200/)).toBeInTheDocument();
  });

  it("warns with the concrete cardinality when a high-cardinality non-numeric condition column is chosen", async () => {
    // C2 残留：非数值列不受「基数 ≤200」候选过滤保护 → 选中高基数非数值列时
    // 必须把「分片退化」的后果说具体，不能只留一句泛化小字。
    datasets.getDatasetPreview.mockResolvedValue({
      columns: ANOMALY_COLUMNS,
      dtypes: ANOMALY_DTYPES,
      preview: ANOMALY_PREVIEW_ROWS.map((row) => ({ ...row, station_code: `ST-${row.row_id}` })),
      total_rows: 1000,
    });
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    fireEvent.click(await screen.findByRole("button", { name: "新建" }));
    fireEvent.click(await screen.findByRole("button", { name: "范式：无监督异常检测" }));
    const comboboxes = await screen.findAllByRole("combobox");
    fireEvent.mouseDown(comboboxes[0]);
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(comboboxes[1]);
    fireEvent.click(await screen.findByText("weld.csv"));
    await waitFor(() => expect(datasets.getDatasetPreview).toHaveBeenCalledWith("dataset-1", expect.objectContaining({ limit: expect.any(Number) })));

    // 未选列时不显示该告警
    expect(screen.queryByText(/采样内有 \d+ 个不同取值/)).toBeNull();

    fireEvent.mouseDown(screen.getByRole("combobox", { name: "工况列" }));
    fireEvent.click(await screen.findByText("station_code", { selector: ".ant-select-item-option-content" }));

    // 选中 300 个取值的非数值列 → 明确告警（基数 + 护栏后果）
    expect(await screen.findByText(/采样内有 300 个不同取值/)).toBeInTheDocument();
    expect(screen.getByText(/多数分段会低于 200 行护栏而被并入默认段/)).toBeInTheDocument();
  });

  it("shows per-algorithm strength labels for unsupervised tasks", async () => {
    datasets.getDatasetPreview.mockResolvedValue({
      columns: ANOMALY_COLUMNS,
      dtypes: ANOMALY_DTYPES,
      preview: ANOMALY_PREVIEW_ROWS,
      total_rows: 1000,
    });
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    fireEvent.click(await screen.findByRole("button", { name: "新建" }));
    fireEvent.click(await screen.findByRole("button", { name: "范式：无监督异常检测" }));
    const comboboxes = await screen.findAllByRole("combobox");
    fireEvent.mouseDown(comboboxes[0]);
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(comboboxes[1]);
    fireEvent.click(await screen.findByText("weld.csv"));

    // 强度计费口径按范式区分（2026-11-16 用户反馈：选 3 个算法 + 轻度应搜
    // 30 次）：无监督=每算法 N 次；机群共享模式开关为 Switch 形态（同日恢复）
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "搜索强度" }));
    for (const label of ["轻度（每算法 10 次）", "中（每算法 30 次）", "高（每算法 80 次）", "Ultra（每算法 200 次）"]) {
      expect(await screen.findByText(label, { selector: ".ant-select-item-option-content" })).toBeInTheDocument();
    }
    fireEvent.keyDown(screen.getByRole("combobox", { name: "搜索强度" }), { key: "Escape" });
    const fleetSwitch = screen.getByRole("switch", { name: "机群共享模式" });
    expect(fleetSwitch).toBeDisabled(); // 未选工况列时禁用（真实浏览器里点不动）
  });

  it("clears a condition column that is no longer allowed after switching datasets", async () => {
    mockListDatasets([
      { id: "dataset-1", name: "weld.csv", format: "csv" },
      { id: "dataset-2", name: "other.csv", format: "csv" },
    ]);
    datasets.getDatasetPreview.mockImplementation((datasetId: string) => {
      if (datasetId === "dataset-2") {
        // device_no 在新数据集里变成高基数列 → 不再是合法工况列
        return Promise.resolve({
          columns: ANOMALY_COLUMNS,
          dtypes: ANOMALY_DTYPES,
          preview: ANOMALY_PREVIEW_ROWS.map((row) => ({ ...row, device_no: row.row_id })),
          total_rows: 1000,
        });
      }
      return Promise.resolve({
        columns: ANOMALY_COLUMNS,
        dtypes: ANOMALY_DTYPES,
        preview: ANOMALY_PREVIEW_ROWS,
        total_rows: 1000,
      });
    });
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    fireEvent.click(await screen.findByRole("button", { name: "新建" }));
    fireEvent.click(await screen.findByRole("button", { name: "范式：无监督异常检测" }));
    const comboboxes = await screen.findAllByRole("combobox");
    fireEvent.mouseDown(comboboxes[0]);
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(comboboxes[1]);
    fireEvent.click(await screen.findByText("weld.csv"));
    await waitFor(() => expect(datasets.getDatasetPreview).toHaveBeenCalledWith("dataset-1", expect.objectContaining({ limit: expect.any(Number) })));

    fireEvent.mouseDown(screen.getByRole("combobox", { name: "工况列" }));
    fireEvent.click(await screen.findByText("device_no", { selector: ".ant-select-item-option-content" }));
    const fleetSwitch = screen.getByRole("switch", { name: "机群共享模式" });
    fireEvent.click(fleetSwitch);
    expect(fleetSwitch).toBeChecked();

    // 切换数据集：device_no 变为高基数列 → 工况列与机群共享模式一并清空
    fireEvent.mouseDown(comboboxes[1]);
    fireEvent.click(await screen.findByText("other.csv"));
    await waitFor(() => expect(datasets.getDatasetPreview).toHaveBeenCalledWith("dataset-2", expect.objectContaining({ limit: expect.any(Number) })));

    await waitFor(() => expect(screen.getByRole("switch", { name: "机群共享模式" })).not.toBeChecked());
    expect(screen.getByRole("switch", { name: "机群共享模式" })).toBeDisabled();
    // 工况列选择框里不再显示 device_no（下拉项仍可能留在 DOM，只看已选值）
    const conditionSelect = screen.getByRole("combobox", { name: "工况列" });
    await waitFor(() => expect(conditionSelect.closest(".ant-select")?.querySelector(".ant-select-selection-item")).toBeNull());
  });

  it.skip("submits the selected input columns with the target column", async () => {
    api.post.mockImplementation((url: string) => url === "/experiments"
      ? Promise.resolve({ data: { id: "experiment-new", name: "自动建模" } })
      : Promise.reject({ response: { data: { detail: "Error" } } }));
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    const comboboxes = await screen.findAllByRole("combobox");
    fireEvent.mouseDown(comboboxes[0]);
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(comboboxes[1]);
    fireEvent.click(await screen.findByText("weld.csv"));
    await waitFor(() => expect(datasets.getDatasetPreview).toHaveBeenCalledWith("dataset-1", expect.objectContaining({ limit: expect.any(Number) })));
    fireEvent.mouseDown(comboboxes[3]);
    fireEvent.click(await screen.findByText("quality", { selector: ".ant-select-item-option-content" }));

    fireEvent.mouseDown(screen.getByRole("combobox", { name: "输入列" }));
    const forceOptions = await screen.findAllByText("force", { selector: ".ant-select-item-option-content" });
    fireEvent.click(forceOptions[forceOptions.length - 1]);
    fireEvent.click(screen.getByRole("button", { name: "thunderbolt Run" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/training/automl/run", expect.objectContaining({
      target_column: "quality",
      input_columns: ["feature"],
    })));
  });

  it.skip("keeps the algorithm family selection when switching task type", async () => {
    api.post.mockImplementation((url: string) => url === "/experiments"
      ? Promise.resolve({ data: { id: "experiment-new", name: "自动建模" } })
      : Promise.reject({ response: { data: { detail: "Error" } } }));
    render(<MemoryRouter><AntApp><AutoMLPage /></AntApp></MemoryRouter>);

    const comboboxes = await screen.findAllByRole("combobox");
    fireEvent.mouseDown(comboboxes[0]);
    fireEvent.click(await screen.findByText("Weld line"));
    fireEvent.mouseDown(comboboxes[1]);
    fireEvent.click(await screen.findByText("weld.csv"));
    await waitFor(() => expect(datasets.getDatasetPreview).toHaveBeenCalledWith("dataset-1", expect.objectContaining({ limit: expect.any(Number) })));
    fireEvent.mouseDown(comboboxes[3]);
    fireEvent.click(await screen.findByText("quality", { selector: ".ant-select-item-option-content" }));

    fireEvent.mouseDown(screen.getByRole("combobox", { name: "算法家族" }));
    fireEvent.click(await screen.findByText("LightGBM"));
    fireEvent.mouseDown(screen.getByRole("combobox", { name: "任务类型" }));
    fireEvent.click(await screen.findByText("Regression"));
    fireEvent.click(screen.getByRole("button", { name: "thunderbolt Run" }));

    await waitFor(() => expect(api.post).toHaveBeenCalledWith("/training/automl/run", expect.objectContaining({
      task: "regression",
      algorithm_ids: ["lightgbm"],
    })));
  });
});
