import apiClient from "./client";

/** S4 审计问答 API（补齐路线第二批 B2-01/B2-04，技术方案 §7）。
 *
 * 问数只走指标注册表（LLM 不生成 SQL，返回 answered/clarify/denied 三态）；
 * 审计报告十类模板、结构化证据 + 全局唯一引用编号 + 生成后校验。 */

export type AuditTemplateKey =
  | "quality" | "alerts" | "spc" | "drift" | "model"
  | "labeling" | "agent_actions" | "root_cause" | "process_window" | "disposition";

export const AUDIT_TEMPLATES: { key: AuditTemplateKey; zh: string; en: string }[] = [
  { key: "quality", zh: "质量总览", en: "Quality overview" },
  { key: "alerts", zh: "预警分析", en: "Alert analysis" },
  { key: "spc", zh: "SPC 过程", en: "SPC process" },
  { key: "drift", zh: "漂移", en: "Drift" },
  { key: "model", zh: "模型", en: "Model" },
  { key: "labeling", zh: "标注质量", en: "Labeling quality" },
  { key: "agent_actions", zh: "智能体动作", en: "Agent actions" },
  { key: "root_cause", zh: "根因", en: "Root cause" },
  { key: "process_window", zh: "过程窗口", en: "Process window" },
  { key: "disposition", zh: "处置", en: "Disposition" },
];

export interface AuditReport {
  id: string;
  template_key: string;
  status: string;
  content_markdown: string;
  evidence: unknown;
  citation_errors: unknown;
  created_at: string | null;
}

export interface MetricRegistryItem {
  name: string;
  footnote: string;
  source?: string;
}

export interface AskMetricsResult {
  status: "answered" | "clarify" | "denied";
  value?: unknown;
  metric?: string;
  footnote?: string;
  message?: string;
  candidates?: string[];
  known_metrics?: string[];
}

export interface TrustScore {
  score: number;
  grade: string;
  factors: Record<string, unknown>;
  computed_at: string | null;
}

export const askMetrics = (projectId: string, question: string) =>
  apiClient.post(`/projects/${projectId}/ask-metrics`, { question })
    .then((res) => res.data as AskMetricsResult);

export const listMetricRegistry = (projectId: string) =>
  apiClient.get(`/projects/${projectId}/metric-registry`)
    .then((res) => res.data as { items: MetricRegistryItem[]; custom_names: string[] });

/** 生成报告请求单独的超时（毫秒）。全局默认 30s 对这个请求不够：叙述生成首次失败
 *  会再试一次（上游流卡住要 60s 才判定），两次都卡住最坏约 130s——不等到底，浏览器
 *  会先报超时，而服务端其实还在生成、报告随后照常入库。反向代理读超时是 300s，留有余量。 */
export const AUDIT_REPORT_TIMEOUT_MS = 180_000;

/** 生成审计报告。skillIds：用户手选的技能（最多 2 个），只作叙述的口径参考——
 *  2026-12-30 用户裁定不自动匹配，没选时请求不带 skill_ids 键（缺省不注入）。 */
export const createAuditReport = (
  projectId: string, templateKey: string, params: Record<string, unknown> = {}, skillIds: readonly string[] = [],
) =>
  apiClient.post(`/projects/${projectId}/audit-reports`, {
    template_key: templateKey, params,
    ...(skillIds.length ? { skill_ids: [...skillIds] } : {}),
  }, { timeout: AUDIT_REPORT_TIMEOUT_MS })
    .then((res) => res.data as AuditReport);

/** 审计叙述单次最多参考的技能数（与后端 AUDIT_SKILL_BUDGET.max_skills 一致） */
export const AUDIT_MAX_SKILLS = 2;

export const listAuditReports = (projectId: string) =>
  apiClient.get(`/projects/${projectId}/audit-reports`)
    .then((res) => (res.data?.items || []) as AuditReport[]);

export const getAuditReport = (projectId: string, reportId: string) =>
  apiClient.get(`/projects/${projectId}/audit-reports/${reportId}`)
    .then((res) => res.data as AuditReport);

export const auditReportExportUrl = (projectId: string, reportId: string) =>
  `/api/projects/${projectId}/audit-reports/${reportId}/export.md`;

export const computeTrustScore = (projectId: string, versionId: string) =>
  apiClient.get(`/projects/${projectId}/model-versions/${versionId}/trust-score`)
    .then((res) => res.data as TrustScore);

export const listTrustScores = (projectId: string, versionId: string) =>
  apiClient.get(`/projects/${projectId}/model-versions/${versionId}/trust-scores`)
    .then((res) => (res.data?.items || []) as { score: number; grade: string; computed_at: string | null }[]);

export const cbpeEstimate = (projectId: string, versionId: string) =>
  apiClient.get(`/projects/${projectId}/model-versions/${versionId}/cbpe-estimate`)
    .then((res) => res.data as Record<string, unknown>);

export const refreshModelCard = (projectId: string, versionId: string) =>
  apiClient.post(`/projects/${projectId}/model-versions/${versionId}/model-card/refresh`)
    .then((res) => res.data as { card_id: string; sections: Record<string, unknown>; data_fingerprint_changed: boolean; approval_status: string });

export const explainSample = (projectId: string, versionId: string, row: Record<string, unknown>) =>
  apiClient.get(`/projects/${projectId}/model-versions/${versionId}/explain-sample`, { params: { row: JSON.stringify(row) } })
    .then((res) => res.data as Record<string, unknown>);
