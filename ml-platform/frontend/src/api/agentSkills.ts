import apiClient from "./client";

/** 智能体技能管理（智能体中心 / 已安装技能，2026-12-14）。
 *  后端契约见 backend/app/api/agent_skills.py：读=登录用户，写=admin，收藏=个人数据。
 *  错误统一为 {code: "SKILL_*", message}，由 i18n apiErrors 本地化。 */

export interface AgentSkill {
  id: string;
  repo_id: string | null;
  name: string;
  description: string;
  author: string;
  provider: string;
  tags: string[];
  version: string;
  safety_level: string;
  category: string;
  source_type: "created" | "repo" | "upload";
  source_detail: string;
  enabled: boolean;
  /** 当前用户是否收藏（★，按用户隔离） */
  favorite: boolean;
  /** 运行时使用统计（2026-12-15 运行时接入）：智能体任务/AI 对话注入次数 */
  use_count: number;
  last_used_at: string | null;
  file_count: number;
  total_size: number;
  created_by: string;
  created_at: string | null;
  updated_at: string | null;
  /** 仅详情/导出载荷带：SKILL.md 全文与附加文件 */
  skill_md?: string;
  files?: Record<string, string>;
}

export interface SkillRepository {
  id: string;
  name: string;
  description: string;
  provider: string;
  catalog_size: number;
  /** 内置仓库（播种创建）随平台版本发布：界面据此隐藏发布/删除入口 */
  is_builtin: boolean;
}

export interface CatalogEntry {
  name: string;
  description: string;
  version: string;
  safety_level: string;
  category: string;
  tags: string[];
  installed: boolean;
}

export interface SkillRecommendation {
  skill_id: string;
  name: string;
  version: string;
  category: string;
  safety_level: string;
  score: number;
  /** 命中的检索词（推荐理由展示） */
  matched: string[];
}

/** 词法相关度推荐（只推荐不默认选用，向导第一步/对话选用弹层共用） */
export async function recommendSkills(text: string, limit = 5): Promise<SkillRecommendation[]> {
  const res = await apiClient.post("/agent-skills/recommend", { text, limit });
  return res.data;
}

export interface FileEntry {
  path: string;
  size: number;
}

export interface ValidationIssue {
  level: "error" | "warning" | "info";
  code: string;
  message: string;
}

export interface ValidationResult {
  skill_id: string;
  name: string;
  valid: boolean;
  issues: ValidationIssue[];
}

export interface SkillCreatePayload {
  name: string;
  description?: string;
  version?: string;
  safety_level?: string;
  category?: string;
  tags?: string[];
  author?: string;
  provider?: string;
  skill_md?: string;
}

export interface DependencyEdge {
  from: string;
  to: string;
  missing: boolean;
}

export interface DependencyGraph {
  nodes: { name: string; version: string; category: string; dependencies: string[] }[];
  edges: DependencyEdge[];
  missing: string[];
  /** 缺失依赖名 → 能安装它的仓库目录 */
  missing_sources: Record<string, { repo_id: string; repo_name: string; version: string }[]>;
  cycles: string[][];
  /** 处于环上或依赖环的技能 */
  cyclic: string[];
  /** 拓扑序：被依赖者在前（推荐安装/加载顺序） */
  order: string[];
}

/** 上传结果：技能 + 被跳过的文件 + 被剥离的包裹目录 */
export interface UploadResult extends AgentSkill {
  skipped: { path: string; reason: "binary" | "too_large" | "ignored" }[];
  wrapper: string | null;
}

export async function listSkills(): Promise<AgentSkill[]> {
  const res = await apiClient.get("/agent-skills");
  return res.data;
}

export async function createSkill(payload: SkillCreatePayload): Promise<AgentSkill> {
  const res = await apiClient.post("/agent-skills", payload);
  return res.data;
}

export async function uninstallSkill(id: string): Promise<void> {
  await apiClient.delete(`/agent-skills/${id}`);
}

export async function setFavorite(id: string, favorite: boolean): Promise<void> {
  await apiClient.put(`/agent-skills/${id}/favorite`, { favorite });
}

export async function listRepositories(): Promise<SkillRepository[]> {
  const res = await apiClient.get("/agent-skills/repositories");
  return res.data;
}

export async function listRepositoryCatalog(repoId: string): Promise<CatalogEntry[]> {
  const res = await apiClient.get(`/agent-skills/repositories/${repoId}/catalog`);
  return res.data;
}

export async function installFromRepository(repoId: string, name: string): Promise<AgentSkill> {
  const res = await apiClient.post(`/agent-skills/repositories/${repoId}/install`, { name });
  return res.data;
}

/** 发布结果：同名再发布 replaced=true（仓库条目的版本管理） */
export interface RepositoryPublishResult {
  name: string;
  version: string;
  replaced: boolean;
  catalog_size: number;
  skipped: { path: string; reason: "binary" | "too_large" | "ignored" }[];
}

export async function createRepository(payload: {
  name: string;
  description?: string;
  provider?: string;
}): Promise<SkillRepository> {
  const res = await apiClient.post("/agent-skills/repositories", payload);
  return res.data;
}

/** 发布技能包到自建仓库目录：与 uploadSkillFiles 同一套 multipart（路径+文件）。 */
export async function publishRepositoryEntry(
  repoId: string,
  name: string,
  description: string,
  items: { path: string; file: File }[],
): Promise<RepositoryPublishResult> {
  const form = new FormData();
  form.append("name", name);
  form.append("description", description);
  for (const item of items) {
    form.append("paths", item.path);
    form.append("files", item.file, item.path.split("/").pop() || item.file.name);
  }
  const res = await apiClient.post(`/agent-skills/repositories/${repoId}/catalog`, form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return res.data;
}

export async function deleteRepositoryEntry(repoId: string, name: string): Promise<void> {
  await apiClient.delete(`/agent-skills/repositories/${repoId}/catalog/${name}`);
}

export async function deleteRepository(repoId: string): Promise<void> {
  await apiClient.delete(`/agent-skills/repositories/${repoId}`);
}

/** 重命名/改自建仓库元数据（name 缺省即不改名；内置仓库后端 409）。 */
export async function renameRepository(
  repoId: string,
  payload: { name?: string; description?: string; provider?: string },
): Promise<SkillRepository> {
  const res = await apiClient.patch(`/agent-skills/repositories/${repoId}`, payload);
  return res.data;
}

export async function listFiles(id: string): Promise<FileEntry[]> {
  const res = await apiClient.get(`/agent-skills/${id}/files`);
  return res.data;
}

export async function readFile(id: string, path: string): Promise<{ path: string; content: string }> {
  const res = await apiClient.get(`/agent-skills/${id}/file`, { params: { path } });
  return res.data;
}

export async function saveFile(id: string, path: string, content: string): Promise<AgentSkill> {
  const res = await apiClient.put(`/agent-skills/${id}/file`, { path, content });
  return res.data;
}

export async function validateSkill(id: string): Promise<ValidationResult> {
  const res = await apiClient.post(`/agent-skills/${id}/validate`);
  return res.data;
}

export async function getDependencyGraph(): Promise<DependencyGraph> {
  const res = await apiClient.get("/agent-skills/dependencies");
  return res.data;
}

/** 导出技能包（zip：每个技能一个文件夹 + manifest.json）。出错时响应体也是 Blob，
 *  调用方先经 normalizeBlobError 还原再交给 formatApiError。 */
export async function exportSkillsZip(ids: string[]): Promise<Blob> {
  const res = await apiClient.post(
    "/agent-skills/batch-export",
    { ids, format: "zip" },
    { responseType: "blob" },
  );
  return res.data as Blob;
}

/** 上传技能：多文件 + 相对路径；targetName 为目标技能名（已存在则合并）。
 *  逐项 append 到同一个 FormData（paths 与 files 各自保持顺序，后端按同名字段配对）。 */
export async function uploadSkillFiles(
  targetName: string,
  description: string,
  items: { path: string; file: File }[],
): Promise<UploadResult> {
  const form = new FormData();
  form.append("name", targetName);
  form.append("description", description);
  for (const item of items) {
    form.append("paths", item.path);
    form.append("files", item.file, item.path.split("/").pop() || item.file.name);
  }
  const res = await apiClient.post("/agent-skills/upload", form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return res.data;
}
