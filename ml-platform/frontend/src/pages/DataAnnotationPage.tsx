import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import { App as AntApp, Button, Drawer, Dropdown, Empty, Modal, Segmented, Spin, Steps, Table, Tag, Tooltip } from "antd";
import { DeleteOutlined, DownloadOutlined, EyeOutlined, LeftOutlined, ReloadOutlined, RightOutlined, UploadOutlined } from "@ant-design/icons";
import { useNavigate, useSearchParams } from "react-router-dom";

import AppLayout from "../components/AppLayout";
import PageHeading from "../components/PageHeading";
import DeleteConfirmation from "../components/DeleteConfirmation";
import TableRowAction from "../components/TableRowAction";
import LegacyRunsTable from "../components/annotation/LegacyRunsTable";
import TaskOperationsPanel from "../components/annotation/TaskOperationsPanel";
import LabelQualityPanel from "../components/annotation/LabelQualityPanel";
import LabelSchemaEditor, { createLabelColumn, defaultLabelColumns, type LabelColumnDraft } from "../components/LabelSchemaEditor";
import AutomaticAnnotationStrategyEditor, {
  createAutomaticStrategyDraft,
  createAutomaticRule,
  typedAutomaticValue,
  type AutomaticRuleDraft,
  type AutomaticAnnotationSourceColumn,
  type AutomaticStrategyDraft,
  type ClusterOption,
} from "../components/AutomaticAnnotationStrategyEditor";
import { useI18n } from "../i18n";
import { useAdaptivePolling } from "../hooks/useAdaptivePolling";
import { normalizeTaskStatus, taskStatusColor, taskStatusLabel } from "../utils/taskStatus";
import { parseBackendTime } from "../utils/time";
import { createUuid } from "../utils/uuid";
import { formatApiError, default as apiClient } from "../api/client";
import { listDatasets, listDatasetVersions, type DatasetVersionOption } from "../api/datasets";
import { listAnnotationModelVersions, type AnnotationModelVersion, type AnnotationOutputColumn } from "../api/models";
import { createLabelSchema } from "../api/labelSchemas";
import { listSavedStrategies, saveAnnotationStrategy, type SavedAnnotationStrategy } from "../api/savedStrategies";
import {
  createAnnotationPreview,
  getAnnotationPreview,
  listAnnotationPreviewSamples,
  listAnnotationExecutionResults,
  listAnnotationExecutionStats,
  listAnnotationOperations,
  listAnnotationTasks,
  createGenericAnnotationTask,
  updateGenericAnnotationTaskConfiguration,
  transitionAnnotationTask,
  type AnnotationTask,
  type AnnotationOperation,
} from "../api/annotationTasks";
import PreviewDrawer from "../components/PreviewDrawer";
import PreviewProgress from "../components/PreviewProgress";
import ReturnAcceptancePanel from "../components/ReturnAcceptancePanel";
import AnnotationCommentModerationPanel from "../components/AnnotationCommentModerationPanel";
import AssignmentDialog from "../components/AssignmentDialog";
import ClusterPreviewPanel, { type ClusterEvaluation } from "../components/ClusterPreviewPanel";
import { createAssignments, listAnnotatorSubjects, listTaskAssignments, type AnnotatorSubject, type Assignment, type SampleScope } from "../api/annotatorAssignments";
import {
  deleteQualityRun,
  downloadQualityAnnotationExport,
  getQualitySample,
  getQualityRun,
  listQualityRuns,
  listQualitySamples,
  saveLabeledDataset,
  submitQualityLabel,
  type QualityRun,
  type QualityLabelMode,
  type QualitySample,
  type QualitySampleDetail,
} from "../api/spotWeldQuality";
import { deleteAnnotationTask } from "../api/annotationTasks";

// 后端以 UTC 存储时间戳（无时区标记的 ISO 字符串）；
// 补 "Z" 后再解析，使其按浏览器本地时区正确展示（如北京时间 +8）。
function formatBackendTimestamp(value: string | null | undefined): string {
  if (!value) return "-";
  const parsed = parseBackendTime(value);
  return parsed ? parsed.toLocaleString() : value;
}

interface ProjectOption { id: string; name: string; project_role?: string; }

interface DatasetOption {
  id?: string;
  artifact_id?: string;
  name?: string;
  format?: string;
  row_count?: number;
}

interface PreviewDrawerState {
  snapshot?: Record<string, unknown>;
  loading?: boolean;
  sampleTotal?: number;
  taskId: string;
  previewId?: string;
  operationId?: string;
  taskRevision: number;
  status?: string;
  summary?: Record<string, unknown>;
  strategySummary?: Record<string, unknown>;
  progress?: number;
  errorMessage?: string | null;
  samples: Array<{ sample_id: string; row_index: number; values: Record<string, unknown> }>;
  sampleCursor?: string | null;
}

interface RevisionConflictState {
  taskId: string;
  attemptedRevision: number;
  currentRevision?: number;
  labels?: Record<string, unknown>;
  message: string;
}

type GenericAutomaticConfiguration = Record<string, unknown>;

type ExecutionStatsKind = "sample" | "cluster" | "rule" | "final_label";

interface ExecutionViewState {
  operation: AnnotationOperation;
  results: Array<{ id: string; sample_id: string; row_index: number; status: string; values: Record<string, unknown>; provenance: Record<string, unknown> }>;
  resultsCursor: string | null;
  statsKind: ExecutionStatsKind;
  stats: Array<Record<string, unknown>>;
  statsCursor: string | null;
  loading: boolean;
  error: string | null;
}

type LabelOption = readonly [string, string];
function qualityLabelText(value: string | null | undefined): string {
  if (!value) return "-";
  return value;
}

function labelOptionsForRun(run: QualityRun | undefined): LabelOption[] {
  const classes = run?.target_schema?.classes || [];
  return classes.map((value) => [value, value] as const);
}

function labelHeadingForRun(run: QualityRun | undefined, copy: { humanLabel: string }): string {
  if (run?.label_mode !== "manual" || !run.target_schema?.name || !run.target_schema?.dtype) return copy.humanLabel;
  return `${copy.humanLabel}（${run.target_schema.name} · ${run.target_schema.dtype}）`;
}

function normalizeLabelValue(value: string, run: QualityRun | undefined): string | null {
  const raw = value.trim();
  if (!raw) return null;
  const dtype = String(run?.target_schema?.dtype || "").toLowerCase();
  if (dtype.startsWith("int") || dtype === "integer" || dtype === "int") {
    const number = Number(raw);
    return Number.isFinite(number) && Number.isInteger(number) ? String(number) : null;
  }
  if (dtype.startsWith("float") || dtype === "double" || dtype === "number") {
    const number = Number(raw);
    return Number.isFinite(number) ? String(number) : null;
  }
  return raw;
}

function annotationProgressText(run: QualityRun): string {
  const progress = run.annotation_progress;
  if (!progress) return "0/0 0%";
  return `${progress.annotated_count}/${progress.total_count} ${progress.percent}%`;
}

// 聚类/预览在样本量大时要跑分钟级（异步操作+1s 轮询）——原地静态「生成中」会被当成
// 没反应。秒数计时做成独立小组件：每秒只重渲染自己，不拖动整棵向导页面。
function runModeText(run: QualityRun, copy: { manual: string; automatic: string }): string {
  return run.label_mode === "manual" ? copy.manual : copy.automatic;
}

function runStatusText(run: QualityRun, lang: "zh" | "en"): string {
  const status = run.label_mode === "manual"
    ? (normalizeTaskStatus(run.status) === "completed" ? "completed" : "running")
    : run.status;
  return taskStatusLabel(status, lang);
}

function runStatusColor(run: QualityRun): string {
  const status = run.label_mode === "manual"
    ? (normalizeTaskStatus(run.status) === "completed" ? "completed" : "running")
    : run.status;
  return taskStatusColor(status);
}

const warningColor: Record<string, string> = {
  critical: "red", warning: "orange", notice: "gold", none: "green",
};

function fullSampleValue(value: unknown): string {
  const displayValue = value;
  if (typeof displayValue === "string") return displayValue;
  if (displayValue == null) return "-";
  if (Array.isArray(displayValue)) return `[${displayValue.map((item) => String(item)).join(", ")}]`;
  if (typeof displayValue === "object") return JSON.stringify(displayValue);
  return String(displayValue);
}

function isRevisionConflict(error: unknown): boolean {
  return Number((error as any)?.response?.status) === 409;
}

function revisionConflictFromError(error: any, task: AnnotationTask): RevisionConflictState {
  const detail = error?.response?.data?.detail;
  const payload = detail && typeof detail === "object" ? detail : {};
  const currentRevision = Number(payload.current_revision ?? payload.task_revision ?? payload.revision);
  const labels = payload.labels && typeof payload.labels === "object" ? payload.labels as Record<string, unknown> : undefined;
  return {
    taskId: task.id,
    attemptedRevision: task.task_revision,
    currentRevision: Number.isFinite(currentRevision) ? currentRevision : undefined,
    labels,
    message: String(payload.message || "任务修订已变化，请确认服务端最新状态后重试"),
  };
}

function labelColumnConstraints(item: Record<string, unknown>): Pick<AnnotationOutputColumn, "enum_values" | "min_value" | "max_value"> {
  return {
    enum_values: Array.isArray(item.enum_values) && item.enum_values.length ? item.enum_values as Array<number | string> : undefined,
    min_value: typeof item.min_value === "number" ? item.min_value : undefined,
    max_value: typeof item.max_value === "number" ? item.max_value : undefined,
  };
}

function outputColumnsFromSnapshot(task: AnnotationTask): AnnotationOutputColumn[] {
  const configuration = task.task_snapshot?.configuration as Record<string, unknown> | undefined;
  const outputContract = configuration?.model_output_contract as { columns?: unknown } | undefined;
  const schema = task.task_snapshot?.label_schema as { columns?: unknown } | undefined;
  const frozenColumns = (Array.isArray(schema?.columns) ? schema.columns : []).filter((column): column is Record<string, unknown> => Boolean(column && typeof column === "object"));
  if (Array.isArray(outputContract?.columns)) {
    return outputContract.columns.filter((column): column is AnnotationOutputColumn => Boolean(
      column && typeof column === "object"
      && typeof (column as AnnotationOutputColumn).machine_key === "string"
      && typeof (column as AnnotationOutputColumn).display_name === "string"
      && ["string", "int", "float"].includes((column as AnnotationOutputColumn).value_type),
    )).map((column) => {
      // 用户自定义的冻结标签列约束优先于模型合同声明的类别
      const frozen = frozenColumns.find((item) => item.machine_key === column.machine_key);
      return frozen ? { ...column, ...labelColumnConstraints(frozen) } : column;
    });
  }
  return frozenColumns.flatMap((item) => {
    const machineKey = typeof item.machine_key === "string" ? item.machine_key : "";
    const displayName = typeof item.display_name === "string" ? item.display_name : machineKey;
    const valueType = item.value_type;
    return machineKey && ["string", "int", "float"].includes(String(valueType))
      ? [{ machine_key: machineKey, display_name: displayName, value_type: valueType as AnnotationOutputColumn["value_type"], required: Boolean(item.required), ...labelColumnConstraints(item) }]
      : [];
  });
}

function frozenLabelColumnCount(task: AnnotationTask): number {
  const schema = task.task_snapshot?.label_schema as { columns?: unknown } | undefined;
  return Array.isArray(schema?.columns) ? schema.columns.length : 0;
}

function sourceColumnsFromSnapshot(task: AnnotationTask): AutomaticAnnotationSourceColumn[] {
  const datasetVersion = task.task_snapshot?.dataset_version as { columns?: unknown } | undefined;
  if (Array.isArray(datasetVersion?.columns)) {
    const columns = datasetVersion.columns.flatMap((column) => {
      if (!column || typeof column !== "object") return [];
      const item = column as Record<string, unknown>;
      const name = typeof item.name === "string" ? item.name : "";
      return name ? [{ name, dtype: typeof item.dtype === "string" ? item.dtype : "string" }] : [];
    });
    if (columns.length) return columns;
  }
  return Array.isArray(task.task_snapshot?.visible_columns)
    ? task.task_snapshot.visible_columns.map((name) => ({ name: String(name), dtype: "string" }))
    : [];
}

/** 标签 schema 名称按任务名自动派生（与弱监督任务同一约定），任务名为空时回退占位名 */
function schemaNameForTask(taskName: string): string {
  return `${taskName.trim() || "annotation-task"}-labels`;
}

function valueText(value: unknown): string {
  return value == null ? "" : String(value);
}

function strategyDraftFromTask(task: AnnotationTask, columns: AnnotationOutputColumn[]): AutomaticStrategyDraft {
  const configuration = (task.task_snapshot?.configuration || {}) as Record<string, unknown>;
  const rules = Array.isArray(configuration.rules) ? configuration.rules.flatMap((raw, index) => {
    if (!raw || typeof raw !== "object") return [];
    const rule = raw as Record<string, unknown>;
    const rawWhen = rule.when as Record<string, unknown> | undefined;
    const group = rawWhen && (rawWhen.all || rawWhen.any);
    const rawConditions = Array.isArray(group) ? group : rawWhen ? [rawWhen] : [];
    const conditions = rawConditions.flatMap((condition, conditionIndex) => {
      if (!condition || typeof condition !== "object") return [];
      const [field, operations] = Object.entries(condition as Record<string, unknown>)[0] || [];
      if (!field || !operations || typeof operations !== "object") return [];
      const [operator, rawValue] = Object.entries(operations as Record<string, unknown>)[0] || [];
      if (!operator) return [];
      return [{ id: `${String(rule.id || `rule-${index}`)}-condition-${conditionIndex}`, field, operator: operator as any, value: valueText(rawValue) }];
    });
    if (!conditions.length) return [];
    return [{
      id: String(rule.id || `rule-${index}`),
      priority: Number.isInteger(rule.priority) ? Number(rule.priority) : 0,
      join: rawWhen && Array.isArray(rawWhen.any) ? "any" : "all",
      conditions,
      values: Object.fromEntries(columns.map((column) => [column.machine_key, valueText((rule.values as Record<string, unknown> | undefined)?.[column.machine_key])])),
      clusterIds: Array.isArray(rule.cluster_ids) ? rule.cluster_ids.map(String).join(",") : "",
    } satisfies AutomaticRuleDraft];
  }) : [];
  const selectedClusters = Array.isArray(configuration.selected_clusters) ? configuration.selected_clusters.map(String) : [];
  const rawOtherValues = (configuration.other_values && typeof configuration.other_values === "object" ? configuration.other_values : {}) as Record<string, unknown>;
  const rawClusterLabels = configuration.cluster_labels && typeof configuration.cluster_labels === "object" ? configuration.cluster_labels as Record<string, Record<string, unknown>> : {};
  return {
    strategy: ["cluster", "rule", "cluster_rule"].includes(String(configuration.strategy)) ? configuration.strategy as AutomaticStrategyDraft["strategy"] : "cluster",
    selectedClusters,
    annotationScope: configuration.annotation_scope === "strategy_hits" ? "strategy_hits" : "all",
    otherValues: Object.fromEntries(columns.map((column) => [column.machine_key, valueText(rawOtherValues[column.machine_key])])),
    clusterLabels: Object.fromEntries(Object.entries(rawClusterLabels).map(([clusterId, values]) => [clusterId, Object.fromEntries(columns.map((column) => [column.machine_key, valueText(values?.[column.machine_key])]))])),
    rules: rules.length ? rules : [createAutomaticRule(columns)],
  };
}

function sourceColumnValueType(dtype: string): "int" | "float" | "boolean" | "string" {
  const normalized = dtype.trim().toLowerCase();
  if (normalized.includes("int") || normalized.includes("uint")) return "int";
  if (normalized.includes("float") || normalized.includes("double") || normalized.includes("decimal") || normalized === "number") return "float";
  if (normalized === "bool" || normalized === "boolean") return "boolean";
  return "string";
}

function typedRuleConditionValue(
  field: string,
  operator: string,
  raw: string,
  sourceColumns: AutomaticAnnotationSourceColumn[],
): { value?: string | number | boolean | Array<string | number | boolean>; error?: string } {
  const sourceColumn = sourceColumns.find((column) => column.name === field);
  if (!sourceColumn) return { error: `规则字段 ${field} 不在冻结数据版本中` };
  if (["is_null", "not_null"].includes(operator)) return { value: true };
  const valueType = sourceColumnValueType(sourceColumn.dtype);
  if (["gt", "gte", "lt", "lte"].includes(operator) && !["int", "float"].includes(valueType)) {
    return { error: `规则字段 ${field} 不是数值列，不能使用数值比较` };
  }
  const rawValues = ["in", "not_in"].includes(operator) ? raw.split(",").map((item) => item.trim()).filter(Boolean) : [raw.trim()];
  if (!rawValues.length || rawValues.some((value) => !value)) return { error: `规则字段 ${field} 的比较值不能为空` };
  const values = rawValues.map((value) => {
    if (valueType === "string") return { value };
    if (valueType === "boolean") {
      if (["true", "1"].includes(value.toLowerCase())) return { value: true };
      if (["false", "0"].includes(value.toLowerCase())) return { value: false };
      return { error: `规则字段 ${field} 必须是 true 或 false` };
    }
    const numeric = Number(value);
    if (!Number.isFinite(numeric) || (valueType === "int" && !Number.isInteger(numeric))) {
      return { error: `规则字段 ${field} 必须是${valueType === "int" ? "整数" : "有限浮点数"}` };
    }
    return { value: numeric };
  });
  const invalid = values.find((item) => item.error);
  if (invalid?.error) return { error: invalid.error };
  const normalized = values.map((item) => item.value!);
  return { value: ["in", "not_in"].includes(operator) ? normalized : normalized[0] };
}

function automaticConfigurationFromDraft(
  draft: AutomaticStrategyDraft,
  columns: AnnotationOutputColumn[],
  sourceColumns: AutomaticAnnotationSourceColumn[],
  clustering: boolean,
  discovery: boolean,
  clusterMethod: "weighted_kmeans" | "umap_hdbscan" = "weighted_kmeans",
): { configuration?: GenericAutomaticConfiguration; error?: string } {
  if (!clustering) return { configuration: { clustering: false, strategy: "model" } };
  if (discovery) return { configuration: { clustering: true, cluster_discovery: true, cluster_method: clusterMethod } };
  // 标注范围：全量=未命中样本用其他兜底值标注（必填）；仅策略命中=未命中样本不进入任务，无需兜底值
  const strategyHits = draft.annotationScope === "strategy_hits";
  const otherValues: Record<string, string | number> = {};
  if (!strategyHits) {
    for (const column of columns) {
      const result = typedAutomaticValue(column, draft.otherValues[column.machine_key] || "");
      if (result.error) return { error: result.error };
      otherValues[column.machine_key] = result.value!;
    }
  }
  const rules = [] as Array<Record<string, unknown>>;
  if (draft.strategy === "rule" || draft.strategy === "cluster_rule") {
    for (const rule of draft.rules) {
      const conditions = rule.conditions.map((condition) => {
        if (!condition.field || (!condition.value.trim() && !["is_null", "not_null"].includes(condition.operator))) return null;
        const result = typedRuleConditionValue(condition.field, condition.operator, condition.value, sourceColumns);
        return result.error ? result : { [condition.field]: { [condition.operator]: result.value } };
      });
      if (!conditions.length || conditions.some((condition) => condition === null)) return { error: "规则条件不完整" };
      const invalidCondition = conditions.find((condition) => condition && "error" in condition) as { error?: string } | undefined;
      if (invalidCondition?.error) return { error: invalidCondition.error };
      const values: Record<string, string | number> = {};
      for (const column of columns) {
        const raw = rule.values[column.machine_key] || "";
        if (!raw.trim()) continue;
        const result = typedAutomaticValue(column, raw);
        if (result.error) return { error: `规则 ${rule.id}：${result.error}` };
        values[column.machine_key] = result.value!;
      }
      if (!Object.keys(values).length) return { error: "每条规则至少需要一个命中标签值" };
      rules.push({
        id: rule.id,
        priority: Number.isInteger(rule.priority) ? rule.priority : 0,
        when: conditions.length === 1 ? conditions[0] : { [rule.join]: conditions },
        values,
        ...(rule.clusterIds.trim() ? { cluster_ids: rule.clusterIds.split(",").map((item) => item.trim()).filter(Boolean) } : {}),
      });
    }
  }
  const configuration: GenericAutomaticConfiguration = {
    clustering: true,
    strategy: draft.strategy,
    annotation_scope: strategyHits ? "strategy_hits" : "all",
    other_values: otherValues,
    ...(rules.length ? { rules } : {}),
  };
  if (!discovery && (draft.strategy === "cluster" || draft.strategy === "cluster_rule")) {
    if (!draft.selectedClusters.length) return { error: "至少选择一个簇" };
    const clusterLabels: Record<string, Record<string, string | number>> = {};
    for (const clusterId of draft.selectedClusters) {
      const labels: Record<string, string | number> = {};
      for (const column of columns) {
        const result = typedAutomaticValue(column, draft.clusterLabels[clusterId]?.[column.machine_key] || "");
        if (result.error) return { error: `簇 ${clusterId}：${result.error}` };
        labels[column.machine_key] = result.value!;
      }
      clusterLabels[clusterId] = labels;
    }
    configuration.selected_clusters = draft.selectedClusters;
    configuration.cluster_labels = clusterLabels;
  }
  return { configuration };
}

export default function DataAnnotationPage() {
  const { message } = AntApp.useApp();
  const { lang, t } = useI18n();
  const copy = t.dataAnnotation;
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const [projects, setProjects] = useState<ProjectOption[]>([]);
  const [projectId, setProjectId] = useState(searchParams.get("projectId") || "");
  const [datasetArtifactId, setDatasetArtifactId] = useState(searchParams.get("datasetId") || "");
  const [runs, setRuns] = useState<QualityRun[]>([]);
  // A-17 服务端分页：历史任务表 limit/offset 拉取，避免一次性载入全部 run
  const [runsPage, setRunsPage] = useState(1);
  const [runsPageSize, setRunsPageSize] = useState(20);
  const [runsTotal, setRunsTotal] = useState(0);
  const [genericTasks, setGenericTasks] = useState<AnnotationTask[]>([]);
  const [taskListTab, setTaskListTab] = useState<"all" | "active" | "legacy" | "quality">("all");
  const [annotationOperations, setAnnotationOperations] = useState<AnnotationOperation[]>([]);
  const [annotationOperationsCursor, setAnnotationOperationsCursor] = useState<string | null>(null);
  const [commentTaskId, setCommentTaskId] = useState<string | null>(null);
  const [executionView, setExecutionView] = useState<ExecutionViewState | null>(null);
  const [operationsLoading, setOperationsLoading] = useState(false);
  const [genericTaskLoading, setGenericTaskLoading] = useState(false);
  const [previewDrawer, setPreviewDrawer] = useState<PreviewDrawerState | null>(null);
  // A 批次十四：终态预览也要先拉一次（progress/samples 装载），此后停轮
  const [previewPollSettled, setPreviewPollSettled] = useState(false);
  const [assignmentTask, setAssignmentTask] = useState<AnnotationTask | null>(null);
  const [annotators, setAnnotators] = useState<AnnotatorSubject[]>([]);
  const [assignmentExisting, setAssignmentExisting] = useState<Assignment[]>([]);
  const [assignmentLoading, setAssignmentLoading] = useState(false);
  const [assignmentOverlapWarning, setAssignmentOverlapWarning] = useState<string | null>(null);
  const [revisionConflict, setRevisionConflict] = useState<RevisionConflictState | null>(null);
  const [datasets, setDatasets] = useState<DatasetOption[]>([]);
  const [genericVersions, setGenericVersions] = useState<DatasetVersionOption[]>([]);
  const [genericModelVersions, setGenericModelVersions] = useState<AnnotationModelVersion[]>([]);
  const [genericVersionId, setGenericVersionId] = useState("");
  const [genericTaskName, setGenericTaskName] = useState("");
  const [genericCompletionCriteria, setGenericCompletionCriteria] = useState("");
  const [genericDueAt, setGenericDueAt] = useState(() => new Date(Date.now() + 7 * 24 * 60 * 60 * 1000).toISOString().slice(0, 10));
  const [genericScopeMode, setGenericScopeMode] = useState<"all" | "filter">("all");
  const [genericScopeConditions, setGenericScopeConditions] = useState<Array<{ id: string; column: string; operator: string; value: string }>>([]);
  const [genericVisibleColumns, setGenericVisibleColumns] = useState<string[]>([]);
  const [genericTasksCursor, setGenericTasksCursor] = useState<string | null>(null);
  const [editConfigTask, setEditConfigTask] = useState<AnnotationTask | null>(null);
  const [editConfigDraft, setEditConfigDraft] = useState<{ name: string; instructions: string; completionCriteria: string; dueAt: string; visibleColumns: string[] }>({ name: "", instructions: "", completionCriteria: "", dueAt: "", visibleColumns: [] });
  const [editConfigSaving, setEditConfigSaving] = useState(false);
  const [genericManualSchema, setGenericManualSchema] = useState<{ id: string; columns: LabelColumnDraft[] } | null>(null);
  const [genericFieldDescriptions, setGenericFieldDescriptions] = useState<Record<string, string>>({});
  const [genericInstructions, setGenericInstructions] = useState("");
  const [genericModelVersionId, setGenericModelVersionId] = useState("");
  const [genericClustering, setGenericClustering] = useState(false);
  const [genericClusterMethod, setGenericClusterMethod] = useState<"weighted_kmeans" | "umap_hdbscan">("weighted_kmeans");
  // 密度聚类（UMAP+HDBSCAN）可选参数覆盖：留空用平台默认（2026-12-04 用户
  // 拍板：固定参数对不同粒度的数据不合理）。值为字符串，提交前转数字校验
  const [genericClusterParams, setGenericClusterParams] = useState<Record<string, string>>({});

  const buildClusterParams = (): { params?: Record<string, number>; error?: string } => {
    const params: Record<string, number> = {};
    for (const [key, raw] of Object.entries(genericClusterParams)) {
      const text = String(raw).trim();
      if (!text) continue;
      const numeric = Number(text);
      if (!Number.isFinite(numeric)) return { error: `密度聚类参数「${key}」必须是数字` };
      params[key] = numeric;
    }
    return { params: Object.keys(params).length ? params : undefined };
  };
  // 聚类特征来源：raw=原始数据列等权（默认，不依赖模型）；model=模型特征空间按模型重要性加权
  const [genericClusterSource, setGenericClusterSource] = useState<"raw" | "model">("raw");
  const [genericSourceUpdating, setGenericSourceUpdating] = useState(false);
  // 切换聚类特征来源：已有发现任务时只更新该任务的配置（不新建任务），
  // 更新后回到「生成聚类预览」，避免反复切换堆出多个孤儿任务（2026-12-04 用户反馈）
  const switchClusterSource = async (nextSource: "raw" | "model") => {
    setGenericClusterSource(nextSource);
    setGenericDiscoveryError(null);
    setGenericDiscoveryErrorCode(null);
    setGenericDiscoveryPreviewId(null);
    const task = genericDiscoveryTask;
    if (!task) return;
    const snapshot = task.task_snapshot || {};
    const visibleColumns = Array.isArray(snapshot.visible_columns) ? snapshot.visible_columns.map(String) : [];
    setGenericSourceUpdating(true);
    try {
      const clusterParamsBuilt = buildClusterParams();
      const updated = await updateGenericAnnotationTaskConfiguration(task.id, {
        task_revision: task.task_revision,
        name: task.name,
        visible_columns: visibleColumns,
        instructions: String(snapshot.instructions || ""),
        configuration: {
          clustering: true,
          cluster_discovery: true,
          cluster_method: genericClusterMethod,
          cluster_source: nextSource,
          ...(clusterParamsBuilt.params ? { cluster_params: clusterParamsBuilt.params } : {}),
        },
      });
      setGenericDiscoveryTask({ ...updated, preview: null });
      message.success("聚类特征来源已更新，点击「生成聚类预览」重新聚类");
    } catch (error) {
      message.error(formatApiError(error, "聚类特征来源更新失败，请重试"));
    } finally {
      setGenericSourceUpdating(false);
    }
  };
  const [genericSetupStep, setGenericSetupStep] = useState<1 | 2>(1);
  const [genericDiscoveryTask, setGenericDiscoveryTask] = useState<AnnotationTask | null>(null);
  const [genericDiscoveryPreviewId, setGenericDiscoveryPreviewId] = useState<string | null>(null);
  const [genericDiscoveryError, setGenericDiscoveryError] = useState<string | null>(null);
  const [genericDiscoveryErrorCode, setGenericDiscoveryErrorCode] = useState<string | null>(null);
  const [genericFinalPreviewId, setGenericFinalPreviewId] = useState<string | null>(null);
  const [genericFinalPreviewError, setGenericFinalPreviewError] = useState<string | null>(null);
  const [genericFinalStage, setGenericFinalStage] = useState(false);
  const [, setGenericFinalAttempt] = useState(0);
  const [genericFinalSamples, setGenericFinalSamples] = useState<Awaited<ReturnType<typeof listAnnotationPreviewSamples>> | null>(null);
  const [genericAutomaticDraft, setGenericAutomaticDraft] = useState<AutomaticStrategyDraft>(() => createAutomaticStrategyDraft([]));
  // 聚类预览后管理员可在向导第 2 步定义标签列；保存后优先于模型输出契约列参与策略配置
  const [genericAutoSchema, setGenericAutoSchema] = useState<{ id: string; columns: LabelColumnDraft[] } | null>(null);
  // 弱监督=否（模型原始输出）任务的标签列可选改名：机器键=契约键（模型输出按
  // 它写入，不可改），标签名称=验收生成数据版本的物理列名（2026-12-04 用户需求）
  const [genericLabelRenames, setGenericLabelRenames] = useState<Record<string, string>>({});
  const [genericSavedStrategies, setGenericSavedStrategies] = useState<SavedAnnotationStrategy[]>([]);
  const [genericStrategyName, setGenericStrategyName] = useState("");
  const [genericImportStrategyId, setGenericImportStrategyId] = useState("");
  const [genericStrategySaving, setGenericStrategySaving] = useState(false);
  const [automaticConfigTask, setAutomaticConfigTask] = useState<AnnotationTask | null>(null);
  const [automaticConfigSchema, setAutomaticConfigSchema] = useState<{ id: string; columns: LabelColumnDraft[] } | null>(null);
  const [automaticConfigDraft, setAutomaticConfigDraft] = useState<AutomaticStrategyDraft>(() => createAutomaticStrategyDraft([]));
  const [automaticConfigSaving, setAutomaticConfigSaving] = useState(false);
  const [genericCreating, setGenericCreating] = useState(false);
  const [runId, setRunId] = useState(searchParams.get("runId") || "");
  const [samples, setSamples] = useState<QualitySample[]>([]);
  const [selected, setSelected] = useState<QualitySampleDetail | null>(null);
  const [loadingProjects, setLoadingProjects] = useState(true);
  const [loadingRuns, setLoadingRuns] = useState(false);
  const [loadingDatasets, setLoadingDatasets] = useState(false);
  const [loadingSamples, setLoadingSamples] = useState(false);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [downloadingAnnotationExport, setDownloadingAnnotationExport] = useState(false);
  const [savingLabeledDataset, setSavingLabeledDataset] = useState(false);
  const [label, setLabel] = useState("");
  const [labelOptions, setLabelOptions] = useState<LabelOption[]>([]);
  const [editingLabelList, setEditingLabelList] = useState(false);
  const [newLabelText, setNewLabelText] = useState("");
  const [savingLabel, setSavingLabel] = useState(false);
  const [deletingRunId, setDeletingRunId] = useState("");
  const [labelMode, setLabelMode] = useState<QualityLabelMode>(searchParams.get("mode") === "manual" ? "manual" : "automatic");
  const [workspaceMode, setWorkspaceMode] = useState(Boolean(searchParams.get("runId")));
  const [genericSetupMode, setGenericSetupMode] = useState(() => (
    searchParams.get("view") === "setup"
  ));
  const activeContextRef = useRef({ projectId, runId });
  const detailRequestId = useRef(0);
  const runsRequestId = useRef(0);
  const skipUrlStateSyncRef = useRef(false);
  activeContextRef.current = { projectId, runId };

  const isCurrentContext = (expectedProjectId: string, expectedRunId: string) => (
    activeContextRef.current.projectId === expectedProjectId
    && activeContextRef.current.runId === expectedRunId
  );

  const selectedProject = useMemo(() => projects.find((item) => item.id === projectId), [projects, projectId]);
  const selectedGenericModelVersion = useMemo(
    () => genericModelVersions.find((item) => item.id === genericModelVersionId),
    [genericModelVersions, genericModelVersionId],
  );
  const selectedGenericOutputColumns = selectedGenericModelVersion?.output_contract?.columns || [];
  // 弱监督任务（§7.1 步骤 5）的标签列可由用户指定；未指定时沿用模型输出合同。
  const effectiveAutoColumns = genericAutoSchema?.columns || selectedGenericOutputColumns;
  const selectedRun = runs.find((item) => item.id === runId);
  const selectedRunLabelSchemaKey = [
    selectedRun?.id || "",
    selectedRun?.label_mode || "",
    selectedRun?.target_schema?.name || "",
    selectedRun?.target_schema?.dtype || "",
    ...(selectedRun?.target_schema?.classes || []),
  ].join("\u0000");
  const labelOptionsStyle = useMemo(() => {
    const longestLabelLength = labelOptions.reduce((length, [, text]) => Math.max(length, Array.from(text).length), 0);
    return { "--label-option-width": `calc(${Math.max(longestLabelLength, 4)}ch + 68px)` } as CSSProperties;
  }, [labelOptions]);
  const requestedView = searchParams.get("view");
  const requestedRunId = searchParams.get("runId");
  const isWorkspace = workspaceMode || requestedView === "workspace";
  const isTaskList = !isWorkspace && (
    requestedView === "tasks"
    || (!searchParams.get("datasetId") && !searchParams.get("runId") && !requestedView)
  );
  const isSetup = !isWorkspace && !isTaskList;
  const projectRole = selectedProject?.project_role || "";
  const canCreate = ["owner", "editor"].includes(projectRole);
  const canLabel = ["owner", "editor", "operator"].includes(projectRole);

  useEffect(() => {
    setLabelOptions(labelOptionsForRun(selectedRun));
    setEditingLabelList(false);
    setNewLabelText("");
  }, [selectedRunLabelSchemaKey]);

  useEffect(() => {
    setLabelMode(searchParams.get("mode") === "manual" ? "manual" : "automatic");
  }, [searchParams]);

  useEffect(() => {
    let active = true;
    apiClient.get("/projects")
      .then((response) => {
        if (!active) return;
        const items = (response.data.items || response.data || []) as ProjectOption[];
        setProjects(items);
        setProjectId((current) => items.some((item) => item.id === current) ? current : isTaskList ? "" : items[0]?.id || "");
      })
      .catch(() => { if (active) setProjects([]); })
      .finally(() => { if (active) setLoadingProjects(false); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (isSetup && !loadingProjects && !projectId && projects[0]) setProjectId(projects[0].id);
  }, [isSetup, loadingProjects, projectId, projects]);

  useEffect(() => {
    if (loadingProjects) {
      runsRequestId.current += 1;
      setRuns([]);
      return;
    }
    let active = true;
    const requestId = ++runsRequestId.current;
    setLoadingRuns(true);
    const taskListMode = isTaskList;
    const expectedProjectId = projectId;
    const runPageParams = { limit: runsPageSize, offset: (runsPage - 1) * runsPageSize };
    const loadRuns = taskListMode
      ? listQualityRuns(projectId || undefined, runPageParams)
      : projectId && projects.some((project) => project.id === projectId)
        ? listQualityRuns(projectId, runPageParams)
        : Promise.resolve({ items: [] as QualityRun[], total: 0 });
    loadRuns
      .then(({ items, total }) => {
        if (!active || runsRequestId.current !== requestId || (!taskListMode && activeContextRef.current.projectId !== expectedProjectId)) return;
        setRunsTotal(Number.isFinite(total) ? total : items.length);
        const uniqueItems = Array.from(new Map(items.map((item) => [item.id, item])).values())
          .sort((left, right) => String(right.created_at || "").localeCompare(String(left.created_at || "")));
        setRuns(uniqueItems);
        setRunId((current) => {
          if (uniqueItems.some((run) => run.id === current)) return current;
          return requestedRunId && uniqueItems.some((run) => run.id === requestedRunId) ? requestedRunId : "";
        });
        // 请求的 run 不在当前页：拉单条详情并入列表兜底选中（原全量加载下不存在此缺口）
        if (projectId && requestedRunId && !uniqueItems.some((run) => run.id === requestedRunId)) {
          getQualityRun(projectId, requestedRunId)
            .then((run) => {
              if (!active || runsRequestId.current !== requestId || !run?.id) return;
              setRuns((current) => [run, ...current.filter((item) => item.id !== run.id)]);
              setRunId(requestedRunId);
            })
            .catch(() => { /* 兜底失败维持原行为 */ });
        }
      })
      .catch((error) => {
        if (active && runsRequestId.current === requestId && (taskListMode || activeContextRef.current.projectId === expectedProjectId)) {
          message.error(formatApiError(error, "标注任务加载失败"));
        }
      })
      .finally(() => {
        if (active && runsRequestId.current === requestId && (taskListMode || activeContextRef.current.projectId === expectedProjectId)) {
          setLoadingRuns(false);
        }
      });
    return () => { active = false; };
  }, [isTaskList, loadingProjects, projects, projectId, message, requestedRunId, runsPage, runsPageSize]);

  useEffect(() => {
    if (!isTaskList) {
      // 保留 genericTasks：向导内的复用守卫（同版本+模型+范围的未完成发现任务
      // 原位复用，不新建）依赖这份列表；回到任务列表时本 effect 会重新拉取覆盖。
      setAnnotationOperations([]);
      setAnnotationOperationsCursor(null);
      return;
    }
    let active = true;
    setGenericTaskLoading(true);
    listAnnotationTasks(projectId || undefined)
      .then((result) => {
        if (!active) return;
        setGenericTasks(result.items || []);
        setGenericTasksCursor(result.next_cursor || null);
      })
      .catch((error) => { if (active) { setGenericTasks([]); setGenericTasksCursor(null); message.error(formatApiError(error, "通用任务加载失败")); } })
      .finally(() => { if (active) setGenericTaskLoading(false); });
    return () => { active = false; };
  }, [isTaskList, projectId]);

  const loadMoreGenericTasks = async () => {
    if (!genericTasksCursor || genericTaskLoading) return;
    setGenericTaskLoading(true);
    try {
      const result = await listAnnotationTasks(projectId || undefined, 50, genericTasksCursor);
      setGenericTasks((current) => {
        const seen = new Set(current.map((item) => item.id));
        return [...current, ...(result.items || []).filter((item) => !seen.has(item.id))];
      });
      setGenericTasksCursor(result.next_cursor || null);
    } catch (error) {
      message.error(formatApiError(error, "通用任务加载失败"));
    } finally {
      setGenericTaskLoading(false);
    }
  };

  useEffect(() => {
    if (!isTaskList || !projectId) {
      setAnnotationOperations([]);
      setAnnotationOperationsCursor(null);
      return;
    }
    let active = true;
    setOperationsLoading(true);
    listAnnotationOperations(projectId)
      .then((result) => { if (active) { setAnnotationOperations(result.items || []); setAnnotationOperationsCursor(result.next_cursor || null); } })
      .catch((error) => { if (active) { setAnnotationOperations([]); setAnnotationOperationsCursor(null); message.error(formatApiError(error, "通用操作加载失败")); } })
      .finally(() => { if (active) setOperationsLoading(false); });
    return () => { active = false; };
  }, [isTaskList, projectId, message]);

  // Publishing and execution now advance automatically once previews finish,
  // so keep the task list fresh while any task is still transitioning.
  const hasTransitioningTasks = isTaskList && genericTasks.some(
    (task) => ["previewing", "executing"].includes(task.status),
  );
  useAdaptivePolling(() => { void refreshGenericTaskData(); }, {
    enabled: hasTransitioningTasks,
    intervalMs: 2000,
    signature: genericTasks.map((task) => task.status).join(","),
  });

  // A 批次十四：三处 1s 预览轮询迁 useAdaptivePolling（签名含状态，终态由
  // enabled=false 停轮——原裸 setInterval 的 clearInterval 逻辑等价）
  const previewDrawerStatus = previewDrawer?.status ?? null;
  useAdaptivePolling(() => {
    const taskId = previewDrawer?.taskId;
    const previewId = previewDrawer?.previewId;
    if (!previewId || !taskId) return;
    (async () => {
      try {
        const preview = await getAnnotationPreview(taskId, previewId);
        const previewStatus = String(preview.status);
        const previewSummary = preview.summary || {};
        const taskStatus = previewStatus === "completed" || previewStatus === "ready"
          ? (previewSummary.configuration_complete === false || Number(previewSummary.needs_review_count || 0) > 0 ? "needs_review" : "preview_ready")
          : previewStatus === "failed" || previewStatus === "cancelled"
            ? previewStatus
            : "previewing";
        setGenericTasks((items) => items.map((item) => item.id === taskId && item.task_revision === preview.task_revision
          ? {
              ...item,
              status: ["draft", "previewing", "failed", "needs_review"].includes(item.status) ? taskStatus : item.status,
              preview: {
                ...preview,
                id: preview.id || previewId,
                operation_id: preview.operation_id || previewDrawer?.operationId || null,
              },
            }
          : item));
        setPreviewDrawer((current) => current ? {
          ...current,
          status: previewStatus,
          progress: preview.progress,
          summary: preview.summary || current.summary,
          strategySummary: preview.strategy_summary || current.strategySummary,
          errorMessage: preview.error_code || preview.error?.message || null,
        } : current);
        const terminal = ["completed", "ready", "failed", "cancelled"].includes(previewStatus);
        if (terminal) setPreviewPollSettled(true);
        if (terminal && previewStatus !== "failed" && previewStatus !== "cancelled") {
          const page = await listAnnotationPreviewSamples(taskId, previewId, 50);
          setPreviewDrawer((current) => current ? {
            ...current,
            samples: page.items.map((item) => ({ sample_id: item.sample_id, row_index: item.row_index, values: item.values })),
            sampleCursor: page.next_cursor,
            sampleTotal: page.total,
          } : current);
        }
      } catch (error) {
        setPreviewDrawer((current) => current ? { ...current, errorMessage: formatApiError(error, "预览状态加载失败") } : current);
      }
    })();
  }, {
    // A 批次十四：终态预览也要先拉一次（progress/samples 装载）再停；
    // settled 在轮询见到终态时置位，是唯一停止条件
    enabled: Boolean(previewDrawer?.previewId) && !previewPollSettled,
    intervalMs: 1000,
    signature: String(previewDrawerStatus ?? ""),
  });

  // A 批次十四：发现预览轮询迁 useAdaptivePolling
  useAdaptivePolling(() => {
    const taskId = genericDiscoveryTask?.id;
    const previewId = genericDiscoveryPreviewId;
    if (!taskId || !previewId) return;
    (async () => {
      try {
        const preview = await getAnnotationPreview(taskId, previewId);
        setGenericDiscoveryTask((current) => current ? { ...current, preview: { ...preview, id: previewId } } : current);
        const previewStatus = String(preview.status);
        if (["failed", "cancelled"].includes(previewStatus)) {
          setGenericDiscoveryErrorCode(String(preview.error?.code || preview.error_code || previewStatus));
          setGenericDiscoveryError(preview.error?.message || preview.error_code || copy.clusterPreviewFailed);
        }
      } catch (error) {
        setGenericDiscoveryError(formatApiError(error, copy.clusterPreviewFailed));
      }
    })();
  }, {
    // 只有终态才停轮：queued/running 也是有效状态，提前停轮会让向导永远卡在「生成中」
    enabled: Boolean(genericDiscoveryPreviewId) && Boolean(genericDiscoveryTask) && !genericFinalStage
      && !["completed", "ready", "failed", "cancelled"].includes(String(genericDiscoveryTask?.preview?.status)),
    intervalMs: 1000,
    signature: String(genericDiscoveryTask?.preview?.status ?? ""),
  });

  // A 批次十四：最终预览轮询迁 useAdaptivePolling
  useAdaptivePolling(() => {
    const taskId = genericDiscoveryTask?.id;
    const previewId = genericFinalPreviewId;
    if (!taskId || !previewId) return;
    (async () => {
      try {
        const preview = await getAnnotationPreview(taskId, previewId);
        setGenericDiscoveryTask((current) => current && current.task_revision === preview.task_revision
          ? { ...current, preview: { ...preview, id: previewId } } : current);
        const previewStatus = String(preview.status);
        if (["completed", "ready"].includes(previewStatus)) {
          const page = await listAnnotationPreviewSamples(taskId, previewId, 50);
          setGenericFinalSamples(page);
          setGenericFinalPreviewError(null);
        } else if (["failed", "cancelled"].includes(previewStatus)) {
          setGenericFinalPreviewError(preview.error_code || preview.error?.message || "最终预览生成失败");
        }
      } catch (error) {
        setGenericFinalPreviewError(formatApiError(error, "最终预览状态加载失败"));
      }
    })();
  }, {
    enabled: Boolean(genericFinalStage) && Boolean(genericFinalPreviewId) && Boolean(genericDiscoveryTask)
      && !genericFinalSamples,
    intervalMs: 1000,
    signature: String(genericDiscoveryTask?.preview?.status ?? ""),
  });

  const openTaskPreview = async (task: AnnotationTask) => {
    const configHash = String(task.task_snapshot?.config_hash || "sha256:task");
    try {
      const existing = task.preview && task.preview.task_revision === task.task_revision
        && !["failed", "cancelled"].includes(task.preview.status)
        ? task.preview
        : null;
      const preview = existing
        ? { preview_id: existing.id, operation_id: existing.operation_id || undefined, task_revision: existing.task_revision, status: existing.status, dispatch_id: null }
        : await createAnnotationPreview(task.id, task.task_revision, configHash);
      setPreviewDrawer({
        snapshot: task.task_snapshot,
        taskId: task.id,
        previewId: preview.preview_id,
        operationId: preview.operation_id,
        taskRevision: preview.task_revision,
        status: preview.status,
        progress: 0,
        summary: { status: preview.status, dispatch_id: preview.dispatch_id || null, task_revision: preview.task_revision },
        samples: [],
        sampleCursor: null,
      });
      setPreviewPollSettled(false);
    } catch (error) {
      if (isRevisionConflict(error)) setRevisionConflict(revisionConflictFromError(error, task));
      else message.error(formatApiError(error, "任务预览失败"));
    }
  };

  const openAssignmentDialog = async (task: AnnotationTask) => {
    setAssignmentTask(task);
    setAssignmentOverlapWarning(null);
    setAssignmentLoading(true);
    try {
      const [subjects, existingAssignments] = await Promise.all([
        listAnnotatorSubjects("", task.project_id || projectId),
        listTaskAssignments(task.id),
      ]);
      setAnnotators(subjects.filter((item) => item.status === "active"));
      setAssignmentExisting(Array.isArray(existingAssignments) ? existingAssignments : []);
    } catch (error) {
      message.error(formatApiError(error, "标注员加载失败"));
      setAnnotators([]);
      setAssignmentExisting([]);
    } finally {
      setAssignmentLoading(false);
    }
  };

  const sampleScopeForTask = (task: AnnotationTask): SampleScope => {
    const scope = task.sample_scope || {};
    if (scope.kind === "all" || scope.kind === "filter") {
      return { kind: "frozen_task_scope" };
    }
    const sampleIds = Array.isArray(scope.sample_ids) ? scope.sample_ids.map(String) : [];
    return { kind: "ids", sample_ids: sampleIds };
  };

  const submitAssignment = async (payload: { annotator_ids: string[]; sample_scope: SampleScope; due_at?: string }) => {
    if (!assignmentTask) return;
    setAssignmentLoading(true);
    try {
      const result = await createAssignments(assignmentTask.id, payload);
      setAssignmentOverlapWarning(result.overlap_warning || null);
      if (!result.overlap_warning) {
        message.success("指派已提交");
        setAssignmentTask(null);
      }
    } catch (error) {
      if (isRevisionConflict(error)) setRevisionConflict(revisionConflictFromError(error, assignmentTask));
      else message.error(formatApiError(error, "指派失败"));
    } finally {
      setAssignmentLoading(false);
    }
  };

  const clusterOptionsForTask = (task: AnnotationTask): ClusterOption[] => {
    const rawClusters = task.preview?.summary?.clusters;
    return Array.isArray(rawClusters) ? rawClusters.flatMap((cluster) => {
      if (!cluster || typeof cluster !== "object") return [];
      const item = cluster as Record<string, unknown>;
      const clusterId = item.cluster_id;
      const sampleCount = Number(item.sample_count);
      return clusterId !== undefined && Number.isFinite(sampleCount)
        ? [{ clusterId: String(clusterId), sampleCount }]
        : [];
    }) : [];
  };

  const clusterEvaluationForTask = (task: AnnotationTask): ClusterEvaluation | null => {
    const raw = task.preview?.summary?.cluster_evaluation;
    return raw && typeof raw === "object" ? raw as ClusterEvaluation : null;
  };

  const openAutomaticConfiguration = (task: AnnotationTask) => {
    const columns = outputColumnsFromSnapshot(task);
    // Weak-supervision tasks may still carry the discovery placeholder
    // schema (labels are defined after clustering); the drawer collects it.
    if (!columns.length && frozenLabelColumnCount(task) === 0) {
      message.error("任务没有可配置的冻结标签合同");
      return;
    }
    setAutomaticConfigSchema(null);
    setAutomaticConfigTask(task);
    setAutomaticConfigDraft(strategyDraftFromTask(task, columns));
  };

  const saveAutomaticConfigSchema = async (columns: LabelColumnDraft[]) => {
    if (!projectId || !automaticConfigTask) { message.error(lang === "zh" ? "请先选择项目" : "Select a project first"); return; }
    try {
      const schema = await createLabelSchema(projectId, `${automaticConfigTask.name}-labels`, columns, "annotation");
      setAutomaticConfigSchema({ id: schema.id, columns });
      message.success(lang === "zh" ? "自定义标签 schema 已保存" : "Custom label schema saved");
    } catch (error) {
      message.error(formatApiError(error, lang === "zh" ? "标签 schema 保存失败" : "Failed to save the label schema"));
    }
  };

  const saveAutomaticConfiguration = async () => {
    if (!automaticConfigTask || automaticConfigSaving) return;
    const hasFrozenLabels = frozenLabelColumnCount(automaticConfigTask) > 0;
    if (!hasFrozenLabels && !automaticConfigSchema) {
      message.error(lang === "zh" ? "请先保存标签 schema（聚类后定义标签列）" : "Save the label schema first (labels are defined after clustering)");
      return;
    }
    const columns = hasFrozenLabels ? outputColumnsFromSnapshot(automaticConfigTask) : automaticConfigSchema!.columns;
    const configuration = automaticConfigurationFromDraft(
      automaticConfigDraft,
      columns,
      sourceColumnsFromSnapshot(automaticConfigTask),
      true,
      false,
    );
    if (configuration.error || !configuration.configuration) {
      message.error(configuration.error || "自动标注策略配置无效");
      return;
    }
    const snapshot = automaticConfigTask.task_snapshot || {};
    const visibleColumns = Array.isArray(snapshot.visible_columns) ? snapshot.visible_columns.map(String) : [];
    setAutomaticConfigSaving(true);
    try {
      const updated = await updateGenericAnnotationTaskConfiguration(automaticConfigTask.id, {
        task_revision: automaticConfigTask.task_revision,
        ...(!hasFrozenLabels && automaticConfigSchema ? { label_schema_id: automaticConfigSchema.id } : {}),
        visible_columns: visibleColumns,
        instructions: String(snapshot.instructions || ""),
        configuration: configuration.configuration,
      });
      setGenericTasks((items) => items.map((item) => item.id === updated.id ? { ...item, ...updated } : item));
      setAutomaticConfigTask(null);
      message.success("自动标注策略已保存，请重新生成预览");
    } catch (error) {
      if (isRevisionConflict(error)) setRevisionConflict(revisionConflictFromError(error, automaticConfigTask));
      else message.error(formatApiError(error, "自动标注策略保存失败"));
    } finally {
      setAutomaticConfigSaving(false);
    }
  };

  const refreshGenericTaskData = async () => {
    if (!isTaskList) return;
    try {
      const tasks = await listAnnotationTasks(projectId || undefined);
      const operationsResult = projectId ? await listAnnotationOperations(projectId) : null;
      setGenericTasks(tasks.items || []);
      setGenericTasksCursor(tasks.next_cursor || null);
      setAnnotationOperations(operationsResult?.items || []);
      setAnnotationOperationsCursor(operationsResult?.next_cursor || null);
    } catch (error) {
      message.error(formatApiError(error, "通用任务刷新失败"));
    }
  };

  const loadMoreAnnotationOperations = async () => {
    if (!projectId || !annotationOperationsCursor || operationsLoading) return;
    setOperationsLoading(true);
    try {
      const page = await listAnnotationOperations(projectId, 50, annotationOperationsCursor);
      setAnnotationOperations((items) => [...items, ...(page.items || [])]);
      setAnnotationOperationsCursor(page.next_cursor || null);
    } catch (error) {
      message.error(formatApiError(error, "更多通用操作加载失败"));
    } finally {
      setOperationsLoading(false);
    }
  };

  const loadExecutionView = async (operation: AnnotationOperation, statsKind: ExecutionStatsKind = "sample", append = false) => {
    const current = executionView?.operation.id === operation.id ? executionView : null;
    setExecutionView((value) => value && value.operation.id === operation.id ? { ...value, loading: true, error: null } : {
      operation, results: [], resultsCursor: null, statsKind, stats: [], statsCursor: null, loading: true, error: null,
    });
    try {
      const resultCursor = append ? current?.resultsCursor || undefined : undefined;
      const statsCursor = append && current?.statsKind === statsKind ? current.statsCursor || undefined : undefined;
      const [results, stats] = await Promise.all([
        append && !current?.resultsCursor ? null : listAnnotationExecutionResults(operation.task_id, operation.id, 50, resultCursor),
        append && current?.statsKind === statsKind && !current.statsCursor ? null : listAnnotationExecutionStats(operation.task_id, operation.id, statsKind, 50, statsCursor),
      ]);
      setExecutionView((value) => value && value.operation.id === operation.id ? {
        ...value,
        statsKind,
        results: results ? (append ? [...value.results, ...results.items] : results.items) : value.results,
        resultsCursor: results ? results.next_cursor : value.resultsCursor,
        stats: stats ? (append && value.statsKind === statsKind ? [...value.stats, ...stats.items] : stats.items) : value.stats,
        statsCursor: stats ? stats.next_cursor : value.statsCursor,
        loading: false,
        error: null,
      } : value);
    } catch (error) {
      const rendered = formatApiError(error, "执行结果加载失败");
      setExecutionView((value) => value && value.operation.id === operation.id ? { ...value, loading: false, error: rendered } : value);
      message.error(rendered);
    }
  };

  const transitionGenericTask = async (
    task: AnnotationTask,
    action: "pause" | "resume" | "cancel" | "return" | "accept" | "complete" | "archive" | "restore" | "reopen",
  ) => {
    try {
      await transitionAnnotationTask(task.id, task.task_revision, action);
      await refreshGenericTaskData();
    } catch (error) {
      if (isRevisionConflict(error)) setRevisionConflict(revisionConflictFromError(error, task));
      else message.error(formatApiError(error, "任务状态更新失败"));
    }
  };

  const openEditConfiguration = (task: AnnotationTask) => {
    setEditConfigTask(task);
    setEditConfigDraft({
      name: task.name || "",
      instructions: String(task.task_snapshot?.instructions || ""),
      completionCriteria: String(task.completion_criteria ?? task.task_snapshot?.completion_criteria ?? ""),
      dueAt: task.due_at ? String(task.due_at).slice(0, 10) : "",
      visibleColumns: Array.isArray(task.task_snapshot?.visible_columns) ? task.task_snapshot.visible_columns.map(String) : [],
    });
  };

  const saveEditConfiguration = async () => {
    if (!editConfigTask || editConfigSaving) return;
    if (!editConfigDraft.name.trim()) {
      message.error(copy.nameRequired);
      return;
    }
    if (!editConfigDraft.visibleColumns.length) {
      message.error(lang === "zh" ? "请至少选择一个可见字段" : "Select at least one visible field");
      return;
    }
    setEditConfigSaving(true);
    try {
      const updated = await updateGenericAnnotationTaskConfiguration(editConfigTask.id, {
        task_revision: editConfigTask.task_revision,
        name: editConfigDraft.name.trim(),
        visible_columns: editConfigDraft.visibleColumns,
        instructions: editConfigDraft.instructions,
        completion_criteria: editConfigDraft.completionCriteria,
        due_at: editConfigDraft.dueAt ? new Date(`${editConfigDraft.dueAt}T23:59:59`).toISOString() : null,
        configuration: (editConfigTask.task_snapshot?.configuration as Record<string, unknown>) || {},
      });
      setGenericTasks((items) => items.map((item) => item.id === updated.id ? { ...item, ...updated } : item));
      message.success(copy.configurationSaved);
      setEditConfigTask(null);
    } catch (error) {
      if (isRevisionConflict(error)) setRevisionConflict(revisionConflictFromError(error, editConfigTask));
      else message.error(formatApiError(error, lang === "zh" ? "任务配置保存失败" : "Unable to save task configuration"));
    } finally {
      setEditConfigSaving(false);
    }
  };

  const retryTaskPreview = async (task: AnnotationTask) => {
    await openTaskPreview(task);
  };

  const loadMorePreviewSamples = async () => {
    if (!previewDrawer?.previewId || !previewDrawer.sampleCursor || previewDrawer.loading) return;
    const previewId = previewDrawer.previewId;
    setPreviewDrawer((current) => current ? { ...current, loading: true } : current);
    try {
      const page = await listAnnotationPreviewSamples(previewDrawer.taskId, previewDrawer.previewId, 50, previewDrawer.sampleCursor);
      setPreviewDrawer((current) => current?.previewId === previewId ? {
        ...current,
        samples: [...current.samples, ...page.items.map((item) => ({ sample_id: item.sample_id, row_index: item.row_index, values: item.values }))],
        sampleCursor: page.next_cursor,
        sampleTotal: page.total,
      } : current);
    } catch (error) {
      message.error(formatApiError(error, "预览样本加载失败"));
    } finally {
      setPreviewDrawer((current) => current?.previewId === previewId ? { ...current, loading: false } : current);
    }
  };

  useEffect(() => {
    if (!isSetup || loadingProjects || !projectId) {
      setDatasets([]);
      return;
    }
    let active = true;
    setLoadingDatasets(true);
    listDatasets(projectId)
      .then((items) => {
        if (!active) return;
        const compatible = (items as DatasetOption[]).filter((item) => {
          const format = String(item.format || item.name?.split(".").pop() || "").toLowerCase();
          return ["csv", "xls", "xlsx"].includes(format);
        });
        setDatasets(compatible);
      })
      .catch((error) => {
        if (active) message.error(formatApiError(error, "数据管理文件加载失败"));
      })
      .finally(() => { if (active) setLoadingDatasets(false); });
    return () => { active = false; };
  }, [isSetup, requestedView, loadingProjects, projectId, message]);

  useEffect(() => {
    setGenericVersions([]);
    setGenericVersionId("");
    if (!isSetup || !genericSetupMode || loadingProjects || !projectId) {
      return;
    }
    let active = true;
    listDatasetVersions(projectId)
      .then((items) => { if (active) setGenericVersions(items); })
      .catch((error) => { if (active) message.error(formatApiError(error, "数据版本加载失败")); });
    return () => { active = false; };
  }, [isSetup, genericSetupMode, loadingProjects, projectId, message]);

  useEffect(() => {
    const version = genericVersions.find((item) => item.id === genericVersionId);
    setGenericVisibleColumns(version ? version.columns.map((column) => column.name) : []);
    setGenericScopeMode("all");
    setGenericScopeConditions([]);
  }, [genericVersionId, genericVersions]);

  useEffect(() => {
    setGenericModelVersions([]);
    setGenericModelVersionId("");
    if (!isSetup || !genericSetupMode || labelMode !== "automatic" || loadingProjects || !projectId) {
      return;
    }
    let active = true;
    listAnnotationModelVersions(projectId)
      .then((items) => { if (active) setGenericModelVersions(items); })
      .catch((error) => { if (active) message.error(formatApiError(error, "可用模型版本加载失败")); });
    return () => { active = false; };
  }, [isSetup, genericSetupMode, labelMode, loadingProjects, projectId, message]);

  useEffect(() => {
    setGenericAutomaticDraft(createAutomaticStrategyDraft(effectiveAutoColumns));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedGenericModelVersion?.id, genericAutoSchema?.id]);

  // 进入向导第 2 步（聚类流程）时加载项目已保存的标注策略供导入
  useEffect(() => {
    if (!genericSetupMode || labelMode !== "automatic" || !genericClustering || !projectId) return;
    let active = true;
    listSavedStrategies(projectId)
      .then((items) => { if (active) setGenericSavedStrategies(items); })
      .catch(() => { if (active) setGenericSavedStrategies([]); });
    return () => { active = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [genericSetupMode, labelMode, genericClustering, projectId]);

  useEffect(() => {
    if (skipUrlStateSyncRef.current) {
      skipUrlStateSyncRef.current = false;
      return;
    }
    if (requestedView === "tasks") {
      if (workspaceMode) setWorkspaceMode(false);
      if (runId) setRunId("");
      if (datasetArtifactId) setDatasetArtifactId("");
      setSelected(null);
      setLabel("");
      setSearchParams((current) => {
        current.delete("type");
        current.set("view", "tasks");
        current.delete("runId");
        current.delete("sampleId");
        current.delete("datasetId");
        current.delete("mode");
        return current;
      }, { replace: true });
      return;
    }
    setSearchParams((current) => {
      if (projectId) current.set("projectId", projectId); else current.delete("projectId");
      if (datasetArtifactId) current.set("datasetId", datasetArtifactId); else current.delete("datasetId");
      if (runId) current.set("runId", runId); else current.delete("runId");
      return current;
    }, { replace: true });
  }, [projectId, datasetArtifactId, runId, requestedView, workspaceMode, setSearchParams]);

  useEffect(() => {
    detailRequestId.current += 1;
    if (!projectId || !runId) { setSamples([]); setSelected(null); setLoadingDetail(false); return; }
    let active = true;
    setLoadingSamples(true);
    setSelected(null);
    listQualitySamples(projectId, runId)
      .then((items) => { if (active) setSamples(items); })
      .catch((error) => { if (active) message.error(formatApiError(error, "样本队列加载失败")); })
      .finally(() => { if (active) setLoadingSamples(false); });
    return () => { active = false; };
  }, [projectId, runId, selectedRun?.status, message]);

  const selectSample = async (sample: QualitySample) => {
    if (!projectId || !runId) return;
    const expectedProjectId = projectId;
    const expectedRunId = runId;
    const requestId = ++detailRequestId.current;
    setLoadingDetail(true);
    try {
      const detail = await getQualitySample(projectId, runId, sample.id);
      if (detailRequestId.current !== requestId || !isCurrentContext(expectedProjectId, expectedRunId)) return;
      setSelected(detail);
      setLabel(detail.current_label || "");
    } catch (error) {
      if (detailRequestId.current === requestId && isCurrentContext(expectedProjectId, expectedRunId)) {
        message.error(formatApiError(error, "样本详情加载失败"));
      }
    } finally {
      if (detailRequestId.current === requestId && isCurrentContext(expectedProjectId, expectedRunId)) {
        setLoadingDetail(false);
      }
    }
  };

  useEffect(() => {
    const requestedSampleId = searchParams.get("sampleId");
    if (!requestedSampleId || selected?.id === requestedSampleId) return;
    const requestedSample = samples.find((sample) => sample.id === requestedSampleId);
    if (requestedSample) void selectSample(requestedSample);
  }, [samples, selected?.id, searchParams]);

  const openSetup = (nextMode: QualityLabelMode = "automatic") => {
    setWorkspaceMode(false);
    setGenericSetupMode(true);
    setRunId("");
    setLabelMode(nextMode);
    setGenericVersionId("");
    setGenericManualSchema(null);
    setGenericFieldDescriptions({});
    setGenericInstructions("");
    setGenericModelVersionId("");
    setGenericClustering(false);
    setGenericClusterMethod("weighted_kmeans");
    setGenericClusterParams({});
    resetGenericScopeDraft();
    setGenericAutomaticDraft(createAutomaticStrategyDraft([]));
    setGenericAutoSchema(null);
    setGenericLabelRenames({});
    setGenericSavedStrategies([]);
    setGenericStrategyName("");
    setGenericImportStrategyId("");
    setGenericDiscoveryTask(null);
    setGenericDiscoveryPreviewId(null);
    setGenericDiscoveryError(null);
    setGenericFinalPreviewId(null);
    setGenericFinalPreviewError(null);
    setGenericFinalStage(false);
    setGenericFinalSamples(null);
    setGenericSetupStep(1);
    // push 而非 replace：向导是列表之上的一次前进，浏览器返回必须回到
    // 「数据标注任务列表」；此前 replace 吃掉列表历史项，返回直接跳到
    // 进入数据标注前的页面（用户实测：数据管理 → 数据标注 → 新建任务 →
    // 浏览器返回落回数据管理，2026-12-28 报障）。
    setSearchParams((current) => {
      current.delete("type");
      current.set("view", "setup");
      current.set("mode", nextMode);
      current.delete("runId");
      return current;
    }, { replace: false });
  };

  const buildGenericSampleScope = (): { kind: "all" | "filter"; filters?: Record<string, unknown> } => {
    if (genericScopeMode !== "filter") return { kind: "all" };
    const version = genericVersions.find((item) => item.id === genericVersionId);
    const numericColumns = new Set((version?.columns || []).filter((column) => ["int", "float", "int64", "float64", "number"].includes(String(column.dtype).toLowerCase())).map((column) => column.name));
    // Every condition row must survive into the frozen scope; a column-keyed
    // map silently dropped same-column conditions (e.g. ranges) and leaked the
    // samples the user meant to exclude into the task.
    const conditions: Array<Record<string, Record<string, unknown>>> = [];
    for (const condition of genericScopeConditions) {
      const column = condition.column.trim();
      if (!column) continue;
      if (condition.operator === "is_null" || condition.operator === "not_null") {
        conditions.push({ [column]: { [condition.operator]: true } });
        continue;
      }
      if (!condition.value.trim()) continue;
      const raw = condition.value.trim();
      const numeric = Number(raw);
      conditions.push({ [column]: { [condition.operator]: numericColumns.has(column) && Number.isFinite(numeric) ? numeric : raw } });
    }
    return conditions.length ? { kind: "filter", filters: { all: conditions } } : { kind: "all" };
  };

  const resetGenericScopeDraft = () => {
    setGenericScopeMode("all");
    setGenericScopeConditions([]);
  };

  const notifyAutoRenamedTask = (task: AnnotationTask, requestedName: string) => {
    if (task.name && requestedName && task.name !== requestedName) {
      message.info(lang === "zh" ? `任务名称与现有任务重复，已自动改为「${task.name}」` : `Task name already existed; renamed to "${task.name}"`);
      // 同步向导与冻结契约摘要中展示的任务名称（蓝框）
      setGenericTaskName(task.name);
    }
  };

  const createGenericTaskFromSetup = async () => {
    if (!projectId || !genericVersionId) return;
    const version = genericVersions.find((item) => item.id === genericVersionId && item.project_id === projectId);
    if (!version || genericCreating) return;
    if (!genericTaskName.trim()) {
      message.error(copy.nameRequired);
      return;
    }
    if (labelMode === "manual" && !genericManualSchema) {
      message.error(lang === "zh" ? "请先保存标签列定义" : "Save the label column definition first");
      return;
    }
    if (labelMode === "automatic" && !selectedGenericModelVersion) {
      message.error("自动任务需要选择已启用模型版本");
      return;
    }
    if (labelMode === "automatic" && (!effectiveAutoColumns.length)) {
      message.error("自动任务需要可用的标签列");
      return;
    }
    const sampleScope = buildGenericSampleScope();
    if (sampleScope.kind === "all" && genericScopeMode === "filter") {
      message.error(lang === "zh" ? "请至少配置一条有效的样本筛选条件" : "Configure at least one valid sample filter condition");
      return;
    }
    if (!genericVisibleColumns.length) {
      message.error(lang === "zh" ? "请至少选择一个可见字段" : "Select at least one visible field");
      return;
    }
    const automaticConfiguration = labelMode === "automatic"
      ? automaticConfigurationFromDraft(
        genericAutomaticDraft,
        effectiveAutoColumns,
        version.columns.map((column) => ({ name: column.name, dtype: column.dtype })),
        genericClustering,
        genericClustering && genericAutomaticDraft.strategy !== "rule",
        genericClusterMethod,
      )
      : null;
    if (automaticConfiguration?.error) {
      message.error(automaticConfiguration.error);
      return;
    }
    setGenericCreating(true);
    try {
      // 弱监督=否且保存过标签名称时绑定用户 schema（机器键=契约键，仅改名）；
      // 未保存则沿用后端按契约自动建的 schema（默认列名）
      const schema = labelMode === "manual"
        ? { id: genericManualSchema!.id }
        : (labelMode === "automatic" && !genericClustering && genericAutoSchema ? { id: genericAutoSchema.id } : null);
      const task = await createGenericAnnotationTask({
        project_id: projectId,
        dataset_version_id: genericVersionId,
        ...(schema ? { label_schema_id: schema.id } : {}),
        ...(selectedGenericModelVersion && labelMode === "automatic" ? { model_version_id: selectedGenericModelVersion.id } : {}),
        name: genericTaskName.trim(),
        mode: labelMode,
        sample_scope: sampleScope,
        visible_columns: genericVisibleColumns,
        instructions: genericInstructions,
        completion_criteria: genericCompletionCriteria,
        due_at: genericDueAt ? new Date(`${genericDueAt}T23:59:59`).toISOString() : null,
        configuration: automaticConfiguration?.configuration || {},
        field_descriptions: genericFieldDescriptions,
      }, createUuid());
      notifyAutoRenamedTask(task, genericTaskName.trim());
      setGenericTasks((items) => [task, ...items.filter((item) => item.id !== task.id)]);
      resetGenericScopeDraft();
      if (labelMode === "automatic") {
        await startFinalPreview(task);
      } else {
        // Manual tasks publish automatically once their preview completes, so
        // kick off the preview right away instead of returning to a draft.
        const configHash = task.task_snapshot?.config_hash;
        if (typeof configHash === "string" && configHash) {
          try {
            await createAnnotationPreview(task.id, task.task_revision, configHash);
            message.success(lang === "zh" ? "任务已创建，预览完成后将自动发布" : "Task created; it publishes automatically once the preview completes");
          } catch (error) {
            message.error(formatApiError(error, "任务预览失败"));
          }
        } else {
          message.success("通用标注任务已创建");
        }
        returnToTaskList();
      }
    } catch (error) {
      message.error(formatApiError(error, "通用标注任务创建失败"));
    } finally {
      setGenericCreating(false);
    }
  };

  const startGenericDiscovery = async () => {
    if (!projectId || !genericVersionId || genericCreating || genericDiscoveryTask) return;
    const version = genericVersions.find((item) => item.id === genericVersionId && item.project_id === projectId);
    if (!version) return;
    if (!genericTaskName.trim()) {
      message.error(copy.nameRequired);
      return;
    }
    // 模型特征空间聚类需要模型；原始数据列聚类模型完全不参与，无模型也可
    // （2026-12-07 用户需求：模型与标签合同移入第二步按用途条件出现）
    if (genericClusterSource === "model" && !selectedGenericModelVersion) {
      message.error("模型特征空间聚类需要选择已启用模型版本");
      return;
    }
    if (!genericVisibleColumns.length) {
      message.error(lang === "zh" ? "请至少选择一个可见字段" : "Select at least one visible field");
      return;
    }
    const sampleScope = buildGenericSampleScope();
    if (sampleScope.kind === "all" && genericScopeMode === "filter") {
      message.error(lang === "zh" ? "请至少配置一条有效的样本筛选条件" : "Configure at least one valid sample filter condition");
      return;
    }
    setGenericCreating(true);
    setGenericDiscoveryError(null);
    try {
      // 一次「新建」意图只落一个任务（2026-12-04 用户反馈）：同项目+同数据版本+
      // 同模型版本（冻结契约不可改）+同冻结范围（配置更新端点不收范围）的未完成
      // 簇发现任务（draft/pending/failed）原位复用——把当前表单配置更新上去，
      // 在同一任务上生成预览；只有真正的新意图（不同数据/模型/范围）才新建任务。
      const reusable = genericTasks.find((item) =>
        item.project_id === projectId
        && item.dataset_version_id === genericVersionId
        && item.mode === "automatic"
        && ["draft", "pending", "failed"].includes(String(item.status))
        && item.task_snapshot?.configuration?.cluster_discovery === true
        && (selectedGenericModelVersion
          ? item.task_snapshot?.configuration?.model_version_id === selectedGenericModelVersion.id
          : !item.task_snapshot?.configuration?.model_version_id)
        && JSON.stringify(item.sample_scope || {}) === JSON.stringify(sampleScope)
      );
      let task: AnnotationTask;
      const clusterParamsBuilt = buildClusterParams();
      if (clusterParamsBuilt.error) {
        setGenericCreating(false);
        message.error(clusterParamsBuilt.error);
        return;
      }
      const clusterConfiguration = {
        clustering: true,
        cluster_discovery: true,
        cluster_method: genericClusterMethod,
        cluster_source: genericClusterSource,
        ...(clusterParamsBuilt.params ? { cluster_params: clusterParamsBuilt.params } : {}),
      };
      // 模型仅在实际用到时随任务冻结（弱监督=是+模型特征空间）；原始数据列
      // 聚类不带模型——快照无 model_version_id，预览走纯原始数据分支
      const modelVersionPayload = selectedGenericModelVersion && genericClusterSource === "model"
        ? { model_version_id: selectedGenericModelVersion.id }
        : {};
      if (reusable) {
        const updated = await updateGenericAnnotationTaskConfiguration(reusable.id, {
          task_revision: reusable.task_revision,
          name: genericTaskName.trim(),
          visible_columns: genericVisibleColumns,
          instructions: genericInstructions,
          completion_criteria: genericCompletionCriteria,
          due_at: genericDueAt ? new Date(`${genericDueAt}T23:59:59`).toISOString() : null,
          configuration: clusterConfiguration,
        });
        task = updated;
        if (updated.name && updated.name !== genericTaskName.trim()) {
          setGenericTaskName(updated.name);
          message.info(lang === "zh" ? `任务名称与现有任务重复，已自动改为「${updated.name}」` : `Task name already existed; renamed to "${updated.name}"`);
        }
        message.info(lang === "zh" ? `已复用未完成任务「${task.name}」，配置已更新并在其上重新生成聚类预览` : `Reused unfinished task "${task.name}"; configuration updated and clustering preview regenerated`);
      } else {
        task = await createGenericAnnotationTask({
          project_id: projectId,
          dataset_version_id: genericVersionId,
          ...modelVersionPayload,
          name: genericTaskName.trim(),
          mode: "automatic",
          sample_scope: sampleScope,
          visible_columns: genericVisibleColumns,
          instructions: genericInstructions,
          completion_criteria: genericCompletionCriteria,
          due_at: genericDueAt ? new Date(`${genericDueAt}T23:59:59`).toISOString() : null,
          configuration: clusterConfiguration,
          field_descriptions: genericFieldDescriptions,
        }, createUuid());
        notifyAutoRenamedTask(task, genericTaskName.trim());
      }
      setGenericDiscoveryTask({ ...task, preview: null });
      setGenericFinalPreviewId(null);
      setGenericFinalPreviewError(null);
      setGenericTasks((items) => [task, ...items.filter((item) => item.id !== task.id)]);
      const configHash = String(task.task_snapshot?.config_hash || "sha256:task");
      const preview = await createAnnotationPreview(task.id, task.task_revision, configHash);
      setGenericDiscoveryPreviewId(preview.preview_id);
    } catch (error) {
      setGenericDiscoveryError(formatApiError(error, copy.clusterPreviewFailed));
    } finally {
      setGenericCreating(false);
    }
  };

  // 字段解释文件（csv/txt）：每行左侧字段名、右侧描述，逗号或制表符分隔。
  const handleFieldDescriptionFile = async (file: File | undefined) => {
    if (!file) return;
    try {
      const text = await file.text();
      const descriptions: Record<string, string> = {};
      for (const rawLine of text.split(/\r?\n/)) {
        const line = rawLine.trim();
        if (!line) continue;
        const separatorIndex = [line.indexOf(","), line.indexOf("\t")].filter((index) => index >= 0).sort((a, b) => a - b)[0];
        if (separatorIndex === undefined) continue;
        const name = line.slice(0, separatorIndex).trim();
        const description = line.slice(separatorIndex + 1).trim();
        if (name) descriptions[name] = description;
      }
      if (!Object.keys(descriptions).length) {
        message.error(lang === "zh" ? "未从文件中解析到任何“字段名,描述”行" : "No 'field,description' lines were parsed from the file");
        return;
      }
      setGenericFieldDescriptions(descriptions);
      message.success(lang === "zh" ? `已解析 ${Object.keys(descriptions).length} 个字段说明` : `Parsed ${Object.keys(descriptions).length} field descriptions`);
    } catch (error) {
      message.error(formatApiError(error, lang === "zh" ? "字段解释文件读取失败" : "Failed to read the field description file"));
    }
  };

  const saveGenericManualSchema = async (columns: LabelColumnDraft[]) => {
    if (!projectId) { message.error(lang === "zh" ? "请先选择项目" : "Select a project first"); return; }
    // 标签 schema 名称与弱监督任务一致，按任务名自动派生（服务端同名自动升版本）
    if (!genericTaskName.trim()) { message.error(copy.nameRequired); return; }
    try {
      const schema = await createLabelSchema(projectId, schemaNameForTask(genericTaskName), columns, "annotation");
      setGenericManualSchema({ id: schema.id, columns });
      message.success(lang === "zh" ? "标签列定义已保存，创建任务时将绑定这些标签列" : "Label columns saved; the task will bind them");
    } catch (error) {
      message.error(formatApiError(error, lang === "zh" ? "标签列定义保存失败" : "Failed to save the label columns"));
    }
  };

  const saveGenericAutoSchema = async (columns: LabelColumnDraft[]) => {
    if (!projectId) { message.error(lang === "zh" ? "请先选择项目" : "Select a project first"); return; }
    if (!genericTaskName.trim()) { message.error(copy.nameRequired); return; }
    try {
      const schema = await createLabelSchema(projectId, schemaNameForTask(genericTaskName), columns, "annotation");
      setGenericAutoSchema({ id: schema.id, columns });
      message.success(lang === "zh" ? "标签 schema 已保存，策略配置将使用这些标签列" : "Label schema saved; the strategy will use these label columns");
    } catch (error) {
      message.error(formatApiError(error, lang === "zh" ? "标签 schema 保存失败" : "Failed to save the label schema"));
    }
  };

  // 弱监督=否：按模型输出契约保存改名后的标签列（机器键/值类型保持契约值，
  // 仅 display_name 可改——后端按契约逐列校验，改名只影响验收物理列名）
  const saveContractLabelNames = async () => {
    if (!selectedGenericModelVersion) return;
    const columns = defaultLabelColumns(selectedGenericOutputColumns).map((column) => ({
      ...column,
      display_name: (genericLabelRenames[column.machine_key] ?? column.display_name).trim() || column.display_name,
    }));
    await saveGenericAutoSchema(columns);
  };

  const saveStrategyDraftToLibrary = async () => {
    if (!projectId || genericStrategySaving) return;
    const name = genericStrategyName.trim();
    if (!name) { message.error(lang === "zh" ? "请先填写策略名称" : "Enter a strategy name first"); return; }
    setGenericStrategySaving(true);
    try {
      await saveAnnotationStrategy(projectId, name, genericAutomaticDraft);
      setGenericSavedStrategies(await listSavedStrategies(projectId));
      message.success(lang === "zh" ? `标注策略「${name}」已保存` : `Strategy "${name}" saved`);
    } catch (error) {
      message.error(formatApiError(error, lang === "zh" ? "保存策略失败" : "Failed to save the strategy"));
    } finally {
      setGenericStrategySaving(false);
    }
  };

  const importStrategyDraftFromLibrary = () => {
    const strategyId = genericImportStrategyId;
    if (!strategyId) { message.error(lang === "zh" ? "请先选择要导入的策略" : "Select a strategy to import first"); return; }
    const saved = genericSavedStrategies.find((item) => item.id === strategyId);
    if (!saved) return;
    const payload = saved.payload;
    const base = createAutomaticStrategyDraft(effectiveAutoColumns);
    setGenericAutomaticDraft({
      strategy: payload.strategy,
      selectedClusters: payload.selectedClusters || [],
      annotationScope: payload.annotationScope === "strategy_hits" ? "strategy_hits" : "all",
      otherValues: { ...base.otherValues, ...(payload.otherValues || {}) },
      clusterLabels: payload.clusterLabels || {},
      rules: payload.rules?.length ? payload.rules : base.rules,
    });
    message.success(lang === "zh" ? `已导入策略「${saved.name}」` : `Imported strategy "${saved.name}"`);
  };

  const saveGenericStrategy = async () => {
    if (!genericDiscoveryTask || genericCreating || !projectId) return;
    // 策略配置必须先在蓝框保存标签列定义（schema）后才能进行
    if (!genericAutoSchema) {
      message.error(lang === "zh" ? "请先填写「标签列定义」并保存 schema，再保存自动标注策略。" : "Define and save the label schema before saving the automatic strategy.");
      return;
    }
    const version = genericVersions.find((item) => item.id === genericVersionId);
    const sourceColumns = (version?.columns || []).map((column) => ({ name: column.name, dtype: column.dtype }));
    const result = automaticConfigurationFromDraft(genericAutomaticDraft, effectiveAutoColumns, sourceColumns, true, false);
    if (result.error || !result.configuration) {
      message.error(result.error || "自动标注策略配置无效");
      return;
    }
    setGenericCreating(true);
    try {
      const schema = genericAutoSchema;
      const requestedName = genericTaskName.trim() || genericDiscoveryTask.name || "";
      const updated = await updateGenericAnnotationTaskConfiguration(genericDiscoveryTask.id, {
        task_revision: genericDiscoveryTask.task_revision,
        name: requestedName,
        label_schema_id: schema.id,
        visible_columns: genericVisibleColumns,
        instructions: genericInstructions,
        completion_criteria: genericCompletionCriteria,
        due_at: genericDueAt ? new Date(`${genericDueAt}T23:59:59`).toISOString() : null,
        configuration: result.configuration,
      });
      notifyAutoRenamedTask(updated, requestedName);
      setGenericTasks((items) => [updated, ...items.filter((item) => item.id !== updated.id)]);
      await startFinalPreview(updated);
    } catch (error) {
      message.error(formatApiError(error, "自动标注策略保存失败"));
    } finally {
      setGenericCreating(false);
    }
  };

  const startFinalPreview = async (task: AnnotationTask) => {
    // Preserve the committed revision even if enqueueing the preview fails.
    setGenericFinalStage(true);
    setGenericDiscoveryPreviewId(null);
    setGenericDiscoveryTask({ ...task, preview: null });
    setGenericFinalPreviewId(null);
    setGenericFinalPreviewError(null);
    setGenericFinalSamples(null);
    try {
      const configHash = task.task_snapshot?.config_hash;
      if (typeof configHash !== "string" || !configHash) throw new Error("Missing frozen configuration hash");
      const preview = await createAnnotationPreview(task.id, task.task_revision, configHash);
      setGenericFinalPreviewId(preview.preview_id);
      setGenericFinalAttempt((value) => value + 1);
    } catch (error) {
      setGenericFinalPreviewError(formatApiError(error, "最终预览生成失败"));
    }
  };

  const genericFinalReady = Boolean(genericFinalStage && genericDiscoveryTask && genericFinalPreviewId
    && genericDiscoveryTask.preview?.id === genericFinalPreviewId
    && genericDiscoveryTask.preview?.task_revision === genericDiscoveryTask.task_revision
    && ["completed", "ready"].includes(String(genericDiscoveryTask.preview?.status))
    && genericDiscoveryTask.preview?.summary?.configuration_complete === true
    && Number(genericDiscoveryTask.preview?.summary?.needs_review_count || 0) === 0
    && genericFinalSamples && !genericFinalPreviewError);

  const loadMoreGenericFinalSamples = async () => {
    if (!genericDiscoveryTask || !genericFinalPreviewId || !genericFinalSamples?.next_cursor || genericCreating) return;
    try {
      const page = await listAnnotationPreviewSamples(
        genericDiscoveryTask.id,
        genericFinalPreviewId,
        50,
        genericFinalSamples.next_cursor,
      );
      setGenericFinalSamples((current) => current ? {
        ...page,
        items: [...current.items, ...page.items],
      } : page);
    } catch (error) {
      message.error(formatApiError(error, "加载最终预览样本失败"));
    }
  };

  const returnToTaskList = () => {
    setGenericFinalStage(false);
    setGenericFinalPreviewId(null);
    setGenericDiscoveryPreviewId(null);
    detailRequestId.current += 1;
    skipUrlStateSyncRef.current = true;
    setWorkspaceMode(false);
    setGenericSetupMode(false);
    setDatasetArtifactId("");
    setRunId("");
    setSelected(null);
    setLabel("");
    const next = new URLSearchParams();
    next.set("view", "tasks");
    if (projectId) next.set("projectId", projectId);
    next.set("mode", labelMode);
    setSearchParams(next, { replace: true });
  };

  const openRunWorkspace = (run: QualityRun, mode: QualityLabelMode = run.label_mode || "automatic") => {
    skipUrlStateSyncRef.current = true;
    setWorkspaceMode(true);
    if (run.project_id) setProjectId(run.project_id);
    setRunId(run.id);
    setLabelMode(mode);
      setSearchParams((current) => {
      current.delete("type");
      current.set("view", "workspace");
      current.set("projectId", projectId);
      current.set("runId", run.id);
      current.set("mode", mode);
      // push：列表 → 工作台是一次前进，浏览器返回回列表（与 openSetup 同理，
      // replace 会吃掉列表历史项导致返回跳过列表）。
      return current;
    }, { replace: false });
  };

  const refreshRuns = async () => {
    const expectedProjectId = projectId;
    const requestId = ++runsRequestId.current;
    setLoadingRuns(true);
    try {
      const { items, total } = await listQualityRuns(expectedProjectId || undefined, {
        limit: runsPageSize,
        offset: (runsPage - 1) * runsPageSize,
      });
      if (runsRequestId.current !== requestId || activeContextRef.current.projectId !== expectedProjectId) return;
      setRunsTotal(total);
      setRuns(items);
    } catch (error) {
      if (runsRequestId.current === requestId && activeContextRef.current.projectId === expectedProjectId) {
        message.error(formatApiError(error, "标注任务加载失败"));
      }
    } finally {
      if (runsRequestId.current === requestId && activeContextRef.current.projectId === expectedProjectId) {
        setLoadingRuns(false);
      }
    }
  };

  const saveLabel = async (nextLabel: string) => {
    if (!projectId || !runId || !selected || !nextLabel || savingLabel) return;
    const normalizedLabel = normalizeLabelValue(nextLabel, selectedRun);
    if (!normalizedLabel) {
      message.error(`标签必须符合 ${selectedRun?.target_schema?.dtype || "目标列"} 类型`);
      return;
    }
    const sampleId = selected.id;
    const previousLabel = label;
    setLabel(normalizedLabel);
    setSavingLabel(true);
    try {
      const saved = await submitQualityLabel(projectId, runId, sampleId, { label: normalizedLabel, note: "" });
      setSelected((current) => current?.id === sampleId ? { ...current, ...saved } : current);
      setSamples((current) => current.map((sample) => sample.id === sampleId ? { ...sample, ...saved } : sample));
      await refreshActiveWorkspace();
      message.success("标签已保存");
    } catch (error) {
      setLabel(previousLabel);
      message.error(formatApiError(error, "标签保存失败"));
    } finally {
      setSavingLabel(false);
    }
  };

  const addLabelOption = () => {
    const text = newLabelText.trim();
    if (!text) return;
    const normalized = normalizeLabelValue(text, selectedRun);
    if (!normalized) {
      message.error(`标签必须符合 ${selectedRun?.target_schema?.dtype || "目标列"} 类型`);
      return;
    }
    const value = selectedRun?.label_mode === "manual" && selectedRun.target_schema
      ? normalized
      : text.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "") || `custom_${labelOptions.length + 1}`;
    if (labelOptions.some(([currentValue, currentText]) => currentValue === value || currentText === normalized)) {
      message.warning("标签已存在");
      return;
    }
    setLabelOptions((current) => [...current, [value, normalized]]);
    setNewLabelText("");
  };

  const removeLabelOption = (value: string, text: string) => {
    if (label === value) {
      message.warning("当前样本已使用该标签，请先更换样本标签");
      return;
    }
    setLabelOptions((current) => current.filter(([currentValue]) => currentValue !== value));
    message.success(`已从标签列表移除“${text}”`);
  };

  const refreshActiveWorkspace = async () => {
    if (!projectId || !runId) return;
    const expectedProjectId = projectId;
    const expectedRunId = runId;
    const [latestRun, latestSamples] = await Promise.all([
      getQualityRun(expectedProjectId, expectedRunId),
      listQualitySamples(expectedProjectId, expectedRunId),
    ]);
    if (!isCurrentContext(expectedProjectId, expectedRunId)) return;
    setRuns((current) => current.map((item) => item.id === latestRun.id ? latestRun : item));
    setSamples(latestSamples);
    const selectedSample = selected && latestSamples.find((item) => item.id === selected.id);
    if (selectedSample) {
      setSelected((current) => current?.id === selectedSample.id ? { ...current, ...selectedSample } : current);
      setLabel(selectedSample.current_label || "");
    }
  };

  const removeRun = async (run: QualityRun) => {
    const runProjectId = run.project_id || projectId;
    if (!runProjectId || deletingRunId) return;
    setDeletingRunId(run.id);
    try {
      await deleteQualityRun(runProjectId, run.id);
      setRuns((current) => current.filter((item) => item.id !== run.id));
      message.success("标注任务已删除");
    } catch (error) {
      message.error(formatApiError(error, "标注任务删除失败"));
    } finally {
      setDeletingRunId("");
    }
  };

  const downloadAnnotations = async (format: "csv" | "xlsx") => {
    if (!projectId || !runId) return;
    setDownloadingAnnotationExport(true);
    try {
      const blob = await downloadQualityAnnotationExport(projectId, runId, format);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `data-annotations-${runId.slice(0, 8)}.${format}`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (error) {
      message.error(formatApiError(error, "标注导出失败"));
    } finally {
      setDownloadingAnnotationExport(false);
    }
  };

  const saveToDataManagement = async () => {
    if (!projectId || !runId || !canLabel) return;
    setSavingLabeledDataset(true);
    try {
      const saved = await saveLabeledDataset(projectId, runId, "current");
      message.success(`已保存到数据管理：${saved.name}`);
      navigate(`/data?projectId=${encodeURIComponent(projectId)}`);
    } catch (error) {
      message.error(formatApiError(error, "标注数据保存失败"));
    } finally {
      setSavingLabeledDataset(false);
    }
  };

  useAdaptivePolling(() => {
    void refreshActiveWorkspace().catch((error) => message.error(formatApiError(error, "标注进度刷新失败")));
  }, {
    enabled: Boolean(projectId && runId && ["queued", "validating", "running"].includes(String(selectedRun?.status || ""))),
    intervalMs: 1000,
    signature: `${selectedRun?.status || ""}:${selectedRun?.annotation_progress?.annotated_count ?? ""}:${selectedRun?.annotation_progress?.percent ?? ""}`,
  });

  const taskColumns = [
    {
      title: copy.task,
      key: "task",
      render: (_: unknown, run: QualityRun) => <div className="table-primary-cell">
        <strong>{run.id.slice(0, 8)}</strong>
        <span>{runModeText(run, copy)}</span>
      </div>,
    },
    { title: copy.project, key: "project", render: (_: unknown, run: QualityRun) => run.project_name || run.project_id || "-" },
    { title: copy.creator, key: "creator", render: (_: unknown, run: QualityRun) => run.created_by_name || run.created_by_id || "-" },
    { title: copy.modeStatus, key: "status", render: (_: unknown, run: QualityRun) => <Tag color={runStatusColor(run)}>{runStatusText(run, lang)}</Tag> },
    { title: copy.progress, key: "progress", render: (_: unknown, run: QualityRun) => annotationProgressText(run) },
    {
      title: copy.actions,
      key: "actions",
      align: "right" as const,
      render: (_: unknown, run: QualityRun) => <div className="table-row-actions">
        <TableRowAction
          label={`${run.label_mode === "manual" ? copy.viewManual : copy.view} ${run.id}`}
          icon={<EyeOutlined />}
          onClick={() => openRunWorkspace(run)}
        />
        <DeleteConfirmation
          label={`${copy.deleteTask} ${run.id}`}
          targetName={run.id}
          loading={deletingRunId === run.id}
          onConfirm={() => void removeRun(run)}
        />
      </div>,
    },
  ];

  const activeGenericTasks = genericTasks.filter(
    (task) => !["completed", "cancelled", "archived"].includes(task.status),
  );
  const pendingStrategyTasks = genericTasks.filter(
    (task) => task.mode === "automatic" && task.status === "needs_review",
  );
  const pendingAcceptanceTasks = genericTasks.filter(
    (task) => ["awaiting_return", "returned_pending_acceptance"].includes(task.status),
  );
  const runningOperations = annotationOperations.filter(
    (operation) => !["completed", "failed", "cancelled"].includes(operation.state),
  );

  const genericTaskActionItems = (task: AnnotationTask) => {
    const items: Array<{ key: string; label: string; danger?: boolean }> = [];
    if (["draft", "failed", "needs_review"].includes(task.status)) items.push({ key: "edit", label: copy.editTask });
    if (["draft", "failed"].includes(task.status)) items.push({ key: "retry-preview", label: copy.retryPreview });
    if (task.mode === "automatic" && task.status === "needs_review") items.push({ key: "configure", label: lang === "zh" ? "配置策略" : "Configure strategy" });
    items.push({ key: "comments", label: lang === "zh" ? "批注管理" : "Comments" });
    if (["preview_ready", "executing", "awaiting_annotation", "in_progress", "awaiting_return"].includes(task.status)) items.push({ key: "pause", label: lang === "zh" ? "暂停" : "Pause" });
    if (task.status === "paused") items.push({ key: "resume", label: lang === "zh" ? "恢复" : "Resume" });
    if (["draft", "preview_ready", "executing", "awaiting_annotation", "in_progress", "awaiting_return", "paused", "failed", "needs_review"].includes(task.status)) items.push({ key: "cancel", label: lang === "zh" ? "取消" : "Cancel" });
    if (task.status === "awaiting_return") items.push({ key: "return", label: lang === "zh" ? "提交回传" : "Return" });
    if (task.status === "returned_pending_acceptance") items.push({ key: "accept", label: lang === "zh" ? "验收" : "Accept" });
    if (task.status === "accepted") items.push({ key: "complete", label: lang === "zh" ? "完成" : "Complete" });
    if (["accepted", "completed", "cancelled"].includes(task.status)) items.push({ key: "archive", label: lang === "zh" ? "归档" : "Archive" });
    if (task.status === "completed") items.push({ key: "reopen", label: lang === "zh" ? "重开" : "Reopen" });
    if (task.status === "archived") items.push({ key: "restore", label: lang === "zh" ? "恢复归档" : "Restore" });
    return items;
  };

  const runGenericTaskAction = (task: AnnotationTask, key: string) => {
    switch (key) {
      case "edit": openEditConfiguration(task); break;
      case "retry-preview": void retryTaskPreview(task); break;
      case "configure": openAutomaticConfiguration(task); break;
      case "comments": setCommentTaskId(task.id); break;
      case "pause": void transitionGenericTask(task, "pause"); break;
      case "resume": void transitionGenericTask(task, "resume"); break;
      case "cancel": void transitionGenericTask(task, "cancel"); break;
      case "return": void transitionGenericTask(task, "return"); break;
      case "accept": void transitionGenericTask(task, "accept"); break;
      case "complete": void transitionGenericTask(task, "complete"); break;
      case "archive": void transitionGenericTask(task, "archive"); break;
      case "reopen": void transitionGenericTask(task, "reopen"); break;
      case "restore": void transitionGenericTask(task, "restore"); break;
    }
  };

  const tasksView = (
    <>
      <PageHeading
        section="algo"
        navKey="data_annotation"
        actions={(
          <div className="data-annotation__task-actions">
            <select aria-label={copy.project} value={projectId} onChange={(event) => setProjectId(event.target.value)} disabled={loadingProjects}>
              <option value="">{lang === "zh" ? "全部项目" : "All projects"}</option>
              {projects.map((project) => <option key={project.id} value={project.id}>{project.name}</option>)}
            </select>
            <Button onClick={() => openSetup("manual")}>{copy.manualTask}</Button>
            <Button type="primary" onClick={() => openSetup("automatic")}>{copy.automaticTask}</Button>
          </div>
        )}
      />
      <div className="data-annotation__stats" role="region" aria-label={lang === "zh" ? "任务统计" : "Task statistics"}>
        <div className="data-annotation__stat data-annotation__stat--blue">
          <div>
            <span className="data-annotation__stat-label">{lang === "zh" ? "进行中任务" : "Active tasks"}</span>
            <span className="data-annotation__stat-value">{activeGenericTasks.length}</span>
          </div>
          <span className="data-annotation__stat-dot" aria-hidden="true" />
        </div>
        <div className="data-annotation__stat data-annotation__stat--orange">
          <div>
            <span className="data-annotation__stat-label">{lang === "zh" ? "待配置策略" : "Pending strategy"}</span>
            <span className="data-annotation__stat-value">{pendingStrategyTasks.length}</span>
            {pendingStrategyTasks.length > 0 && <span className="data-annotation__stat-hint">{lang === "zh" ? "聚类预览已完成" : "Cluster preview ready"}</span>}
          </div>
          <span className="data-annotation__stat-dot" aria-hidden="true" />
        </div>
        <div className="data-annotation__stat data-annotation__stat--purple">
          <div>
            <span className="data-annotation__stat-label">{lang === "zh" ? "待验收回传" : "Pending acceptance"}</span>
            <span className="data-annotation__stat-value">{pendingAcceptanceTasks.length}</span>
          </div>
          <span className="data-annotation__stat-dot" aria-hidden="true" />
        </div>
        <div className="data-annotation__stat data-annotation__stat--green">
          <div>
            <span className="data-annotation__stat-label">{lang === "zh" ? "运行中操作" : "Running operations"}</span>
            <span className="data-annotation__stat-value">{runningOperations.length}</span>
            {runningOperations.length > 0 && <span className="data-annotation__stat-hint">{lang === "zh" ? "执行 · 预览生成" : "Execution · preview"}</span>}
          </div>
          <span className="data-annotation__stat-dot" aria-hidden="true" />
        </div>
      </div>
      <div className="table-surface data-annotation__tasks-surface" role="region" aria-label={copy.taskListLabel}>
          <div className="data-annotation__section-head">
            <h3>{copy.tasksSection}</h3>
          </div>
          <div className="data-annotation__tabs" role="tablist" aria-label={lang === "zh" ? "任务视图" : "Task view"}>
            <Segmented
              value={taskListTab}
              onChange={(value) => setTaskListTab(value as typeof taskListTab)}
              options={[
                { label: lang === "zh" ? "全部任务" : "All tasks", value: "all" },
                { label: `${lang === "zh" ? "进行中" : "Active"} ${activeGenericTasks.length}`, value: "active" },
                { label: `${lang === "zh" ? "历史任务" : "Legacy"} ${runs.length}`, value: "legacy" },
                { label: lang === "zh" ? "标注质量" : "Label quality", value: "quality" },
              ]}
            />
          </div>
          {taskListTab === "quality" && (
            projectId
              ? <LabelQualityPanel projectId={projectId} />
              : <Empty description={lang === "zh" ? "先选择项目" : "Select a project first"} />
          )}
          {taskListTab !== "legacy" && taskListTab !== "quality" && (taskListTab === "all" ? genericTasks.length > 0 : activeGenericTasks.length > 0) && <div className="data-annotation__generic-tasks" role="region" aria-label={copy.genericTasks}>
            <Table<AnnotationTask>
              rowKey="id"
              size="small"
              loading={genericTaskLoading}
              dataSource={taskListTab === "active" ? activeGenericTasks : genericTasks}
              pagination={false}
              scroll={{ x: 980 }}
              columns={[
                { title: lang === "zh" ? "任务" : "Task", dataIndex: "id", render: (id: string, task: AnnotationTask) => { const shortId = String(id || "").slice(0, 8); return <div className="table-primary-cell"><strong>{task.name?.trim() || shortId}</strong><span>{task.mode === "manual" ? copy.manual : copy.automatic} · {shortId}</span></div>; } },
                { title: lang === "zh" ? "状态" : "Status", dataIndex: "status", render: (value: string) => <Tag color={taskStatusColor(value)}>{taskStatusLabel(value, lang)}</Tag> },
                { title: copy.sampleCount, key: "samples", render: (_: unknown, task: AnnotationTask) => { const count = (task.task_snapshot?.scope as { sample_count?: number } | undefined)?.sample_count; return count === undefined || count === null ? "-" : `${count} ${copy.rows}`; } },
                { title: copy.createdAt, dataIndex: "created_at", render: (value: string | null) => formatBackendTimestamp(value) },
                { title: copy.dueAt, dataIndex: "due_at", render: (value: string | null) => value ? (parseBackendTime(value)?.toLocaleDateString() ?? value) : "-" },
                { title: lang === "zh" ? "修订" : "Revision", dataIndex: "task_revision" },
                { title: copy.actions, key: "actions", align: "right" as const, render: (_: unknown, task: AnnotationTask) => {
                  const assignable = ["preview_ready", "awaiting_annotation", "in_progress"].includes(task.status);
                  const moreItems = genericTaskActionItems(task);
                  return <div className="table-row-actions data-annotation__row-actions">
                    <button type="button" className="ant-btn ant-btn-sm" onClick={() => { void openTaskPreview(task); }}>{lang === "zh" ? "预览" : "Preview"}</button>
                    <button type="button" className="ant-btn ant-btn-sm" disabled={!assignable} title={assignable ? undefined : (lang === "zh" ? "任务当前状态不允许指派（需预览就绪/待标注/进行中）" : "Assignment requires the task to be preview ready, awaiting annotation, or in progress")} onClick={() => { void openAssignmentDialog(task); }}>{lang === "zh" ? "指派标注员" : "Assign"}</button>
                    {moreItems.map((item) => <button key={item.key} type="button" className={`ant-btn ant-btn-sm${item.danger ? " ant-btn-dangerous" : ""}`} onClick={() => runGenericTaskAction(task, item.key)}>{item.label}</button>)}
                    <DeleteConfirmation
                      label={`删除通用任务 ${task.id}`}
                      targetName={task.name?.trim() || String(task.id || "").slice(0, 8)}
                      onConfirm={() => {
                        void deleteAnnotationTask(task.id).then(() => {
                          setGenericTasks((items) => items.filter((item) => item.id !== task.id));
                          message.success("通用任务已删除");
                        }).catch((error) => message.error(formatApiError(error, "通用任务删除失败")));
                      }}
                    />
                  </div>;
                } },
              ]}
            />
            {genericTasksCursor && <div className="table-row-actions"><button type="button" className="ant-btn ant-btn-sm" onClick={() => { void loadMoreGenericTasks(); }} disabled={genericTaskLoading}>{copy.loadMoreTasks}</button></div>}
          </div>}
          {taskListTab !== "legacy" && taskListTab !== "quality" && (taskListTab === "all" ? genericTasks.length === 0 : activeGenericTasks.length === 0) && !genericTaskLoading && <Empty description={copy.noTasks} />}
          {taskListTab !== "quality" && taskListTab !== "active" && runs.length > 0 && (
            <LegacyRunsTable
              sectionTitle={copy.legacySection}
              emptyText={copy.noTasks}
              runs={runs}
              loading={loadingRuns}
              columns={taskColumns}
              page={runsPage}
              pageSize={runsPageSize}
              total={runsTotal}
              onPageChange={(page, pageSize) => { setRunsPage(page); setRunsPageSize(pageSize); }}
            />
          )}
      </div>
      <TaskOperationsPanel
        lang={lang}
        title={copy.operationsSection}
        operations={annotationOperations}
        loading={operationsLoading}
        cursor={annotationOperationsCursor}
        formatTimestamp={formatBackendTimestamp}
        onRefresh={() => { void refreshGenericTaskData(); }}
        onLoadMore={() => { void loadMoreAnnotationOperations(); }}
        onViewExecutionResult={(operation) => { void loadExecutionView(operation); }}
      />
      {projectId && <ReturnAcceptancePanel projectId={projectId} />}
      <Drawer
        open={Boolean(executionView)}
        title={copy.executionResults}
        onClose={() => setExecutionView(null)}
        width={720}
      >
        {executionView && <div className="data-annotation__execution-view" role="region" aria-label="执行结果">
          <div className="table-row-actions">
            {(["sample", "cluster", "rule", "final_label"] as ExecutionStatsKind[]).map((kind) => <button key={kind} type="button" className="ant-btn ant-btn-sm" onClick={() => { void loadExecutionView(executionView.operation, kind); }} disabled={executionView.loading || executionView.statsKind === kind}>{kind}</button>)}
          </div>
          {executionView.error && <div role="alert">{executionView.error}</div>}
          <Table<ExecutionViewState["results"][number]> rowKey="id" size="small" loading={executionView.loading} dataSource={executionView.results} pagination={false} scroll={{ x: 700 }} columns={[
            { title: "样本", dataIndex: "sample_id" }, { title: "序号", dataIndex: "row_index" }, { title: "状态", dataIndex: "status", render: (value: string) => <Tag color={taskStatusColor(value)}>{taskStatusLabel(value, lang)}</Tag> },
            { title: "最终标签", dataIndex: "values", render: (value: unknown) => <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{JSON.stringify(value)}</pre> },
            { title: "来源", dataIndex: "provenance", render: (value: unknown) => <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{JSON.stringify(value)}</pre> },
          ]} />
          <Table<Record<string, unknown>> rowKey={(item) => String(item.key)} size="small" loading={executionView.loading} dataSource={executionView.stats} pagination={false} columns={executionView.statsKind === "sample" ? [
            { title: "样本", dataIndex: "sample_id", render: String }, { title: "序号", dataIndex: "row_index", render: String }, { title: "状态", dataIndex: "status", render: (value: string) => <Tag color={taskStatusColor(value)}>{taskStatusLabel(value, lang)}</Tag> },
          ] : [
            { title: "统计", dataIndex: "key", render: (value: unknown) => String(value) }, { title: "数量", dataIndex: "count", render: (value: unknown) => value == null ? "-" : String(value) },
          ]} />
          {(executionView.resultsCursor || executionView.statsCursor) && <button type="button" className="ant-btn ant-btn-sm" onClick={() => { void loadExecutionView(executionView.operation, executionView.statsKind, true); }} disabled={executionView.loading}>加载更多结果</button>}
        </div>}
      </Drawer>
      {commentTaskId && <AnnotationCommentModerationPanel taskId={commentTaskId} open onClose={() => setCommentTaskId(null)} />}
      <PreviewDrawer
        open={Boolean(previewDrawer)}
        snapshot={previewDrawer?.snapshot}
        status={previewDrawer?.status}
        loading={previewDrawer?.loading}
        sampleTotal={previewDrawer?.sampleTotal}
        operationId={previewDrawer?.operationId}
        summary={previewDrawer?.summary}
        progress={previewDrawer?.progress}
        strategySummary={previewDrawer?.strategySummary}
        errorMessage={previewDrawer?.errorMessage}
        samples={previewDrawer?.samples}
        hasMore={Boolean(previewDrawer?.sampleCursor)}
        onLoadMore={() => { void loadMorePreviewSamples(); }}
        onClose={() => setPreviewDrawer(null)}
      />
      <Modal
        open={Boolean(automaticConfigTask)}
        title="配置自动标注策略"
        onCancel={() => setAutomaticConfigTask(null)}
        footer={[
          <button type="button" className="ant-btn" key="cancel" onClick={() => setAutomaticConfigTask(null)} disabled={automaticConfigSaving}>取消</button>,
          <button type="button" className="ant-btn ant-btn-primary" key="save" onClick={() => { void saveAutomaticConfiguration(); }} disabled={automaticConfigSaving}>{automaticConfigSaving ? "保存中..." : "保存策略"}</button>,
        ]}
        width={960}
      >
        {automaticConfigTask && <>
          {frozenLabelColumnCount(automaticConfigTask) === 0 && <div className="data-annotation__setup-field" style={{ marginBottom: 12 }} aria-label="自定义标签 schema">
            <LabelSchemaEditor showPurpose={false} initialColumns={automaticConfigSchema?.columns || defaultLabelColumns(outputColumnsFromSnapshot(automaticConfigTask))} onSave={(columns) => { void saveAutomaticConfigSchema(columns); }} />
            <small>{lang === "zh" ? "聚类已完成，请先定义并保存标签列，再配置标注策略。" : "Clustering is done; define and save the label columns before configuring the strategy."}</small>
          </div>}
          {clusterOptionsForTask(automaticConfigTask).length > 0 && <div className="data-annotation__setup-field" style={{ marginBottom: 12 }}>
            <div className="data-annotation__cluster-split">
              <ClusterPreviewPanel
                clusters={clusterOptionsForTask(automaticConfigTask)}
                evaluation={clusterEvaluationForTask(automaticConfigTask)}
                lang={lang}
              />
              <AutomaticAnnotationStrategyEditor
                idPrefix={`automatic-task-${automaticConfigTask.id}`}
                columns={automaticConfigSchema?.columns || outputColumnsFromSnapshot(automaticConfigTask)}
                sourceColumns={sourceColumnsFromSnapshot(automaticConfigTask)}
                clusters={clusterOptionsForTask(automaticConfigTask)}
                value={automaticConfigDraft}
                onChange={setAutomaticConfigDraft}
              />
            </div>
          </div>}
        </>}
      </Modal>
      <AssignmentDialog
        open={Boolean(assignmentTask)}
        taskRevision={assignmentTask?.task_revision || 0}
        sampleScope={assignmentTask ? sampleScopeForTask(assignmentTask) : { kind: "frozen_task_scope" }}
        annotators={annotators}
        assignedIds={assignmentExisting.map((item) => item.annotator_subject_id)}
        overlapWarning={assignmentOverlapWarning}
        loading={assignmentLoading}
        defaultDueAt={assignmentTask?.due_at ?? null}
        onClose={() => setAssignmentTask(null)}
        onSubmit={(payload) => { void submitAssignment(payload); }}
      />
      <Modal
        open={Boolean(editConfigTask)}
        title={copy.editTask}
        onCancel={() => setEditConfigTask(null)}
        footer={[
          <button type="button" className="ant-btn" key="cancel" onClick={() => setEditConfigTask(null)} disabled={editConfigSaving}>{lang === "zh" ? "取消" : "Cancel"}</button>,
          <button type="button" className="ant-btn ant-btn-primary" key="save" onClick={() => { void saveEditConfiguration(); }} disabled={editConfigSaving}>{editConfigSaving ? copy.savingConfiguration : copy.saveConfiguration}</button>,
        ]}
      >
        {editConfigTask && <div className="data-annotation__setup" aria-label={copy.editTask}>
          <div className="data-annotation__setup-field">
            <label htmlFor="edit-task-name">{copy.taskName}</label>
            <input id="edit-task-name" aria-label={copy.taskName} value={editConfigDraft.name} onChange={(event) => setEditConfigDraft((current) => ({ ...current, name: event.target.value }))} />
          </div>
          <div className="data-annotation__setup-field">
            <label htmlFor="edit-task-instructions">{lang === "zh" ? "标注说明" : "Instructions"}</label>
            <textarea id="edit-task-instructions" aria-label={lang === "zh" ? "标注说明" : "Instructions"} rows={4} value={editConfigDraft.instructions} onChange={(event) => setEditConfigDraft((current) => ({ ...current, instructions: event.target.value }))} />
          </div>
          <div className="data-annotation__setup-field">
            <label htmlFor="edit-task-completion-criteria">{copy.completionCriteria}</label>
            <textarea id="edit-task-completion-criteria" aria-label={copy.completionCriteria} rows={3} value={editConfigDraft.completionCriteria} onChange={(event) => setEditConfigDraft((current) => ({ ...current, completionCriteria: event.target.value }))} />
          </div>
          <div className="data-annotation__setup-field">
            <label htmlFor="edit-task-due-at">{copy.dueAt}</label>
            <input id="edit-task-due-at" type="date" aria-label={copy.dueAt} value={editConfigDraft.dueAt} onChange={(event) => setEditConfigDraft((current) => ({ ...current, dueAt: event.target.value }))} />
          </div>
          <div className="data-annotation__setup-field">
            <label>{copy.visibleColumns}</label>
            <div className="data-annotation__output-contract" role="group" aria-label={copy.visibleColumns}>
              {(editConfigTask.task_snapshot?.dataset_version?.columns || []).map((column: { name: string; dtype?: string }) => <label key={column.name} className="data-annotation__visible-column">
                <input type="checkbox" aria-label={column.name} checked={editConfigDraft.visibleColumns.includes(column.name)} onChange={(event) => setEditConfigDraft((current) => ({ ...current, visibleColumns: event.target.checked ? [...current.visibleColumns, column.name] : current.visibleColumns.filter((name) => name !== column.name) }))} />
                {column.name} · {column.dtype || "string"}
              </label>)}
            </div>
          </div>
        </div>}
      </Modal>
      <Modal
        open={Boolean(revisionConflict)}
        title="版本冲突"
        onCancel={() => setRevisionConflict(null)}
        footer={null}
      >
        {revisionConflict && <div role="alertdialog" aria-label="版本冲突">
          <p>{revisionConflict.message}</p>
          {revisionConflict.currentRevision !== undefined && <p>服务端当前修订：{revisionConflict.currentRevision}</p>}
          {revisionConflict.labels && <pre>{JSON.stringify(revisionConflict.labels, null, 2)}</pre>}
          <button type="button" className="ant-btn ant-btn-primary" onClick={() => setRevisionConflict(null)}>确认并覆盖完整标签</button>
        </div>}
      </Modal>
    </>
  );

  const modelIneligibleReasonText = (reason?: string | null) => {
    if (reason === "MODEL_SOURCE_UNSUPPORTED") return copy.modelIneligibleSourceUnsupported;
    if (reason === "MODEL_OUTPUT_CONTRACT_INVALID") return copy.modelIneligibleContractInvalid;
    return copy.modelIneligibleNotEnabled;
  };
  // 第一步门控不含模型（2026-12-07 用户需求）：模型与标签合同移到第二步且
  // 按用途条件出现；模型要求在各自动作处校验（原始数据列聚类无需模型）
  const genericSetupBasicsIncomplete = !canCreate || !genericTaskName.trim() || !genericVisibleColumns.length || !genericVersions.some((item) => item.id === genericVersionId && item.project_id === projectId);

  const genericSetupView = (
    <>
      <div className="page-header data-annotation__tasks-header">
        <div className="page-header-copy">
          <h2 className="page-title">{labelMode === "manual" ? "新建手动标注任务" : "新建自动标注任务"}</h2>
          <p className="page-subtitle">基于数据版本、标签 schema 和通用配置创建任务</p>
        </div>
        <button type="button" className="ant-btn" onClick={returnToTaskList}>{copy.backToTasks}</button>
      </div>
      <section className="data-annotation__setup" aria-label="通用任务创建">
        {labelMode === "automatic" && <Steps current={genericSetupStep - 1} items={[{ title: copy.setupStepBasics }, { title: copy.setupStepRules }]} />}
        {(labelMode === "manual" || genericSetupStep === 1) && <>
        <section className="data-annotation__setup-section" aria-labelledby="generic-setup-source">
          <h3 id="generic-setup-source" className="data-annotation__setup-section-title">{lang === "zh" ? "数据来源" : "Data source"}</h3>
          <div className="data-annotation__setup-grid">
            <div className="data-annotation__setup-field">
              <label htmlFor="generic-setup-project">{copy.project}</label>
              <select id="generic-setup-project" aria-label={copy.project} value={projectId} onChange={(event) => setProjectId(event.target.value)} disabled={loadingProjects}>
                <option value="">{copy.chooseProject}</option>
                {projects.map((project) => <option value={project.id} key={project.id}>{project.name}</option>)}
              </select>
            </div>
            <div className="data-annotation__setup-field">
              <label htmlFor="generic-dataset-version">数据版本</label>
              <select id="generic-dataset-version" aria-label="数据版本" value={genericVersionId} onChange={(event) => setGenericVersionId(event.target.value)} disabled={!projectId || !genericVersions.length || !!genericDiscoveryTask}>
                <option value="">选择数据版本</option>
                {genericVersions.map((version) => <option value={version.id} key={version.id}>{version.source_name || `数据版本 v${version.version}`} · v{version.version} · {version.row_count} 行 · {version.columns.length} 列</option>)}
              </select>
            </div>
          </div>
        </section>

        <section className="data-annotation__setup-section" aria-labelledby="generic-setup-basics">
          <h3 id="generic-setup-basics" className="data-annotation__setup-section-title">{lang === "zh" ? "任务信息" : "Task details"}</h3>
          <div className="data-annotation__setup-grid">
            <div className="data-annotation__setup-field">
              <label htmlFor="generic-task-name">{copy.taskName}</label>
              <input id="generic-task-name" aria-label={copy.taskName} autoComplete="off" value={genericTaskName} onChange={(event) => setGenericTaskName(event.target.value)} placeholder={copy.taskNamePlaceholder} maxLength={200} />
            </div>
            <div className="data-annotation__setup-field">
              <label htmlFor="generic-due-at">{copy.dueAt}</label>
              <input id="generic-due-at" type="date" aria-label={copy.dueAt} value={genericDueAt} onChange={(event) => setGenericDueAt(event.target.value)} />
            </div>
          </div>
        </section>

        {labelMode === "manual" && <section className="data-annotation__setup-section" aria-labelledby="generic-setup-labels">
          <h3 id="generic-setup-labels" className="data-annotation__setup-section-title">{lang === "zh" ? "标签设置" : "Label settings"}</h3>
          <LabelSchemaEditor
            showPurpose={false}
            initialColumns={genericManualSchema?.columns ?? [createLabelColumn(1)]}
            onSave={(columns) => { void saveGenericManualSchema(columns); }}
          />
          {genericManualSchema
            ? <small>{lang === "zh" ? `已保存标签列定义（${genericManualSchema.columns.length} 列），创建任务时将绑定这些标签列。` : `Saved label columns (${genericManualSchema.columns.length}); the task will bind these columns.`}</small>
            : <small>{lang === "zh" ? `保存标签列定义时会自动使用 schema 名称「${schemaNameForTask(genericTaskName)}」。` : `Saving the label columns uses the schema name "${schemaNameForTask(genericTaskName)}" automatically.`}</small>}
        </section>}

        <section className="data-annotation__setup-section" aria-labelledby="generic-setup-scope">
          <h3 id="generic-setup-scope" className="data-annotation__setup-section-title">{lang === "zh" ? "样本范围与可见字段" : "Sample scope and visible fields"}</h3>
          <div className="data-annotation__setup-field">
            <label>{copy.sampleScope}</label>
            <div className="data-annotation__scope-mode" role="radiogroup" aria-label={copy.sampleScope}>
              <label><input type="radio" name="generic-scope-mode" checked={genericScopeMode === "all"} disabled={!!genericDiscoveryTask} onChange={() => setGenericScopeMode("all")} />{copy.scopeAll}</label>
              <label><input type="radio" name="generic-scope-mode" checked={genericScopeMode === "filter"} disabled={!!genericDiscoveryTask} onChange={() => setGenericScopeMode("filter")} />{copy.scopeFilter}</label>
            </div>
            {genericScopeMode === "filter" && <div className="data-annotation__scope-conditions">
              {genericScopeConditions.map((condition) => (
                <div className="data-annotation__scope-condition" key={condition.id}>
                  <select aria-label={copy.scopeColumn} value={condition.column} onChange={(event) => setGenericScopeConditions((current) => current.map((item) => item.id === condition.id ? { ...item, column: event.target.value } : item))}>
                    <option value="">{copy.scopeColumn}</option>
                    {(genericVersions.find((item) => item.id === genericVersionId)?.columns || []).map((column) => <option value={column.name} key={column.name}>{column.name}</option>)}
                  </select>
                  <select aria-label={copy.scopeOperator} value={condition.operator} onChange={(event) => setGenericScopeConditions((current) => current.map((item) => item.id === condition.id ? { ...item, operator: event.target.value } : item))}>
                    {Object.entries(copy.operators).map(([key, text]) => <option value={key} key={key}>{text}</option>)}
                  </select>
                  <input aria-label={copy.scopeValue} value={condition.value} onChange={(event) => setGenericScopeConditions((current) => current.map((item) => item.id === condition.id ? { ...item, value: event.target.value } : item))} disabled={condition.operator === "is_null" || condition.operator === "not_null"} />
                  <button type="button" className="ant-btn" aria-label={copy.removeScopeCondition} onClick={() => setGenericScopeConditions((current) => current.filter((item) => item.id !== condition.id))}>×</button>
                </div>
              ))}
              <button type="button" className="ant-btn" onClick={() => setGenericScopeConditions((current) => [...current, { id: createUuid(), column: "", operator: "eq", value: "" }])}>{copy.addScopeCondition}</button>
              <small>{lang === "zh" ? "多个条件之间为 AND 关系" : "Conditions are combined with AND"}</small>
            </div>}
          </div>
          <div className="data-annotation__setup-field">
            <label>{copy.visibleColumns}</label>
            <div className="data-annotation__visible-columns" aria-label={copy.visibleColumns}>
              {(genericVersions.find((item) => item.id === genericVersionId)?.columns || []).map((column) => (
                <label key={column.name}><input type="checkbox" checked={genericVisibleColumns.includes(column.name)} onChange={(event) => setGenericVisibleColumns((current) => event.target.checked ? [...current, column.name] : current.filter((name) => name !== column.name))} />{column.name}</label>
              ))}
            </div>
          </div>
        </section>

        <section className="data-annotation__setup-section" aria-labelledby="generic-setup-field-desc">
          <h3 id="generic-setup-field-desc" className="data-annotation__setup-section-title">{lang === "zh" ? "字段解释" : "Field descriptions"}</h3>
          <div className="data-annotation__setup-field">
            <label htmlFor="generic-field-descriptions">{lang === "zh" ? "字段解释文件（可选，csv/txt，每行：字段名,描述）" : "Field description file (optional, csv/txt, one 'field,description' per line)"}</label>
            <input
              id="generic-field-descriptions"
              aria-label={lang === "zh" ? "字段解释文件" : "Field description file"}
              type="file"
              accept=".csv,.txt,.tsv,text/csv,text/plain"
              onChange={(event) => { void handleFieldDescriptionFile(event.target.files?.[0]); }}
            />
            {Object.keys(genericFieldDescriptions).length > 0
              ? <small>
                {lang === "zh"
                  ? `已解析 ${Object.keys(genericFieldDescriptions).length} 个字段说明，创建任务后同步到标注员工作区。`
                  : `${Object.keys(genericFieldDescriptions).length} field descriptions parsed; they sync to the annotator workspace after creation.`}
              </small>
              : <small>{lang === "zh" ? "上传后按列名自动匹配，匹配上的字段会在标注员工作区显示说明。" : "Uploaded rows are matched by column name; matched fields show their description in the annotator workspace."}</small>}
          </div>
        </section>

        <section className="data-annotation__setup-section" aria-labelledby="generic-setup-notes">
          <h3 id="generic-setup-notes" className="data-annotation__setup-section-title">{lang === "zh" ? "任务说明" : "Task instructions"}</h3>
          <div className="data-annotation__setup-field">
            <label htmlFor="generic-instructions">标注说明</label>
            <textarea id="generic-instructions" aria-label="标注说明" value={genericInstructions} onChange={(event) => setGenericInstructions(event.target.value)} rows={4} />
          </div>
          <div className="data-annotation__setup-field">
            <label htmlFor="generic-completion-criteria">{copy.completionCriteria}</label>
            <textarea id="generic-completion-criteria" aria-label={copy.completionCriteria} value={genericCompletionCriteria} onChange={(event) => setGenericCompletionCriteria(event.target.value)} rows={3} placeholder={copy.completionCriteriaPlaceholder} />
          </div>
        </section>
        </>}
        {labelMode === "automatic" && genericSetupStep === 2 && <div className="data-annotation__setup-step2">
          <div className="data-annotation__setup-step2-main">
          <div className="data-annotation__setup-field">
            <label id="generic-weak-supervision-label">{copy.weakSupervision}</label>
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }} role="radiogroup" aria-label={copy.weakSupervision}>
              {([
                { value: "no", title: copy.weakSupervisionNo, desc: copy.clusteringOffHint },
                { value: "yes", title: copy.weakSupervisionYes, desc: copy.clusteringOnHint },
              ] as Array<{ value: "yes" | "no"; title: string; desc: string }>).map((option) => {
                const selected = genericClustering === (option.value === "yes");
                return (
                  <button
                    key={option.value}
                    type="button"
                    role="radio"
                    aria-checked={selected}
                    disabled={!!genericDiscoveryTask}
                    onClick={() => {
                      const next = option.value === "yes";
                      if (next === genericClustering) return;
                      setGenericClustering(next);
                      // 切换弱监督清掉改名草稿与已存 schema：聚类流程在发现后重新定义
                      // 标签列，模型输出流程的改名 schema 与其机器键语义不同，不能跨用
                      setGenericAutoSchema(null);
                      setGenericLabelRenames({});
                    }}
                    style={{
                      flex: "1 1 300px",
                      maxWidth: 420,
                      textAlign: "left",
                      padding: "10px 12px",
                      borderRadius: 8,
                      cursor: "pointer",
                      border: selected ? "2px solid #2563eb" : "1px solid var(--border-default)",
                      background: selected ? "rgba(37, 99, 235, 0.10)" : "transparent",
                      color: "inherit",
                    }}
                  >
                    <div style={{ fontWeight: 650, marginBottom: 4 }}>{selected ? "✓ " : ""}{option.title}</div>
                    <div style={{ fontSize: 12, color: "var(--text-tertiary)" }}>{option.desc}</div>
                  </button>
                );
              })}
            </div>
          </div>
          {/* 模型与标签合同移入第二步（2026-12-07 用户需求）：仅在实际用到模型时
              出现——弱监督=否（模型输出=标签）或聚类特征来源=模型特征空间；
              弱监督=是+原始数据列时模型完全不参与，无模型也能建任务 */}
          {(!genericClustering || genericClusterSource === "model") && <section className="data-annotation__setup-section" aria-labelledby="generic-setup-model">
            <h3 id="generic-setup-model" className="data-annotation__setup-section-title">{lang === "zh" ? "模型与标签合同" : "Model and label contract"}</h3>
            <div className="data-annotation__setup-field">
              <label htmlFor="generic-model-version">已启用模型版本</label>
              <select id="generic-model-version" aria-label="已启用模型版本" value={genericModelVersionId} onChange={(event) => setGenericModelVersionId(event.target.value)} disabled={!genericModelVersions.length || !!genericDiscoveryTask}>
                <option value="">{genericModelVersions.length === 0 ? copy.noModelVersions : "请选择模型版本"}</option>
                {genericModelVersions.map((modelVersion) => <option value={modelVersion.id} key={modelVersion.id} disabled={modelVersion.selectable === false}>{modelVersion.model_name} · v{modelVersion.version_number}{modelVersion.selectable === false ? ` · ${modelIneligibleReasonText(modelVersion.ineligible_reason)}` : ""}{modelVersion.feature_engineering ? " · 特征工程" : ""}</option>)}
              </select>
              {selectedGenericModelVersion?.feature_engineering && (
                <p style={{ margin: "6px 0 0", fontSize: 12, lineHeight: 1.7, color: "#1668dc" }}>
                  {lang === "zh"
                    ? "该模型来自智能体任务，特征工程已随模型一并保存——任务执行时会自动按训练时的特征加工样本数据（缺特征列也能直接用），无需手工对齐。"
                    : "This model comes from an agent task with its feature engineering saved — samples will be transformed automatically before inference (missing feature columns are handled)."}
                </p>
              )}
            </div>
            {selectedGenericModelVersion && <div className="data-annotation__setup-field">
              <label>冻结标签合同</label>
              <div className="data-annotation__output-contract" aria-label="冻结标签合同">
                {selectedGenericOutputColumns.map((column) => <span key={column.machine_key}>{column.display_name} · {column.machine_key} · {column.value_type}</span>)}
              </div>
            </div>}
          </section>}
          {!genericClustering && selectedGenericModelVersion && (() => {
            const contractColumns = defaultLabelColumns(selectedGenericOutputColumns);
            return (
              <div className="data-annotation__setup-field" aria-label="标签列名称">
                <label>标签列名称（可选修改）</label>
                {contractColumns.map((column, index) => {
                  const value = genericLabelRenames[column.machine_key] ?? column.display_name;
                  return (
                    <div key={column.machine_key} className="data-annotation__strategy-library-row">
                      <input
                        aria-label={`标签列名称 ${index + 1}`}
                        value={value}
                        onChange={(event) => setGenericLabelRenames((current) => ({ ...current, [column.machine_key]: event.target.value }))}
                      />
                      <code style={{ fontSize: 12, color: "var(--text-tertiary)" }}>{column.machine_key}</code>
                    </div>
                  );
                })}
                <small>
                  {lang === "zh"
                    ? `模型按机器键（${selectedGenericOutputColumns.map((column) => column.machine_key).join("、")}）写入标签值，机器键不可改；左侧标签名称是验收后写入数据集的物理列名，可改为中文等。改名后点「保存标签名称」，创建任务时生效；不改名直接创建则沿用模型输出列名。`
                    : `The model writes label values by machine key (${selectedGenericOutputColumns.map((column) => column.machine_key).join(", ")}); the display name becomes the physical dataset column after acceptance. Save renamed names to apply, or create the task as-is to keep the contract names.`}
                </small>
                <div className="data-annotation__strategy-library-row">
                  <button type="button" className="ant-btn ant-btn-sm" onClick={() => { void saveContractLabelNames(); }}>
                    {lang === "zh" ? "保存标签名称" : "Save label names"}
                  </button>
                  {genericAutoSchema && (
                    <button type="button" className="ant-btn ant-btn-sm" onClick={() => { setGenericAutoSchema(null); setGenericLabelRenames({}); }}>
                      {lang === "zh" ? "恢复默认列名" : "Reset to default names"}
                    </button>
                  )}
                </div>
                {genericAutoSchema && <small>{lang === "zh" ? `已保存：创建任务将使用以上标签名称作为数据列名（schema ${genericAutoSchema.columns.length} 列）。` : `Saved: the task will use these names as dataset columns (${genericAutoSchema.columns.length} columns).`}</small>}
              </div>
            );
          })()}
          {genericClustering && (() => {
            const discoveryStatus = String(genericDiscoveryTask?.preview?.status ?? "");
            const discoveryBusy = Boolean(genericDiscoveryPreviewId) && !["completed", "ready", "failed", "cancelled"].includes(discoveryStatus);
            // 无模型任务（创建时未带模型）不能后补模型切到模型特征空间：
            // 模型版本在配置更新端点是冻结键（MODEL_VERSION_IMMUTABLE）
            const taskModelFrozen = Boolean(genericDiscoveryTask?.task_snapshot?.configuration?.model_version_id);
            const modelSourceDisabled = genericModelVersions.length === 0
              || (Boolean(genericDiscoveryTask) && !taskModelFrozen);
            const sourceOptions: Array<{ value: "raw" | "model"; title: string; desc: string }> = [
              {
                value: "raw",
                title: lang === "zh" ? "原始数据列（推荐默认）" : "Raw data columns (recommended)",
                desc: lang === "zh" ? "直接对源数据数值列等权聚类，不使用模型与特征重要性" : "Cluster numeric source columns with equal weights; no model involved",
              },
              {
                value: "model",
                title: lang === "zh" ? "模型特征空间" : "Model feature space",
                desc: lang === "zh"
                  ? (modelSourceDisabled
                    ? (genericModelVersions.length === 0
                      ? "暂无可用模型版本：请在模型库注册并审批启用后使用"
                      : "当前任务创建时未绑定模型，模型版本已冻结，不能后补切到模型特征空间")
                    : "按模型特征重要性加权；无监督模型没有特征重要性，不可用")
                  : "Weighted by model importance; unsupervised models have none",
              },
            ];
            const resetDiscoveryToCreate = (nextSource: "raw" | "model") => {
              setGenericClusterSource(nextSource);
              setGenericDiscoveryPreviewId(null);
              setGenericDiscoveryError(null);
              setGenericDiscoveryErrorCode(null);
              void switchClusterSource(nextSource);
            };
            return <div className="data-annotation__setup-field">
              <label>聚类特征来源</label>
              <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }} role="radiogroup" aria-label="聚类特征来源">
                {sourceOptions.map((option) => {
                  const selected = genericClusterSource === option.value;
                  const optionDisabled = discoveryBusy || (option.value === "model" && modelSourceDisabled);
                  return (
                    <button
                      key={option.value}
                      type="button"
                      role="radio"
                      aria-checked={selected}
                      disabled={optionDisabled}
                      onClick={() => resetDiscoveryToCreate(option.value)}
                      style={{
                        flex: "1 1 280px",
                        maxWidth: 380,
                        textAlign: "left",
                        padding: "10px 12px",
                        borderRadius: 8,
                        cursor: "pointer",
                        border: selected ? "2px solid #2563eb" : "1px solid var(--border-default)",
                        background: selected ? "rgba(37, 99, 235, 0.10)" : "transparent",
                        color: "inherit",
                      }}
                    >
                      <div style={{ fontWeight: 650, marginBottom: 4 }}>{selected ? "✓ " : ""}{option.title}</div>
                      <div style={{ fontSize: 12, color: "var(--text-tertiary)" }}>{option.desc}</div>
                    </button>
                  );
                })}
              </div>
              <small>
                {genericClusterSource === "raw"
                  ? (lang === "zh" ? "直接对源数据的数值列等权聚类，不使用模型与其特征重要性。" : "Cluster numeric source columns with equal weights; no model or importance involved.")
                  : (lang === "zh" ? "需要模型提供特征重要性：无监督模型没有特征重要性，会提示不能使用。" : "Requires model feature importance: unsupervised models have none and will be rejected.")}
              </small>
            </div>;
          })()}
          {genericClustering && <div className="data-annotation__setup-field">
            <label htmlFor="generic-cluster-method">{lang === "zh" ? "聚类方式" : "Clustering method"}</label>
            <select
              id="generic-cluster-method"
              aria-label={lang === "zh" ? "聚类方式" : "Clustering method"}
              value={genericClusterMethod}
              disabled={!!genericDiscoveryTask}
              onChange={(event) => setGenericClusterMethod(event.target.value as "weighted_kmeans" | "umap_hdbscan")}
            >
              <option value="weighted_kmeans">{lang === "zh" ? "加权 KMeans（轮廓系数自动选 K）" : "Weighted KMeans (silhouette K)"}</option>
              <option value="umap_hdbscan">{lang === "zh" ? "UMAP + HDBSCAN（密度聚类，自动定簇，可识别噪声点）" : "UMAP + HDBSCAN (density, auto K, noise)"}</option>
            </select>
            <small>
              {genericClusterMethod === "umap_hdbscan"
                ? (lang === "zh" ? "非线性降维 + 密度聚类，可发现任意形状簇；噪声点不进入任何簇、按 needs_review 处理。超过 2 万样本时按确定性抽样 2 万拟合、全量分配（硬上限 20 万）。" : "Non-linear embedding + density clustering; noise points stay unassigned. Scopes over 20k fit on a deterministic 20k sample and assign all rows (hard cap: 200k).")
                : (lang === "zh" ? "默认路线：全范围有界流式，K 由轮廓系数自动选择。" : "Default route: bounded streaming, silhouette-selected K.")}
            </small>
          </div>}
          {genericClustering && genericClusterMethod === "umap_hdbscan" && (
            <div className="data-annotation__setup-field" aria-label="密度聚类参数">
              <label>密度聚类参数（可选，留空用默认）</label>
              <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
                {[
                  { key: "n_neighbors", label: "近邻数", placeholder: "15" },
                  { key: "min_dist", label: "最小间距", placeholder: "0.1" },
                  { key: "n_components", label: "嵌入维度", placeholder: "8" },
                  { key: "min_cluster_size", label: "最小簇规模", placeholder: "20" },
                  { key: "min_samples", label: "核心点数", placeholder: "5" },
                ].map((item) => (
                  <label key={item.key} style={{ fontSize: 12, display: "flex", flexDirection: "column", gap: 2 }}>
                    {item.label}
                    <input
                      aria-label={`密度聚类参数 ${item.label}`}
                      value={genericClusterParams[item.key] ?? ""}
                      placeholder={item.placeholder}
                      disabled={!!genericDiscoveryTask}
                      onChange={(event) => setGenericClusterParams((current) => ({ ...current, [item.key]: event.target.value }))}
                      style={{ width: 96 }}
                    />
                  </label>
                ))}
              </div>
              <small>
                {lang === "zh"
                  ? "簇数过多时调大「最小簇规模」和「核心点数」可得到更少更大的簇；改参数后需重新生成预览（默认值：15 / 0.1 / 8 / 20 / 5）。"
                  : "Raise min cluster size / core points to get fewer, larger clusters; changing params requires regenerating the preview (defaults: 15 / 0.1 / 8 / 20 / 5)."}
              </small>
            </div>
          )}
          {genericFinalPreviewId && genericDiscoveryTask ? (
            <div className="data-annotation__setup-field" aria-label="最终预览">
              <label>最终预览</label>
                  {!genericFinalPreviewError && !["completed", "ready"].includes(String(genericDiscoveryTask.preview?.status)) && <div className="data-annotation__setup-field" aria-label="最终预览生成中"><small>最终预览生成中</small><PreviewProgress progress={Number(genericDiscoveryTask.preview?.progress) || 0} /></div>}
              {genericFinalPreviewError && <><p role="alert">{genericFinalPreviewError}</p><button type="button" className="ant-btn" onClick={() => {
                setGenericFinalPreviewError(null);
                const configHash = String(genericDiscoveryTask.task_snapshot?.config_hash || "sha256:task");
                void createAnnotationPreview(genericDiscoveryTask.id, genericDiscoveryTask.task_revision, configHash)
                  .then((preview) => {
                    setGenericFinalPreviewId(preview.preview_id);
                    setGenericFinalAttempt((value) => value + 1);
                  })
                  .catch((error) => setGenericFinalPreviewError(formatApiError(error, "最终预览生成失败")));
              }}>重试最终预览</button></>}
              {!genericFinalPreviewError && genericFinalReady && <small>{lang === "zh" ? "最终标签预览已完成，任务将自动开始执行。" : "The final label preview is complete; the task starts executing automatically."}</small>}
              {!genericFinalPreviewError && genericFinalSamples && (
                <div className="data-annotation__final-preview" aria-label="最终预览结果">
                  <strong>全量统计</strong>
                  <pre>{JSON.stringify(genericDiscoveryTask.preview?.summary || {}, null, 2)}</pre>
                  <strong>分页样本（{genericFinalSamples.items.length} / {genericFinalSamples.total}）</strong>
                  <div className="data-annotation__final-preview-samples">
                    {genericFinalSamples.items.map((sample) => (
                      <pre key={`${sample.sample_id}-${sample.row_index}`}>{JSON.stringify(sample.values, null, 2)}</pre>
                    ))}
                  </div>
                  {genericFinalSamples.next_cursor && <button type="button" className="ant-btn ant-btn-sm" onClick={() => void loadMoreGenericFinalSamples()} disabled={genericCreating}>加载更多预览样本</button>}
                </div>
              )}
            </div>
          ) : genericClustering && (genericDiscoveryTask ? (() => {
            // 发现预览分状态渲染：只有 queued/running 才显示「生成中」——
            // 失败/取消的预览（含失败处理器保底的 progress≥10）绝不能渲染成
            // 运行中（2026-12-03 用户实测：失败后仍显示假进度+无停止入口）。
            const discoveryStatus = String(genericDiscoveryTask.preview?.status ?? "");
            const discoveryRunning = Boolean(genericDiscoveryPreviewId)
              && !["completed", "ready", "failed", "cancelled"].includes(discoveryStatus);
            if (genericDiscoveryError) {
              const permanentImportanceError = genericDiscoveryErrorCode === "FEATURE_IMPORTANCE_UNAVAILABLE";
              return <div className="data-annotation__setup-field" aria-label="聚类预览失败">
                <label>{copy.clusterPreviewTitle}</label>
                <p role="alert">{genericDiscoveryError}</p>
                {permanentImportanceError
                  ? <div>
                      <small>该模型没有特征重要性，无法按模型特征空间聚类。点击下方按钮改用「原始数据列」聚类（在当前任务上重新生成预览，不新建任务），或返回上一步更换监督模型。</small>
                      <button type="button" className="ant-btn" disabled={genericSourceUpdating} onClick={() => {
                        // 永久性配置错误重试无意义：原位切到原始数据列（与来源卡片
                        // 同一 switchClusterSource 路径），同一任务上重新生成预览，
                        // 不再新建任务（2026-12-04 用户反馈：一个操作堆出两个任务）
                        void switchClusterSource("raw");
                      }}>{genericSourceUpdating ? "来源切换中..." : "切换为「原始数据列」重新聚类"}</button>
                    </div>
                  : <button type="button" className="ant-btn" onClick={() => {
                      setGenericDiscoveryError(null);
                      setGenericDiscoveryErrorCode(null);
                      const configHash = String(genericDiscoveryTask.task_snapshot?.config_hash || "sha256:task");
                      void createAnnotationPreview(genericDiscoveryTask.id, genericDiscoveryTask.task_revision, configHash)
                        .then((preview) => setGenericDiscoveryPreviewId(preview.preview_id))
                        .catch((error) => setGenericDiscoveryError(formatApiError(error, copy.clusterPreviewFailed)));
                    }}>{copy.retryClusterPreview}</button>}
              </div>;
            }
            if (["failed", "cancelled"].includes(discoveryStatus)) {
              const failedMessage = String(genericDiscoveryTask.preview?.error?.message || genericDiscoveryTask.preview?.error_code || copy.clusterPreviewFailed);
              return <div className="data-annotation__setup-field" aria-label="聚类预览失败">
                <label>{copy.clusterPreviewTitle}</label>
                <p role="alert">{failedMessage}</p>
              </div>;
            }
            if (["completed", "ready"].includes(discoveryStatus)) {
              const excludedInfo = (genericDiscoveryTask.preview?.summary as { cluster_excluded?: { count?: number; sample_ids?: string[] } } | undefined)?.cluster_excluded;
              return <>
                  {excludedInfo && (excludedInfo.count || 0) > 0 && (
                    <div className="data-annotation__setup-field" role="status" aria-label="弃用样本提示">
                      <p style={{ margin: "4px 0", fontSize: 12, lineHeight: 1.7, color: "#b45309" }}>
                        {lang === "zh"
                          ? `已弃用 ${excludedInfo.count} 条不可用样本（含无限大/无限小等非法值或缺失值）：这些样本不参与聚类，按策略的兜底值或人工复核处理；原始数据未做任何改动。`
                          : `${excludedInfo.count} unusable sample(s) (infinite/invalid/missing values) were excluded from clustering; they fall back to the strategy's default values or manual review. Original data untouched.`}
                      </p>
                    </div>
                  )}
                  {(() => {
                    // 簇数过多提示（2026-12-04 用户实测 v6 5431 行 UMAP 产出 121 簇，
                    // 而数据自然粒度只有 24 种力矩规格）：密度聚类的宽松密度定义会
                    // 把规格内微小波动切成独立密度岛——对标注场景不可用（逐簇映射
                    // 无法维护），提示改用加权 KMeans 或缩小样本范围。不动算法默认
                    // 值（那套参数按报告级数据调的，本提示只给决策依据）。
                    const clusterCount = clusterOptionsForTask(genericDiscoveryTask).length;
                    if (clusterCount <= 60) return null;
                    return <div className="data-annotation__setup-field" role="alert" aria-label="簇数过多提示">
                      <p style={{ margin: "4px 0", fontSize: 12, lineHeight: 1.7, color: "#b45309" }}>
                        {lang === "zh"
                          ? `本次聚类产生了 ${clusterCount} 个簇（样本 ${String(genericDiscoveryTask.preview?.summary?.sample_count ?? "")} 条）：簇数过多通常意味着聚类粒度过细，逐簇配置标注策略会很难维护。建议改用「加权 KMeans（轮廓系数自动选 K）」（同数据通常得到个位数簇），或用「按条件筛选」缩小样本范围后重试。`
                          : `This clustering produced ${clusterCount} clusters; too many clusters usually means over-fine granularity and makes per-cluster strategy mapping hard to maintain. Consider switching to Weighted KMeans (silhouette-selected K) or narrowing the sample scope.`}
                      </p>
                    </div>;
                  })()}
                  <div className="data-annotation__setup-field">
                    <ClusterPreviewPanel
                      clusters={clusterOptionsForTask(genericDiscoveryTask)}
                      evaluation={clusterEvaluationForTask(genericDiscoveryTask)}
                      lang={lang}
                    />
                    <div className="data-annotation__cluster-split">
                      {genericAutoSchema
                        ? <AutomaticAnnotationStrategyEditor
                            idPrefix="generic-setup-automatic"
                            columns={effectiveAutoColumns}
                            sourceColumns={(genericVersions.find((item) => item.id === genericVersionId)?.columns || []).map((column) => ({ name: column.name, dtype: column.dtype }))}
                            clusters={clusterOptionsForTask(genericDiscoveryTask)}
                            value={genericAutomaticDraft}
                            onChange={setGenericAutomaticDraft}
                          />
                        : <div className="data-annotation__strategy-locked" aria-label={lang === "zh" ? "自动标注策略未解锁" : "Strategy locked"}>
                            <h4>{lang === "zh" ? "自动标注策略" : "Automatic strategy"}</h4>
                            <p>{lang === "zh" ? "请先在右侧填写「标签列定义」并保存 schema，之后才能配置自动标注策略。" : "Define and save the label schema on the right before configuring the automatic strategy."}</p>
                          </div>}
                      <div className="data-annotation__setup-field" aria-label={lang === "zh" ? "标签与策略库" : "Labels and strategy library"}>
                        <LabelSchemaEditor
                          showPurpose={false}
                          initialColumns={genericAutoSchema?.columns || defaultLabelColumns(selectedGenericOutputColumns)}
                          onSave={(columns) => { void saveGenericAutoSchema(columns); }}
                        />
                        {genericAutoSchema && <small>{lang === "zh" ? `已保存 schema（${genericAutoSchema.columns.length} 列），保存策略时将绑定这些标签列。` : `Saved schema (${genericAutoSchema.columns.length} columns); saving the strategy will bind these label columns.`}</small>}
                        <div className="data-annotation__strategy-library" aria-label={lang === "zh" ? "策略库" : "Strategy library"}>
                          <div className="data-annotation__setup-field">
                            <label htmlFor="generic-strategy-name">{lang === "zh" ? "保存策略" : "Save strategy"}</label>
                            <div className="data-annotation__strategy-library-row">
                              <input id="generic-strategy-name" aria-label={lang === "zh" ? "策略名称" : "Strategy name"} value={genericStrategyName} onChange={(event) => setGenericStrategyName(event.target.value)} placeholder={lang === "zh" ? "策略名称" : "Strategy name"} />
                              <button type="button" className="ant-btn ant-btn-sm" onClick={() => void saveStrategyDraftToLibrary()} disabled={genericStrategySaving}>{genericStrategySaving ? (lang === "zh" ? "保存中..." : "Saving...") : (lang === "zh" ? "保存策略" : "Save")}</button>
                            </div>
                            <small>{lang === "zh" ? "保存当前页面中配置的自动标注策略，便于复用。" : "Save the strategy configured on this page for reuse."}</small>
                          </div>
                          <div className="data-annotation__setup-field">
                            <label htmlFor="generic-strategy-import">{lang === "zh" ? "导入策略" : "Import strategy"}</label>
                            <div className="data-annotation__strategy-library-row">
                              <select id="generic-strategy-import" aria-label={lang === "zh" ? "已保存策略" : "Saved strategies"} value={genericImportStrategyId} onChange={(event) => setGenericImportStrategyId(event.target.value)}>
                                <option value="">{lang === "zh" ? "选择已保存策略" : "Select a saved strategy"}</option>
                                {genericSavedStrategies.map((item) => <option value={item.id} key={item.id}>{item.name}</option>)}
                              </select>
                              <button type="button" className="ant-btn ant-btn-sm" onClick={importStrategyDraftFromLibrary} disabled={!genericSavedStrategies.length}>{lang === "zh" ? "导入策略" : "Import"}</button>
                            </div>
                            <small>{lang === "zh" ? "将已保存的策略导入到左侧自动标注策略配置。" : "Import a saved strategy into the strategy editor on the left."}</small>
                          </div>
                        </div>
                      </div>
                    </div>
                    <small>{copy.clusterPreviewReadyHint}</small>
                  </div>
                </>;
            }
            if (discoveryRunning) {
              // 运行态卡片：统一进度组件（进度条+百分比+耗时提示）。此分支曾在
              // 重构中丢失（previewId 存在且 running 时 IIFE 落到 return null，
              // 整个聚类预览区消失——2026-12-04 用户实测截图）
              return <div className="data-annotation__setup-field" aria-label="聚类预览生成中">
                <label>{copy.clusterPreviewTitle}</label>
                <PreviewProgress progress={Number(genericDiscoveryTask.preview?.progress) || 0} />
              </div>;
            }
            if (!genericDiscoveryPreviewId) {
              // 已有发现任务但尚未生成预览（来源刚切换/上次失败）：同一任务上
              // 重新生成预览，不再新建任务（2026-12-04 用户反馈）
              return <div className="data-annotation__setup-field" aria-label="聚类预览">
                <label>{copy.clusterPreviewTitle}</label>
                <button
                  type="button"
                  className="ant-btn"
                  onClick={() => {
                    const configHash = String(genericDiscoveryTask.task_snapshot?.config_hash || "sha256:task");
                    void createAnnotationPreview(genericDiscoveryTask.id, genericDiscoveryTask.task_revision, configHash)
                      .then((preview) => setGenericDiscoveryPreviewId(preview.preview_id))
                      .catch((error) => setGenericDiscoveryError(formatApiError(error, copy.clusterPreviewFailed)));
                  }}
                  disabled={genericSourceUpdating || genericCreating}
                >
                  {genericSourceUpdating ? "来源切换中..." : copy.generateClusters}
                </button>
                <small>{copy.discoveryHint}</small>
              </div>;
            }
            return null;
          })() : <div className="data-annotation__setup-field" aria-label="聚类预览">
              <label>{copy.clusterPreviewTitle}</label>
              <button type="button" className="ant-btn" onClick={() => void startGenericDiscovery()} disabled={genericSetupBasicsIncomplete || genericCreating}>
                {genericCreating ? copy.clusterPreviewRunning : copy.generateClusters}
              </button>
              {genericDiscoveryError && <p role="alert">{genericDiscoveryError}</p>}
              <small>{copy.discoveryHint}</small>
            </div>)}
          </div>
          <aside className="data-annotation__contract-aside" aria-label={lang === "zh" ? "冻结契约摘要" : "Frozen contract summary"}>
            <h4>{lang === "zh" ? "冻结契约摘要" : "Frozen contract"}</h4>
            {(() => {
              const selectedGenericVersion = genericVersions.find((item) => item.id === genericVersionId);
              return <>
                <div className="data-annotation__contract-row"><span>{lang === "zh" ? "任务名称" : "Task name"}</span><b>{genericTaskName.trim() || "—"}</b></div>
                <div className="data-annotation__contract-row"><span>{lang === "zh" ? "数据版本" : "Data version"}</span><b>{selectedGenericVersion ? `${selectedGenericVersion.source_name || `v${selectedGenericVersion.version}`} · ${selectedGenericVersion.row_count} ${copy.rows}` : "—"}</b></div>
                <div className="data-annotation__contract-row"><span>{lang === "zh" ? "模型版本" : "Model version"}</span><b>{selectedGenericModelVersion ? `${selectedGenericModelVersion.model_name} · v${selectedGenericModelVersion.version_number}` : "—"}</b></div>
                <div className="data-annotation__contract-row"><span>{lang === "zh" ? "样本范围" : "Sample scope"}</span><b>{genericScopeMode === "all" ? copy.scopeAll : `${copy.scopeFilter} · ${genericScopeConditions.length} ${lang === "zh" ? "个条件" : "conditions"}`}</b></div>
                <div className="data-annotation__contract-row"><span>{lang === "zh" ? "输出列" : "Output columns"}</span><b>{effectiveAutoColumns.length ? effectiveAutoColumns.map((column) => column.display_name).join(" / ") : "—"}</b></div>
                <div className="data-annotation__contract-row"><span>{lang === "zh" ? "契约状态" : "Contract"}</span><b className="data-annotation__contract-status">{selectedGenericModelVersion ? (lang === "zh" ? "已冻结" : "Frozen") : "—"}</b></div>
                <p className="data-annotation__contract-hint">{lang === "zh" ? "第 1 步已锁定的信息在此常驻展示，避免跨步骤来回切换。" : "Step 1 selections stay visible here."}</p>
              </>;
            })()}
          </aside>
        </div>}
        <div className="data-annotation__setup-footer data-annotation__setup-footer--centered">
          {labelMode === "automatic" && genericSetupStep === 2 && <button type="button" className="ant-btn" onClick={() => setGenericSetupStep(1)}>{copy.prevStep}</button>}
          {labelMode === "automatic" && genericSetupStep === 1
            ? <button type="button" className="ant-btn ant-btn-primary" onClick={() => setGenericSetupStep(2)} disabled={genericSetupBasicsIncomplete}>{copy.nextStep}</button>
            : labelMode === "automatic" && genericFinalPreviewId && genericDiscoveryTask
              ? <button type="button" className="ant-btn ant-btn-primary" onClick={() => { resetGenericScopeDraft(); returnToTaskList(); }} disabled={genericCreating}>
                  {lang === "zh" ? "返回任务列表" : "Back to task list"}
                </button>
            : labelMode === "automatic" && genericClustering
              ? (genericDiscoveryTask
                  ? <button type="button" className="ant-btn ant-btn-primary" onClick={() => void saveGenericStrategy()} disabled={!genericDiscoveryPreviewId || !["completed", "ready"].includes(String(genericDiscoveryTask.preview?.status)) || genericCreating || !genericAutoSchema}>
                      {genericCreating ? "保存中..." : copy.saveStrategy}
                    </button>
                  : <button type="button" className="ant-btn ant-btn-primary" onClick={() => void startGenericDiscovery()} disabled={genericSetupBasicsIncomplete || genericCreating}>
                      {genericCreating ? copy.clusterPreviewRunning : copy.generateClusters}
                    </button>)
              : <button type="button" className="ant-btn ant-btn-primary" onClick={() => void createGenericTaskFromSetup()} disabled={genericSetupBasicsIncomplete || genericCreating || (labelMode === "manual" && !genericManualSchema)} title={labelMode === "manual" && !genericManualSchema ? "请先保存标签列定义" : undefined}>
                  {genericCreating ? "创建中..." : "创建通用任务"}
                </button>}
        </div>
      </section>
    </>
  );

  const workspaceView = (
    <>
      <div className="spot-weld-annotation__topbar">
        <div className="spot-weld-annotation__crumb" aria-label={lang === "zh" ? "任务位置" : "Task location"}>
          <span>{t.spotWeld.title}</span>
          <span className="spot-weld-annotation__crumb-sep" aria-hidden="true">/</span>
          <strong>{selectedRun ? selectedRun.id.slice(0, 8) : (selectedProject?.name || "—")}</strong>
          {selectedRun && <Tag color={runStatusColor(selectedRun)}>{runStatusText(selectedRun, lang)}</Tag>}
        </div>
        <div className="spot-weld-annotation__actions">
          <button type="button" className="ant-btn" aria-label={copy.backToTasks} onClick={returnToTaskList}>{copy.backToTasks}</button>
          {projectId && selectedRun && <Dropdown trigger={["click"]} disabled={downloadingAnnotationExport} menu={{ items: [{ key: "csv", label: "CSV" }, { key: "xlsx", label: "XLSX" }], onClick: ({ key }) => { void downloadAnnotations(key as "csv" | "xlsx"); } }}>
            <button type="button" className="ant-btn" aria-label={copy.export} disabled={downloadingAnnotationExport}><DownloadOutlined />{copy.export}</button>
          </Dropdown>}
          {projectId && selectedRun?.status === "completed" && <button type="button" className="ant-btn" aria-label={copy.saveToData} onClick={() => void saveToDataManagement()} disabled={!canLabel || savingLabeledDataset}>{savingLabeledDataset ? copy.saving : copy.saveToData}</button>}
          <Tooltip title={copy.refreshTasks}><button type="button" className="ant-btn ant-btn-icon-only" aria-label={copy.refreshTasks} onClick={() => { void refreshRuns(); }} disabled={loadingRuns}><ReloadOutlined /></button></Tooltip>
        </div>
      </div>
      <div className="spot-weld-annotation__metabar">
        <span className="spot-weld-annotation__meta-item">{lang === "zh" ? "模式" : "Mode"} <b>{selectedRun?.label_mode === "manual" ? copy.manual : copy.automatic}</b></span>
        <span className="spot-weld-annotation__meta-item">{lang === "zh" ? "样本" : "Samples"} <b>{samples.length} {copy.rows}</b></span>
        {selectedRun && selectedRun.annotation_progress && (
          <span className="spot-weld-annotation__meta-item spot-weld-annotation__meta-progress">
            {lang === "zh" ? "进度" : "Progress"}
            <span className="spot-weld-annotation__progress-track" aria-hidden="true"><i style={{ width: `${Math.min(100, Math.max(0, Number(selectedRun.annotation_progress.percent) || 0))}%` }} /></span>
            <b>{Number(selectedRun.annotation_progress.percent) || 0}%</b>
          </span>
        )}
      </div>
      <div className="spot-weld-annotation__workspace spot-weld-annotation__workspace--detail">
        <section className="spot-weld-annotation__region spot-weld-annotation__queue" aria-labelledby="spot-weld-queue-title">
          <div className="spot-weld-annotation__region-head"><h3 id="spot-weld-queue-title">{copy.sampleQueue}</h3><div className="spot-weld-annotation__queue-meta"><Tag>{samples.length} {copy.rows}</Tag>{selectedRun && <Tag color="blue">{annotationProgressText(selectedRun)}</Tag>}</div></div>
          {loadingRuns || loadingSamples ? <Spin /> : samples.length === 0 ? <Empty description={copy.noSamples} /> : (
            <div className="spot-weld-annotation__sample-list">
              {samples.map((sample) => <button type="button" className={`spot-weld-annotation__sample ${selected?.id === sample.id ? "is-selected" : ""}`} key={sample.id} onClick={() => selectSample(sample)} aria-label={sample.display_id}>
                <span><strong>{sample.display_id}</strong><small>{copy.row.replace("{index}", String(sample.source_row_index ?? "-"))}</small></span>
                <Tag color={selectedRun?.label_mode === "manual" ? undefined : warningColor[sample.warning_level || "none"]}>{qualityLabelText(sample.current_label || sample.automatic_label) || copy.unlabelled}</Tag>
              </button>)}
            </div>
          )}
        </section>
        <section className="spot-weld-annotation__region spot-weld-annotation__detail" aria-labelledby="spot-weld-detail-title">
          <div className="spot-weld-annotation__region-head"><h3 id="spot-weld-detail-title">{copy.sampleDetail}</h3>{selectedRun && <Tag color={runStatusColor(selectedRun)}>{runStatusText(selectedRun, lang)}</Tag>}</div>
          {loadingDetail ? <Spin /> : !selected ? <Empty description={copy.selectSample} /> : <>
            <section className="spot-weld-annotation__label-editor" aria-label={copy.humanLabel}>
              <div className="spot-weld-annotation__label-head">
                <div className="spot-weld-annotation__subhead"><h4>{labelHeadingForRun(selectedRun, copy)}</h4><small>{savingLabel ? copy.saving : label ? copy.selectedSaved : copy.unlabelled}</small></div>
                <div className="spot-weld-annotation__label-head-actions">
                  {selectedRun?.target_schema?.dtype && <Tag color="blue">{copy.type}: {selectedRun.target_schema.dtype}</Tag>}
                  <button type="button" className="ant-btn" aria-label={copy.edit} onClick={() => setEditingLabelList((current) => !current)} disabled={!canLabel || savingLabel}>{editingLabelList ? copy.done : copy.edit}</button>
                </div>
              </div>
              <div className="spot-weld-annotation__label-options" role="group" aria-label={copy.labelOptions} style={labelOptionsStyle}>
                {labelOptions.map(([value, text]) => <span className="spot-weld-annotation__label-item" key={value}>
                  <button type="button" className={`spot-weld-annotation__label-option ${label === value ? "is-selected" : ""}`} aria-pressed={label === value} onClick={() => void saveLabel(value)} disabled={!canLabel || savingLabel}>{text}</button>
                  {editingLabelList && <button type="button" className="ant-btn ant-btn-icon-only ant-btn-danger-icon spot-weld-annotation__label-remove" aria-label={lang === "zh" ? `删除人工标签 ${text}` : `${copy.deleteCondition} ${text}`} onClick={() => removeLabelOption(value, text)} disabled={!canLabel || savingLabel}><DeleteOutlined /></button>}
                </span>)}
              </div>
              {editingLabelList && <div className="spot-weld-annotation__label-list-editor">
                <input aria-label={copy.newLabel} value={newLabelText} onChange={(event) => setNewLabelText(event.target.value)} placeholder={copy.inputNewLabel} onKeyDown={(event) => { if (event.key === "Enter") addLabelOption(); }} />
                <button type="button" className="ant-btn" onClick={addLabelOption} disabled={!canLabel || savingLabel || !newLabelText.trim()}>{copy.addLabel}</button>
              </div>}
              <div className="spot-weld-annotation__label-footer"><small className="spot-weld-annotation__status">{copy.status}: {selected.review_status || copy.pendingReview}</small><small>{copy.overrideHint}</small></div>
            </section>
            <section className="spot-weld-annotation__raw-data" aria-labelledby="spot-weld-raw-data-title">
              <div className="spot-weld-annotation__subhead"><h4 id="spot-weld-raw-data-title">{copy.sampleData}</h4><small>{copy.fieldsCount.replace("{count}", String(Object.keys(selected.table_values || {}).length))}</small></div>
              <div className="spot-weld-annotation__raw-data-list">
                {Object.entries(selected.table_values || {}).map(([name, value]) => {
                  return <div className="spot-weld-annotation__raw-data-row" key={name}><span>{name}</span><strong>{fullSampleValue(value)}</strong></div>;
                })}
                <div className="spot-weld-annotation__raw-data-row"><span>{copy.label}</span><strong>{label ? qualityLabelText(label) : copy.unlabelled}</strong></div>
              </div>
            </section>
          </>}
        </section>
      </div>
    </>
  );

  return (
    <AppLayout>
      <div className="page-shell fade-in spot-weld-annotation">
        {isTaskList ? (loadingProjects ? <div className="data-annotation__loading"><Spin /></div> : tasksView) : isSetup ? (loadingProjects ? <div className="data-annotation__loading"><Spin /></div> : genericSetupView) : workspaceView}
      </div>
    </AppLayout>
  );
}
