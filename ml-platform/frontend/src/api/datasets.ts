import apiClient from "./client";

export type DatasetVersionOption = {
  id: string;
  project_id: string;
  source_name?: string | null;
  version: number;
  status: string;
  row_count: number;
  column_count: number;
  columns: Array<{ name: string; dtype: string; nullable: boolean; position: number }>;
};

export async function listDatasets(projectId?: string, options?: { agentFeatures?: boolean }) {
  const params = new URLSearchParams();
  if (projectId) params.set("project_id", projectId);
  // agentFeatures=true：只取智能体任务落盘的特征表（数据管理「智能体特征表」
  // 栏目）；缺省排除——两者默认互斥（AutoMLPage 复用下拉两次请求合并）
  if (options?.agentFeatures) params.set("agent_features", "true");
  const suffix = params.toString() ? `?${params.toString()}` : "";
  const response = await apiClient.get(`/datasets${suffix}`);
  return response.data.items || [];
}

export type ModelArtifactOption = {
  id: string;
  name: string;
  format?: string | null;
  file_size?: number | null;
  created_at?: string | null;
};

export async function listModelArtifacts(projectId?: string): Promise<ModelArtifactOption[]> {
  if (!projectId) return [];
  const response = await apiClient.get(
    `/projects/${encodeURIComponent(projectId)}/model-artifacts`,
  );
  return response.data.items || [];
}

export type DeploymentOption = {
  id: string;
  name: string;
  observed_state?: string;
  desired_state?: string;
};

export async function listInferenceDeployments(projectId?: string): Promise<DeploymentOption[]> {
  if (!projectId) return [];
  const response = await apiClient.get(
    `/projects/${encodeURIComponent(projectId)}/inference-deployments`,
  );
  return response.data.items || [];
}

export async function getDatasetPreview(datasetId: string, options?: { limit?: number }) {
  const suffix = options && options.limit !== undefined ? `?limit=${options.limit}` : "";
  const response = await apiClient.get(`/datasets/${datasetId}/preview${suffix}`);
  return response.data;
}

export async function listDatasetVersions(projectId?: string): Promise<DatasetVersionOption[]> {
  if (!projectId) return [];
  const response = await apiClient.get(`/projects/${encodeURIComponent(projectId)}/dataset-versions`);
  return response.data.items || [];
}

export async function downloadDatasetArtifact(datasetId: string, fallbackName = "dataset.csv") {
  const response = await apiClient.get(`/datasets/${datasetId}/download`, { responseType: "blob" });
  const disposition = String(response.headers?.["content-disposition"] || "");
  const encodedName = disposition.match(/filename\*=utf-8''([^;]+)/i)?.[1];
  const filename = encodedName ? decodeURIComponent(encodedName) : fallbackName;
  const href = URL.createObjectURL(response.data as Blob);
  const link = document.createElement("a");
  link.href = href;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(href);
}
