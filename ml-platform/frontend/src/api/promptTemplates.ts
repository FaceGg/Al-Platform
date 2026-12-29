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

export const PROMPT_STAGES = ["analysis", "feature", "modeling", "evaluation"] as const;

/** 四阶段中英标签唯一来源：模板页 Tabs/阶段列/新建弹窗与向导模板控件共用，
 * 避免「存为模板」沉淀的阶段名与页面展示两处各写一份。 */
export const PROMPT_STAGE_LABELS: Record<string, { zh: string; en: string }> = {
  analysis: { zh: "分析", en: "Analysis" },
  feature: { zh: "特征", en: "Feature" },
  modeling: { zh: "建模", en: "Modeling" },
  evaluation: { zh: "评审", en: "Review" },
};

export function promptStageLabel(stage: string, zh: boolean): string {
  return PROMPT_STAGE_LABELS[stage]?.[zh ? "zh" : "en"] ?? stage;
}
