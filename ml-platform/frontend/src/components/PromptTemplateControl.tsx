import { useEffect, useState } from "react";
import {
  createPromptTemplate,
  listPromptTemplates,
  usePromptTemplate,
} from "../api/promptTemplates";

const STAGE_LABELS: Record<string, { zh: string; en: string }> = {
  analysis: { zh: "分析", en: "Analysis" },
  feature: { zh: "特征", en: "Feature" },
  modeling: { zh: "建模", en: "Modeling" },
  evaluation: { zh: "评审", en: "Review" },
};

interface TemplateItem {
  id: string;
  name: string;
  content: string;
  usage_count: number;
}

/** 提示词模板控件（2026-12-24 用户需求「每个步骤都支持」）：向导每个步骤的
 * 提示词框配「从模板选择」（回填并计入使用次数，恒可见——无模板时禁用提示）
 * 与「存为模板」（按阶段沉淀，自动命名）。输入框盒模型 border-box 修溢出。 */
export default function PromptTemplateControl({ stage, zh, value, onChange }: {
  stage: string;
  zh: boolean;
  value: string;
  onChange: (next: string) => void;
}) {
  const [templates, setTemplates] = useState<TemplateItem[]>([]);
  const [saved, setSaved] = useState("");

  useEffect(() => {
    listPromptTemplates({ stage })
      .then((items) => setTemplates(Array.isArray(items) ? items : []))
      .catch(() => setTemplates([]));
  }, [stage]);

  const stageLabel = STAGE_LABELS[stage]?.[zh ? "zh" : "en"] ?? stage;
  const hint = templates.length === 0
    ? (zh ? `暂无${stageLabel}模板——写好后点「存为模板」沉淀` : `No ${stageLabel} template yet — save one below`)
    : (zh ? "从模板选择（回填后可再编辑，并计入使用次数）" : "Pick a template (fills the prompt, counts usage)");

  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", marginBottom: 8 }}>
      {/* 2026-12-25 用户反馈重设计：模板行带显式标签+紧凑宽度，与提示词输入框拉开视觉差 */}
      <span style={{ fontSize: 12, color: "var(--v2-dim)", flexShrink: 0 }}>从模板选择：</span>
      <select
        className="v2-select"
        style={{ width: 300, maxWidth: "100%", boxSizing: "border-box" }}
        value=""
        disabled={templates.length === 0}
        onChange={(e) => {
          const template = templates.find((item) => item.id === e.target.value);
          if (!template) return;
          onChange(template.content);
          usePromptTemplate(template.id)
            .then(() => {
              setTemplates((cur) => cur.map((item) => (
                item.id === template.id ? { ...item, usage_count: item.usage_count + 1 } : item
              )));
            })
            .catch(() => undefined);
        }}
      >
        <option value="">{hint}</option>
        {templates.map((item) => (
          <option key={item.id} value={item.id}>{`${item.name} · 用${item.usage_count}次`}</option>
        ))}
      </select>
      <button
        type="button"
        className="v2-chip"
        style={{ cursor: value.trim() ? "pointer" : "not-allowed", opacity: value.trim() ? 1 : 0.5 }}
        onClick={() => {
          const content = value.trim();
          if (!content) return;
          createPromptTemplate({
            name: `${stageLabel}${zh ? "模板 " : " template "}${new Date().toISOString().slice(5, 16).replace("T", " ")}`,
            stage,
            content,
          })
            .then(() => {
              setSaved(zh ? "已存为模板 ✓" : "saved ✓");
              setTimeout(() => setSaved(""), 2500);
              listPromptTemplates({ stage })
                .then((items) => setTemplates(Array.isArray(items) ? items : []))
                .catch(() => undefined);
            })
            .catch(() => setSaved(zh ? "保存失败" : "failed"));
        }}
      >{zh ? "存为模板" : "Save template"}{saved ? ` ${saved}` : ""}</button>
    </div>
  );
}
