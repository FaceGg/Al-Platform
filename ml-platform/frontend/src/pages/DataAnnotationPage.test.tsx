import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { App as AntApp } from "antd";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, useLocation, useNavigate } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import DataAnnotationPage from "./DataAnnotationPage";
import { translations } from "../i18n";

const { get, post, put, remove, datasets, datasetVersions, modelVersions } = vi.hoisted(() => ({
  get: vi.fn(), post: vi.fn(), put: vi.fn(), remove: vi.fn(), datasets: vi.fn(), datasetVersions: vi.fn(), modelVersions: vi.fn(),
}));
const quality = vi.hoisted(() => ({ saveLabeledDataset: vi.fn() }));

vi.mock("../components/AppLayout", () => ({ default: ({ children }: any) => <>{children}</> }));
vi.mock("../api/client", () => ({ default: { get, post, put, delete: remove }, formatApiError: () => "request failed" }));
vi.mock("../api/datasets", () => ({ listDatasets: datasets, listDatasetVersions: datasetVersions }));
vi.mock("../api/models", () => ({ listAnnotationModelVersions: modelVersions }));
vi.mock("../api/spotWeldQuality", async () => {
  const actual = await vi.importActual<typeof import("../api/spotWeldQuality")>("../api/spotWeldQuality");
  return { ...actual, saveLabeledDataset: quality.saveLabeledDataset };
});
vi.mock("echarts", () => ({
  init: () => ({ setOption: vi.fn(), resize: vi.fn(), dispose: vi.fn() }),
}));

function LocationProbe() {
  const location = useLocation();
  return <output data-testid="annotation-location">{location.pathname}{location.search}</output>;
}

function BrowserBackButton() {
  const navigate = useNavigate();
  return <button type="button" onClick={() => navigate(-1)}>browser-back</button>;
}


/** 依次填写第 1 列的枚举值（第一个输入框默认存在） */
function fillEnumValues(values: string[]) {
  values.forEach((value, index) => {
    if (index > 0) fireEvent.click(screen.getByRole("button", { name: "添加枚举值 1" }));
    fireEvent.change(screen.getByLabelText(`枚举值 1 值 ${index + 1}`), { target: { value } });
  });
}

describe("DataAnnotationPage", () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  beforeEach(() => {
    get.mockReset();
    post.mockReset();
    post.mockResolvedValue({ data: {} });
    put.mockReset();
    put.mockResolvedValue({ data: {} });
    remove.mockReset();
    remove.mockResolvedValue({ data: { deleted: 1, run_id: "run-1" } });
    datasets.mockReset();
    datasets.mockResolvedValue([
      { id: "dataset-report", artifact_id: "dataset-report", name: "customer-data.csv", format: "csv", row_count: 12 },
      { id: "dataset-image", artifact_id: "dataset-image", name: "sample-image.png", format: "png", row_count: 1 },
    ]);
    datasetVersions.mockReset();
    datasetVersions.mockResolvedValue([]);
    modelVersions.mockReset();
    modelVersions.mockResolvedValue([]);
    quality.saveLabeledDataset.mockReset();
    quality.saveLabeledDataset.mockResolvedValue({ artifact_id: "saved-1", name: "labeled-data.csv" });
    get.mockImplementation((url: string) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [{ id: "project-1", name: "焊装线", project_role: "owner" }] } });
      if (url === "/datasets?project_id=project-1") return Promise.resolve({ data: { items: [
        { id: "dataset-report", artifact_id: "dataset-report", name: "customer-data.csv", format: "csv", row_count: 12 },
        { id: "dataset-image", artifact_id: "dataset-image", name: "sample-image.png", format: "png", row_count: 1 },
      ] } });
      if (url === "/spot-weld/runs" || url === "/projects/project-1/spot-weld/runs") return Promise.resolve({ data: { items: [
        {
          id: "run-1",
          project_id: "project-1",
          project_name: "焊装线",
          created_by_name: "alice",
          status: "completed",
          sample_count: 1,
          label_mode: "automatic",
          target_schema: { name: "Fault", dtype: "int64", classes: ["0", "1"] },
          annotation_progress: { annotated_count: 1, total_count: 1, percent: 100 },
        },
        {
          id: "run-manual",
          project_id: "project-1",
          project_name: "焊装线",
          created_by_name: "bob",
          status: "running",
          sample_count: 4,
          label_mode: "manual",
          annotation_progress: { annotated_count: 2, total_count: 4, percent: 50 },
        },
      ], total: 2, limit: 20, offset: 0 } });
      if (url.includes("/spot-weld/datasets/") && url.endsWith("/columns")) return Promise.resolve({ data: {
        columns: [{ name: "wld1c", dtype: "float64" }, { name: "Fault", dtype: "object" }],
        row_count: 12,
        target_candidates: ["wld1c", "Fault"],
      } });
      if (url === "/projects/project-1/spot-weld/models") return Promise.resolve({ data: { items: [{
        id: "model-1", name: "分类模型", version: "v1", status: "completed", framework: "scikit-learn",
        registered_model_id: "registered-1", model_version_id: "version-1",
        feature_schema: [{ name: "wld1c", dtype: "float64" }],
        label_dtype: "int64", target_column: "Fault", target_column_dtype: "int64",
      }] } });
      if (url.endsWith("/samples")) return Promise.resolve({ data: { items: [{ id: "sample-1", display_id: "W-0001", review_status: "pending_review", warning_level: "none" }] } });
      if (url.endsWith("/samples/sample-1")) return Promise.resolve({ data: { id: "sample-1", display_id: "W-0001", review_status: "pending_review", table_values: { feature_a: 1 }, waveforms: { current: [], voltage: [], resistance: [], power: [] } } });
      return Promise.resolve({ data: { items: [] } });
    });
  });

  it("opens the task list directly without annotation type cards", async () => {
    render(
      <MemoryRouter>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    expect(await screen.findByRole("button", { name: "新建手动标注任务" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "新建自动标注任务" })).toBeInTheDocument();
    const taskList = screen.getByRole("region", { name: "数据标注任务列表" });
    expect(taskList).toBeInTheDocument();
    expect(taskList).toHaveClass("table-surface");
    expect(taskList.querySelector("article")).not.toBeInTheDocument();
    expect(screen.queryByText("SPOT WELD / TASKS")).not.toBeInTheDocument();
    expect(screen.queryByText("点焊标注任务")).not.toBeInTheDocument();
    expect(screen.queryByText("查看任务状态、标注方式和当前进度")).not.toBeInTheDocument();
    expect(await screen.findByText("1/1 100%")).toBeInTheDocument();
    expect(within(taskList).getByRole("columnheader", { name: "任务" })).toBeInTheDocument();
    expect(within(taskList).getByRole("columnheader", { name: "项目" })).toBeInTheDocument();
    expect(within(taskList).getByRole("columnheader", { name: "创建者" })).toBeInTheDocument();
    expect(within(taskList).getByRole("columnheader", { name: "操作" })).toBeInTheDocument();
    expect(within(taskList).getAllByText("焊装线")).toHaveLength(2);
    expect(screen.getByText("alice")).toBeInTheDocument();
    expect(screen.queryByText("电极柱极焊数据标注")).not.toBeInTheDocument();
  });

  it("hides publish and execute actions for preview-ready tasks", async () => {
    const genericTask = {
      id: "generic-task-1",
      project_id: "project-1",
      mode: "automatic",
      status: "preview_ready",
      task_revision: 0,
      sample_scope: { kind: "ids", sample_ids: ["sample-1"] },
      preview: { id: "preview-1", task_revision: 0, status: "completed", summary: { sample_count: 1 } },
      task_snapshot: { config_hash: "sha256:generic-task" },
    };
    get.mockImplementation((url: string) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [{ id: "project-1", name: "通用数据项目", project_role: "owner" }] } });
      if (url === "/annotation-tasks") {
        return Promise.resolve({ data: { items: [genericTask], total: 1, next_cursor: null } });
      }
      return Promise.resolve({ data: { items: [] } });
    });

    render(
      <MemoryRouter initialEntries={["/data-annotation?view=tasks&projectId=project-1"]}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    const genericList = await screen.findByRole("region", { name: "通用任务列表" });
    // Publishing and execution advance automatically once previews finish,
    // so the row no longer offers manual 发布/执行 actions.
    expect(within(genericList).queryByRole("button", { name: "发布" })).not.toBeInTheDocument();
    expect(within(genericList).queryByRole("button", { name: "执行" })).not.toBeInTheDocument();
  });

  it("polls the task list while a task is still previewing", async () => {
    const genericTask = {
      id: "generic-task-1",
      project_id: "project-1",
      mode: "manual",
      status: "previewing",
      task_revision: 0,
      sample_scope: { kind: "ids", sample_ids: ["sample-1"] },
      task_snapshot: { config_hash: "sha256:generic-task" },
    };
    let listCalls = 0;
    get.mockImplementation((url: string) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [{ id: "project-1", name: "通用数据项目", project_role: "owner" }] } });
      if (url === "/annotation-tasks") {
        listCalls += 1;
        return Promise.resolve({ data: { items: [genericTask], total: 1, next_cursor: null } });
      }
      return Promise.resolve({ data: { items: [] } });
    });

    render(
      <MemoryRouter initialEntries={["/data-annotation?view=tasks&projectId=project-1"]}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    await screen.findByRole("region", { name: "通用任务列表" });
    const callsAfterLoad = listCalls;
    // The list refreshes every 2s while a previewing task is in flight.
    await waitFor(() => expect(listCalls).toBeGreaterThan(callsAfterLoad), { timeout: 8000 });
  }, 15000);

  it("disables assignment outside assignable states and lists project-granted annotators", async () => {
    const draftTask = {
      id: "generic-draft",
      project_id: "project-1",
      mode: "manual",
      status: "draft",
      task_revision: 0,
      sample_scope: { kind: "ids", sample_ids: ["sample-1"] },
      task_snapshot: { config_hash: "sha256:generic-task" },
    };
    const readyTask = { ...draftTask, id: "generic-ready", status: "preview_ready" };
    get.mockImplementation((url: string) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [{ id: "project-1", name: "通用数据项目", project_role: "owner" }] } });
      if (url === "/annotation-tasks") return Promise.resolve({ data: { items: [draftTask, readyTask], total: 2, next_cursor: null } });
      if (url === "/annotators") return Promise.resolve({ data: { items: [{ id: "subject-1", username: "granted-annotator", status: "active" }, { id: "subject-2", username: "free-annotator", status: "active" }] } });
      if (url === "/annotation-tasks/generic-ready/assignments") return Promise.resolve({ data: { items: [{ id: "asg-1", task_id: "generic-ready", annotator_subject_id: "subject-1", sample_scope: { kind: "frozen_task_scope" }, scope_hash: "sha256:scope", state: "active", task_revision: 0 }] } });
      return Promise.resolve({ data: { items: [] } });
    });

    render(
      <MemoryRouter initialEntries={["/data-annotation?view=tasks&projectId=project-1"]}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    const genericList = await screen.findByRole("region", { name: "通用任务列表" });
    const assignButtons = within(genericList).getAllByRole("button", { name: "指派标注员" });
    expect(assignButtons).toHaveLength(2);
    expect(assignButtons[0]).toBeDisabled();
    expect(assignButtons[0]).toHaveAttribute("title", "任务当前状态不允许指派（需预览就绪/待标注/进行中）");
    expect(assignButtons[1]).toBeEnabled();

    fireEvent.click(assignButtons[1]);
    expect(await screen.findByRole("dialog", { name: "指派任务" })).toBeInTheDocument();
    await waitFor(() => expect(get).toHaveBeenCalledWith("/annotators", { params: { q: undefined, project_id: "project-1" } }));
    expect(get).toHaveBeenCalledWith("/annotation-tasks/generic-ready/assignments");
    expect(await screen.findByText("已指派标注员（1）")).toBeInTheDocument();
    expect(screen.getByText("granted-annotator")).toBeInTheDocument();
    fireEvent.mouseDown(document.querySelector(".ant-select-selector")!);
    expect(screen.getByTitle("free-annotator")).toBeInTheDocument();
    expect(screen.queryByTitle("granted-annotator")).not.toBeInTheDocument();
  });

  it("prefills the assignment due date from the task due date", async () => {
    const readyTask = {
      id: "generic-due",
      project_id: "project-1",
      mode: "manual",
      status: "preview_ready",
      task_revision: 0,
      name: "带截止时间任务",
      due_at: "2026-10-05T23:59:59",
      sample_scope: { kind: "ids", sample_ids: ["sample-1"] },
      task_snapshot: { config_hash: "sha256:generic-task" },
    };
    get.mockImplementation((url: string) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [{ id: "project-1", name: "通用数据项目", project_role: "owner" }] } });
      if (url === "/annotation-tasks") return Promise.resolve({ data: { items: [readyTask], total: 1, next_cursor: null } });
      if (url === "/annotators") return Promise.resolve({ data: { items: [] } });
      if (url === "/annotation-tasks/generic-due/assignments") return Promise.resolve({ data: { items: [] } });
      return Promise.resolve({ data: { items: [] } });
    });

    render(
      <MemoryRouter initialEntries={["/data-annotation?view=tasks&projectId=project-1"]}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    const genericList = await screen.findByRole("region", { name: "通用任务列表" });
    fireEvent.click(within(genericList).getByRole("button", { name: "指派标注员" }));
    const dueInput = await screen.findByLabelText("截止时间");
    // due_at 是无时区标记的 UTC；输入框应显示该时刻的本地时间（而非 UTC 墙上时间）。
    const dueMoment = new Date(`${readyTask.due_at}Z`);
    const pad = (n: number) => String(n).padStart(2, "0");
    const expectedLocal = `${dueMoment.getFullYear()}-${pad(dueMoment.getMonth() + 1)}-${pad(dueMoment.getDate())}T${pad(dueMoment.getHours())}:${pad(dueMoment.getMinutes())}`;
    expect(dueInput).toHaveValue(expectedLocal);
    expect(screen.getByText("截止时间（已按任务截止时间填充，可修改）")).toBeInTheDocument();
  });

  it("parses an uploaded field description file into the creation payload", async () => {
    datasetVersions.mockResolvedValue([{
      id: "version-1",
      project_id: "project-1",
      version: 1,
      status: "ready",
      row_count: 2,
      column_count: 2,
      columns: [
        { name: "score", dtype: "float", nullable: false, position: 0 },
        { name: "grade", dtype: "object", nullable: false, position: 1 },
      ],
    }]);
    post.mockImplementation((url: string) => {
      if (url === "/annotations/label-schemas") return Promise.resolve({ data: { id: "schema-1", project_id: "project-1", name: "labels", version: 1 } });
      if (url === "/annotation-tasks") return Promise.resolve({ data: { id: "generic-desc-1", project_id: "project-1", mode: "manual", status: "draft", task_revision: 0 } });
      return Promise.resolve({ data: {} });
    });

    render(<MemoryRouter><AntApp><DataAnnotationPage /></AntApp></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button", { name: "新建手动标注任务" }));
    await screen.findByRole("heading", { name: "新建手动标注任务" });
    fireEvent.change(await screen.findByLabelText("数据版本"), { target: { value: "version-1" } });
    fireEvent.change(screen.getByLabelText("任务名称"), { target: { value: "字段解释任务" } });

    const file = new File(["score,焊点强度分值\ngrade,质量等级"], "fields.csv", { type: "text/csv" });
    Object.defineProperty(file, "text", { value: async () => "score,焊点强度分值\ngrade,质量等级" });
    fireEvent.change(screen.getByLabelText("字段解释文件"), { target: { files: [file] } });
    expect(await screen.findByText(/已解析 2 个字段说明/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("标签名称 1"), { target: { value: "质量" } });
    fireEvent.change(screen.getByLabelText("枚举值 1 值 1"), { target: { value: "ok" } });
    fireEvent.click(screen.getByRole("button", { name: "保存 schema" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/annotations/label-schemas", expect.anything()));
    fireEvent.click(screen.getByRole("button", { name: "创建通用任务" }));

    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/annotation-tasks",
      expect.objectContaining({
        field_descriptions: { score: "焊点强度分值", grade: "质量等级" },
      }),
      expect.anything(),
    ));
  });

  it("shows the generic operation center for the selected project", async () => {
    get.mockImplementation((url: string) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [{ id: "project-1", name: "通用数据项目", project_role: "owner" }] } });
      if (url === "/annotation-tasks") return Promise.resolve({ data: { items: [], total: 0, next_cursor: null } });
      if (url === "/annotation-operations") return Promise.resolve({ data: {
        items: [{ id: "d471a117-cc88-4b9b-9ee2-4f53d9d2ac6c", resource_type: "annotation_preview", task_id: "task-1", state: "running", stage: "materializing", progress: 40, attempt: 1, error_code: null, result_summary: { sample_count: 2 }, created_at: "2026-09-10T00:00:00" }],
        total: 1,
        next_cursor: null,
      } });
      return Promise.resolve({ data: { items: [] } });
    });

    render(
      <MemoryRouter initialEntries={["/data-annotation?view=tasks&projectId=project-1"]}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    const center = await screen.findByRole("region", { name: "通用任务操作" });
    expect(within(center).getByText("materializing")).toBeInTheDocument();
    expect(within(center).getByText("40%" )).toBeInTheDocument();
    expect(within(center).getByText("d471a117")).toBeInTheDocument();
    expect(within(center).getByText("task-1")).toBeInTheDocument();
  });

  it("shows the acceptance action for returned generic tasks", async () => {
    const genericTask = {
      id: "returned-task-1",
      project_id: "project-1",
      mode: "manual",
      status: "returned_pending_acceptance",
      task_revision: 3,
      sample_scope: { kind: "all" },
    };
    get.mockImplementation((url: string) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [{ id: "project-1", name: "通用数据项目", project_role: "owner" }] } });
      if (url === "/annotation-tasks") return Promise.resolve({ data: { items: [genericTask], total: 1, next_cursor: null } });
      return Promise.resolve({ data: { items: [] } });
    });
    post.mockResolvedValue({ data: { ...genericTask, status: "accepted", task_revision: 4 } });

    render(
      <MemoryRouter initialEntries={["/data-annotation?view=tasks&projectId=project-1"]}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    const genericList = await screen.findByRole("region", { name: "通用任务列表" });
    fireEvent.click(within(genericList).getByRole("button", { name: "验收" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/annotation-tasks/returned-task-1/transition",
      { task_revision: 3, action: "accept", preview_id: undefined },
    ));
  });

  it("loads the next cursor page in the generic operation center", async () => {
    get.mockImplementation((url: string, config?: { params?: { cursor?: string } }) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [{ id: "project-1", name: "通用数据项目", project_role: "owner" }] } });
      if (url === "/annotation-tasks") return Promise.resolve({ data: { items: [], total: 0, next_cursor: null } });
      if (url === "/annotation-operations") {
        return Promise.resolve({ data: config?.params?.cursor
          ? { items: [{ id: "bbbbbbbb-2222-4ccc-9ddd-222222222222", resource_type: "annotation_execution", task_id: "task-1", state: "queued", stage: "queued", progress: 0, attempt: 0 }], total: 2, next_cursor: null }
          : { items: [{ id: "d471a117-cc88-4b9b-9ee2-4f53d9d2ac6c", resource_type: "annotation_preview", task_id: "task-1", state: "running", stage: "materializing", progress: 40, attempt: 1 }], total: 2, next_cursor: "operation-1" },
        });
      }
      return Promise.resolve({ data: { items: [] } });
    });

    render(
      <MemoryRouter initialEntries={["/data-annotation?view=tasks&projectId=project-1"]}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    const center = await screen.findByRole("region", { name: "通用任务操作" });
    fireEvent.click(within(center).getByRole("button", { name: "加载更多操作" }));
    expect(await within(center).findByText("bbbbbbbb")).toBeInTheDocument();
  });

  it.each(["results", "stats"])("does not restart the exhausted %s stream when loading execution pages", async (exhausted) => {
    get.mockImplementation((url: string, config?: { params?: { cursor?: string; kind?: string } }) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [{ id: "project-1", name: "Project" }] } });
      if (url === "/annotation-operations") return Promise.resolve({ data: { items: [{ id: "op-1", resource_type: "annotation_execution", task_id: "task-1", state: "completed", progress: 100 }], next_cursor: null } });
      if (url.endsWith("/results") || url.endsWith("/stats")) {
        const stream = url.endsWith("/results") ? "results" : "stats";
        const page = config?.params?.cursor ? 2 : 1;
        return Promise.resolve({ data: {
          items: stream === "results"
            ? [{ id: `result-${page}`, sample_id: `sample-${page}`, row_index: page, status: "completed", values: { quality: "pass" }, provenance: { quality: "model" } }]
            : [{ key: `stat-${page}`, sample_id: `stat-sample-${page}`, row_index: page, status: "completed" }],
          total: stream === exhausted ? 1 : 2,
          next_cursor: stream !== exhausted && page === 1 ? "next" : null,
        } });
      }
      return Promise.resolve({ data: { items: [], next_cursor: null } });
    });
    render(<MemoryRouter initialEntries={["/data-annotation?view=tasks&projectId=project-1"]}><AntApp><DataAnnotationPage /></AntApp></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button", { name: "查看结果" }));
    const view = await screen.findByRole("region", { name: "执行结果" });
    fireEvent.click(await within(view).findByRole("button", { name: "加载更多结果" }));
    await waitFor(() => expect(within(view).queryByRole("button", { name: "加载更多结果" })).not.toBeInTheDocument());
    expect(within(view).getAllByText("sample-1", { exact: true })).toHaveLength(1);
    expect(get.mock.calls.filter(([url]) => url.endsWith(`/${exhausted}`))).toHaveLength(1);
    expect(view).toHaveTextContent("stat-sample-1");
    expect(view).toHaveTextContent('"quality":"pass"');
    expect(view).toHaveTextContent('"quality":"model"');
  });

  it("opens an existing preview without recreating it or regressing an executing task", async () => {
    const task = { id: "task-1", project_id: "project-1", mode: "automatic", status: "executing", task_revision: 2,
      preview: { id: "preview-1", task_revision: 2, status: "completed" },
      task_snapshot: { instructions: "Inspect quality", visible_columns: ["feature"], label_schema: { columns: [{ key: "quality" }] } } };
    get.mockImplementation((url: string) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [{ id: "project-1", name: "Project" }] } });
      if (url === "/annotation-tasks") return Promise.resolve({ data: { items: [task], next_cursor: null } });
      if (url.endsWith("/previews/preview-1")) return Promise.resolve({ data: { ...task.preview, progress: 100, summary: { sample_count: 0 } } });
      return Promise.resolve({ data: { items: [], total: 0, next_cursor: null } });
    });
    render(<MemoryRouter initialEntries={["/data-annotation?view=tasks&projectId=project-1"]}><AntApp><DataAnnotationPage /></AntApp></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button", { name: /^预览$/ }));
    expect(await screen.findByRole("dialog", { name: "任务预览" })).toHaveTextContent("Inspect quality");
    // A 批次十四：预览轮询迁 useAdaptivePolling 后与列表加载并发，断言
    // 放宽为"预览接口至少被调用一次"（顺序不再确定）
    await waitFor(() => expect(get.mock.calls.some(([url]) => url === "/annotation-tasks/task-1/previews/preview-1")).toBe(true));
    expect(post.mock.calls.filter(([url]) => url.endsWith("/preview"))).toHaveLength(0);
    expect(within(screen.getByRole("region", { name: "通用任务列表" })).queryByRole("button", { name: /^执行$/ })).not.toBeInTheDocument();
  });

  it("opens the generic setup for a new automatic task", async () => {
    render(
      <MemoryRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    expect(await screen.findByRole("button", { name: "新建自动标注任务" })).toBeInTheDocument();
    await act(async () => {
      fireEvent.click(screen.getByRole("button", { name: "新建自动标注任务" }));
      await Promise.resolve();
    });
    expect(await screen.findByRole("heading", { name: "新建自动标注任务" })).toBeInTheDocument();
    expect(screen.getByLabelText("数据版本")).toBeInTheDocument();
    expect(screen.getByLabelText("已启用模型版本")).toBeInTheDocument();
    expect(screen.queryByLabelText("模型制品标识")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("搜索强度")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "下一页" })).toBeInTheDocument();
    expect(screen.queryByLabelText("是否启用弱监督标注")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("目标列来源")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("目标列")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("弱监督标注策略")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "开始自动标注" })).not.toBeInTheDocument();
    expect(screen.queryByText("准备模拟数据")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("已有质量运行")).not.toBeInTheDocument();
  });

  it("creates a generic manual task from a dataset version and label schema", async () => {
    datasetVersions.mockResolvedValue([{
      id: "version-1",
      project_id: "project-1",
      version: 1,
      status: "ready",
      row_count: 2,
      column_count: 2,
      columns: [{ name: "feature", dtype: "float", nullable: false, position: 0 }],
    }]);
    post.mockImplementation((url: string) => {
      if (url === "/annotations/label-schemas") return Promise.resolve({ data: { id: "schema-1", project_id: "project-1", name: "labels", version: 1 } });
      if (url === "/annotation-tasks") return Promise.resolve({ data: {
        id: "generic-created-1",
        project_id: "project-1",
        mode: "manual",
        status: "draft",
        task_revision: 0,
        sample_scope: { kind: "all" },
        task_snapshot: { config_hash: "sha256:created-task" },
      } });
      if (url === "/annotation-tasks/generic-created-1/preview") {
        return Promise.resolve({ data: { preview_id: "preview-created-1", operation_id: "operation-created-1", task_revision: 0, status: "queued" } });
      }
      return Promise.resolve({ data: {} });
    });

    render(
      <MemoryRouter>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "新建手动标注任务" }));
    await screen.findByRole("heading", { name: "新建手动标注任务" });
    fireEvent.change(await screen.findByLabelText("数据版本"), { target: { value: "version-1" } });
    fireEvent.change(screen.getByLabelText("任务名称"), { target: { value: "Q3 复检任务" } });
    fireEvent.change(screen.getByLabelText("完成标准"), { target: { value: "全部样本标签填写完整" } });
    fireEvent.change(screen.getByLabelText("截止时间"), { target: { value: "2026-09-30" } });
    // 标签列定义与自动任务一致：先保存标签列，再创建任务；schema 名称按任务名自动派生
    fireEvent.change(screen.getByLabelText("标签名称 1"), { target: { value: "质量" } });
    fireEvent.change(screen.getByLabelText("列说明 1"), { target: { value: "按质检标准填写" } });
    fireEvent.change(screen.getByLabelText("枚举值 1 值 1"), { target: { value: "ok" } });
    // 页面按用途分区，标题可见
    expect(screen.getByRole("heading", { name: "数据来源" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "任务信息" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "标签设置" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "样本范围与可见字段" })).toBeInTheDocument();
    expect(screen.getByText(/自动使用 schema 名称「Q3 复检任务-labels」/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "保存 schema" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/annotations/label-schemas",
      expect.objectContaining({
        project_id: "project-1",
        name: "Q3 复检任务-labels",
        columns: [expect.objectContaining({ machine_key: "label-1", display_name: "质量", instruction: "按质检标准填写", enum_values: ["ok"] })],
      }),
    ));
    fireEvent.click(screen.getByRole("button", { name: "创建通用任务" }));

    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/annotation-tasks",
      expect.objectContaining({
        project_id: "project-1",
        dataset_version_id: "version-1",
        label_schema_id: "schema-1",
        mode: "manual",
        name: "Q3 复检任务",
        sample_scope: { kind: "all" },
        visible_columns: ["feature"],
        completion_criteria: "全部样本标签填写完整",
        due_at: new Date("2026-09-30T23:59:59").toISOString(),
      }),
      expect.objectContaining({ headers: expect.objectContaining({ "Idempotency-Key": expect.any(String), "X-Request-ID": expect.any(String) }) }),
    ));
    // Manual tasks publish automatically once their preview completes, so the
    // frontend kicks off the preview right after creation.
    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/annotation-tasks/generic-created-1/preview",
      expect.objectContaining({ task_revision: 0, config_hash: "sha256:created-task" }),
    ));
  });

  it("serializes the sample scope filter and visible columns when creating a generic task", async () => {
    datasetVersions.mockResolvedValue([{
      id: "version-1",
      project_id: "project-1",
      version: 1,
      status: "ready",
      row_count: 2,
      column_count: 2,
      columns: [
        { name: "score", dtype: "float", nullable: false, position: 0 },
        { name: "grade", dtype: "object", nullable: false, position: 1 },
      ],
    }]);
    post.mockResolvedValue({ data: { id: "generic-scope-1", project_id: "project-1", mode: "manual", status: "draft", task_revision: 0 } });

    render(<MemoryRouter><AntApp><DataAnnotationPage /></AntApp></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button", { name: "新建手动标注任务" }));
    await screen.findByRole("heading", { name: "新建手动标注任务" });
    fireEvent.change(await screen.findByLabelText("数据版本"), { target: { value: "version-1" } });
    expect(screen.getByRole("button", { name: "创建通用任务" })).toBeDisabled();
    fireEvent.change(screen.getByLabelText("任务名称"), { target: { value: "筛选任务" } });
    // 标签列定义：保存后创建任务时绑定该 schema（schema 名称按任务名自动派生）
    fireEvent.change(screen.getByLabelText("标签名称 1"), { target: { value: "grade-label" } });
    fireEvent.change(screen.getByLabelText("枚举值 1 值 1"), { target: { value: "A" } });
    fireEvent.click(screen.getByRole("button", { name: "保存 schema" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/annotations/label-schemas", expect.anything()));
    fireEvent.click(screen.getByLabelText("按条件筛选"));
    fireEvent.click(screen.getByRole("button", { name: "添加条件" }));
    fireEvent.change(screen.getAllByLabelText("字段")[0], { target: { value: "score" } });
    fireEvent.change(screen.getAllByLabelText("运算符")[0], { target: { value: "gt" } });
    fireEvent.change(screen.getAllByLabelText("值")[0], { target: { value: "0.5" } });
    fireEvent.click(screen.getByRole("button", { name: "添加条件" }));
    fireEvent.change(screen.getAllByLabelText("字段")[1], { target: { value: "grade" } });
    fireEvent.change(screen.getAllByLabelText("运算符")[1], { target: { value: "eq" } });
    fireEvent.change(screen.getAllByLabelText("值")[1], { target: { value: "A" } });
    fireEvent.click(screen.getByLabelText("grade"));
    fireEvent.click(screen.getByRole("button", { name: "创建通用任务" }));

    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/annotation-tasks",
      expect.objectContaining({
        name: "筛选任务",
        // Every condition row survives inside an AND group; the previous
        // column-keyed map dropped same-column conditions.
        sample_scope: { kind: "filter", filters: { all: [{ score: { gt: 0.5 } }, { grade: { eq: "A" } }] } },
        visible_columns: ["score"],
      }),
      expect.anything(),
    ));
  });

  it("edits a draft task configuration and retries a failed preview from the task list", async () => {
    const draftTask = {
      id: "draft-task-1",
      project_id: "project-1",
      mode: "manual",
      status: "draft",
      task_revision: 0,
      name: "原始任务",
      completion_criteria: "初稿完成标准",
      due_at: "2026-09-30T23:59:59+00:00",
      created_at: "2026-09-16T08:30:00",
      sample_scope: { kind: "all" },
      task_snapshot: {
        visible_columns: ["score"],
        instructions: "初稿说明",
        completion_criteria: "初稿完成标准",
        dataset_version: { columns: [{ name: "score", dtype: "float64", nullable: false, position: 0 }, { name: "grade", dtype: "object", nullable: false, position: 1 }] },
        configuration: {},
        scope: { sample_count: 12 },
      },
    };
    const failedTask = {
      id: "failed-task-1",
      project_id: "project-1",
      mode: "manual",
      status: "failed",
      task_revision: 2,
      name: "失败任务",
      created_at: "2026-09-15T09:00:00",
      sample_scope: { kind: "all" },
    };
    get.mockImplementation((url: string) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [{ id: "project-1", name: "通用数据项目", project_role: "owner" }] } });
      if (url === "/annotation-tasks") return Promise.resolve({ data: { items: [draftTask, failedTask], total: 2, next_cursor: null } });
      return Promise.resolve({ data: { items: [] } });
    });
    put.mockResolvedValue({ data: { ...draftTask, name: "改名任务", task_revision: 1, status: "draft" } });
    post.mockImplementation((url: string) => {
      if (url === "/annotation-tasks/failed-task-1/preview") return Promise.resolve({ data: { operation_id: "operation-9", preview_id: "preview-9", task_revision: 2, status: "queued" } });
      return Promise.resolve({ data: {} });
    });

    render(<MemoryRouter initialEntries={["/data-annotation?view=tasks&projectId=project-1"]}>
      <AntApp><DataAnnotationPage /></AntApp>
    </MemoryRouter>);

    const genericList = await screen.findByRole("region", { name: "通用任务列表" });
    const draftRow = within(genericList).getByText("原始任务").closest("tr")!;
    expect(draftRow).not.toBeNull();
    expect(within(draftRow).getByText("12 条")).toBeInTheDocument();
    // 断言跟随运行环境 locale/时区动态计算（组件用 toLocaleString/toLocaleDateString），
    // 避免 CI（en-US + UTC）与本地（zh-CN + UTC+8）渲染差异导致误报。
    const expectedCreated = new Date("2026-09-16T08:30:00Z").toLocaleString();
    const expectedDue = new Date("2026-09-30T23:59:59+00:00").toLocaleDateString();
    expect(within(draftRow).getByText(expectedCreated)).toBeInTheDocument();
    expect(within(draftRow).getByText(expectedDue)).toBeInTheDocument();

    fireEvent.click(within(draftRow).getByRole("button", { name: "编辑任务" }));
    const dialog = await screen.findByRole("dialog");
    fireEvent.change(within(dialog).getByLabelText("任务名称"), { target: { value: "改名任务" } });
    fireEvent.change(within(dialog).getByLabelText("完成标准"), { target: { value: "全部样本标签经复核" } });
    fireEvent.click(within(dialog).getByLabelText(/grade/));
    fireEvent.click(within(dialog).getByRole("button", { name: "保存修改" }));

    await waitFor(() => expect(put).toHaveBeenCalledWith(
      "/annotation-tasks/draft-task-1/configuration",
      {
        task_revision: 0,
        name: "改名任务",
        visible_columns: ["score", "grade"],
        instructions: "初稿说明",
        completion_criteria: "全部样本标签经复核",
        due_at: new Date("2026-09-30T23:59:59").toISOString(),
        configuration: {},
      },
    ));

    const failedRow = within(genericList).getByText("失败任务").closest("tr")!;
    fireEvent.click(within(failedRow).getByRole("button", { name: "重新生成预览" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/annotation-tasks/failed-task-1/preview", { task_revision: 2, config_hash: "sha256:task" }));
  });

  it("creates a generic automatic task from an enabled model version contract", async () => {
    datasetVersions.mockResolvedValue([{
      id: "version-1",
      project_id: "project-1",
      version: 1,
      status: "ready",
      row_count: 2,
      column_count: 2,
      columns: [{ name: "feature", dtype: "float", nullable: false, position: 0 }],
    }]);
    modelVersions.mockResolvedValue([{
      id: "model-version-1",
      registered_model_id: "registered-1",
      model_name: "模型一",
      version_number: 1,
      algorithm: "RandomForestClassifier",
      feature_schema: [{ name: "feature", dtype: "float64" }],
      output_contract: {
        model_version_id: "model-version-1",
        registered_model_id: "registered-1",
        model_name: "模型一",
        version_number: 1,
        columns: [{ machine_key: "label", display_name: "label", value_type: "int", required: true }],
        contract_hash: "contract-hash-1",
      },
    }]);
    post.mockImplementation((url: string) => {
      if (url === "/annotations/label-schemas") return Promise.resolve({ data: { id: "schema-1", project_id: "project-1", name: "labels", version: 1 } });
      if (url === "/automl-tasks") return Promise.resolve({ data: {
        id: "generic-automl-1",
        project_id: "project-1",
        mode: "automatic",
        status: "draft",
        task_revision: 0,
        sample_scope: { kind: "all" },
      } });
      return Promise.resolve({ data: {} });
    });

    render(
      <MemoryRouter>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "新建自动标注任务" }));
    await screen.findByRole("heading", { name: "新建自动标注任务" });
    fireEvent.change(await screen.findByLabelText("数据版本"), { target: { value: "version-1" } });
    fireEvent.change(await screen.findByLabelText("已启用模型版本"), { target: { value: "model-version-1" } });
    fireEvent.change(screen.getByLabelText("任务名称"), { target: { value: "自动预标任务" } });
    expect(screen.queryByLabelText("搜索强度")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "下一页" }));
    expect(await screen.findByLabelText("是否启用弱监督标注")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "创建通用任务" }));

    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/annotation-tasks",
      expect.objectContaining({
        project_id: "project-1",
        dataset_version_id: "version-1",
        model_version_id: "model-version-1",
        mode: "automatic",
        configuration: { clustering: false, strategy: "model" },
      }),
      expect.objectContaining({ headers: expect.objectContaining({ "Idempotency-Key": expect.any(String), "X-Request-ID": expect.any(String) }) }),
    ));
    const automlPayload = post.mock.calls.find(([url]) => url === "/annotation-tasks")?.[1] as Record<string, unknown>;
    expect(automlPayload).not.toHaveProperty("search_strength");
    expect(automlPayload).not.toHaveProperty("model_artifact_id");
  });

  it("keeps polling the cluster preview until it finishes and constrains the strategy by the label definition", async () => {
    datasetVersions.mockResolvedValue([{
      id: "version-1",
      project_id: "project-1",
      version: 1,
      status: "ready",
      row_count: 2,
      column_count: 2,
      columns: [{ name: "feature", dtype: "float", nullable: false, position: 0 }],
    }]);
    modelVersions.mockResolvedValue([{
      id: "model-version-1",
      registered_model_id: "registered-1",
      model_name: "模型一",
      version_number: 1,
      algorithm: "RandomForestClassifier",
      feature_schema: [{ name: "feature", dtype: "float64" }],
      output_contract: {
        model_version_id: "model-version-1",
        registered_model_id: "registered-1",
        model_name: "模型一",
        version_number: 1,
        columns: [{ machine_key: "label", display_name: "label", value_type: "int", required: true, enum_values: [0, 1] }],
        contract_hash: "contract-hash-1",
      },
    }]);
    const discoveryTask = {
      id: "discovery-task-1",
      mode: "automatic",
      status: "draft",
      task_revision: 0,
      name: "聚类发现任务",
      task_snapshot: { config_hash: "sha256:discovery", sample_ids: [], visible_columns: ["feature"], label_schema: { columns: [] } },
      sample_scope: { kind: "all" },
      preview: null,
    };
    post.mockImplementation((url: string) => {
      if (url === "/annotation-tasks") return Promise.resolve({ data: discoveryTask });
      if (url === "/annotation-tasks/discovery-task-1/preview") return Promise.resolve({ data: { preview_id: "preview-1", task_revision: 0, status: "queued", dispatch_id: null, operation_id: null } });
      if (url === "/annotations/label-schemas") return Promise.resolve({ data: { id: "schema-1", project_id: "project-1", name: "labels", version: 1 } });
      return Promise.resolve({ data: {} });
    });
    const defaultGet = get.getMockImplementation();
    let polls = 0;
    get.mockImplementation((url: string, ...rest: unknown[]) => {
      if (url === "/annotation-tasks/discovery-task-1/previews/preview-1") {
        polls += 1;
        return Promise.resolve({ data: {
          id: "preview-1",
          status: polls === 1 ? "running" : "completed",
          task_revision: 0,
          progress: polls === 1 ? 10 : 100,
          summary: { clusters: [{ cluster_id: 0, sample_count: 2 }] },
        } });
      }
      return defaultGet ? defaultGet(url, ...rest) : Promise.resolve({ data: { items: [] } });
    });

    render(<MemoryRouter><AntApp><DataAnnotationPage /></AntApp></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button", { name: "新建自动标注任务" }));
    fireEvent.change(await screen.findByLabelText("数据版本"), { target: { value: "version-1" } });
    fireEvent.change(await screen.findByLabelText("已启用模型版本"), { target: { value: "model-version-1" } });
    fireEvent.change(screen.getByLabelText("任务名称"), { target: { value: "聚类发现任务" } });
    fireEvent.click(screen.getByRole("button", { name: "下一页" }));
    fireEvent.change(await screen.findByLabelText("是否启用弱监督标注"), { target: { value: "yes" } });
    fireEvent.click((await screen.findAllByRole("button", { name: "生成聚类预览" }))[0]);

    // 首轮返回 running 不能停轮，否则向导永远卡在「生成中」，标签列定义也不会出现
    expect(await screen.findByLabelText("枚举值 1 值 1", undefined, { timeout: 5000 })).toHaveValue(0);
    expect(polls).toBeGreaterThan(1);
    // 模型合同声明的类别预填为枚举值；标签列定义与手动任务一致，不显示用途
    expect(screen.getByLabelText("枚举值 1 值 2")).toHaveValue(1);
    expect(screen.queryByLabelText("schema 用途")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "保存 schema" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/annotations/label-schemas", expect.objectContaining({
      columns: [{ machine_key: "label", display_name: "label", value_type: "int", required: true, enum_values: [0, 1] }],
    })));
    // 策略取值同样受约束：枚举列只能选定义值
    const fallback = await screen.findByLabelText("其他兜底值 label");
    expect(within(fallback).getAllByRole("option").map((option) => option.textContent)).toEqual(["请选择", "0", "1"]);
  });

  it("generates a cluster preview in the wizard and saves the cluster strategy", async () => {
    datasetVersions.mockResolvedValue([{
      id: "version-1",
      project_id: "project-1",
      version: 1,
      status: "ready",
      row_count: 2,
      column_count: 2,
      columns: [{ name: "feature", dtype: "float", nullable: false, position: 0 }],
    }]);
    modelVersions.mockResolvedValue([{
      id: "model-version-1",
      registered_model_id: "registered-1",
      model_name: "模型一",
      version_number: 1,
      algorithm: "RandomForestClassifier",
      feature_schema: [{ name: "feature", dtype: "float64" }],
      output_contract: {
        model_version_id: "model-version-1",
        registered_model_id: "registered-1",
        model_name: "模型一",
        version_number: 1,
        columns: [{ machine_key: "label", display_name: "label", value_type: "string", required: true }],
        contract_hash: "contract-hash-1",
      },
    }]);
    const discoveryTask = {
      id: "discovery-task-1",
      mode: "automatic",
      status: "draft",
      task_revision: 0,
      name: "聚类发现任务",
      task_snapshot: {
        config_hash: "sha256:discovery",
        sample_ids: [],
        visible_columns: ["feature"],
        label_schema: { columns: [{ machine_key: "label", display_name: "label", value_type: "string", required: true }] },
      },
      sample_scope: { kind: "all" },
      preview: null,
    };
    post.mockImplementation((url: string) => {
      if (url === "/annotation-tasks") return Promise.resolve({ data: discoveryTask });
      if (url === "/annotation-tasks/discovery-task-1/preview") return Promise.resolve({ data: { preview_id: "preview-1", task_revision: 0, status: "queued", dispatch_id: null, operation_id: null } });
      if (url === "/annotations/label-schemas") return Promise.resolve({ data: { id: "schema-1", project_id: "project-1", name: "labels", version: 1 } });
      return Promise.resolve({ data: {} });
    });
    const defaultGet = get.getMockImplementation();
    get.mockImplementation((url: string, ...rest: unknown[]) => {
      if (url === "/annotation-tasks/discovery-task-1/previews/preview-1") {
        return Promise.resolve({ data: {
          id: "preview-1",
          status: "completed",
          task_revision: 0,
          progress: 100,
          summary: {
            clusters: [{ cluster_id: 0, sample_count: 2 }],
            cluster_evaluation: {
              selected_k: 2,
              k_scores: { "2": 0.5 },
              evaluation_mode: "all_rows",
              evaluation_sample_count: 2,
              total_sample_count: 2,
              importance_method: "model_native",
            },
          },
        } });
      }
      return defaultGet ? defaultGet(url, ...rest) : Promise.resolve({ data: { items: [] } });
    });
    put.mockResolvedValue({ data: { ...discoveryTask, task_revision: 1, status: "needs_review" } });

    render(<MemoryRouter><AntApp><DataAnnotationPage /></AntApp></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button", { name: "新建自动标注任务" }));
    fireEvent.change(await screen.findByLabelText("数据版本"), { target: { value: "version-1" } });
    fireEvent.change(await screen.findByLabelText("已启用模型版本"), { target: { value: "model-version-1" } });
    fireEvent.change(screen.getByLabelText("任务名称"), { target: { value: "聚类发现任务" } });
    fireEvent.click(screen.getByRole("button", { name: "下一页" }));
    fireEvent.change(await screen.findByLabelText("是否启用弱监督标注"), { target: { value: "yes" } });
    // 密度聚类方式：切换后创建任务 payload 携带 cluster_method=umap_hdbscan
    fireEvent.change(await screen.findByLabelText("聚类方式"), { target: { value: "umap_hdbscan" } });
    expect(await screen.findByText(/范围上限 2 万样本/)).toBeInTheDocument();
    fireEvent.click((await screen.findAllByRole("button", { name: "生成聚类预览" }))[0]);
    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/annotation-tasks",
      expect.objectContaining({
        configuration: { clustering: true, cluster_discovery: true, cluster_method: "umap_hdbscan" },
      }),
      expect.anything(),
    ), { timeout: 3000 });
    await waitFor(() => expect(post).toHaveBeenCalledWith("/annotation-tasks/discovery-task-1/preview", expect.anything()), { timeout: 3000 });
    // 保存标签 schema 前策略编辑器处于锁定提示状态
    expect(await screen.findByLabelText("自动标注策略未解锁")).toBeInTheDocument();
    // 聚类预览后，蓝框位置恢复标签 schema 编辑器与策略库（保存策略/导入策略）
    expect(await screen.findByLabelText("标签 schema 编辑器")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "保存 schema" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "保存策略" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "导入策略" })).toBeInTheDocument();
    // 默认标签列按模型输出契约预填机器键、名称与类型；机器键随后续标签名称编辑生成
    expect(screen.getByLabelText("机器键 1")).toHaveTextContent("label");
    expect(screen.getByLabelText("标签名称 1")).toHaveValue("label");
    expect(screen.getByLabelText("类型 1")).toHaveValue("string");
    expect(screen.getByLabelText("约束方式 1")).toHaveValue("enum");
    // 填写枚举值并保存 schema 后才能编辑自动标注策略
    fillEnumValues(["cluster-a","fallback"]);
    fireEvent.click(screen.getByRole("button", { name: "保存 schema" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/annotations/label-schemas", expect.objectContaining({ name: "聚类发现任务-labels" })));
    expect(await screen.findByLabelText("自动标注策略")).toHaveValue("cluster");
    expect(await screen.findByLabelText("聚类预览效果")).toBeInTheDocument();
    expect(screen.getByText("簇 0")).toBeInTheDocument();
    expect(screen.getByText("簇数 K：2")).toBeInTheDocument();
    expect(screen.getByText(/全量评分/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("checkbox", { name: "簇 0 · 2 个样本" }));
    fireEvent.change(screen.getByLabelText("簇 0 label"), { target: { value: "cluster-a" } });
    fireEvent.change(screen.getByLabelText("其他兜底值 label"), { target: { value: "fallback" } });
    // 保存策略：当前向导中的标注规则保存到策略库
    fireEvent.change(screen.getByLabelText("策略名称"), { target: { value: "策略一" } });
    fireEvent.click(screen.getByRole("button", { name: "保存策略" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/annotations/saved-strategies", expect.objectContaining({
      project_id: "project-1",
      name: "策略一",
      payload: expect.objectContaining({ strategy: "cluster", selectedClusters: ["0"] }),
    })));
    fireEvent.click(screen.getByRole("button", { name: "保存策略并完成" }));

    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/annotation-tasks",
      expect.objectContaining({
        model_version_id: "model-version-1",
        configuration: {
          clustering: true,
          cluster_discovery: true,
          cluster_method: "umap_hdbscan",
        },
      }),
      expect.anything(),
    ));
    await waitFor(() => expect(put).toHaveBeenCalledWith(
      "/annotation-tasks/discovery-task-1/configuration",
      expect.objectContaining({
        task_revision: 0,
        label_schema_id: "schema-1",
        configuration: {
          clustering: true,
          strategy: "cluster",
          annotation_scope: "all",
          selected_clusters: ["0"],
          cluster_labels: { "0": { "label": "cluster-a" } },
          other_values: { "label": "fallback" },
        },
      }),
    ));
  });

  it("narrows the annotation task to strategy hits when the annotation scope is strategy hits", async () => {
    datasetVersions.mockResolvedValue([{
      id: "version-1",
      project_id: "project-1",
      version: 1,
      status: "ready",
      row_count: 2,
      column_count: 2,
      columns: [{ name: "feature", dtype: "float", nullable: false, position: 0 }],
    }]);
    modelVersions.mockResolvedValue([{
      id: "model-version-1",
      registered_model_id: "registered-1",
      model_name: "模型一",
      version_number: 1,
      algorithm: "RandomForestClassifier",
      feature_schema: [{ name: "feature", dtype: "float64" }],
      output_contract: {
        model_version_id: "model-version-1",
        registered_model_id: "registered-1",
        model_name: "模型一",
        version_number: 1,
        columns: [{ machine_key: "label", display_name: "label", value_type: "string", required: true }],
        contract_hash: "contract-hash-1",
      },
    }]);
    const discoveryTask = {
      id: "discovery-task-1",
      mode: "automatic",
      status: "draft",
      task_revision: 0,
      name: "聚类发现任务",
      task_snapshot: {
        config_hash: "sha256:discovery",
        sample_ids: [],
        visible_columns: ["feature"],
        label_schema: { columns: [{ machine_key: "label", display_name: "label", value_type: "string", required: true }] },
      },
      sample_scope: { kind: "all" },
      preview: null,
    };
    post.mockImplementation((url: string) => {
      if (url === "/annotation-tasks") return Promise.resolve({ data: discoveryTask });
      if (url === "/annotation-tasks/discovery-task-1/preview") return Promise.resolve({ data: { preview_id: "preview-1", task_revision: 0, status: "queued", dispatch_id: null, operation_id: null } });
      if (url === "/annotations/label-schemas") return Promise.resolve({ data: { id: "schema-1", project_id: "project-1", name: "labels", version: 1 } });
      return Promise.resolve({ data: {} });
    });
    const defaultGet = get.getMockImplementation();
    get.mockImplementation((url: string, ...rest: unknown[]) => {
      if (url === "/annotation-tasks/discovery-task-1/previews/preview-1") {
        return Promise.resolve({ data: {
          id: "preview-1",
          status: "completed",
          task_revision: 0,
          progress: 100,
          summary: {
            clusters: [{ cluster_id: 0, sample_count: 2 }],
            cluster_evaluation: {
              selected_k: 2,
              k_scores: { "2": 0.5 },
              evaluation_mode: "all_rows",
              evaluation_sample_count: 2,
              total_sample_count: 2,
              importance_method: "model_native",
            },
          },
        } });
      }
      return defaultGet ? defaultGet(url, ...rest) : Promise.resolve({ data: { items: [] } });
    });
    put.mockResolvedValue({ data: { ...discoveryTask, task_revision: 1, status: "needs_review" } });

    render(<MemoryRouter><AntApp><DataAnnotationPage /></AntApp></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button", { name: "新建自动标注任务" }));
    fireEvent.change(await screen.findByLabelText("数据版本"), { target: { value: "version-1" } });
    fireEvent.change(await screen.findByLabelText("已启用模型版本"), { target: { value: "model-version-1" } });
    fireEvent.change(screen.getByLabelText("任务名称"), { target: { value: "聚类发现任务" } });
    fireEvent.click(screen.getByRole("button", { name: "下一页" }));
    fireEvent.change(await screen.findByLabelText("是否启用弱监督标注"), { target: { value: "yes" } });
    fireEvent.click((await screen.findAllByRole("button", { name: "生成聚类预览" }))[0]);
    await waitFor(() => expect(post).toHaveBeenCalledWith("/annotation-tasks/discovery-task-1/preview", expect.anything()), { timeout: 3000 });
    expect(await screen.findByLabelText("自动标注策略未解锁")).toBeInTheDocument();
    expect(await screen.findByLabelText("标签 schema 编辑器")).toBeInTheDocument();
    fillEnumValues(["cluster-a"]);
    fireEvent.click(screen.getByRole("button", { name: "保存 schema" }));
    expect(await screen.findByLabelText("自动标注策略")).toHaveValue("cluster");
    fireEvent.click(screen.getByRole("checkbox", { name: "簇 0 · 2 个样本" }));
    fireEvent.change(screen.getByLabelText("簇 0 label"), { target: { value: "cluster-a" } });
    // 标注范围=仅策略命中：只标注策略命中的样本，其他兜底值不再需要
    fireEvent.click(screen.getByRole("radio", { name: "仅策略命中" }));
    expect(screen.queryByLabelText("其他兜底值 label")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "保存策略并完成" }));

    await waitFor(() => expect(put).toHaveBeenCalledWith(
      "/annotation-tasks/discovery-task-1/configuration",
      expect.objectContaining({
        task_revision: 0,
        label_schema_id: "schema-1",
        configuration: expect.objectContaining({
          clustering: true,
          strategy: "cluster",
          annotation_scope: "strategy_hits",
          selected_clusters: ["0"],
          cluster_labels: { "0": { "label": "cluster-a" } },
          other_values: {},
        }),
      }),
    ));
  });

  it("syncs the auto-renamed task name into the wizard contract summary", async () => {
    datasetVersions.mockResolvedValue([{
      id: "version-1",
      project_id: "project-1",
      version: 1,
      status: "ready",
      row_count: 2,
      column_count: 2,
      columns: [{ name: "feature", dtype: "float", nullable: false, position: 0 }],
    }]);
    modelVersions.mockResolvedValue([{
      id: "model-version-1",
      registered_model_id: "registered-1",
      model_name: "模型一",
      version_number: 1,
      algorithm: "RandomForestClassifier",
      feature_schema: [{ name: "feature", dtype: "float64" }],
      output_contract: {
        model_version_id: "model-version-1",
        registered_model_id: "registered-1",
        model_name: "模型一",
        version_number: 1,
        columns: [{ machine_key: "label", display_name: "label", value_type: "string", required: true }],
        contract_hash: "contract-hash-1",
      },
    }]);
    // 后端因重名自动改为「聚类发现任务-2」
    const discoveryTask = {
      id: "discovery-task-1",
      mode: "automatic",
      status: "draft",
      task_revision: 0,
      name: "聚类发现任务-2",
      task_snapshot: {
        config_hash: "sha256:discovery",
        sample_ids: [],
        visible_columns: ["feature"],
        label_schema: { columns: [{ machine_key: "label", display_name: "label", value_type: "string", required: true }] },
      },
      sample_scope: { kind: "all" },
      preview: null,
    };
    post.mockImplementation((url: string) => {
      if (url === "/annotation-tasks") return Promise.resolve({ data: discoveryTask });
      if (url === "/annotation-tasks/discovery-task-1/preview") return Promise.resolve({ data: { preview_id: "preview-1", task_revision: 0, status: "queued", dispatch_id: null, operation_id: null } });
      if (url === "/annotations/label-schemas") return Promise.resolve({ data: { id: "schema-1", project_id: "project-1", name: "labels", version: 1 } });
      return Promise.resolve({ data: {} });
    });
    const defaultGet = get.getMockImplementation();
    get.mockImplementation((url: string, ...rest: unknown[]) => {
      if (url === "/annotation-tasks/discovery-task-1/previews/preview-1") {
        return Promise.resolve({ data: {
          id: "preview-1",
          status: "completed",
          task_revision: 0,
          progress: 100,
          summary: {
            clusters: [{ cluster_id: 0, sample_count: 2 }],
            cluster_evaluation: {
              selected_k: 2,
              k_scores: { "2": 0.5 },
              evaluation_mode: "all_rows",
              evaluation_sample_count: 2,
              total_sample_count: 2,
              importance_method: "model_native",
            },
          },
        } });
      }
      return defaultGet ? defaultGet(url, ...rest) : Promise.resolve({ data: { items: [] } });
    });
    put.mockResolvedValue({ data: { ...discoveryTask, task_revision: 1, status: "needs_review" } });

    render(<MemoryRouter><AntApp><DataAnnotationPage /></AntApp></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button", { name: "新建自动标注任务" }));
    fireEvent.change(await screen.findByLabelText("数据版本"), { target: { value: "version-1" } });
    fireEvent.change(await screen.findByLabelText("已启用模型版本"), { target: { value: "model-version-1" } });
    fireEvent.change(screen.getByLabelText("任务名称"), { target: { value: "聚类发现任务" } });
    fireEvent.click(screen.getByRole("button", { name: "下一页" }));
    fireEvent.change(await screen.findByLabelText("是否启用弱监督标注"), { target: { value: "yes" } });
    fireEvent.click((await screen.findAllByRole("button", { name: "生成聚类预览" }))[0]);
    await waitFor(() => expect(post).toHaveBeenCalledWith("/annotation-tasks/discovery-task-1/preview", expect.anything()), { timeout: 3000 });
    await screen.findByLabelText("聚类预览效果");
    // 蓝框：冻结契约摘要中的任务名称同步为重命名后的名称
    expect(screen.getByText("聚类发现任务-2")).toBeInTheDocument();

    // 先填写枚举值并保存标签 schema，解锁左侧自动标注策略编辑器（任务名已同步为重命名后的名称）
    fillEnumValues(["cluster-a","fallback"]);
    fireEvent.click(screen.getByRole("button", { name: "保存 schema" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/annotations/label-schemas", expect.objectContaining({ name: "聚类发现任务-2-labels" })));

    fireEvent.click(screen.getByRole("checkbox", { name: "簇 0 · 2 个样本" }));
    fireEvent.change(screen.getByLabelText("簇 0 label"), { target: { value: "cluster-a" } });
    fireEvent.change(screen.getByLabelText("其他兜底值 label"), { target: { value: "fallback" } });
    fireEvent.click(screen.getByRole("button", { name: "保存策略并完成" }));
    // 保存策略时提交的也是重命名后的名称
    await waitFor(() => expect(put).toHaveBeenCalledWith(
      "/annotation-tasks/discovery-task-1/configuration",
      expect.objectContaining({ name: "聚类发现任务-2", label_schema_id: "schema-1" }),
    ));
  });

  it("imports a saved strategy into the wizard strategy editor", async () => {
    datasetVersions.mockResolvedValue([{
      id: "version-1",
      project_id: "project-1",
      version: 1,
      status: "ready",
      row_count: 2,
      column_count: 2,
      columns: [{ name: "feature", dtype: "float", nullable: false, position: 0 }],
    }]);
    modelVersions.mockResolvedValue([{
      id: "model-version-1",
      registered_model_id: "registered-1",
      model_name: "模型一",
      version_number: 1,
      algorithm: "RandomForestClassifier",
      feature_schema: [{ name: "feature", dtype: "float64" }],
      output_contract: {
        model_version_id: "model-version-1",
        registered_model_id: "registered-1",
        model_name: "模型一",
        version_number: 1,
        columns: [{ machine_key: "label", display_name: "label", value_type: "string", required: true }],
        contract_hash: "contract-hash-1",
      },
    }]);
    const discoveryTask = {
      id: "discovery-task-1",
      mode: "automatic",
      status: "draft",
      task_revision: 0,
      name: "聚类发现任务",
      task_snapshot: {
        config_hash: "sha256:discovery",
        sample_ids: [],
        visible_columns: ["feature"],
        label_schema: { columns: [{ machine_key: "label", display_name: "label", value_type: "string", required: true }] },
      },
      sample_scope: { kind: "all" },
      preview: null,
    };
    post.mockImplementation((url: string) => {
      if (url === "/annotation-tasks") return Promise.resolve({ data: discoveryTask });
      if (url === "/annotation-tasks/discovery-task-1/preview") return Promise.resolve({ data: { preview_id: "preview-1", task_revision: 0, status: "queued", dispatch_id: null, operation_id: null } });
      return Promise.resolve({ data: {} });
    });
    const defaultGet = get.getMockImplementation();
    get.mockImplementation((url: string, ...rest: unknown[]) => {
      if (url === "/annotation-tasks/discovery-task-1/previews/preview-1") {
        return Promise.resolve({ data: {
          id: "preview-1",
          status: "completed",
          task_revision: 0,
          progress: 100,
          summary: {
            clusters: [{ cluster_id: 0, sample_count: 2 }],
            cluster_evaluation: {
              selected_k: 2,
              k_scores: { "2": 0.5 },
              evaluation_mode: "all_rows",
              evaluation_sample_count: 2,
              total_sample_count: 2,
              importance_method: "model_native",
            },
          },
        } });
      }
      if (url === "/annotations/saved-strategies") {
        return Promise.resolve({ data: { items: [{
          id: "strategy-1",
          project_id: "project-1",
          name: "既有策略",
          payload: {
            strategy: "rule",
            selectedClusters: [],
            otherValues: { "label": "imported-fallback" },
            clusterLabels: {},
            rules: [{
              id: "rule-1",
              priority: 0,
              join: "all",
              conditions: [{ id: "cond-1", field: "feature", operator: "gt", value: "1" }],
              values: { "label": "rule-label" },
              clusterIds: "",
            }],
          },
          created_at: null,
          updated_at: null,
        }] } });
      }
      return defaultGet ? defaultGet(url, ...rest) : Promise.resolve({ data: { items: [] } });
    });

    render(<MemoryRouter><AntApp><DataAnnotationPage /></AntApp></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button", { name: "新建自动标注任务" }));
    fireEvent.change(await screen.findByLabelText("数据版本"), { target: { value: "version-1" } });
    fireEvent.change(await screen.findByLabelText("已启用模型版本"), { target: { value: "model-version-1" } });
    fireEvent.change(screen.getByLabelText("任务名称"), { target: { value: "聚类发现任务" } });
    fireEvent.click(screen.getByRole("button", { name: "下一页" }));
    fireEvent.change(await screen.findByLabelText("是否启用弱监督标注"), { target: { value: "yes" } });
    fireEvent.click((await screen.findAllByRole("button", { name: "生成聚类预览" }))[0]);
    await waitFor(() => expect(post).toHaveBeenCalledWith("/annotation-tasks/discovery-task-1/preview", expect.anything()), { timeout: 3000 });
    // 保存标签 schema 前策略编辑器锁定；填写枚举值并保存后解锁
    expect(await screen.findByLabelText("自动标注策略未解锁")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("枚举值 1 值 1"), { target: { value: "ok" } });
    fireEvent.click(screen.getByRole("button", { name: "保存 schema" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/annotations/label-schemas", expect.anything()));
    expect(await screen.findByLabelText("自动标注策略")).toHaveValue("cluster");

    // 导入策略：从已保存策略选择并导入到左侧自动标注策略编辑器
    fireEvent.change(await screen.findByLabelText("已保存策略"), { target: { value: "strategy-1" } });
    fireEvent.click(screen.getByRole("button", { name: "导入策略" }));
    await waitFor(() => expect(screen.getByLabelText("自动标注策略")).toHaveValue("rule"));
    expect(screen.getByLabelText("其他兜底值 label")).toHaveValue("imported-fallback");
    // 旧策略没有标注范围字段：导入后落全量（兜底值显示且必填）
    expect(screen.getByRole("radio", { name: "全量" })).toBeChecked();
    expect(screen.getByLabelText("规则 1 优先级")).toBeInTheDocument();
  });

  it("generates a cluster preview in the wizard and saves the rule strategy", async () => {
    datasetVersions.mockResolvedValue([{
      id: "version-1",
      project_id: "project-1",
      version: 1,
      status: "ready",
      row_count: 2,
      column_count: 2,
      columns: [{ name: "feature", dtype: "float", nullable: false, position: 0 }],
    }]);
    modelVersions.mockResolvedValue([{
      id: "model-version-1",
      registered_model_id: "registered-1",
      model_name: "模型一",
      version_number: 1,
      algorithm: "RandomForestClassifier",
      feature_schema: [{ name: "feature", dtype: "float64" }],
      output_contract: {
        model_version_id: "model-version-1",
        registered_model_id: "registered-1",
        model_name: "模型一",
        version_number: 1,
        columns: [{ machine_key: "label", display_name: "label", value_type: "string", required: true }],
        contract_hash: "contract-hash-1",
      },
    }]);
    const discoveryTask = {
      id: "discovery-task-1",
      mode: "automatic",
      status: "draft",
      task_revision: 0,
      name: "规则标注任务",
      task_snapshot: {
        config_hash: "sha256:discovery",
        sample_ids: [],
        visible_columns: ["feature"],
        label_schema: { columns: [{ machine_key: "label", display_name: "label", value_type: "string", required: true }] },
      },
      sample_scope: { kind: "all" },
      preview: null,
    };
    post.mockImplementation((url: string) => {
      if (url === "/annotation-tasks") return Promise.resolve({ data: discoveryTask });
      if (url === "/annotation-tasks/discovery-task-1/preview") return Promise.resolve({ data: { preview_id: "preview-1", task_revision: 0, status: "queued", dispatch_id: null, operation_id: null } });
      if (url === "/annotations/label-schemas") return Promise.resolve({ data: { id: "schema-1", project_id: "project-1", name: "labels", version: 1 } });
      return Promise.resolve({ data: {} });
    });
    const defaultGet = get.getMockImplementation();
    get.mockImplementation((url: string, ...rest: unknown[]) => {
      if (url === "/annotation-tasks/discovery-task-1/previews/preview-1") {
        return Promise.resolve({ data: {
          id: "preview-1",
          status: "completed",
          task_revision: 0,
          progress: 100,
          summary: {
            clusters: [{ cluster_id: 0, sample_count: 2 }],
            cluster_evaluation: {
              selected_k: 2,
              k_scores: { "2": 0.5 },
              evaluation_mode: "all_rows",
              evaluation_sample_count: 2,
              total_sample_count: 2,
              importance_method: "model_native",
            },
          },
        } });
      }
      return defaultGet ? defaultGet(url, ...rest) : Promise.resolve({ data: { items: [] } });
    });
    put.mockResolvedValue({ data: { ...discoveryTask, task_revision: 1, status: "needs_review" } });

    render(<MemoryRouter><AntApp><DataAnnotationPage /></AntApp></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button", { name: "新建自动标注任务" }));
    fireEvent.change(await screen.findByLabelText("数据版本"), { target: { value: "version-1" } });
    fireEvent.change(await screen.findByLabelText("已启用模型版本"), { target: { value: "model-version-1" } });
    fireEvent.change(screen.getByLabelText("任务名称"), { target: { value: "规则标注任务" } });
    fireEvent.click(screen.getByRole("button", { name: "下一页" }));
    fireEvent.change(await screen.findByLabelText("是否启用弱监督标注"), { target: { value: "yes" } });
    fireEvent.click((await screen.findAllByRole("button", { name: "生成聚类预览" }))[0]);
    // 标签在聚类完成后添加：先填写枚举值并保存标签 schema，解锁策略编辑器
    await waitFor(() => expect(post).toHaveBeenCalledWith("/annotation-tasks/discovery-task-1/preview", expect.anything()), { timeout: 3000 });
    await screen.findByLabelText("枚举值 1 值 1");
    fillEnumValues(["fallback","positive"]);
    fireEvent.click(screen.getByRole("button", { name: "保存 schema" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith("/annotations/label-schemas", expect.objectContaining({ name: "规则标注任务-labels" })));
    fireEvent.change(await screen.findByLabelText("自动标注策略"), { target: { value: "rule" } });
    fireEvent.change(screen.getByLabelText("其他兜底值 label"), { target: { value: "fallback" } });
    fireEvent.change(screen.getByLabelText("规则 1 条件 1 字段"), { target: { value: "feature" } });
    fireEvent.change(screen.getByLabelText("规则 1 条件 1 比较"), { target: { value: "gte" } });
    fireEvent.change(screen.getByLabelText("规则 1 条件 1 比较值"), { target: { value: "0.5" } });
    fireEvent.change(screen.getByLabelText("规则 1 命中 label"), { target: { value: "positive" } });
    fireEvent.click(screen.getByRole("button", { name: "保存策略并完成" }));

    await waitFor(() => expect(put).toHaveBeenCalledWith(
      "/annotation-tasks/discovery-task-1/configuration",
      expect.objectContaining({
        task_revision: 0,
        label_schema_id: "schema-1",
        configuration: {
          clustering: true,
          strategy: "rule",
          annotation_scope: "all",
          other_values: { "label": "fallback" },
          rules: [expect.objectContaining({ when: { feature: { gte: 0.5 } }, values: { "label": "positive" } })],
        },
      }),
    ));
  });

  it("marks ineligible model versions as disabled with an explanation", async () => {
    datasetVersions.mockResolvedValue([{
      id: "version-1",
      project_id: "project-1",
      version: 1,
      status: "ready",
      row_count: 2,
      column_count: 2,
      columns: [{ name: "feature", dtype: "float", nullable: false, position: 0 }],
    }]);
    modelVersions.mockResolvedValue([
      {
        id: "model-version-1",
        registered_model_id: "registered-1",
        model_name: "模型一",
        version_number: 1,
        algorithm: "RandomForestClassifier",
        feature_schema: [{ name: "feature", dtype: "float64" }],
        output_contract: {
          model_version_id: "model-version-1",
          registered_model_id: "registered-1",
          model_name: "模型一",
          version_number: 1,
          columns: [{ machine_key: "label", display_name: "label", value_type: "string", required: true }],
          contract_hash: "contract-hash-1",
        },
      },
      {
        id: "model-version-2",
        registered_model_id: "registered-2",
        model_name: "模型二",
        version_number: 2,
        algorithm: "GradientBoostingClassifier",
        feature_schema: [{ name: "feature", dtype: "float64" }],
        output_contract: null,
        selectable: false,
        ineligible_reason: "MODEL_SOURCE_UNSUPPORTED",
      },
    ]);

    render(<MemoryRouter><AntApp><DataAnnotationPage /></AntApp></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button", { name: "新建自动标注任务" }));
    const ineligibleOption = await screen.findByRole("option", { name: /模型二 · v2/ });
    expect(ineligibleOption).toBeDisabled();
    expect(ineligibleOption).toHaveTextContent("仅支持平台训练产物（joblib）");
    const eligibleOption = screen.getByRole("option", { name: /模型一 · v1/ });
    expect(eligibleOption).toBeEnabled();
    fireEvent.change(screen.getByLabelText("已启用模型版本"), { target: { value: "model-version-1" } });
    expect(screen.getByLabelText("已启用模型版本")).toHaveValue("model-version-1");
  });

  it("returns to the basics step from the rules step via the back button", async () => {
    datasetVersions.mockResolvedValue([{
      id: "version-1",
      project_id: "project-1",
      version: 1,
      status: "ready",
      row_count: 2,
      column_count: 2,
      columns: [{ name: "feature", dtype: "float", nullable: false, position: 0 }],
    }]);
    modelVersions.mockResolvedValue([{
      id: "model-version-1",
      registered_model_id: "registered-1",
      model_name: "模型一",
      version_number: 1,
      algorithm: "RandomForestClassifier",
      feature_schema: [{ name: "feature", dtype: "float64" }],
      output_contract: {
        model_version_id: "model-version-1",
        registered_model_id: "registered-1",
        model_name: "模型一",
        version_number: 1,
        columns: [{ machine_key: "label", display_name: "label", value_type: "string", required: true }],
        contract_hash: "contract-hash-1",
      },
    }]);

    render(<MemoryRouter><AntApp><DataAnnotationPage /></AntApp></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button", { name: "新建自动标注任务" }));
    fireEvent.change(await screen.findByLabelText("数据版本"), { target: { value: "version-1" } });
    fireEvent.change(await screen.findByLabelText("已启用模型版本"), { target: { value: "model-version-1" } });
    fireEvent.change(screen.getByLabelText("任务名称"), { target: { value: "向导回退任务" } });
    fireEvent.click(screen.getByRole("button", { name: "下一页" }));
    fireEvent.change(await screen.findByLabelText("是否启用弱监督标注"), { target: { value: "yes" } });
    expect((await screen.findAllByRole("button", { name: "生成聚类预览" })).length).toBeGreaterThan(0);
    expect(screen.getAllByRole("button", { name: "生成聚类预览" })[0]).toBeEnabled();
    fireEvent.click(screen.getByRole("button", { name: "上一页" }));
    expect(await screen.findByLabelText("数据版本")).toBeInTheDocument();
    expect(screen.queryByLabelText("是否启用弱监督标注")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "下一页" })).toBeEnabled();
  });

  it("serializes configuration rules using the data-version column types", async () => {
    const genericTask = {
      id: "generic-task-1",
      project_id: "project-1",
      mode: "automatic",
      status: "needs_review",
      task_revision: 0,
      sample_scope: { kind: "all" },
      task_snapshot: {
        visible_columns: ["feature"],
        instructions: "",
        dataset_version: { columns: [{ name: "feature", dtype: "float64", nullable: false, position: 0 }] },
        label_schema: { columns: [{ machine_key: "label", display_name: "Label", value_type: "string", required: true }] },
        configuration: { clustering: true, cluster_discovery: true },
      },
      preview: {
        id: "preview-1",
        task_revision: 0,
        status: "completed",
        summary: { configuration_complete: false, clusters: [{ cluster_id: 0, sample_count: 3 }] },
      },
    };
    get.mockImplementation((url: string) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [{ id: "project-1", name: "焊装线", project_role: "owner" }] } });
      if (url === "/annotation-tasks") return Promise.resolve({ data: { items: [genericTask], total: 1, next_cursor: null } });
      return Promise.resolve({ data: { items: [], total: 0, next_cursor: null } });
    });
    put.mockResolvedValue({ data: { ...genericTask, status: "draft", task_revision: 1 } });

    render(<MemoryRouter initialEntries={["/data-annotation?view=tasks&projectId=project-1"]}><AntApp><DataAnnotationPage /></AntApp></MemoryRouter>);
    const list = await screen.findByRole("region", { name: "通用任务列表" });
    fireEvent.click(within(list).getByRole("button", { name: "配置策略" }));
    expect(await screen.findByRole("dialog", { name: "配置自动标注策略" })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("自动标注策略"), { target: { value: "cluster_rule" } });
    fireEvent.change(screen.getByLabelText("其他兜底值 Label"), { target: { value: "other" } });
    fireEvent.click(screen.getByRole("checkbox", { name: "簇 0 · 3 个样本" }));
    fireEvent.change(screen.getByLabelText("簇 0 Label"), { target: { value: "clustered" } });
    fireEvent.change(screen.getByLabelText("规则 1 条件 1 字段"), { target: { value: "feature" } });
    fireEvent.change(screen.getByLabelText("规则 1 条件 1 比较"), { target: { value: "gte" } });
    fireEvent.change(screen.getByLabelText("规则 1 条件 1 比较值"), { target: { value: "0.5" } });
    fireEvent.change(screen.getByLabelText("规则 1 命中 Label"), { target: { value: "positive" } });
    fireEvent.click(screen.getByRole("button", { name: "保存策略" }));

    await waitFor(() => expect(put).toHaveBeenCalledWith(
      "/annotation-tasks/generic-task-1/configuration",
      expect.objectContaining({
        task_revision: 0,
        configuration: expect.objectContaining({
          clustering: true,
          strategy: "cluster_rule",
          annotation_scope: "all",
          selected_clusters: ["0"],
          cluster_labels: { "0": { label: "clustered" } },
          other_values: { label: "other" },
          rules: [expect.objectContaining({
            when: { feature: { gte: 0.5 } },
            values: { label: "positive" },
          })],
        }),
      }),
    ));
  });

  it.each(["empty", "failed"] as const)("clears project-scoped creation resources while replacement lookups are %s", async (outcome) => {
    const defaultGet = get.getMockImplementation()!;
    get.mockImplementation((url: string) => url === "/projects"
      ? Promise.resolve({ data: { items: [
        { id: "project-1", name: "Project A", project_role: "owner" },
        { id: "project-2", name: "Project B", project_role: "owner" },
      ] } })
      : defaultGet(url));
    const oldVersion = {
      id: "version-1", project_id: "project-1", version: 1, status: "ready",
      row_count: 2, column_count: 1,
      columns: [{ name: "feature", dtype: "float", nullable: false, position: 0 }],
    };
    let finishVersions!: (items: unknown[]) => void;
    let failVersions!: (error: Error) => void;
    let finishModels!: (items: unknown[]) => void;
    let failModels!: (error: Error) => void;
    const pendingVersions = new Promise((resolve, reject) => { finishVersions = resolve; failVersions = reject; });
    const pendingModels = new Promise((resolve, reject) => { finishModels = resolve; failModels = reject; });
    datasetVersions.mockImplementation((id: string) => id === "project-1" ? Promise.resolve([oldVersion]) : pendingVersions);
    modelVersions.mockImplementation((id: string) => id === "project-1"
      ? Promise.resolve([{
        id: "model-version-1", registered_model_id: "registered-1", model_name: "Model A", version_number: 1,
        algorithm: "RandomForestClassifier", feature_schema: [{ name: "feature", dtype: "float64" }],
        output_contract: { model_version_id: "model-version-1", registered_model_id: "registered-1", model_name: "Model A", version_number: 1,
          columns: [{ machine_key: "label", display_name: "label", value_type: "string", required: true }], contract_hash: "hash-1" },
      }])
      : pendingModels);
    post.mockClear();

    render(<MemoryRouter initialEntries={["/data-annotation?view=setup&mode=automatic&projectId=project-1"]}>
      <AntApp><DataAnnotationPage /></AntApp>
    </MemoryRouter>);
    await screen.findByRole("option", { name: "Model A · v1" });
    fireEvent.change(screen.getByLabelText("数据版本"), { target: { value: "version-1" } });
    fireEvent.change(screen.getByLabelText("已启用模型版本"), { target: { value: "model-version-1" } });
    fireEvent.change(screen.getByLabelText("任务名称"), { target: { value: "项目内任务" } });
    expect(screen.getByRole("button", { name: "下一页" })).toBeEnabled();
    fireEvent.change(screen.getByLabelText("项目"), { target: { value: "project-2" } });
    await waitFor(() => expect(modelVersions).toHaveBeenCalledWith("project-2"));

    expect(await screen.findByLabelText("数据版本")).toHaveValue("");
    expect(screen.getByLabelText("已启用模型版本")).toHaveValue("");
    expect(screen.queryByRole("option", { name: "Model A · v1" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "下一页" })).toBeDisabled();
    await act(async () => {
      if (outcome === "failed") {
        failVersions(new Error("Version lookup failed"));
        failModels(new Error("Model lookup failed"));
      } else {
        finishVersions([]);
        finishModels([]);
      }
    });
    fireEvent.click(screen.getByRole("button", { name: "下一页" }));
    expect(post).not.toHaveBeenCalled();
  });

  it("loads compatible data-management files from an automatic-label setup link", async () => {
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&view=setup&mode=automatic&projectId=project-1&datasetId=dataset-report"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    await waitFor(() => expect(datasets).toHaveBeenCalledWith("project-1"));
    expect(await screen.findByRole("option", { name: "customer-data.csv · 12 行" })).toBeInTheDocument();
    expect(screen.queryByRole("option", { name: /sample-image\.png/ })).not.toBeInTheDocument();
  });

  it("opens a manual task directly in the annotation workspace", async () => {
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&view=tasks&projectId=project-1"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "手工标注 run-manual" }));

    expect(await screen.findByText("样本队列")).toBeInTheDocument();
    expect(screen.getByText("2/4 50%")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "上传报告" })).not.toBeInTheDocument();
  });

  it("offers annotation export after a project and run are selected", async () => {
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&projectId=project-1&runId=run-1"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    expect(await screen.findByRole("button", { name: "导出标注" })).toBeInTheDocument();
    const styles = readFileSync(resolve(process.cwd(), "src/styles/global.css"), "utf8");
    expect(styles).toContain(".spot-weld-annotation__sample-list");
    expect(styles).toContain("overflow-y: auto");
  });

  it("deletes an annotation task after confirmation", async () => {
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&view=tasks&projectId=project-1"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "删除标注任务 run-manual" }));
    expect(remove).not.toHaveBeenCalled();
    fireEvent.click(within(await screen.findByRole("tooltip")).getByRole("button", { name: /删\s*除/ }));

    await waitFor(() => expect(remove).toHaveBeenCalledWith("/projects/project-1/spot-weld/runs/run-manual"));
  });

  it("provides English copy for the weak-supervision fallback rule", () => {
    expect(translations.en.dataAnnotation.fallbackLabel).toBe("Other");
    expect(translations.en.dataAnnotation.fallbackCondition).toBe("All other cases");
  });

  it("does not delete an annotation task when confirmation is cancelled", async () => {
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&view=tasks&projectId=project-1"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "删除标注任务 run-manual" }));
    fireEvent.click(within(await screen.findByRole("tooltip")).getByRole("button", { name: /取\s*消/ }));

    expect(remove).not.toHaveBeenCalled();
  });

  it("shows task actions in the task-list header and keeps delete available for every task", async () => {
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&view=tasks&projectId=project-1"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    const list = await screen.findByRole("region", { name: "数据标注任务列表" });
    expect(screen.getByRole("heading", { name: "算法平台 / 数据标注" })).toBeInTheDocument();
    expect(list.closest(".table-surface")).toBeInTheDocument();
    expect(within(list).getByRole("button", { name: "删除标注任务 run-1" })).toBeEnabled();
    expect(within(list).getByRole("button", { name: "删除标注任务 run-manual" })).toBeEnabled();
  });

  it("loads every accessible project's tasks and shows project and creator columns", async () => {
    get.mockImplementation((url: string) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [
        { id: "project-1", name: "焊装线", project_role: "owner" },
        { id: "project-2", name: "总装线", project_role: "editor" },
      ] } });
      if (url === "/spot-weld/runs") return Promise.resolve({ data: { items: [
        { id: "run-1", project_id: "project-1", project_name: "焊装线", created_by_name: "alice", status: "completed", label_mode: "automatic", annotation_progress: { annotated_count: 1, total_count: 1, percent: 100 } },
        { id: "run-2", project_id: "project-2", project_name: "总装线", created_by_name: "carol", status: "completed", label_mode: "manual", annotation_progress: { annotated_count: 2, total_count: 2, percent: 100 } },
      ] } });
      return Promise.resolve({ data: { items: [] } });
    });
    render(<MemoryRouter initialEntries={["/data-annotation?view=tasks"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}><AntApp><DataAnnotationPage /></AntApp></MemoryRouter>);
    const list = await screen.findByRole("region", { name: "数据标注任务列表" });
    // A-17：任务列表请求带服务端分页参数（limit 默认 20、offset 0）
    await waitFor(() => expect(get).toHaveBeenCalledWith("/spot-weld/runs", { params: { limit: 20, offset: 0 } }));
    expect(within(list).getByText("焊装线")).toBeInTheDocument();
    expect(within(list).getByText("总装线")).toBeInTheDocument();
    expect(within(list).getByText("alice")).toBeInTheDocument();
    expect(within(list).getByText("carol")).toBeInTheDocument();
    expect(within(list).getByRole("button", { name: "查看标注 run-1" })).toBeInTheDocument();
    expect(within(list).getByRole("button", { name: "手工标注 run-2" })).toBeInTheDocument();
  });

  it("limits manual task status display to running or completed while preserving automatic statuses", async () => {
    get.mockImplementation((url: string) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [{ id: "project-1", name: "焊装线", project_role: "owner" }] } });
      if (url === "/spot-weld/runs") return Promise.resolve({ data: { items: [
        { id: "manual-failed", project_id: "project-1", project_name: "焊装线", created_by_name: "alice", status: "failed", label_mode: "manual" },
        { id: "manual-cancelled", project_id: "project-1", project_name: "焊装线", created_by_name: "bob", status: "cancelled", label_mode: "manual" },
        { id: "automatic-failed", project_id: "project-1", project_name: "焊装线", created_by_name: "carol", status: "failed", label_mode: "automatic" },
      ] } });
      return Promise.resolve({ data: { items: [] } });
    });

    render(<MemoryRouter initialEntries={["/data-annotation?view=tasks"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}><AntApp><DataAnnotationPage /></AntApp></MemoryRouter>);

    const list = await screen.findByRole("region", { name: "数据标注任务列表" });
    expect(within(list).getAllByText("运行中")).toHaveLength(2);
    expect(within(list).getByText("失败")).toBeInTheDocument();
  });

  it("does not show domain-specific rules after automatic task creation", async () => {
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&view=workspace&projectId=project-1&runId=run-1"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "W-0001" }));
    expect(await screen.findByText("当前样本数据")).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/点焊|焊点|飞溅|虚焊|烧穿|波形|工艺规则/);
  });

  it("does not show process rules for manual tasks", async () => {
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&view=workspace&projectId=project-1&runId=run-manual&mode=manual"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "W-0001" }));
    expect(await screen.findByRole("heading", { name: "人工标签" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "工艺规则" })).not.toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "标注规则" })).not.toBeInTheDocument();
  });

  it("refreshes an active run and its sample queue every second", async () => {
    vi.useFakeTimers();
    get.mockImplementation((url: string) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [{ id: "project-1", name: "焊装线", project_role: "owner" }] } });
      if (url === "/projects/project-1/spot-weld/runs") return Promise.resolve({ data: { items: [{
        id: "run-live", status: "running", label_mode: "automatic",
        annotation_progress: { annotated_count: 0, total_count: 10, percent: 0 },
      }] } });
      if (url === "/projects/project-1/spot-weld/runs/run-live") return Promise.resolve({ data: {
        id: "run-live", status: "running", label_mode: "automatic",
        annotation_progress: { annotated_count: 5, total_count: 10, percent: 50 },
      } });
      if (url.endsWith("/runs/run-live/samples")) return Promise.resolve({ data: { items: [] } });
      return Promise.resolve({ data: { items: [] } });
    });
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&view=workspace&projectId=project-1&runId=run-live"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );
    await act(async () => { await Promise.resolve(); await Promise.resolve(); });
    get.mockClear();

    await act(async () => { vi.advanceTimersByTime(1000); await Promise.resolve(); await Promise.resolve(); });

    expect(get).toHaveBeenCalledWith("/projects/project-1/spot-weld/runs/run-live");
    expect(get).toHaveBeenCalledWith("/projects/project-1/spot-weld/runs/run-live/samples", { params: {} });
    expect(get).not.toHaveBeenCalledWith("/projects/project-1/spot-weld/runs/run-live/samples/sample-1");
    vi.useRealTimers();
  });

  it("returns to the task list in one action and clears workspace parameters", async () => {
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&view=workspace&projectId=project-1&datasetId=dataset-report&runId=run-1&sampleId=sample-1"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <LocationProbe />
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "返回任务列表" }));

    expect(await screen.findByRole("button", { name: "新建手动标注任务" })).toBeInTheDocument();
    await waitFor(() => expect(screen.getByTestId("annotation-location")).toHaveTextContent("view=tasks"));
    expect(screen.getByTestId("annotation-location")).not.toHaveTextContent("runId=");
    expect(screen.getByTestId("annotation-location")).not.toHaveTextContent("datasetId=");
    expect(screen.getByTestId("annotation-location")).not.toHaveTextContent("sampleId=");
  });

  it("uses compact rule and sample-data panels in the annotation detail view", () => {
    const styles = readFileSync(resolve(process.cwd(), "src/styles/global.css"), "utf8").replace(/\r\n/g, "\n");
    expect(styles).toContain("max-block-size: min(48vh, 520px);");
    expect(styles).toContain("padding: 4px 6px;");
    expect(styles).not.toContain(".spot-weld-annotation__raw-data-row.is-matched");
    expect(styles).not.toContain(".spot-weld-annotation__raw-data-row.is-unmatched");
    expect(styles).not.toContain(".spot-weld-annotation__rule-list");
  });

  it("keeps the annotation detail header compact", () => {
    const styles = readFileSync(resolve(process.cwd(), "src/styles/global.css"), "utf8").replace(/\r\n/g, "\n");
    expect(styles).toContain(".spot-weld-annotation__workspace-header {\n  min-height: 0;\n  align-items: center;\n  gap: 10px;\n  margin-bottom: 8px;\n  padding: 5px 10px;");
    expect(styles).toContain(".spot-weld-annotation__workspace-header .page-title {\n  font-size: 15px;");
    expect(styles).not.toContain(".spot-weld-annotation__workspace-header .spot-weld-annotation__project");
  });

  it("falls back to an accessible project when the URL project is stale", async () => {
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&view=setup&projectId=missing-project"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    await waitFor(() => expect(get).toHaveBeenCalledWith("/projects/project-1/spot-weld/runs", { params: { limit: 20, offset: 0 } }));
    expect(get).not.toHaveBeenCalledWith("/projects/missing-project/spot-weld/runs");
    expect(screen.getByLabelText("Project")).toHaveValue("project-1");
  });

  it("loads a sample detail and saves an operator label", async () => {
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&projectId=project-1&runId=run-1"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "W-0001" }));
    expect(await screen.findByText("当前样本数据")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "编辑" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "删除人工标签" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "1" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/projects/project-1/spot-weld/runs/run-1/samples/sample-1/labels",
      { label: "1", note: "" },
    ));
  });

  it("uses edit mode for the label list without hiding sample label choices", async () => {
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&projectId=project-1&runId=run-1"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "W-0001" }));
    expect(await screen.findByText("当前样本数据")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "0" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "编辑" }));

    expect(screen.getByRole("textbox", { name: "新建人工标签" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "添加标签" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "0" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "删除人工标签 0" })).toBeInTheDocument();
  });

  it("keeps label editing open during polling and sizes options from the longest label", async () => {
    vi.useFakeTimers();
    const run = {
      id: "run-manual-live",
      status: "running",
      label_mode: "manual",
      target_schema: { name: "Fault", dtype: "string", classes: ["短", "这是最长人工标签"] },
      annotation_progress: { annotated_count: 0, total_count: 1, percent: 0 },
    };
    get.mockImplementation((url: string) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [{ id: "project-1", name: "通用数据项目", project_role: "owner" }] } });
      if (url === "/projects/project-1/spot-weld/runs") return Promise.resolve({ data: { items: [{ ...run, target_schema: { ...run.target_schema } }] } });
      if (url === "/projects/project-1/spot-weld/runs/run-manual-live") return Promise.resolve({ data: { ...run, target_schema: { ...run.target_schema } } });
      if (url.endsWith("/samples/sample-1")) return Promise.resolve({ data: {
        id: "sample-1", display_id: "W-0001", review_status: "pending_review",
        waveforms: { current: [], voltage: [], resistance: [], power: [] },
      } });
      if (url.endsWith("/samples")) return Promise.resolve({ data: { items: [{ id: "sample-1", display_id: "W-0001", review_status: "pending_review" }] } });
      return Promise.resolve({ data: { items: [] } });
    });

    render(<MemoryRouter initialEntries={["/data-annotation?type=spot-weld&view=workspace&projectId=project-1&runId=run-manual-live"]}><AntApp><DataAnnotationPage /></AntApp></MemoryRouter>);
    await act(async () => { await Promise.resolve(); await Promise.resolve(); await Promise.resolve(); });
    expect(screen.queryByRole("combobox", { name: "Project" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "W-0001" }));
    await act(async () => { await Promise.resolve(); await Promise.resolve(); });
    fireEvent.click(screen.getByRole("button", { name: "编辑" }));

    const options = screen.getByRole("group", { name: "人工标签选项" });
    expect(options.getAttribute("style")).toContain("--label-option-width: calc(8ch + 68px)");
    await act(async () => { vi.advanceTimersByTime(1000); await Promise.resolve(); await Promise.resolve(); });

    const input = screen.getByRole("textbox", { name: "新建人工标签" });
    fireEvent.change(input, { target: { value: "新增标签" } });
    fireEvent.click(screen.getByRole("button", { name: "添加标签" }));
    expect(screen.getByRole("button", { name: "新增标签" })).toBeInTheDocument();
  });

  it("shows every real sample field, keeps automatic labels unselected, and saves a clicked label", async () => {
    get.mockImplementation((url: string) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [{ id: "project-1", name: "通用数据项目", project_role: "owner" }] } });
      if (url === "/projects/project-1/spot-weld/runs") return Promise.resolve({ data: { items: [{
        id: "run-1", status: "completed", label_mode: "automatic",
        target_schema: { name: "decision", dtype: "string", classes: ["accepted", "rejected"] },
      }] } });
      if (url.endsWith("/samples")) return Promise.resolve({ data: { items: [{ id: "sample-1", display_id: "W-0001", review_status: "pending_review", warning_level: "none" }] } });
      if (url.endsWith("/samples/sample-1")) return Promise.resolve({ data: {
        id: "sample-1",
        display_id: "W-0001",
        automatic_label: "accepted",
        current_label: null,
        review_status: "pending_review",
        table_values: {
          feature_a: 10,
          signal_payload: "source-values",
          custom_flag: "retained",
        },
        feature_values: { feature_a: 10 },
        waveforms: { current: [], voltage: [], resistance: [], power: [] },
      } });
      return Promise.resolve({ data: { items: [] } });
    });
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&view=workspace&projectId=project-1&runId=run-1"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "W-0001" }));

    expect(await screen.findByRole("button", { name: "返回任务列表" })).toBeInTheDocument();
    expect(screen.getByText("feature_a")).toBeInTheDocument();
    expect(screen.getByText("signal_payload")).toBeInTheDocument();
    expect(screen.getByText("custom_flag")).toBeInTheDocument();
    expect(screen.getByText("retained")).toBeInTheDocument();
    expect(screen.getByText("source-values")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "accepted" })).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByRole("button", { name: "编辑" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "删除人工标签" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "rejected" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/projects/project-1/spot-weld/runs/run-1/samples/sample-1/labels",
      { label: "rejected", note: "" },
    ));
  });

  it("renders only target-schema labels for automatic correction", async () => {
    get.mockImplementation((url: string) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [{ id: "project-1", name: "通用数据项目", project_role: "owner" }] } });
      if (url === "/projects/project-1/spot-weld/runs") return Promise.resolve({ data: { items: [{
        id: "run-1", status: "completed", sample_count: 1, label_mode: "automatic",
        target_schema: { name: "category", dtype: "string", classes: ["alpha", "beta"] },
      }] } });
      if (url.endsWith("/samples")) return Promise.resolve({ data: { items: [{ id: "sample-1", display_id: "W-0001", review_status: "pending_review", warning_level: "notice" }] } });
      if (url.endsWith("/samples/sample-1")) return Promise.resolve({ data: {
        id: "sample-1",
        display_id: "W-0001",
        review_status: "pending_review",
        automatic_label: "alpha",
        waveforms: { current: [1], voltage: [2], resistance: [3], power: [4] },
      } });
      return Promise.resolve({ data: { items: [] } });
    });
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&projectId=project-1&runId=run-1"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "W-0001" }));
    expect(await screen.findByRole("button", { name: "alpha" })).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByRole("button", { name: "beta" })).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/点焊|焊点|飞溅|虚焊|烧穿|波形|工艺规则/);
  });

  it("shows only user rule labels for weak-supervision correction", async () => {
    get.mockImplementation((url: string) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [{ id: "project-1", name: "通用数据项目", project_role: "owner" }] } });
      if (url === "/projects/project-1/spot-weld/runs") return Promise.resolve({ data: { items: [{
        id: "run-weak", status: "completed", sample_count: 1, label_mode: "automatic", weak_supervision: true,
        target_schema: { name: null, dtype: "string", classes: ["rule-ok", "rule-defect"] },
      }] } });
      if (url.endsWith("/samples")) return Promise.resolve({ data: { items: [{ id: "sample-1", display_id: "W-0001", review_status: "pending_review", warning_level: "none" }] } });
      if (url.endsWith("/samples/sample-1")) return Promise.resolve({ data: {
        id: "sample-1", display_id: "W-0001", review_status: "pending_review", automatic_label: "model-only",
        waveforms: { current: [1], voltage: [2], resistance: [3], power: [4] },
      } });
      return Promise.resolve({ data: { items: [] } });
    });
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&projectId=project-1&runId=run-weak"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "W-0001" }));
    expect(await screen.findByRole("button", { name: "rule-ok" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "rule-defect" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "model-only" })).not.toBeInTheDocument();
  });

  it("offers saving confirmed labels back to data management", async () => {
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&projectId=project-1&runId=run-1"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    expect(await screen.findByRole("button", { name: "保存到数据管理" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "保存到数据管理" }));
    await waitFor(() => expect(quality.saveLabeledDataset).toHaveBeenCalledWith("project-1", "run-1", "current"));
  });

  it("does not render a project switcher in the active workspace", async () => {
    let resolveOldDetail: (value: unknown) => void = () => undefined;
    const oldDetail = new Promise((resolve) => { resolveOldDetail = resolve; });
    get.mockImplementation((url: string) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [
        { id: "project-1", name: "焊装线 A", project_role: "owner" },
        { id: "project-2", name: "焊装线 B", project_role: "owner" },
      ] } });
      if (url === "/projects/project-1/spot-weld/runs") return Promise.resolve({ data: { items: [{ id: "run-1", status: "completed" }] } });
      if (url === "/projects/project-2/spot-weld/runs") return Promise.resolve({ data: { items: [{ id: "run-2", status: "completed" }] } });
      if (url.endsWith("/runs/run-1/samples")) return Promise.resolve({ data: { items: [{ id: "sample-1", display_id: "W-0001", review_status: "pending_review" }] } });
      if (url.endsWith("/runs/run-2/samples")) return Promise.resolve({ data: { items: [] } });
      if (url.endsWith("/runs/run-1/samples/sample-1")) return oldDetail;
      return Promise.resolve({ data: { items: [] } });
    });

    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&projectId=project-1&runId=run-1"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "W-0001" }));
    await waitFor(() => expect(get).toHaveBeenCalledWith("/projects/project-1/spot-weld/runs/run-1/samples/sample-1"));
    expect(screen.queryByRole("combobox", { name: "Project" })).not.toBeInTheDocument();

    await act(async () => {
      resolveOldDetail({ data: {
        id: "sample-1", display_id: "W-0001", review_status: "pending_review",
        waveforms: { current: [1], voltage: [2], resistance: [3], power: [4] },
      } });
      await Promise.resolve();
    });

    expect(screen.getByText("当前样本数据")).toBeInTheDocument();
  });

  it("creates an automatic task in two steps using the registered model output schema", async () => {
    post.mockImplementation((url: string) => {
      if (url === "/projects/project-1/datasets/upload") return Promise.resolve({ data: { artifact_id: "artifact-1" } });
      if (url.endsWith("/spot-weld/validate")) return Promise.resolve({ data: { valid_rows: 12, errors: [] } });
      if (url.endsWith("/spot-weld/runs")) return Promise.resolve({ data: { id: "run-uploaded", status: "queued" } });
      return Promise.resolve({ data: {} });
    });
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&view=setup&projectId=project-1"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    // Datasets load asynchronously and the select is re-mounted during load;
    // re-query it each poll before waiting for the option.
    await waitFor(() => expect(within(screen.getByLabelText("数据管理文件")).getByRole("option", { name: /customer-data/ })).toBeInTheDocument());
    fireEvent.change(screen.getByLabelText("数据管理文件"), { target: { value: "dataset-report" } });
    await waitFor(() => expect(within(screen.getByLabelText("选择模型")).getByRole("option", { name: /分类模型/ })).toBeInTheDocument());
    fireEvent.change(screen.getByLabelText("选择模型"), { target: { value: "model-1" } });
    expect(screen.queryByLabelText("弱监督标注策略")).not.toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("button", { name: /下一页/ })).not.toBeDisabled());
    fireEvent.click(await screen.findByRole("button", { name: /下一页/ }));
    expect(screen.getByLabelText("标注策略")).toHaveValue("model-inference");
    expect(screen.getByLabelText("已选模型")).toHaveValue("分类模型 · v1");
    expect(screen.getByRole("button", { name: /上一页/ })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /上一页/ }).parentElement).toHaveClass("data-annotation__setup-footer--centered");
    fireEvent.click(screen.getByRole("button", { name: "开始自动标注" }));

    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/projects/project-1/spot-weld/runs",
      {
        dataset_artifact_id: "dataset-report",
        field_mapping: {},
        algorithm_ids: [],
        search_method: "bayesian",
        max_trials: 20,
        time_budget: 600,
        label_mode: "automatic",
        workflow_kind: "data_annotation",
        label_dtype: "int",
        selected_model_id: "model-1",
        weak_supervision: false,
        process_rules: undefined,
        cluster_labels: undefined,
      },
      { headers: { "X-Request-ID": expect.any(String), "Idempotency-Key": expect.any(String) } },
    ));
  });

  it("uses a generic model-inference strategy without point-weld domain controls", async () => {
    post.mockImplementation((url: string) => {
      if (url.endsWith("/validate")) return Promise.resolve({ data: { valid_rows: 12, errors: [] } });
      if (url.endsWith("/runs")) return Promise.resolve({ data: { id: "run-generic", status: "queued" } });
      return Promise.resolve({ data: {} });
    });
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&view=setup&mode=automatic&projectId=project-1"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    fireEvent.change(await screen.findByLabelText("数据管理文件"), { target: { value: "dataset-report" } });
    fireEvent.change(screen.getByLabelText("选择模型"), { target: { value: "model-1" } });
    await waitFor(() => expect(screen.getByRole("button", { name: /下一页/ })).not.toBeDisabled());
    fireEvent.click(await screen.findByRole("button", { name: /下一页/ }));
    expect(screen.getByLabelText("标注策略")).toHaveValue("model-inference");
    expect(screen.getByRole("checkbox", { name: "弱监督标注策略" })).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/点焊|焊点|飞溅|虚焊|烧穿|波形|工艺规则/);
    expect(screen.getByRole("button", { name: "开始自动标注" })).not.toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "开始自动标注" }));

    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/projects/project-1/spot-weld/validate",
      expect.objectContaining({
        label_mode: "automatic",
        selected_model_id: "model-1",
        label_dtype: "int",
      }),
    ));
    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/projects/project-1/spot-weld/runs",
      expect.objectContaining({ weak_supervision: false }),
      expect.objectContaining({ headers: expect.objectContaining({ "Idempotency-Key": expect.any(String) }) }),
    ));
  });

  it("starts automatic annotation without a target-column or feature-column contract", async () => {
    get.mockImplementation((url: string) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [{ id: "project-1", name: "焊装线", project_role: "owner" }] } });
      if (url.includes("/spot-weld/datasets/") && url.endsWith("/columns")) return Promise.resolve({ data: {
        columns: [{ name: "wld1c", dtype: "float64" }], row_count: 12, target_candidates: ["wld1c"],
      } });
      if (url === "/projects/project-1/spot-weld/models") return Promise.resolve({ data: { items: [{
        id: "model-1", name: "分类模型", version: "v1", status: "completed", framework: "scikit-learn",
        feature_schema: [{ name: "wld1c", dtype: "float64" }], label_dtype: "int64", target_column: "Fault", target_column_dtype: "int64",
      }] } });
      return Promise.resolve({ data: { items: [] } });
    });
    post.mockImplementation((url: string) => {
      if (url.endsWith("/validate")) return Promise.resolve({ data: { valid_rows: 12, errors: [] } });
      if (url.endsWith("/runs")) return Promise.resolve({ data: { id: "run-no-target", status: "queued" } });
      return Promise.resolve({ data: {} });
    });
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&view=setup&mode=automatic&projectId=project-1&datasetId=dataset-report"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    fireEvent.change(await screen.findByLabelText("选择模型"), { target: { value: "model-1" } });
    const nextButton = await screen.findByRole("button", { name: /下一页/ });
    await waitFor(() => expect(nextButton).not.toBeDisabled());
    fireEvent.click(nextButton);
    fireEvent.click(await screen.findByRole("button", { name: "开始自动标注" }));

    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/projects/project-1/spot-weld/runs",
      expect.objectContaining({
        label_dtype: "int",
        weak_supervision: false,
      }),
      expect.objectContaining({ headers: expect.objectContaining({ "Idempotency-Key": expect.any(String) }) }),
    ));
    const automaticPayload = post.mock.calls.find(([url]) => url === "/projects/project-1/spot-weld/runs")?.[1];
    expect(automaticPayload).not.toHaveProperty("target_column");
    expect(automaticPayload).not.toHaveProperty("target_column_created");
    expect(automaticPayload).not.toHaveProperty("target_column_dtype");
    expect(automaticPayload).not.toHaveProperty("input_columns");
  });

  it("returns to the annotation task list when browser back is used after task creation", async () => {
    post.mockImplementation((url: string) => {
      if (url.endsWith("/validate")) return Promise.resolve({ data: { valid_rows: 12, errors: [] } });
      if (url.endsWith("/runs")) return Promise.resolve({ data: {
        id: "run-created", project_id: "project-1", status: "queued", label_mode: "automatic",
      } });
      return Promise.resolve({ data: {} });
    });
    render(
      <MemoryRouter
        initialEntries={[
          "/automl",
          "/data-annotation?type=spot-weld&view=setup&mode=automatic&projectId=project-1&datasetId=dataset-report",
        ]}
        initialIndex={1}
        future={{ v7_startTransition: true, v7_relativeSplatPath: true }}
      >
        <AntApp><DataAnnotationPage /><LocationProbe /><BrowserBackButton /></AntApp>
      </MemoryRouter>,
    );

    fireEvent.change(await screen.findByLabelText("选择模型"), { target: { value: "model-1" } });
    fireEvent.click(await screen.findByRole("button", { name: /下一页/ }));
    // A-17 后 runs 加载 effect 多一次 loading 往返：按钮渲染需异步等待
    fireEvent.click(await screen.findByRole("button", { name: "开始自动标注" }));
    await waitFor(() => expect(screen.getByTestId("annotation-location")).toHaveTextContent("runId=run-created"));

    fireEvent.click(screen.getByRole("button", { name: "browser-back" }));

    await waitFor(() => expect(screen.getByTestId("annotation-location")).toHaveTextContent("/data-annotation?view=tasks"));
  });

  it("clusters before configuring typed weak-supervision rules", async () => {
    post.mockImplementation((url: string) => {
      if (url.endsWith("/cluster-preview")) return Promise.resolve({ data: {
        model_id: "model-1",
        feature_count: 1,
        best_k: 2,
        silhouette_scores: { "2": 0.81 },
        cluster_counts: { "0": 10, "1": 2 },
        cluster_summaries: [
          { cluster_id: 0, role: "normal", count: 10, percentage: 83.3 },
          { cluster_id: 1, role: "anomaly", count: 2, percentage: 16.7 },
        ],
        cluster_ids: [0, 0, 1],
        pca_coordinates: [[0, 0], [1, 1], [2, 2]],
        weights: [1],
      } });
      if (url.endsWith("/validate")) return Promise.resolve({ data: { valid_rows: 12, errors: [] } });
      if (url.endsWith("/runs")) return Promise.resolve({ data: { id: "run-weak", status: "queued" } });
      return Promise.resolve({ data: {} });
    });
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&view=setup&mode=automatic&projectId=project-1&datasetId=dataset-report"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    fireEvent.change(await screen.findByLabelText("选择模型"), { target: { value: "model-1" } });
    const nextButton = await screen.findByRole("button", { name: /下一页/ });
    await waitFor(() => expect(nextButton).not.toBeDisabled());
    fireEvent.click(nextButton);
    fireEvent.click(await screen.findByRole("checkbox", { name: "弱监督标注策略" }));
    expect(screen.getByText("已启用")).toBeInTheDocument();
    expect(screen.queryByLabelText("标注规则列表")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "开始自动标注" })).not.toBeDisabled();

    fireEvent.click(screen.getByRole("button", { name: "开始聚类" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/projects/project-1/spot-weld/cluster-preview",
      { dataset_artifact_id: "dataset-report", selected_model_id: "model-1" },
    ));
    const normalCluster = await screen.findByText("簇0（正常模式）：10条（83.3%）");
    const anomalyCluster = screen.getByText("簇1（异常模式）：2条（16.7%）");
    expect((normalCluster.previousElementSibling as HTMLElement).style.getPropertyValue("--cluster-color")).toBe("#1677ff");
    expect((anomalyCluster.previousElementSibling as HTMLElement).style.getPropertyValue("--cluster-color")).toBe("#d4380d");
    expect(screen.getByLabelText("聚类图像")).toBeInTheDocument();
    expect(screen.getByLabelText("标注规则列表")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("标签数据类型"), { target: { value: "int" } });
    fireEvent.change(screen.getByLabelText("规则 rule-1 条件 1 值"), { target: { value: "wld1c" } });
    expect(screen.queryByLabelText("规则 rule-1 条件 1 类型")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "编辑条件 1：wld1c" })).toHaveTextContent("wld1c");
    fireEvent.change(screen.getByLabelText("规则 rule-1 条件 3 值"), { target: { value: "5" } });
    expect(screen.queryByLabelText("规则 rule-1 条件 3 类型")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "编辑条件 3：5" })).toHaveTextContent("5");
    fireEvent.click(screen.getByRole("button", { name: "编辑条件 1：wld1c" }));
    expect(screen.getByLabelText("规则 rule-1 条件 1 类型")).toHaveValue("data");
    fireEvent.change(screen.getByLabelText("规则 rule-1 条件 1 值"), { target: { value: "wld1c" } });
    fireEvent.change(screen.getByLabelText("规则 rule-1 标签"), { target: { value: "1" } });
    fireEvent.click(screen.getByRole("button", { name: "添加条件" }));
    expect(screen.getByRole("button", { name: "删除条件 4" })).toHaveTextContent("×");
    fireEvent.click(screen.getByRole("button", { name: "删除条件 4" }));
    expect(screen.queryByRole("button", { name: "删除条件 4" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "添加一行" }));
    expect(screen.getAllByRole("button", { name: "删除" })).toHaveLength(3);
    fireEvent.click(screen.getAllByRole("button", { name: "删除" })[2]);
    fireEvent.click(screen.getAllByRole("button", { name: "删除" })[1]);

    fireEvent.click(screen.getByRole("button", { name: "开始自动标注" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/projects/project-1/spot-weld/validate",
      expect.objectContaining({
        selected_model_id: "model-1",
        label_dtype: "int",
        weak_supervision: true,
        cluster_labels: { "0": "normal", "1": "anomaly" },
        process_rules: [{
          id: "rule-1",
          kind: "condition",
          label: "1",
          tokens: [
            { kind: "data", value: "wld1c" },
            { kind: "logical_operator", value: ">" },
            { kind: "number", value: "5" },
          ],
        }],
      }),
    ));
  });

  it("adds an editable removable fallback rule when weak supervision is enabled", async () => {
    get.mockImplementation((url: string) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [{ id: "project-1", name: "通用数据项目", project_role: "owner" }] } });
      if (url.includes("/spot-weld/models")) return Promise.resolve({ data: { items: [{ id: "model-1", name: "通用模型", label_dtype: "string" }] } });
      if (url.includes("/spot-weld/datasets") && url.endsWith("/columns")) return Promise.resolve({ data: { columns: [{ name: "temperature", dtype: "float64" }], row_count: 2 } });
      return Promise.resolve({ data: { items: [] } });
    });
    post.mockImplementation((url: string) => {
      if (url.endsWith("/cluster-preview")) return Promise.resolve({ data: { best_k: 2, feature_count: 1, cluster_summaries: [{ cluster_id: 0, role: "normal", count: 1, percentage: 50 }, { cluster_id: 1, role: "anomaly", count: 1, percentage: 50 }] } });
      if (url.endsWith("/validate")) return Promise.resolve({ data: { valid_rows: 2, errors: [] } });
      if (url.endsWith("/runs")) return Promise.resolve({ data: { id: "run-fallback", project_id: "project-1", status: "queued" } });
      return Promise.resolve({ data: {} });
    });
    render(
        <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&view=setup&projectId=project-1&mode=automatic"]}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );
    fireEvent.change(await screen.findByLabelText("数据管理文件"), { target: { value: "dataset-report" } });
    fireEvent.change(screen.getByLabelText("选择模型"), { target: { value: "model-1" } });
    const nextButton = await screen.findByRole("button", { name: /下一页/ });
    await waitFor(() => expect(nextButton).not.toBeDisabled());
    fireEvent.click(nextButton);
    fireEvent.click(await screen.findByRole("checkbox", { name: "弱监督标注策略" }));
    fireEvent.click(await screen.findByRole("button", { name: "开始聚类" }));
    expect(await screen.findByDisplayValue("其他")).toBeInTheDocument();
    expect(screen.getByText("除以上规则之外")).toBeInTheDocument();
    expect(screen.queryByLabelText(/fallback-rule 条件 1 类型/)).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("checkbox", { name: "弱监督标注策略" }));
    fireEvent.click(screen.getByRole("checkbox", { name: "弱监督标注策略" }));
    fireEvent.click(await screen.findByRole("button", { name: "开始聚类" }));
    expect(await screen.findAllByDisplayValue("其他")).toHaveLength(1);

    fireEvent.change(screen.getByDisplayValue("其他"), { target: { value: "未分类" } });
    fireEvent.click(screen.getAllByRole("button", { name: "删除" })[0]);
    fireEvent.click(screen.getByRole("button", { name: "开始自动标注" }));

    const expectedFallbackRule = {
      id: expect.stringMatching(/^fallback-rule-/),
      kind: "fallback",
      label: "未分类",
      tokens: [],
    };
    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/projects/project-1/spot-weld/validate",
      expect.objectContaining({ process_rules: [expectedFallbackRule] }),
    ));
    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/projects/project-1/spot-weld/runs",
      expect.objectContaining({ process_rules: [expectedFallbackRule] }),
      expect.objectContaining({ headers: expect.objectContaining({ "Idempotency-Key": expect.any(String) }) }),
    ));
  });

  it("creates a manual task from its dedicated entry with a new target column", async () => {
    post.mockImplementation((url: string) => {
      if (url.endsWith("/spot-weld/validate")) return Promise.resolve({ data: { valid_rows: 12, errors: [] } });
      if (url.endsWith("/spot-weld/runs")) return Promise.resolve({ data: { id: "run-manual", status: "queued" } });
      return Promise.resolve({ data: {} });
    });
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&view=setup&mode=manual&projectId=project-1&datasetId=dataset-report"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    expect(await screen.findByRole("heading", { name: "新建手动标注任务" })).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("目标列来源"), { target: { value: "new" } });
    fireEvent.change(screen.getByLabelText("数据类型"), { target: { value: "float" } });
    fireEvent.change(screen.getByLabelText("目标列"), { target: { value: "人工标签" } });
    fireEvent.click(screen.getByRole("button", { name: "开始手动标注" }));

    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/projects/project-1/spot-weld/runs",
      {
        dataset_artifact_id: "dataset-report",
        field_mapping: {},
        algorithm_ids: [],
        search_method: "bayesian",
        max_trials: 20,
        time_budget: 600,
        label_mode: "manual",
        workflow_kind: "data_annotation",
        target_column: "人工标签",
        target_column_created: true,
        target_column_dtype: "float",
        input_columns: ["wld1c", "Fault"],
      },
      { headers: { "X-Request-ID": expect.any(String), "Idempotency-Key": expect.any(String) } },
    ));
  });

  it("uses an existing target column's dtype and values as manual label options", async () => {
    get.mockImplementation((url: string) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [{ id: "project-1", name: "焊装线", project_role: "owner" }] } });
      if (url === "/projects/project-1/spot-weld/runs") return Promise.resolve({ data: { items: [{
        id: "run-manual", status: "completed", label_mode: "manual",
        target_schema: { name: "Fault", dtype: "int64", classes: ["0", "1"] },
      }] } });
      if (url.endsWith("/samples")) return Promise.resolve({ data: { items: [{ id: "sample-1", display_id: "W-0001", review_status: "pending_review", warning_level: "critical" }] } });
      if (url.endsWith("/samples/sample-1")) return Promise.resolve({ data: {
        id: "sample-1", display_id: "W-0001", review_status: "pending_review",
        waveforms: { current: [1], voltage: [2], resistance: [3], power: [4] },
      } });
      return Promise.resolve({ data: { items: [] } });
    });
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&projectId=project-1&runId=run-manual"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "W-0001" }));

    expect(await screen.findByRole("heading", { name: "人工标签（Fault · int64）" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "0" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "1" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "正常" })).not.toBeInTheDocument();
    const manualQueueTag = within(screen.getByRole("button", { name: "W-0001" })).getByText("-");
    expect(manualQueueTag).not.toHaveClass("ant-tag-red");
    fireEvent.click(screen.getByRole("button", { name: "1" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/projects/project-1/spot-weld/runs/run-manual/samples/sample-1/labels",
      { label: "1", note: "" },
    ));
  });

  it("normalizes a newly added numeric label before submitting it", async () => {
    get.mockImplementation((url: string) => {
      if (url === "/projects") return Promise.resolve({ data: { items: [{ id: "project-1", name: "焊装线", project_role: "owner" }] } });
      if (url === "/projects/project-1/spot-weld/runs") return Promise.resolve({ data: { items: [{ id: "run-manual", status: "completed", label_mode: "manual", target_schema: { name: "Fault", dtype: "int64", classes: ["0", "1"] } }] } });
      if (url.endsWith("/samples")) return Promise.resolve({ data: { items: [{ id: "sample-1", display_id: "W-0001", review_status: "pending_review" }] } });
      if (url.endsWith("/samples/sample-1")) return Promise.resolve({ data: { id: "sample-1", display_id: "W-0001", review_status: "pending_review", waveforms: { current: [], voltage: [], resistance: [], power: [] } } });
      return Promise.resolve({ data: { items: [] } });
    });
    render(<MemoryRouter initialEntries={["/data-annotation?type=spot-weld&projectId=project-1&runId=run-manual"]}><AntApp><DataAnnotationPage /></AntApp></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button", { name: "W-0001" }));
    fireEvent.click(await screen.findByRole("button", { name: "编辑" }));
    fireEvent.change(screen.getByRole("textbox", { name: "新建人工标签" }), { target: { value: "2.0" } });
    fireEvent.click(screen.getByRole("button", { name: "添加标签" }));
    expect(screen.getByRole("button", { name: "2" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "2" }));
    await waitFor(() => expect(post).toHaveBeenCalledWith(
      "/projects/project-1/spot-weld/runs/run-manual/samples/sample-1/labels",
      { label: "2", note: "" },
    ));
  });

  it("does not render the removed label-training controls", async () => {
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&projectId=project-1&runId=run-1"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "W-0001" }));
    expect(screen.queryByText("审核标签训练")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "训练快照" })).not.toBeInTheDocument();
  });

  it("keeps label changes in the detail page instead of snapshot controls", async () => {
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&projectId=project-1&runId=run-1"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    fireEvent.click(await screen.findByRole("button", { name: "W-0001" }));
    expect(await screen.findByRole("button", { name: "0" })).toHaveAttribute("aria-pressed", "false");
    expect(screen.queryByLabelText("快照名称")).not.toBeInTheDocument();
  });

  it("removes simulation and mode-switch controls from task creation", async () => {
    render(
      <MemoryRouter initialEntries={["/data-annotation?type=spot-weld&view=setup&projectId=project-1"]} future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
        <AntApp><DataAnnotationPage /></AntApp>
      </MemoryRouter>,
    );

    expect(await screen.findByRole("heading", { name: "新建自动标注任务" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /模拟数据/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("radio", { name: "自动标注" })).not.toBeInTheDocument();
    expect(screen.queryByRole("radio", { name: "手动标注" })).not.toBeInTheDocument();
  });
});
