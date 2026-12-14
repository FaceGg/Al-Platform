import apiClient from "./client";

/** 智能体技能管理（智能体中心 / 已安装技能，2026-12-14）。
 *  后端契约见 backend/app/api/agent_skills.py：读=登录用户，写=admin。 */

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

export interface SkillUpdatePayload {
  description?: string;
  version?: string;
  safety_level?: string;
  category?: string;
  tags?: string[];
  author?: string;
  provider?: string;
  skill_md?: string;
  enabled?: boolean;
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
  cycles: string[][];
}

export interface SkillsBundle {
  format: "agent-skills-bundle";
  format_version: number;
  exported_at: string;
  skills: AgentSkill[];
}

export async function listSkills(q = ""): Promise<AgentSkill[]> {
  const res = await apiClient.get("/agent-skills", { params: q ? { q } : undefined });
  return res.data;
}

export async function createSkill(payload: SkillCreatePayload): Promise<AgentSkill> {
  const res = await apiClient.post("/agent-skills", payload);
  return res.data;
}

export async function updateSkill(id: string, payload: SkillUpdatePayload): Promise<AgentSkill> {
  const res = await apiClient.patch(`/agent-skills/${id}`, payload);
  return res.data;
}

export async function uninstallSkill(id: string): Promise<void> {
  await apiClient.delete(`/agent-skills/${id}`);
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

export async function batchExport(ids: string[]): Promise<SkillsBundle> {
  const res = await apiClient.post("/agent-skills/batch-export", { ids });
  return res.data;
}

export async function getDependencyGraph(): Promise<DependencyGraph> {
  const res = await apiClient.get("/agent-skills/dependencies");
  return res.data;
}

/** 上传技能：多文件 + 相对路径；targetName 为目标技能名（存在则合并）。
 *  手动读取 File 后走 FormData，避免 multipart 边界被 axios 预设头破坏。 */
export async function uploadSkillFiles(
  targetName: string,
  description: string,
  items: { path: string; file: File }[],
): Promise<AgentSkill> {
  const form = new FormData();
  form.append("name", targetName);
  form.append("description", description);
  for (const item of items) {
    form.append("paths", item.path);
    form.append("files", item.file);
  }
  const res = await apiClient.post("/agent-skills/upload", form, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return res.data;
}
