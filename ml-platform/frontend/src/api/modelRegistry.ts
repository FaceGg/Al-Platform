import apiClient from "./client";

export type ProjectRole = "owner" | "editor" | "operator" | "viewer";
export type ModelSourceKind = "platform_joblib" | "onnx_artifact";
export type ApprovalStatus = "pending" | "approved" | "rejected" | "archived";
export type DesiredState = "stopped" | "running";
export type ObservedState = "stopped" | "starting" | "running" | "stopping" | "failed";

export interface ProjectOption {
  id: string;
  name: string;
  project_role: ProjectRole;
}

export interface FeatureField {
  name: string;
  dtype: string;
}

export interface OutputSchema {
  name: string;
  dtype: string;
  // "anomaly" 是后端真实产出的 task 值（异常检测版本 output_schema.task=anomaly，
  // 见 model_registry.py 的 recalibrate/挂载前置校验）——2026-11-15 第十一轮补。
  task: "classification" | "regression" | "anomaly";
}

export interface RegisteredModel {
  id: string;
  project_id: string;
  name: string;
  description: string;
  latest_version: number | null;
  latest_approval_status: ApprovalStatus | null;
  created_at: string | null;
}

export interface ModelVersion {
  id: string;
  registered_model_id: string;
  version_number: number;
  source_kind: ModelSourceKind;
  framework: string;
  algorithm: string;
  feature_schema: FeatureField[];
  output_schema: OutputSchema;
  metrics: Record<string, number | string | boolean | null>;
  conversion_metadata: Record<string, unknown>;
  approval_status: ApprovalStatus;
  approval_comment: string;
  created_at: string | null;
}

export interface InferenceDeployment {
  id: string;
  project_id: string;
  name: string;
  model_version_id: string;
  desired_state: DesiredState;
  observed_state: ObservedState;
  last_error_code: string | null;
  last_checked_at: string | null;
  created_at: string | null;
}

export type RecordValue = string | number | boolean;
export type InferenceRecord = Record<string, RecordValue>;

export interface PredictionResult {
  deployment_id: string;
  model_version_id: string;
  version_number: number;
  predictions: unknown[];
  probabilities?: unknown[];
  duration_ms: number;
}

export type RolloutStrategy = "immediate" | "canary" | "rolling";
export type RolloutState = "pending" | "preloading" | "progressing" | "paused" | "completed" | "failed" | "rolled_back";
export type RevisionStatus = "draft" | "candidate" | "stable" | "superseded" | "failed";

export interface DeploymentTarget {
  model_version_id: string;
  weight_bps: number;
}

export interface DeploymentRevision {
  id: string;
  deployment_id: string;
  revision_number: number;
  strategy: RolloutStrategy;
  status: RevisionStatus;
  targets: DeploymentTarget[];
  created_at: string | null;
  activated_at: string | null;
}

export interface DeploymentRollout {
  id: string;
  deployment_id: string;
  from_revision_id: string | null;
  to_revision_id: string;
  state: RolloutState;
  current_step: number;
  lock_version: number;
  step_schedule: number[];
  thresholds: Record<string, number>;
  last_error_code: string | null;
  created_at: string | null;
  started_at: string | null;
  completed_at: string | null;
  targets: DeploymentTarget[];
}

export interface InferenceApiKey {
  id: string;
  prefix: string;
  scopes: string[];
  expires_at: string | null;
  last_used_at: string | null;
  revoked_at: string | null;
  created_at: string | null;
}

export interface CreatedInferenceApiKey extends InferenceApiKey {
  plaintext: string;
}

export interface InferenceMetricBucket {
  bucket_start: string;
  request_count: number;
  success_count: number;
  error_count: number;
  limited_count: number;
  load_failure_count: number;
  latency_buckets: Record<string, number>;
  traffic_weights: Record<string, number>;
}

export interface InferenceMetricSummary {
  request_count: number;
  success_count?: number;
  error_count: number;
  limited_count?: number;
  load_failure_count?: number;
  average_batch_size?: number;
  average_latency_ms?: number;
  max_latency_ms?: number;
  p50_latency_ms?: number | null;
  p95_latency_ms?: number | null;
  p99_latency_ms?: number | null;
  latency_buckets?: Record<string, number>;
  traffic_weights?: Record<string, number>;
}

export interface InferenceMetricPage {
  items: InferenceMetricBucket[];
  summary: InferenceMetricSummary;
  page: number;
  page_size: number;
}

export interface InferenceRequestLog {
  id: string;
  request_id: string;
  deployment_id: string;
  revision_id: string | null;
  model_version_id: string | null;
  api_key_id: string | null;
  batch_size: number;
  duration_ms: number;
  status: "success" | "error" | "limited";
  error_code: string | null;
  occurred_at: string;
  expires_at: string;
}

export interface InferenceRequestLogPage {
  items: InferenceRequestLog[];
  page: number;
  page_size: number;
}

export interface ModelCard {
  id: string;
  model_version_id: string;
  operational_guidance: string;
  guidance_revision: number;
  approval_status: ApprovalStatus;
  release_status: string;
  created_at: string | null;
  updated_at: string | null;
}

export interface InferenceQuery {
  since: string;
  until: string;
  page?: number;
  page_size?: number;
}

export interface ListResponse<T> {
  items: T[];
  total: number;
}

function normalizeList<T>(data: unknown): T[] {
  if (Array.isArray(data)) return data as T[];
  if (data && typeof data === "object" && Array.isArray((data as { items?: unknown }).items)) {
    return (data as { items: T[] }).items;
  }
  return [];
}

function normalizePagedList<T>(data: unknown): ListResponse<T> {
  if (Array.isArray(data)) return { items: data as T[], total: data.length };
  if (data && typeof data === "object") {
    const value = data as { items?: unknown; total?: unknown };
    if (Array.isArray(value.items) && typeof value.total === "number") {
      return { items: value.items as T[], total: value.total };
    }
  }
  return { items: [], total: 0 };
}

function commandPayload(lockVersion?: number): { expected_lock_version?: number } {
  return lockVersion === undefined ? {} : { expected_lock_version: lockVersion };
}

const METRIC_PAGE_SIZE = 200;
const LATENCY_BOUNDARIES = [5, 10, 25, 50, 100, 250, 500, 1000, 2500, 5000] as const;

function metricPercentile(histogram: Record<string, number>, percentile: number): number | null {
  const total = Object.values(histogram).reduce((sum, count) => sum + Math.max(0, count), 0);
  if (total === 0) return null;
  const threshold = Math.ceil(total * percentile);
  let seen = 0;
  for (const boundary of LATENCY_BOUNDARIES) {
    seen += Math.max(0, histogram[String(boundary)] || 0);
    if (seen >= threshold) return boundary;
  }
  return LATENCY_BOUNDARIES[LATENCY_BOUNDARIES.length - 1];
}

function summarizeMetricBuckets(items: InferenceMetricBucket[]): InferenceMetricSummary {
  const latencyBuckets: Record<string, number> = {};
  let trafficWeights: Record<string, number> = {};
  let requestCount = 0;
  let successCount = 0;
  let errorCount = 0;
  let limitedCount = 0;
  let loadFailureCount = 0;

  for (const bucket of items) {
    requestCount += bucket.request_count || 0;
    successCount += bucket.success_count || 0;
    errorCount += bucket.error_count || 0;
    limitedCount += bucket.limited_count || 0;
    loadFailureCount += bucket.load_failure_count || 0;
    for (const [boundary, count] of Object.entries(bucket.latency_buckets || {})) {
      latencyBuckets[boundary] = (latencyBuckets[boundary] || 0) + Math.max(0, count || 0);
    }
    if (Object.keys(bucket.traffic_weights || {}).length > 0) trafficWeights = bucket.traffic_weights;
  }

  return {
    request_count: requestCount,
    success_count: successCount,
    error_count: errorCount,
    limited_count: limitedCount,
    load_failure_count: loadFailureCount,
    latency_buckets: latencyBuckets,
    p50_latency_ms: metricPercentile(latencyBuckets, 0.5),
    p95_latency_ms: metricPercentile(latencyBuckets, 0.95),
    p99_latency_ms: metricPercentile(latencyBuckets, 0.99),
    traffic_weights: trafficWeights,
  };
}

export async function listRegisteredModels(projectId: string): Promise<RegisteredModel[]> {
  const response = await apiClient.get(`/projects/${projectId}/registered-models`);
  return normalizeList<RegisteredModel>(response.data);
}

export async function createRegisteredModel(
  projectId: string,
  payload: { name: string; description: string },
): Promise<RegisteredModel> {
  const response = await apiClient.post(`/projects/${projectId}/registered-models`, payload);
  return response.data;
}

export async function listModelVersions(modelId: string): Promise<ModelVersion[]> {
  const response = await apiClient.get(`/registered-models/${modelId}/versions`);
  return normalizeList<ModelVersion>(response.data);
}

export async function registerPlatformVersion(
  modelId: string,
  sourceModelLibraryId: string,
): Promise<ModelVersion> {
  const response = await apiClient.post(`/registered-models/${modelId}/versions`, {
    source_kind: "platform_joblib",
    source_model_library_id: sourceModelLibraryId,
  });
  return response.data;
}

export interface AutoMLRegistrationResponse {
  created: boolean;
  registered_model: RegisteredModel;
  version: ModelVersion;
}

export async function registerAutoMLResult(
  projectId: string,
  jobId: string,
  algorithmId: string,
): Promise<AutoMLRegistrationResponse> {
  const response = await apiClient.post(
    `/projects/${encodeURIComponent(projectId)}/automl-jobs/${encodeURIComponent(jobId)}/results/${encodeURIComponent(algorithmId)}/register`,
  );
  return response.data;
}

export async function uploadOnnxArtifact(projectId: string, file: File) {
  const body = new FormData();
  body.append("file", file);
  const response = await apiClient.post(`/projects/${projectId}/model-artifacts`, body);
  return response.data as { id: string; name: string; format: string; file_size: number; sha256: string };
}

export async function registerOnnxVersion(
  modelId: string,
  payload: {
    source_artifact_id: string;
    feature_schema: FeatureField[];
    output_schema: OutputSchema;
  },
): Promise<ModelVersion> {
  const response = await apiClient.post(`/registered-models/${modelId}/versions`, {
    source_kind: "onnx_artifact",
    ...payload,
  });
  return response.data;
}

export async function approveModelVersion(versionId: string, comment = ""): Promise<ModelVersion> {
  const response = await apiClient.post(`/model-versions/${versionId}/approve`, { comment });
  return response.data;
}

export async function rejectModelVersion(versionId: string, comment: string): Promise<ModelVersion> {
  const response = await apiClient.post(`/model-versions/${versionId}/reject`, { comment });
  return response.data;
}

export async function listDeployments(projectId: string): Promise<InferenceDeployment[]> {
  const response = await apiClient.get(`/projects/${projectId}/inference-deployments`);
  return normalizeList<InferenceDeployment>(response.data);
}

export async function createDeployment(
  projectId: string,
  payload: { name: string; model_version_id: string },
): Promise<InferenceDeployment> {
  const response = await apiClient.post(`/projects/${projectId}/inference-deployments`, payload);
  return response.data;
}

export async function deleteRegisteredModel(modelId: string): Promise<{ id: string }> {
  const response = await apiClient.delete(`/registered-models/${modelId}`);
  return response.data;
}

export async function deleteDeployment(deploymentId: string): Promise<{ id: string }> {
  const response = await apiClient.delete(`/inference-deployments/${deploymentId}`);
  return response.data;
}

export async function startDeployment(deploymentId: string): Promise<InferenceDeployment> {
  const response = await apiClient.post(`/inference-deployments/${deploymentId}/start`);
  return response.data;
}

export async function stopDeployment(deploymentId: string): Promise<InferenceDeployment> {
  const response = await apiClient.post(`/inference-deployments/${deploymentId}/stop`);
  return response.data;
}

export async function predictDeployment(
  deploymentId: string,
  records: InferenceRecord[],
  context?: InferenceRecord,
): Promise<PredictionResult> {
  const payload: { records: InferenceRecord[]; context?: InferenceRecord[] } = { records };
  if (context) payload.context = [context];
  const response = await apiClient.post(`/inference-deployments/${deploymentId}/predict`, payload);
  return response.data;
}

export async function createRollout(
  deploymentId: string,
  payload: { strategy: RolloutStrategy; targets: DeploymentTarget[]; step_schedule?: number[]; max_error_rate?: number; max_p95_ms?: number },
): Promise<DeploymentRollout> {
  const response = await apiClient.post(`/inference-deployments/${deploymentId}/rollouts`, payload);
  return response.data;
}

export async function listRollouts(deploymentId: string): Promise<ListResponse<DeploymentRollout>> {
  const response = await apiClient.get(`/inference-deployments/${deploymentId}/rollouts`);
  return normalizePagedList<DeploymentRollout>(response.data);
}

// M6 半监督档 1（技术方案 §6.2）：标签阈值重标定（confirmed/false_alarm 加权
// 损失最优阈值，不动检测器主体）——门槛 fail-closed（confirmed≥50+形态≥2）
export interface LabelRecalibrateResult {
  version_id: string;
  registered_model_id: string;
  registered_model_name: string;
  stats_artifact_id: string;
  old_threshold: number | null;
  new_threshold: number;
  loss: number;
  fnr: number;
  fpr: number;
  gate: { unlocked: boolean; confirmed_count: number; min_confirmed_required: number; morphology_cluster_count: number | null };
  false_alarm_report: { clusters: { cluster: number; sample_count: number; dense_features: { feature: string; mean_z: number; mean_raw?: number }[] }[]; sample_count: number };
  confirmed_count: number;
  false_alarm_count: number;
}

export async function labelRecalibrateVersion(
  versionId: string,
  // 契约与后端 `LabelRecalibrateRequest`（app/schemas/model_registry.py）严格一致：
  // extra=forbid —— 多传/少传字段都会 422（2026-11-14 第八轮审计 B4 修；
  // 此前这里声明的 positive_label 后端并不接受）。
  payload: {
    labeled_artifact_id: string;
    feedback_marks?: Record<string, "confirmed_fault" | "false_alarm" | "none">;
    mount?: boolean;
  },
): Promise<LabelRecalibrateResult> {
  const response = await apiClient.post(`/model-versions/${versionId}/recalibrate-labels`, payload);
  return response.data;
}

// 弱监督演进派生导出（技术方案 §2.3.3）：回流行带标签导出为监督数据集
export interface DerivedSupervisedDatasetResult {
  dataset_artifact_id: string;
  dataset_name: string;
  rows: number;
  positives: number;
  negatives: number;
  feature_columns: string[];
  label_column: string;
}

export async function deriveSupervisedDataset(
  versionId: string,
  payload: { labeled_artifact_id: string; positive_label?: string },
): Promise<DerivedSupervisedDatasetResult> {
  const response = await apiClient.post(`/model-versions/${versionId}/derive-supervised-dataset`, payload);
  return response.data;
}

// M9 新设备重标定（技术方案 §7.2，三期 M9）：新设备纯正常数据 → 只重跑标定层
// （不动检测器主体）→ fleet_fit 判定（compatible 可挂载 / unfit 不硬迁）→ 注册
// 迁移版本。契约与后端 `DeviceRecalibrateRequest`（app/schemas/model_registry.py）
// 一致（extra=forbid）；contamination 后端为 StrictFloat，界面不传、走基线默认。
export interface DeviceFleetFit {
  compatible: boolean;
  fleet_fpr: number | null;
  tolerance: number;
  baseline_threshold: number | null;
}

export interface DeviceRecalibrateBacktest {
  synthetic_auc: number;
  per_class_recall: Record<string, number>;
  holdout_rows: number;
}

export interface DeviceRecalibrateResult {
  version_id: string;
  registered_model_id: string;
  registered_model_name: string;
  stats_artifact_id: string;
  threshold_score: number;
  unfit_for_fleet: boolean;
  fleet_fit: DeviceFleetFit;
  backtest: DeviceRecalibrateBacktest;
  calibration_rows: number;
}

export async function recalibrateDeviceVersion(
  versionId: string,
  payload: { calibration_artifact_id: string; condition_value: string; contamination?: number },
): Promise<DeviceRecalibrateResult> {
  const response = await apiClient.post(`/model-versions/${versionId}/recalibrate-device`, payload);
  return response.data;
}

// M9 迁移版本挂载为部署分片 target（§7.1.4）：新 stable revision = 既有分片全量
// 复制 + 新分片。契约与后端 `FleetShardCreate` 一致（extra=forbid）：
// - condition_column 必须与部署已有工况列一致（不一致 → 409
//   FLEET_SHARD_CONDITION_COLUMN_MISMATCH），缺省=沿用部署现有工况列
// - rows/total_rows 同时给出 → 按行数比例分配权重（§6.3）
export interface FleetShardCreatePayload {
  model_version_id: string;
  condition_value: string;
  weight_bps?: number;
  condition_column?: string;
  rows?: number;
  total_rows?: number;
}

export interface FleetShardTarget {
  model_version_id: string;
  condition_value: string | null;
  weight_bps: number;
}

export interface FleetShardResult {
  revision_id: string;
  revision_number: number;
  targets: FleetShardTarget[];
}

export async function addFleetShard(
  deploymentId: string,
  payload: FleetShardCreatePayload,
): Promise<FleetShardResult> {
  const response = await apiClient.post(`/inference-deployments/${deploymentId}/fleet-shards`, payload);
  return response.data;
}

// 机群监控聚合（技术方案 §7 三-3，三期 M10）：部署面 per-device 分片概览
export interface FleetShardRunning {
  rows: number;
  alerts: number;
  alert_rate: number | null;
}

export interface FleetShardView {
  condition_value: string | null;
  model_version_id: string;
  version_number: number;
  weight_bps: number;
  threshold_score: number | null;
  fleet_compatible: boolean | null;
  recalibration: boolean;
  backtest: { synthetic_auc: number; per_class_recall: Record<string, number>; holdout_rows: number } | null;
  // per-device 运行期报警率（M10「per-device fpr/PSI 聚合」的 fpr 侧）：无标签
  // 下以该设备回流数据的模型报警率为 fpr proxy（回流/阈值缺失时为 null）。
  running: FleetShardRunning | null;
}

export interface FleetOverview {
  deployment_id: string;
  condition_column: string | null;
  revision_id: string | null;
  revision_number: number | null;
  shards: FleetShardView[];
  psi_per_shard: { condition_value: string | null; psi: number; level: string }[] | null;
}

export async function fetchFleetOverview(deploymentId: string): Promise<FleetOverview> {
  const response = await apiClient.get(`/inference-deployments/${deploymentId}/fleet-overview`);
  return response.data;
}

async function commandRollout(
  deploymentId: string,
  rolloutId: string,
  action: "pause" | "resume" | "rollback",
  lockVersion?: number,
): Promise<DeploymentRollout> {
  const payload = commandPayload(lockVersion);
  const response = await apiClient.post(
    `/inference-deployments/${deploymentId}/rollouts/${rolloutId}/${action}`,
    payload,
  );
  return response.data;
}

export const pauseRollout = (deploymentId: string, rolloutId: string, lockVersion?: number) =>
  commandRollout(deploymentId, rolloutId, "pause", lockVersion);

export const resumeRollout = (deploymentId: string, rolloutId: string, lockVersion?: number) =>
  commandRollout(deploymentId, rolloutId, "resume", lockVersion);

export const rollbackRollout = (deploymentId: string, rolloutId: string, lockVersion?: number) =>
  commandRollout(deploymentId, rolloutId, "rollback", lockVersion);

export async function createInferenceApiKey(
  deploymentId: string,
  payload: { scopes: ["inference.predict"]; expires_at?: string | null },
): Promise<CreatedInferenceApiKey> {
  const response = await apiClient.post(`/inference-deployments/${deploymentId}/api-keys`, payload);
  return response.data;
}

export async function listInferenceApiKeys(deploymentId: string): Promise<ListResponse<InferenceApiKey>> {
  const response = await apiClient.get(`/inference-deployments/${deploymentId}/api-keys`);
  return normalizePagedList<InferenceApiKey>(response.data);
}

export async function rotateInferenceApiKey(keyId: string): Promise<CreatedInferenceApiKey> {
  const response = await apiClient.post(`/inference-api-keys/${keyId}/rotate`);
  return response.data;
}

export async function revokeInferenceApiKey(keyId: string): Promise<InferenceApiKey> {
  const response = await apiClient.post(`/inference-api-keys/${keyId}/revoke`);
  return response.data;
}

// 对话 API 令牌（2026-12-23 问答 API 访问令牌）：scope=chat.invoke，绑定知识库；
// 轮换/吊销与部署级令牌共用 /inference-api-keys/{id}/* 端点
export async function createChatApiKey(
  kbId: string,
  payload: { scopes: ["chat.invoke"]; expires_at?: string | null },
): Promise<CreatedInferenceApiKey> {
  const response = await apiClient.post(`/platform/apis/chat/${kbId}/api-keys`, payload);
  return response.data;
}

export async function listChatApiKeys(kbId: string): Promise<ListResponse<InferenceApiKey>> {
  const response = await apiClient.get(`/platform/apis/chat/${kbId}/api-keys`);
  return normalizePagedList<InferenceApiKey>(response.data);
}

export async function listInferenceMetrics(deploymentId: string, query: InferenceQuery): Promise<InferenceMetricPage> {
  const response = await apiClient.get(`/inference-deployments/${deploymentId}/metrics`, { params: query });
  const data = response.data as Partial<InferenceMetricPage> | null;
  return {
    items: Array.isArray(data?.items) ? data.items as InferenceMetricBucket[] : [],
    summary: (data?.summary || { request_count: 0, error_count: 0 }) as InferenceMetricSummary,
    page: typeof data?.page === "number" ? data.page : query.page || 1,
    page_size: typeof data?.page_size === "number" ? data.page_size : query.page_size || 100,
  };
}

export async function listInferenceMetricWindow(
  deploymentId: string,
  query: Pick<InferenceQuery, "since" | "until">,
): Promise<InferenceMetricPage> {
  const items: InferenceMetricBucket[] = [];
  let page = 1;

  while (true) {
    const result = await listInferenceMetrics(deploymentId, {
      ...query,
      page,
      page_size: METRIC_PAGE_SIZE,
    });
    items.push(...result.items);
    if (result.items.length < METRIC_PAGE_SIZE) break;
    page += 1;
  }

  return {
    items,
    summary: summarizeMetricBuckets(items),
    page: 1,
    page_size: METRIC_PAGE_SIZE,
  };
}

export async function listInferenceRequestLogs(deploymentId: string, query: InferenceQuery): Promise<InferenceRequestLogPage> {
  const response = await apiClient.get(`/inference-deployments/${deploymentId}/request-logs`, { params: query });
  const data = response.data as Partial<InferenceRequestLogPage> | null;
  return {
    items: Array.isArray(data?.items) ? data.items as InferenceRequestLog[] : [],
    page: typeof data?.page === "number" ? data.page : query.page || 1,
    page_size: typeof data?.page_size === "number" ? data.page_size : query.page_size || 100,
  };
}

export async function getModelCard(versionId: string): Promise<ModelCard> {
  const response = await apiClient.get(`/model-versions/${versionId}/model-card`);
  return response.data;
}

export async function updateModelCardGuidance(cardId: string, operationalGuidance: string): Promise<ModelCard> {
  const response = await apiClient.patch(`/model-cards/${cardId}/guidance`, { operational_guidance: operationalGuidance });
  return response.data;
}

export async function exportModelCard(cardId: string): Promise<Record<string, unknown>> {
  const response = await apiClient.get(`/model-cards/${cardId}/export`);
  return response.data as Record<string, unknown>;
}
