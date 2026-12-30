import apiClient from "./client";

export interface PromptTemplate {
  id: string;
  name: string;
  stage: string;
  content: string;
  project_id: string | null;
  usage_count: number;
}

export async function listPromptTemplates(params?: {
  stage?: string;
  project_id?: string;
}): Promise<PromptTemplate[]> {
  const response = await apiClient.get("/prompt-templates", { params });
  return response.data;
}

export async function createPromptTemplate(payload: {
  name: string;
  stage: string;
  content: string;
  project_id?: string | null;
}): Promise<PromptTemplate> {
  const response = await apiClient.post("/prompt-templates", payload);
  return response.data;
}

export async function deletePromptTemplate(id: string): Promise<void> {
  await apiClient.delete(`/prompt-templates/${id}`);
}

export async function usePromptTemplate(id: string): Promise<PromptTemplate> {
  const response = await apiClient.post(`/prompt-templates/${id}/use`);
  return response.data;
}

export const PROMPT_STAGES = ["analysis", "feature", "modeling", "evaluation", "chat"] as const;

/** 五阶段中英标签唯一来源：模板页分栏/阶段列/新建弹窗、向导模板控件与
 * AI 对话系统提示词快选共用，避免「存为模板」沉淀的阶段名与页面展示
 * 两处各写一份。chat=AI对话（AI 对话系统提示词，2026-12-29 新增；分组展示名
 * 2026-12-30 用户裁定「对话人设」→「AI对话」）。 */
export const PROMPT_STAGE_LABELS: Record<string, { zh: string; en: string }> = {
  analysis: { zh: "分析", en: "Analysis" },
  feature: { zh: "特征", en: "Feature" },
  modeling: { zh: "建模", en: "Modeling" },
  evaluation: { zh: "评审", en: "Review" },
  chat: { zh: "AI对话", en: "AI chat" },
};

export function promptStageLabel(stage: string, zh: boolean): string {
  return PROMPT_STAGE_LABELS[stage]?.[zh ? "zh" : "en"] ?? stage;
}
