import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { RocketOutlined } from "@ant-design/icons";
import { getDatasetPreview, listDatasets } from "../api/datasets";
import { fetchDatasetProfile } from "../api/agentCenter";
import apiClient from "../api/client";
import { listPromptTemplates, usePromptTemplate } from "../api/promptTemplates";
import { createAgentRun, listAgentRuns, getAgentRun } from "../api/agentCenter";
import { listSkills, recommendSkills, type AgentSkill, type SkillRecommendation } from "../api/agentSkills";
import { AUTOML_ALGORITHM_OPTIONS, AUTOML_ANOMALY_ALGORITHM_OPTIONS } from "../pages/AutoMLPage";
import { useI18n } from "../i18n";

/**
 * 建模智能体五步向导（平台改版设计稿 v-agent）：
 * 数据分析（选列+备注+提示词）→ 特征工程（形态+列指令）→ 自动建模
 * （算法白名单+参数）→ 评估验收（指标阈值）→ 启动与服务化。
 * 配置条含项目/数据集/目标列/模型与「逐步确认模式」；提交即归档
 * UserGuidance（第四契约）并创建 pending AgentRun。
 */
type StepId = 1 | 2 | 3 | 4 | 5;
type ColumnShape = "tabular" | "waveform" | "unknown";

// pandas dtype 词汇 → 用户可读标签（第二步「数据类型」列，按预览自动分析）。
function friendlyDtype(dtype: string | undefined, samples: unknown[]): string {
  if (dtype) {
    const d = dtype.toLowerCase();
    if (d.startsWith("int") || d.startsWith("uint")) return "int";
    if (d.startsWith("float") || d === "double" || d === "decimal") return "float";
    if (d === "bool" || d === "boolean") return "bool";
    if (d.startsWith("datetime") || d.startsWith("timestamp") || d === "date") return "日期";
    if (d === "object" || d === "string") return "string";
  }
  // dtypes 缺失时按行样例推断（预览行已是 JSON 原生类型）
  const values = samples.filter((value) => value !== null && value !== undefined);
  if (!values.length) return "未知";
  if (values.every((value) => typeof value === "boolean")) return "bool";
  if (values.every((value) => typeof value === "number" && Number.isInteger(value))) return "int";
  if (values.every((value) => typeof value === "number")) return "float";
  if (values.every((value) => typeof value === "string" && /^\d{4}[-/]\d{1,2}[-/]\d{1,2}/.test(value))) return "日期";
  if (values.every((value) => typeof value === "string")) return "string";
  return "未知";
}

const ANALYSIS_PROMPT_CHIPS = [
  { label: "聚焦扭矩-目标偏差", prompt: "聚焦扭矩与目标设定值的偏差通道" },
  { label: "关注时序漂移", prompt: "关注批次间的时序漂移与工装变化" },
  { label: "怀疑判定中间列泄漏", prompt: "怀疑判定中间列（DECIDE_ONE/TWO 等）与目标同源泄漏，重点排查" },
  { label: "不平衡数据按召回优先", prompt: "类别不平衡，少数类召回优先于整体精度" },
];
const FEATURE_PROMPT_CHIPS = [
  { label: "优先比值特征", prompt: "派生特征优先比值/裕度类" },
  { label: "中位数+标记", prompt: "缺失值用中位数填充并加缺失标记列" },
];
const MODELING_PROMPT_CHIPS = [
  { label: "召回优先", prompt: "召回优先于精度" },
  { label: "可解释性优先", prompt: "特征重要性可解释优先" },
  { label: "限轻量模型", prompt: "限制轻量模型，避免大容量过拟合" },
];
const METRIC_ROWS: { key: string; label: string }[] = [
  { key: "accuracy", label: "Acc" },
  { key: "roc_auc", label: "AUC" },
  { key: "f1", label: "F1" },
  { key: "precision", label: "精度" },
  { key: "recall_minority", label: "召回(少数类)" },
];
// 无监督验收指标（技术方案 §3.3/§3.4，与引擎 M1 门禁同源；≥ 方向，除 normal_fpr 反向）
const ANOMALY_METRIC_ROWS: { key: string; label: string }[] = [
  { key: "synthetic_auc", label: "合成基准 AUC" },
  { key: "normal_fpr", label: "误报率 ≤" },
  { key: "stability", label: "稳定性" },
  { key: "perturbation_recall", label: "扰动检出率" },
];

interface ProjectOption { id: string; name?: string }
interface DatasetOption { id: string; name?: string; filename?: string; row_count?: number; column_count?: number }
interface ProfileOption { id: string; name: string; model_id: string; is_default?: boolean; enabled?: boolean }

export default function AgentModelingWizard({ onSubmitted }: { onSubmitted?: () => void }) {
  const { lang } = useI18n();
  const zh = lang === "zh";
  const [, setSearchParams] = useSearchParams();

  const [step, setStep] = useState<StepId>(1);
  const [projects, setProjects] = useState<ProjectOption[]>([]);
  const [projectId, setProjectId] = useState("");
  const [datasets, setDatasets] = useState<DatasetOption[]>([]);
  const [datasetId, setDatasetId] = useState("");
  const [columns, setColumns] = useState<string[]>([]);
  const [selectedColumns, setSelectedColumns] = useState<Record<string, boolean>>({});
  const [columnNotes, setColumnNotes] = useState<Record<string, string>>({});
  const [targetColumn, setTargetColumn] = useState("");
  // 建模范式（技术方案 §2.1）：supervised 默认（存量体验零变化）；anomaly
  // 无监督异常检测——目标列隐藏（非置灰）、污染率先验出现。随 guidance 固化。
  const [taskType, setTaskType] = useState<"supervised" | "anomaly">("supervised");
  const [contamination, setContamination] = useState(0.01);
  // 分工况建模（技术方案 §3.6）：可选工况列，随配方固化（部署路由拓扑二期）
  const [conditionColumn, setConditionColumn] = useState("");
  const [profiles, setProfiles] = useState<ProfileOption[]>([]);
  const [llmProfileId, setLlmProfileId] = useState("");
  // 运行期全自动（2026-11-13 用户澄清：「逐步确认」指向导分步填写，训练
  // 跑起来当然全自动——逐步确认模式开关已退役，不再插运行期暂停）
  const stepByStep = false;
  // 知识源（S1 注入）：平台经验默认开（参数可配+条目可勾选）；知识库按多选
  const [useExperience, setUseExperience] = useState(true);
  const [kbIds, setKbIds] = useState<string[]>([]);
  const [kbOptions, setKbOptions] = useState<{ id: string; name: string; document_count: number }[]>([]);
  const [experienceAll, setExperienceAll] = useState<{ id: string; situation: string; lesson: string; confidence: number }[]>([]);
  const [expTopK, setExpTopK] = useState(5);
  const [expMinConf, setExpMinConf] = useState(0.80);
  const [expSelected, setExpSelected] = useState<string[]>([]);
  // 候选 = active + 置信度≥阈值，按置信度降序取前 topK；候选变化时默认全选
  const experienceCandidates = useMemo(() => (
    experienceAll
      .filter((e) => Number(e.confidence) >= expMinConf)
      .sort((a, b) => Number(b.confidence) - Number(a.confidence))
      .slice(0, expTopK)
  ), [experienceAll, expMinConf, expTopK]);
  useEffect(() => {
    setExpSelected(experienceCandidates.map((e) => e.id));
  }, [experienceCandidates]);
  // 从模板选择回填（2026-12-24 补缺口①）：载入自己沉淀的 analysis 模板供 S1 选用
  useEffect(() => {
    listPromptTemplates({ stage: "analysis" })
      .then((items) => setAnalysisTemplates(items as Array<{ id: string; name: string; content: string; usage_count: number }>))
      .catch(() => setAnalysisTemplates([]));
  }, []);
  // 已安装技能（2026-12-15 运行时接入）：用户主动选用 ≤5；推荐项标「推荐」
  // 不默认勾选（范围假设 A2——推荐错了没有副作用）
  const [skillOptions, setSkillOptions] = useState<AgentSkill[]>([]);
  const [skillIds, setSkillIds] = useState<string[]>([]);
  const [skillRecs, setSkillRecs] = useState<SkillRecommendation[]>([]);
  // 全量数据训练（真实实验合同，默认开）：关=超大数据集保护性抽样上限
  const [fullData, setFullData] = useState(true);

  // Step 2
  // 数据形态全局单选已退役（用户指示）：列级「数据类型」自动识别 + 可改。
  // 波形是"这类列"而非固定列名（cvei/cvev/cver/cvep 只是当前数据里的实例，
  // 下次可能换名）：列名含 wave/波形，或字符串列单元格为长编码串（≥100
  // 字符，波形编码指纹；VIN/编号类短 ID 不误判）判为波形，其余表格。
  // shapeOverrides 只记用户手改，列清单变化不覆盖已选值。
  const [autoShapes, setAutoShapes] = useState<Record<string, ColumnShape>>({});
  // 第二步「数据类型」列：pandas dtype 映射的友好标签（int/float/string/日期/bool），预览自动分析
  const [columnDtypes, setColumnDtypes] = useState<Record<string, string>>({});
  const [shapeOverrides, setShapeOverrides] = useState<Record<string, ColumnShape>>({});
  const [columnFilter, setColumnFilter] = useState("");
  const [columnDirectives, setColumnDirectives] = useState<Record<string, "keep" | "drop" | "">>({});
  const [featurePrompt, setFeaturePrompt] = useState("");

  // Step 3
  // 白名单默认全勾（用户指示 2026-11-06）：默认即全算法族搜索，用户取消
  // 勾选来收窄；全不选仍等价于全族（payload 语义不变）。
  // 范式切换（用户建议 2）：无监督白名单=三族（iforest/ocsvm/autoencoder，
  // 二期 M5 AE 采纳），监督白名单=8 监督族；切换范式时白名单整体重置为
  // 新范式的默认全勾。
  const whitelistOptions = taskType === "anomaly" ? AUTOML_ANOMALY_ALGORITHM_OPTIONS : AUTOML_ALGORITHM_OPTIONS;
  const [algorithmWhitelist, setAlgorithmWhitelist] = useState<Record<string, boolean>>(
    () => Object.fromEntries(AUTOML_ALGORITHM_OPTIONS.map((alg) => [alg.value, true])),
  );
  useEffect(() => {
    setAlgorithmWhitelist(Object.fromEntries(whitelistOptions.map((alg) => [alg.value, true])));
  }, [taskType]);
  const [paramHints, setParamHints] = useState({ trials: "", budget_seconds: "", cv_folds: "" });
  // 集成学习（多模型加权投票）：启用后 S3 取主指标前 K 名候选 soft-voting
  const [ensembleEnabled, setEnsembleEnabled] = useState(false);
  const [ensembleTopK, setEnsembleTopK] = useState("3");
  const [modelingPrompt, setModelingPrompt] = useState("");

  // Step 4
  const [metricGates, setMetricGates] = useState<Record<string, string>>({});
  const [reviewFocus, setReviewFocus] = useState("");
  // 已知异常样本弱监督验证（技术方案 §3.4 S4，无监督可选）：上传少量已确认
  // 异常样本 CSV，S4 门禁通过后冠军模型打分验证检出率（观察项，不一票否决）
  const [knownAnomalyRows, setKnownAnomalyRows] = useState<Record<string, unknown>[]>([]);
  const [testDatasetId, setTestDatasetId] = useState("");
  const [maxRounds, setMaxRounds] = useState("3");
  const [analysisPrompt, setAnalysisPrompt] = useState("");

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  // sp-1 画像（缺失率/互信息排名——列级出域，无行样例）；minority=目标列少数类
  // （第五步缺陷类预览：无语义描述时按少数类判报错回流，与验收口径一致）
  const [profileStats, setProfileStats] = useState<{
    missing: Record<string, number>;
    miRank: Record<string, number>;
    minority?: string;
  }>({ missing: {}, miRank: {} });
  const [templateSaved, setTemplateSaved] = useState("");
  // 从模板选择回填（2026-12-24 用户需求补缺口①）：向导消费提示词模板页沉淀的
  // analysis 模板——选中回填输入框并调 use 端点计数（补缺口②），使用次数进选项标签
  const [analysisTemplates, setAnalysisTemplates] = useState<Array<{ id: string; name: string; content: string; usage_count: number }>>([])

  // 最近一次运行的定稿脚本（sp-2 脚本预览数据源）
  const [lastScript, setLastScript] = useState("");

  useEffect(() => {
    if (!datasetId || !targetColumn) {
      setProfileStats({ missing: {}, miRank: {} });
      return;
    }
    let cancelled = false;
    fetchDatasetProfile(datasetId, targetColumn, projectId || undefined)
      .then((profile) => {
        if (cancelled) return;
        const missing: Record<string, number> = {};
        profile.columns.forEach((column) => {
          missing[column.name] = column.missing_rate;
        });
        const miRank: Record<string, number> = {};
        profile.mutual_info_top.forEach((item, index) => {
          miRank[item.column] = index + 1;
        });
        const distribution = Object.entries(profile.target?.distribution ?? {});
        const minority = distribution.length >= 2
          ? distribution.reduce((least, item) => (item[1] < least[1] ? item : least))[0]
          : undefined;
        setProfileStats({ missing, miRank, minority });
      })
      .catch(() => setProfileStats({ missing: {}, miRank: {} }));
    return () => {
      cancelled = true;
    };
  }, [datasetId, targetColumn, projectId]);

  useEffect(() => {
    apiClient.get("/projects").then((res) => {
      const items = Array.isArray(res.data) ? res.data : res.data?.items;
      setProjects(Array.isArray(items) ? items : []);
    }).catch(() => setProjects([]));
    apiClient.get("/llm-profiles").then((res) => {
      const items = Array.isArray(res.data) ? res.data : res.data?.items || [];
      setProfiles(items);
      // 默认选中限启用档案（默认优先；默认被停用则取第一个启用的）
      const enabledItems = items.filter((p: ProfileOption) => p.enabled !== false);
      const preferred = enabledItems.find((p: ProfileOption) => p.is_default) ?? enabledItems[0];
      if (preferred) setLlmProfileId(String(preferred.id));
    }).catch(() => setProfiles([]));
  }, []);

  useEffect(() => {
    setDatasets([]); setDatasetId("");
    if (!projectId) return;
    listDatasets(projectId).then((items) => setDatasets(Array.isArray(items) ? items : [])).catch(() => setDatasets([]));
  }, [projectId]);

  // 知识源：平台经验全量 active 清单（候选按阈值/topK 前端过滤）与知识库清单
  useEffect(() => {
    let cancelled = false;
    apiClient.get("/knowledge-center/experience", { params: { status: "active" } })
      .then((r) => {
        if (cancelled) return;
        const entries = Array.isArray(r.data) ? r.data : [];
        setExperienceAll(entries.map((e: { id: string; situation: string; lesson: string; confidence: number }) => ({
          id: e.id, situation: e.situation, lesson: e.lesson, confidence: e.confidence,
        })));
      })
      .catch(() => { if (!cancelled) setExperienceAll([]); });
    apiClient.get("/knowledge/bases")
      .then((r) => {
        if (cancelled) return;
        // 排除「平台经验（系统分区）」：与上方平台经验注入重复
        const bases = (Array.isArray(r.data) ? r.data : [])
          .filter((b: { name: string }) => b.name !== "平台经验（系统分区）");
        setKbOptions(bases.slice(0, 12));
      })
      .catch(() => { if (!cancelled) setKbOptions([]); });
    // 已安装技能清单（只列已启用；加载失败静默降级为空清单）
    listSkills()
      .then((items) => { if (!cancelled) setSkillOptions(items.filter((s) => s.enabled)); })
      .catch(() => { if (!cancelled) setSkillOptions([]); });
    return () => { cancelled = true; };
  }, []);

  // 技能推荐：数据集名 + 目标列 + 分析提示词，输入变化防抖调用推荐接口
  useEffect(() => {
    const text = [
      datasets.find((d) => d.id === datasetId)?.name ?? "",
      targetColumn,
      analysisPrompt,
    ].filter(Boolean).join(" ").trim();
    if (!text) { setSkillRecs([]); return; }
    let cancelled = false;
    const timer = setTimeout(() => {
      recommendSkills(text, 3)
        .then((recs) => { if (!cancelled) setSkillRecs(recs); })
        .catch(() => { if (!cancelled) setSkillRecs([]); });
    }, 500);
    return () => { cancelled = true; clearTimeout(timer); };
  }, [datasetId, datasets, targetColumn, analysisPrompt]);

  const applyRecommendedSkills = () => {
    const recommended = skillRecs.map((r) => r.skill_id);
    if (!recommended.length) return;
    setSkillIds((cur) => Array.from(new Set([...cur, ...recommended])).slice(0, 5));
  };

  // sp-2 脚本预览数据源：本项目最近一次 Agent 运行的定稿脚本
  useEffect(() => {
    if (!projectId) { setLastScript(""); return; }
    let cancelled = false;
    listAgentRuns(10).then(async (runs) => {
      if (cancelled) return;
      const mine = runs.find((run) => run.project_id === projectId);
      if (!mine) { setLastScript(""); return; }
      try {
        const detail = await getAgentRun(mine.id);
        if (cancelled) return;
        const rounds = detail.memory_json?.rounds ?? [];
        for (let i = rounds.length - 1; i >= 0; i -= 1) {
          const attempts = rounds[i]?.s2_attempts ?? [];
          for (let j = attempts.length - 1; j >= 0; j -= 1) {
            const script = (attempts[j] as { script?: string; ok?: boolean });
            if (script?.ok && script.script) { setLastScript(script.script); return; }
          }
        }
        setLastScript("");
      } catch { setLastScript(""); }
    }).catch(() => setLastScript(""));
    return () => { cancelled = true; };
  }, [projectId]);

  useEffect(() => {
    setColumns([]); setSelectedColumns({}); setColumnNotes({}); setColumnDirectives({}); setShapeOverrides({}); setAutoShapes({}); setColumnDtypes({}); setTargetColumn("");
    if (!datasetId) return;
    getDatasetPreview(datasetId).then((data) => {
      const cols: string[] = Array.isArray(data.columns)
        ? data.columns.filter((c: unknown): c is string => typeof c === "string")
        : [];
      setColumns(cols);
      // 列级数据分类自动识别（按"这类列"的结构特征，不写死列名）：
      // 列名含 wave/波形；或字符串列的样例单元格出现 ≥100 字符的长编码串
      // （波形编码的指纹——cvei/cvev/cver/cvep 此类；VIN/工位号等短 ID
      // 不误判）。预览行与 dtypes 都拿不到信息时记 unknown（提交时跳过）。
      const rows: Array<Record<string, unknown>> = Array.isArray(data.preview) ? data.preview : [];
      const dtypes: Record<string, string> = (data.dtypes ?? {}) as Record<string, string>;
      const shapes: Record<string, ColumnShape> = {};
      const dtypeLabels: Record<string, string> = {};
      for (const col of cols) {
        const samples = rows
          .map((row) => row?.[col])
          .filter((value) => value !== null && value !== undefined);
        const stringSamples = samples.filter((value): value is string => typeof value === "string" && value.length > 0);
        const hasEvidence = samples.length > 0 || dtypes[col] !== undefined || /wave|波形/i.test(col);
        const isStringType = (dtypes[col] ?? "object") === "object" || stringSamples.length > 0;
        const maxLen = stringSamples.reduce((max, value) => Math.max(max, value.length), 0);
        shapes[col] = !hasEvidence ? "unknown"
          : /wave|波形/i.test(col) || (isStringType && maxLen >= 100)
            ? "waveform"
            : "tabular";
        dtypeLabels[col] = friendlyDtype(dtypes[col], samples);
      }
      setAutoShapes(shapes);
      setColumnDtypes(dtypeLabels);
      setTargetColumn(cols.includes("DECIDE(判定（最终判定）（0-不合格，1-合格）)")
        ? "DECIDE(判定（最终判定）（0-不合格，1-合格）)"
        : cols.includes("label") ? "label" : cols.includes("fault") ? "fault" : "");
    }).catch(() => setColumns([]));
  }, [datasetId]);

  const chosenNotes = useMemo(
    () => Object.entries(columnNotes)
      .filter(([column, note]) => note.trim() && selectedColumns[column])
      .map(([column, note]) => ({ column, note: note.trim() })),
    [columnNotes, selectedColumns],
  );

  const stepStatus = (n: StepId) => (n === step ? "on" : n < step ? "done" : "");
  // 数据分类三级取值：手改 > 预览结构识别 > 列名兜底（预览失败时名字含
  // wave/波形 判波形，其余 unknown——不写死具体列名，波形列下次可能换名）。
  const shapeOf = (column: string): ColumnShape =>
    shapeOverrides[column] ?? autoShapes[column]
    ?? (/wave|波形/i.test(column) ? "waveform" : "unknown");
  // 第二步列清单 = 全部非目标列（30 列上限已退役）；筛选项只影响显示，
  // 载荷始终带全量，避免"搜索态下提交漏列"。
  const directiveColumns = columns.filter(
    (c) => c !== targetColumn
      && (!columnFilter.trim() || c.toLowerCase().includes(columnFilter.trim().toLowerCase())),
  );
  const steps: { n: StepId; tt: string; st: string }[] = [
    { n: 1, tt: zh ? "数据分析" : "Analysis", st: zh ? "选列说明 · 提示词" : "columns · prompts" },
    { n: 2, tt: zh ? "特征工程" : "Features", st: zh ? "列数据类型 · 指令" : "dtypes · directives" },
    { n: 3, tt: zh ? "自动建模" : "Modeling", st: zh ? "算法白名单 · 参数" : "whitelist · params" },
    { n: 4, tt: zh ? "评估验收" : "Evaluation", st: zh ? "测试集 · 指标阈值" : "gates" },
    { n: 5, tt: zh ? "启动与服务化" : "Launch & Serving", st: zh ? "闭环 · 编排 · API" : "closed loop · API" },
  ];

  const submit = async (servitize: boolean) => {
    const isAnomaly = taskType === "anomaly";
    if (!datasetId || (!isAnomaly && !targetColumn)) return;
    if (isAnomaly && (!(contamination > 0) || contamination > 0.5)) return;
    setSubmitting(true); setError("");
    const gates: Record<string, number> = {};
    Object.entries(metricGates).forEach(([key, value]) => {
      const num = Number(value);
      if (value.trim() !== "" && Number.isFinite(num)) gates[key] = num;
    });
    const whitelist = Object.entries(algorithmWhitelist).filter(([, on]) => on).map(([id]) => id);
    const hints: Record<string, number | string> = {};
    if (paramHints.trials) hints.n_trials = Number(paramHints.trials);
    if (paramHints.budget_seconds) hints.budget_seconds = Number(paramHints.budget_seconds);
    if (paramHints.cv_folds) hints.cv_folds = Number(paramHints.cv_folds);
    try {
      await createAgentRun({
        dataset_artifact_id: datasetId,
        // 镜像互斥（技术方案 §2.1）：有监督必须带目标列，无监督必须不带
        ...(isAnomaly ? {} : { target_column: targetColumn }),
        project_id: projectId || null,
        llm_profile_id: llmProfileId || null,
        step_by_step: stepByStep,
        guidance: {
          task_type: taskType,
          analysis: {
            column_notes: chosenNotes,
            prompts: analysisPrompt.trim() ? [analysisPrompt.trim()] : [],
            // 真实实验合同：默认全量训练；仅用户显式关闭才允许抽样上限
            full_data: fullData,
          },
          feature: {
            // 全局 data_shape 单选已退役：列级标注随引导进 S2 提示词
            column_shapes: Object.fromEntries(
              columns.filter((c) => isAnomaly || c !== targetColumn)
                .map((c) => [c, shapeOf(c)])
                .filter(([, shape]) => shape !== "unknown")
            ),
            must_keep: Object.entries(columnDirectives).filter(([, v]) => v === "keep").map(([c]) => c),
            suggest_drop: Object.entries(columnDirectives).filter(([, v]) => v === "drop").map(([c]) => ({ column: c })),
            prompts: featurePrompt.trim() ? [featurePrompt.trim()] : [],
          },
          modeling: {
            algorithm_whitelist: whitelist,
            param_hints: hints,
            ensemble: {
              enabled: ensembleEnabled,
              top_k: Math.max(2, Math.min(5, Number(ensembleTopK) || 3)),
            },
            prompts: modelingPrompt.trim() ? [modelingPrompt.trim()] : [],
            // 无监督污染率先验（宁低勿高，缺省 1%）；有监督不携带
            ...(isAnomaly && contamination > 0 && contamination <= 0.5 ? { contamination } : {}),
            // 分工况建模（§3.6）：空 = 全量单模型
            ...(isAnomaly && conditionColumn ? { condition_column: conditionColumn } : {}),
          },
          evaluation: {
            custom_test_dataset_id: testDatasetId || null,
            metric_gates: gates,
            review_focus: reviewFocus.trim() ? [reviewFocus.trim()] : [],
            ...(isAnomaly && knownAnomalyRows.length ? { known_anomaly_rows: knownAnomalyRows } : {}),
          },
          max_rounds: Math.max(1, Math.min(10, Number(maxRounds) || 3)),
          auto_servitize: servitize,
          use_platform_experience: useExperience,
          knowledge_base_ids: kbIds,
          skill_ids: skillIds,
          experience_top_k: expTopK,
          experience_min_confidence: expMinConf,
          experience_entry_ids: expSelected,
        },
      });
      setSearchParams({ tab: "tasks" }, { replace: true });
      onSubmitted?.();
    } catch (e: any) {
      const detail = e?.response?.data?.detail;
      setError(typeof detail === "object"
        ? `${detail?.code ?? "failed"}: ${JSON.stringify(detail?.errors ?? detail?.message ?? "")}`.slice(0, 300)
        : String(detail || e?.message || e));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div>
      {/* 配置条 */}
      <div style={{ display: "flex", alignItems: "center", gap: 14, flexWrap: "wrap", background: "var(--v2-panel)", border: "1px solid var(--v2-line)", borderRadius: 12, padding: "10px 14px", marginBottom: 14 }}>
        <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12.5 }}>
          {zh ? "项目" : "Project"}
          <select className="v2-select" style={{ minWidth: 130 }} value={projectId} onChange={(e) => setProjectId(e.target.value)} aria-label={zh ? "选择项目" : "Project"}>
            <option value="">—</option>
            {projects.map((p) => <option key={p.id} value={p.id}>{p.name ?? p.id}</option>)}
          </select>
        </label>
        <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12.5 }}>
          {zh ? "数据集" : "Dataset"}
          <select className="v2-select" style={{ minWidth: 210 }} value={datasetId} onChange={(e) => setDatasetId(e.target.value)} disabled={!projectId} aria-label={zh ? "选择数据集" : "Dataset"}>
            <option value="">{zh ? "— 选择数据集 —" : "—"}</option>
            {datasets.map((d) => <option key={d.id} value={d.id}>
              {d.name ?? d.filename ?? d.id}{d.row_count != null ? `（${d.row_count.toLocaleString()} 行 × ${d.column_count ?? "?"} 列）` : ""}
            </option>)}
          </select>
        </label>
        <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12.5 }}>
          {zh ? "任务类型" : "Task type"}
          <select className="v2-select" style={{ minWidth: 150 }} value={taskType} onChange={(e) => {
            const next = e.target.value === "anomaly" ? "anomaly" : "supervised";
            setTaskType(next);
            // 范式互斥（技术方案 §2.1）：切换即清空目标列（换范式=重选）
            if (next === "anomaly") setTargetColumn("");
          }} aria-label={zh ? "选择任务类型" : "Task type"}>
            <option value="supervised">{zh ? "有监督" : "Supervised"}</option>
            <option value="anomaly">{zh ? "异常检测（无监督）" : "Anomaly detection"}</option>
          </select>
        </label>
        {taskType === "anomaly" ? (
          // 无监督：目标列控件整体隐藏（非置灰），污染率先验出现（宁低勿高）
          <>
            <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12.5 }}>
              {zh ? "污染率（预期异常比例）" : "Contamination"}
              <input className="v2-select" style={{ width: 92 }} type="number" min={0.001} max={0.5} step={0.005}
                value={contamination} onChange={(e) => setContamination(Number(e.target.value) || 0.01)}
                aria-label={zh ? "污染率" : "Contamination"} title={zh ? "推荐 0.005–0.01；设得过低（如 0.001）会收紧误报门禁，任务易在千分位波动上挂验收" : "recommended 0.005–0.01"} />
            </label>
            <span style={{ fontSize: 11, color: "var(--v2-dim, #999)", marginLeft: 8 }}>
              {zh ? "推荐 0.005–0.01（设得过低会收紧误报门禁，验收易挂）" : "recommended 0.005–0.01 (too low tightens the FPR gate)"}
            </span>
            <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12.5 }}>
              {zh ? "工况列（可选）" : "Condition column"}
              <select className="v2-select" style={{ minWidth: 140 }} value={conditionColumn}
                onChange={(e) => setConditionColumn(e.target.value)} aria-label={zh ? "选择工况列" : "Condition column"}>
                <option value="">{zh ? "不分工况" : "—"}</option>
                {columns.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </label>
          </>
        ) : (
          <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12.5 }}>
            {zh ? "目标列" : "Target"}
            <select className="v2-select" style={{ minWidth: 180 }} value={targetColumn} onChange={(e) => setTargetColumn(e.target.value)} disabled={!columns.length} aria-label={zh ? "选择目标列" : "Target column"}>
              <option value="">—</option>
              {columns.map((c) => <option key={c} value={c}>{c}</option>)}
            </select>
          </label>
        )}
        <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12.5 }}>
          {zh ? "模型" : "Model"}
          <select className="v2-select" style={{ minWidth: 170 }} value={llmProfileId} onChange={(e) => setLlmProfileId(e.target.value)} aria-label={zh ? "选择大模型档案" : "LLM profile"}>
            {/* 只列启用的模型档案：未启用的供应商/模型不可在新建任务中使用 */}
            {profiles.filter((p) => p.enabled !== false).length === 0 ? <option value="">{zh ? "（无启用的模型档案）" : "(no enabled profiles)"}</option> : null}
            {profiles.filter((p) => p.enabled !== false).map((p) => (
              <option key={String(p.id)} value={String(p.id)}>{p.name}-{p.model_id}{p.is_default ? (zh ? "（默认）" : " (default)") : ""}</option>
            ))}
          </select>
        </label>
      </div>

      {/* 步骤条 */}
      <div className="v2-steps" role="tablist" aria-label={zh ? "向导步骤" : "Wizard steps"}>
        {steps.map((s) => (
          <button key={s.n} type="button" className={`v2-step ${stepStatus(s.n)}`}
            onClick={() => s.n < step && setStep(s.n)}>
            <span className="n">{s.n < step ? "✓" : s.n}</span>
            <span><span className="tt">{s.tt}</span><br /><span className="st">{s.st}</span></span>
          </button>
        ))}
      </div>

      {/* Step 1 数据分析 */}
      {step === 1 && (
        <>
          <div className="v2-panel">
            <h4><span className="bar" />{zh ? "选择数据并说明（勾选列 + 行内备注，帮助大模型理解业务语义）" : "Columns + inline notes"}
              <span className="more">{zh ? `已选 ${Object.values(selectedColumns).filter(Boolean).length} / ${columns.length} 列` : ""}</span></h4>
            <div style={{ maxHeight: 560, overflowY: "auto", border: "1px solid var(--v2-line)", borderRadius: 8 }}>
              <table className="v2-table" style={{ margin: 0 }}>
                <thead><tr>
                  <th><input type="checkbox" aria-label={zh ? "全选列" : "select all columns"}
                    checked={columns.length > 0 && columns.every((c) => !!selectedColumns[c])}
                    onChange={(e) => {
                      // 全选/清空全量列（含目标列；行内备注不受影响）
                      const next: Record<string, boolean> = {};
                      if (e.target.checked) columns.forEach((c) => { next[c] = true; });
                      setSelectedColumns(next);
                    }} /></th>
                  <th>{zh ? "列名" : "Column"}</th>
                  <th>{zh ? "缺失率" : "Missing"}</th>
                  <th>{zh ? "互信息排名" : "MI rank"}</th>
                  <th>{zh ? "我的备注（直接进分析提示词）" : "My note (joins the analysis prompt)"}</th>
                </tr></thead>
                <tbody>
                  {columns.length === 0 ? (
                    <tr><td colSpan={5} className="v2-empty">{projectId
                      ? (zh ? "选择数据集后展示列清单" : "Pick a dataset to list columns")
                      : (zh ? "先在上方选择项目与数据集" : "Choose a project and dataset above")}</td></tr>
                  ) : null}
                  {columns.map((column) => (
                    <tr key={column}>
                      <td><input type="checkbox" aria-label={`select ${column}`} checked={!!selectedColumns[column]}
                        onChange={(e) => setSelectedColumns((cur) => ({ ...cur, [column]: e.target.checked }))} /></td>
                      <td className="tt" style={{ color: column === targetColumn ? "var(--v2-gold)" : undefined }}>
                        {column}{column === targetColumn ? (zh ? "（目标列）" : " (target)") : ""}
                      </td>
                      <td>{profileStats.missing[column] !== undefined
                        ? `${(profileStats.missing[column] * 100).toFixed(1)}%` : "-"}</td>
                      <td>{profileStats.miRank[column] ? `#${profileStats.miRank[column]}` : "—"}</td>
                      <td><input className="v2-select" style={{ minWidth: 260, width: "90%" }} value={columnNotes[column] ?? ""}
                        placeholder={zh ? "选中的列与备注会成为大模型的重点输入" : "note"}
                        onChange={(e) => setColumnNotes((cur) => ({ ...cur, [column]: e.target.value }))} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
          <div className="v2-panel">
            <h4><span className="bar" />{zh ? "数据与训练真实性" : "Data & training fidelity"}</h4>
            <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12.5, cursor: "pointer" }}>
              <input type="checkbox" checked={fullData} onChange={(e) => setFullData(e.target.checked)} />
              <span>
                <b>{zh ? "全量数据训练（推荐）" : "Full-data training (recommended)"}</b>
                <span className="more" style={{ display: "block", color: "var(--v2-dim)", fontSize: 11.5 }}>
                  {zh
                    ? "验收训练使用全部行、类别编码不截断——指标 100% 对应本数据集。仅在数据集达数十万行、验收等待过长时关闭；关闭后超 2 万行将分层抽样，指标旁会显式标注「抽样结果，非全量」。"
                    : "Acceptance training uses every row with no category truncation. Turn off only for very large datasets (sampling cap 20k rows applies and is prominently labeled)."}
                </span>
              </span>
            </label>
          </div>
          <div className="v2-panel">
            <h4><span className="bar" />{zh ? "分析提示词（可选）" : "Analysis prompt (optional)"}</h4>
            {/* 从模板选择回填（2026-12-24 补缺口①②）：选中回填输入框并计数 */}
            {analysisTemplates.length > 0 && (
              <div style={{ marginBottom: 8 }}>
                <select className="v2-select" style={{ width: "100%", maxWidth: 420 }}
                  value=""
                  onChange={(e) => {
                    const template = analysisTemplates.find((item) => item.id === e.target.value);
                    if (!template) return;
                    setAnalysisPrompt(template.content);
                    usePromptTemplate(template.id).then(() => {
                      setAnalysisTemplates((cur) => cur.map((item) => (
                        item.id === template.id ? { ...item, usage_count: item.usage_count + 1 } : item
                      )));
                    }).catch(() => undefined);
                  }}
                >
                  <option value="">{zh ? "从模板选择（回填后可再编辑，并计入使用次数）" : "Pick a template (fills the prompt, counts usage)"}</option>
                  {analysisTemplates.map((item) => (
                    <option key={item.id} value={item.id}>{`${item.name} · 用${item.usage_count}次`}</option>
                  ))}
                </select>
              </div>
            )}
            <input className="v2-select" style={{ width: "100%", minWidth: 0 }} value={analysisPrompt}
              placeholder={zh ? "例如：这批数据来自换夹具后的产线，重点排查工装相关漂移…" : "e.g. focus on fixture drift…"}
              onChange={(e) => setAnalysisPrompt(e.target.value)} />
            <div style={{ display: "flex", flexWrap: "wrap", gap: 7, marginTop: 8 }}>
              {ANALYSIS_PROMPT_CHIPS.map((chip) => (
                <button key={chip.label} type="button" className="v2-chip" style={{ cursor: "pointer" }}
                  onClick={() => setAnalysisPrompt((cur) => (cur ? cur + "；" : "") + chip.prompt)}>{chip.label}</button>
              ))}
              <button type="button" className="v2-chip" style={{ cursor: analysisPrompt.trim() ? "pointer" : "not-allowed", opacity: analysisPrompt.trim() ? 1 : 0.5 }}
                onClick={() => {
                  const content = analysisPrompt.trim();
                  if (!content) return;
                  apiClient.post("/prompt-templates", {
                    name: (zh ? "分析模板 " : "analysis ") + new Date().toISOString().slice(5, 16).replace("T", " "),
                    stage: "analysis",
                    content,
                  }).then(() => {
                    setTemplateSaved(zh ? "已存为模板 ✓" : "saved ✓");
                    setTimeout(() => setTemplateSaved(""), 2500);
                  }).catch(() => setTemplateSaved(zh ? "保存失败" : "failed"));
                }}>{zh ? "存为模板" : "Save template"}{templateSaved ? ` ${templateSaved}` : ""}</button>
            </div>
          </div>
          <div className="v2-panel">
            <h4><span className="bar" />{zh ? "知识源（S1 注入 · 检索失败自动降级）" : "Knowledge sources (injected into S1)"}
              <span className="more">{zh ? "命中情况随任务档案「注入的经验」面板展示" : "hits shown in the run archive panel"}</span></h4>
            <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12.5, cursor: "pointer" }}>
              <input type="checkbox" aria-label={zh ? "注入平台经验" : "inject platform experience"}
                checked={useExperience}
                onChange={(e) => setUseExperience(e.target.checked)} />
              {zh ? "平台经验" : "Platform experience"}
            </label>
            {useExperience ? (
              <>
                <div style={{ display: "flex", alignItems: "center", gap: 16, margin: "8px 0 4px 24px", fontSize: 12.5, flexWrap: "wrap" }}>
                  <label style={{ display: "flex", alignItems: "center", gap: 6 }}>
                    {zh ? "注入条数" : "top-k"}
                    <select className="v2-select" style={{ width: 76 }} aria-label={zh ? "经验注入条数" : "experience top-k"}
                      value={expTopK}
                      onChange={(e) => setExpTopK(Number(e.target.value))}>
                      <option value={3}>3</option>
                      <option value={4}>4</option>
                      <option value={5}>5</option>
                    </select>
                  </label>
                  <label style={{ display: "flex", alignItems: "center", gap: 6 }}>
                    {zh ? "最低置信度" : "min confidence"}
                    <input type="number" className="v2-select" style={{ width: 90 }} aria-label={zh ? "经验最低置信度" : "experience min confidence"}
                      min={0.80} max={1.00} step={0.05}
                      value={expMinConf}
                      onChange={(e) => {
                        const v = Math.min(1, Math.max(0.8, Number(e.target.value) || 0.8));
                        setExpMinConf(Math.round(v * 100) / 100);
                      }} />
                  </label>
                </div>
                <div style={{ margin: "4px 0 4px 24px", display: "flex", flexDirection: "column", gap: 4 }}>
                  {experienceCandidates.length === 0 ? (
                    <span style={{ fontSize: 12, color: "var(--v2-sub)" }}>{zh ? "暂无可注入的平台经验（调整阈值或到知识中心 → 平台经验维护）" : "no injectable experience entries"}</span>
                  ) : experienceCandidates.map((item) => (
                    <label key={item.id} style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12, color: "var(--v2-sub)", cursor: "pointer" }}>
                      <input type="checkbox" aria-label={`exp ${item.situation}`}
                        checked={expSelected.includes(item.id)}
                        onChange={(e) => setExpSelected((cur) => (e.target.checked ? [...cur, item.id] : cur.filter((x) => x !== item.id)))} />
                      <span>
                        <span style={{ color: "var(--v2-dim)" }}>[{item.situation}]</span> → {item.lesson}
                        <span style={{ color: "var(--v2-dim)" }}>（置信度 {Number(item.confidence).toFixed(2)}）</span>
                      </span>
                    </label>
                  ))}
                </div>
              </>
            ) : null}
            <div style={{ marginTop: 8, fontSize: 12.5, color: "var(--v2-sub)" }}>
              {zh ? "知识中心知识库（可多选，检索相关段落进 S1）：" : "Knowledge bases (multi-select):"}
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: "6px 16px", margin: "6px 0 0 24px" }}>
              {kbOptions.length === 0 ? (
                <span style={{ fontSize: 12, color: "var(--v2-dim)" }}>{zh ? "（暂无知识库）" : "(no knowledge bases)"}</span>
              ) : kbOptions.map((kb) => (
                <label key={kb.id} style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12.5, cursor: "pointer" }}>
                  <input type="checkbox" aria-label={`kb ${kb.name}`}
                    checked={kbIds.includes(kb.id)}
                    onChange={(e) => setKbIds((cur) => (e.target.checked ? [...cur, kb.id] : cur.filter((x) => x !== kb.id)))} />
                  {kb.name}
                  <span style={{ color: "var(--v2-dim)", fontSize: 11.5 }}>{kb.document_count} 文档</span>
                </label>
              ))}
            </div>
            {/* 已安装技能（2026-12-15 运行时接入）：推荐标「推荐」不默认勾选；
                依赖由后端按 frontmatter 自动补齐；上限 5 个 */}
            <div style={{ marginTop: 10, fontSize: 12.5, color: "var(--v2-sub)", display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
              <span>{zh ? "已安装技能（S1/S2 注入方法规范，最多 5 个）：" : "Installed skills (method specs for S1/S2, max 5):"}</span>
              {skillRecs.length > 0 && (
                <button type="button" className="v2-btn ghost" style={{ fontSize: 12, padding: "2px 10px" }}
                  onClick={applyRecommendedSkills}>
                  {zh ? `选用推荐项（${skillRecs.length}）` : `Use recommended (${skillRecs.length})`}
                </button>
              )}
            </div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: "6px 16px", margin: "6px 0 0 24px" }}>
              {skillOptions.length === 0 ? (
                <span style={{ fontSize: 12, color: "var(--v2-dim)" }}>
                  {zh ? "（暂无已安装技能——到智能体中心 / 已安装技能 安装）" : "(no installed skills)"}
                </span>
              ) : skillOptions.map((skill) => {
                const recommended = skillRecs.some((r) => r.skill_id === skill.id);
                return (
                  <label key={skill.id} style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 12.5, cursor: "pointer" }}>
                    <input type="checkbox" aria-label={`skill ${skill.name}`}
                      checked={skillIds.includes(skill.id)}
                      onChange={(e) => setSkillIds((cur) => (e.target.checked
                        ? (cur.includes(skill.id) ? cur : [...cur, skill.id]).slice(0, 5)
                        : cur.filter((x) => x !== skill.id)))} />
                    {skill.name}
                    {recommended && (
                      <span data-testid="skill-recommended" style={{ fontSize: 11, color: "var(--v2-blue, #2f9bf5)", border: "1px solid currentColor", borderRadius: 6, padding: "0 4px" }}>
                        {zh ? "推荐" : "recommended"}
                      </span>
                    )}
                    <span style={{ color: "var(--v2-dim)", fontSize: 11.5 }}>{skill.version}</span>
                  </label>
                );
              })}
            </div>
            {skillIds.length > 0 && (
              <div style={{ margin: "4px 0 0 24px", fontSize: 11.5, color: "var(--v2-dim)" }}>
                {zh ? "已选技能会增加每次模型调用的输入 token。" : "Selected skills increase input tokens per model call."}
              </div>
            )}
          </div>
        </>
      )}

      {/* Step 2 特征工程 */}
      {step === 2 && (
        <>
          <div className="v2-panel">
            <h4><span className="bar" />{zh ? "列级指令（可选）" : "Column directives (optional)"}
              <span className="more">{zh ? `全部 ${columns.filter((c) => c !== targetColumn).length} 列 · 数据分类自动识别（波形列=长编码串，换名也能识别），可手动调整` : `all ${columns.filter((c) => c !== targetColumn).length} columns · auto-detected, editable`}</span></h4>
            <input className="v2-select" style={{ width: "100%", minWidth: 0, marginBottom: 8 }}
              aria-label={zh ? "筛选列" : "filter columns"}
              placeholder={zh ? "输入列名关键词筛选显示（不影响提交范围）" : "filter columns (display only)"}
              value={columnFilter}
              onChange={(e) => setColumnFilter(e.target.value)} />
            <div style={{ maxHeight: 560, overflowY: "auto", border: "1px solid var(--v2-line)", borderRadius: 8 }}>
              <table className="v2-table" style={{ margin: 0 }}>
                <thead><tr>
                  <th>{zh ? "列" : "Column"}</th>
                  <th>{zh ? "数据分类" : "Data class"}</th>
                  <th>{zh ? "数据类型" : "Data type"}</th>
                  <th>{zh ? "指令" : "Directive"}</th>
                </tr></thead>
                <tbody>
                  {directiveColumns.map((column) => (
                    <tr key={column}>
                      <td className="tt">{column}</td>
                      <td>
                        <select className="v2-select" style={{ minWidth: 100 }} aria-label={`${zh ? "数据分类" : "data class"} ${column}`}
                          value={shapeOf(column)}
                          onChange={(e) => setShapeOverrides((cur) => ({ ...cur, [column]: e.target.value as ColumnShape }))}>
                          <option value="tabular">{zh ? "表格" : "Tabular"}</option>
                          <option value="waveform">{zh ? "波形" : "Waveform"}</option>
                          <option value="unknown">{zh ? "未知" : "Unknown"}</option>
                        </select>
                      </td>
                      <td style={{ fontSize: 12.5, color: "var(--v2-dim)" }}>
                        {/* 波形列的存储类型是编码字符串，附注处理含义更直观 */}
                        {shapeOf(column) === "waveform" && (columnDtypes[column] ?? "string") === "string"
                          ? (zh ? "string(波形编码)" : "string (waveform)")
                          : (columnDtypes[column] ?? (zh ? "未知" : "unknown"))}
                      </td>
                      <td>
                        <select className="v2-select" style={{ minWidth: 150 }} value={columnDirectives[column] ?? ""}
                          onChange={(e) => setColumnDirectives((cur) => ({ ...cur, [column]: e.target.value as "keep" | "drop" | "" }))}>
                          <option value="">{zh ? "无" : "none"}</option>
                          <option value="keep">{zh ? "必须保留" : "must keep"}</option>
                          <option value="drop">{zh ? "建议剔除" : "suggest drop"}</option>
                        </select>
                      </td>
                    </tr>
                  ))}
                  {!directiveColumns.length ? (
                    <tr><td colSpan={4}><div className="v2-empty">{zh ? "无匹配列" : "no matching columns"}</div></td></tr>
                  ) : null}
                </tbody>
              </table>
            </div>
          </div>
          <div className="v2-panel">
            <h4><span className="bar" />{zh ? "特征提示词（可选）" : "Feature prompt (optional)"}</h4>
            <input className="v2-select" style={{ width: "100%", minWidth: 0 }} value={featurePrompt}
              placeholder={zh ? "派生特征优先比值/裕度类；缺失用中位数+缺失标记" : "e.g. prefer ratio features"}
              onChange={(e) => setFeaturePrompt(e.target.value)} />
            <div className="prompt-chips">
              {FEATURE_PROMPT_CHIPS.map((chip) => (
                <span key={chip.label} className="pchip" style={{ cursor: "pointer" }}
                  onClick={() => setFeaturePrompt((cur) => (cur ? cur + "；" : "") + chip.prompt)}>{chip.label}</span>
              ))}
            </div>
          </div>
          {/* 智能体生成的脚本预览（最近一次运行的定稿脚本，运行后实时更新） */}
          <div className="v2-panel">
            <h4><span className="bar" />{zh ? "智能体生成的脚本预览（运行后实时更新）" : "Agent script preview (live after runs)"}
              {lastScript ? <span className="more">{zh ? "最近定稿" : "latest final"} · {lastScript.length} {zh ? "字符" : "chars"}</span> : null}</h4>
            {lastScript ? (
              <div className="codebox"><span className="cm"># {zh ? "最近一次通过沙箱的特征脚本" : "latest sandbox-passed feature script"}</span>
{lastScript}</div>
            ) : (
              <div className="v2-empty">{zh ? "暂无运行记录——提交任务后此处实时展示智能体生成的脚本" : "No runs yet — the generated script appears here"}</div>
            )}
          </div>
        </>
      )}

      {/* Step 3 自动建模 */}
      {step === 3 && (
        <>
          <div className="v2-panel">
            <h4><span className="bar" />{zh ? "算法白名单（硬约束智能体训练与 S5 闭环重训的算法族，必须使用勾选的；不选 = 全族 + 内置轻量逻辑回归）" : "Algorithm whitelist (hard constraint on agent training and serving retrain families; unchecked families never train; empty = all + built-in logistic)"}</h4>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(170px, 1fr))", gap: 8 }}>
              {whitelistOptions.map((alg) => (
                <label key={alg.value} className={`v2-radio-card${algorithmWhitelist[alg.value] ? " on" : ""}`} style={{ display: "flex", alignItems: "center", gap: 8, cursor: "pointer", marginBottom: 0 }}>
                  <input type="checkbox" checked={!!algorithmWhitelist[alg.value]}
                    onChange={(e) => setAlgorithmWhitelist((cur) => ({ ...cur, [alg.value]: e.target.checked }))} />
                  <span style={{ fontSize: 12.5 }}>{alg.label}</span>
                </label>
              ))}
            </div>
          </div>
          <div className="v2-panel">
            <h4><span className="bar" />{zh ? "参数约束（留空 = 智能体按数据画像决定）" : "Param hints (empty = agent decides)"}</h4>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))", gap: 10 }}>
              <label style={{ fontSize: 12 }}>{zh ? "搜索试验数" : "Trials"}
                <input className="v2-select" style={{ width: "100%", marginTop: 4 }} value={paramHints.trials} placeholder={zh ? "自动" : "auto"}
                  onChange={(e) => setParamHints((cur) => ({ ...cur, trials: e.target.value }))} /></label>
              <label style={{ fontSize: 12 }}>{zh ? "时间预算(秒)" : "Budget (s)"}
                <input className="v2-select" style={{ width: "100%", marginTop: 4 }} value={paramHints.budget_seconds} placeholder={zh ? "自动" : "auto"}
                  onChange={(e) => setParamHints((cur) => ({ ...cur, budget_seconds: e.target.value }))} /></label>
              <label style={{ fontSize: 12 }}>{zh ? "CV 折数" : "CV folds"}
                <input className="v2-select" style={{ width: "100%", marginTop: 4 }} value={paramHints.cv_folds} placeholder="5"
                  onChange={(e) => setParamHints((cur) => ({ ...cur, cv_folds: e.target.value }))} /></label>
            </div>
          </div>
          {taskType !== "anomaly" && (
          <div className="v2-panel">
            <h4><span className="bar" />{zh ? "集成学习（可选）" : "Ensemble (optional)"}
              <span className="more">{zh ? "多模型加权投票：按验证集少数类召回自动加权 soft-voting，冠军取集成与最佳单模型更优者" : "weighted soft-voting of top-k candidates"}</span></h4>
            <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12.5, cursor: "pointer" }}>
              <input type="checkbox" aria-label={zh ? "启用集成学习" : "enable ensemble"}
                checked={ensembleEnabled}
                onChange={(e) => setEnsembleEnabled(e.target.checked)} />
              {zh ? "启用多模型加权投票集成训练" : "Enable weighted-voting ensemble training"}
            </label>
            {ensembleEnabled ? (
              <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12, marginTop: 8 }}>
                {zh ? "集成成员数（按主指标取前 K 名候选，不足 K 个时取全部）" : "Members (top-k candidates)"}
                <select className="v2-select" style={{ width: 130 }} aria-label={zh ? "集成成员数" : "ensemble members"}
                  value={ensembleTopK}
                  onChange={(e) => setEnsembleTopK(e.target.value)}>
                  <option value="2">{zh ? "前 2 名" : "top 2"}</option>
                  <option value="3">{zh ? "前 3 名" : "top 3"}</option>
                  <option value="4">{zh ? "前 4 名" : "top 4"}</option>
                  <option value="5">{zh ? "前 5 名" : "top 5"}</option>
                </select>
              </label>
            ) : null}
          </div>
          )}
          <div className="v2-panel">
            <h4><span className="bar" />{zh ? "建模提示词（可选）" : "Modeling prompt (optional)"}</h4>
            <input className="v2-select" style={{ width: "100%", minWidth: 0 }} value={modelingPrompt}
              placeholder={zh ? "召回优先于精度；需要特征重要性可解释" : "e.g. recall over precision"}
              onChange={(e) => setModelingPrompt(e.target.value)} />
            <div style={{ display: "flex", flexWrap: "wrap", gap: 7, marginTop: 8 }}>
              {MODELING_PROMPT_CHIPS.map((chip) => (
                <button key={chip.label} type="button" className="v2-chip" style={{ cursor: "pointer" }}
                  onClick={() => setModelingPrompt((cur) => (cur ? cur + "；" : "") + chip.prompt)}>{chip.label}</button>
              ))}
            </div>
          </div>
        </>
      )}

      {/* Step 4 评估验收 */}
      {step === 4 && (
        <>
          <div className="v2-panel">
            <h4><span className="bar" />{zh ? "测试集（不选 = 自动留出切分）" : "Test set (auto split by default)"}</h4>
            <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12.5, flexWrap: "wrap" }}>
              {zh ? "从项目数据集选择独立测试集" : "Pick a hold-out test dataset"}
              <select className="v2-select" style={{ minWidth: 220 }} value={testDatasetId}
                onChange={(e) => setTestDatasetId(e.target.value)} aria-label={zh ? "测试集" : "Test dataset"}>
                <option value="">{zh ? "— 自动留出 20%（分层抽样）—" : "— auto hold-out 20% —"}</option>
                {datasets.filter((d) => d.id !== datasetId).map((d) => (
                  <option key={d.id} value={d.id}>{d.name ?? d.id}</option>
                ))}
              </select>
            </label>
            <div style={{ color: "var(--v2-dim)", fontSize: 11.5, marginTop: 6 }}>
              {zh
                ? "未上传独立测试集时自动留出；测试集与训练集走同一特征工程管线。如需新数据集，请先到「算法平台 → 数据管理」上传后回到此处选择。"
                : "Auto hold-out when unset; uploads go through Data Management first."}
            </div>
          </div>
          <div className="v2-panel">
            <h4><span className="bar" />{zh ? "搜索轮数上限" : "Iteration rounds"}</h4>
            <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12.5 }}>
              {zh ? "双门禁迭代最多轮数" : "Max rounds"}
              <input className="v2-select" style={{ width: 90 }} type="number" min={1} max={10}
                value={maxRounds} onChange={(e) => setMaxRounds(e.target.value)}
                aria-label={zh ? "搜索轮数" : "Rounds"} />
              <span style={{ color: "var(--v2-dim)", fontSize: 11.5 }}>{zh ? "（1-10，默认 3；轮数越多耗时与 Token 越多）" : "1-10, default 3"}</span>
            </label>
          </div>
          <div className="v2-panel">
            <h4><span className="bar" />{zh ? (taskType === "anomaly" ? "验收指标阈值（留空 = 平台默认门禁 synthetic_auc≥0.85 / 误报率≤1.5% / 稳定性≥0.8）" : "验收指标阈值（留空项不设门禁；对大模型一票否决）") : "Acceptance gates"}</h4>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(140px, 1fr))", gap: 10 }}>
              {(taskType === "anomaly" ? ANOMALY_METRIC_ROWS : METRIC_ROWS).map((metric) => (
                <label key={metric.key} style={{ background: "var(--v2-bg)", border: "1px solid var(--v2-line)", borderRadius: 9, padding: "8px 11px", fontSize: 12 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", color: "var(--v2-sub)" }}>{metric.label} <span>{metric.key === "normal_fpr" ? "≤" : "≥"}</span></div>
                  <input className="v2-select" style={{ border: "none", background: "transparent", padding: "2px 0 0", minWidth: 0, width: "100%" }}
                    value={metricGates[metric.key] ?? ""} placeholder="—"
                    onChange={(e) => setMetricGates((cur) => ({ ...cur, [metric.key]: e.target.value }))} />
                </label>
              ))}
            </div>
          </div>
          {taskType === "anomaly" && (
          <div className="v2-panel">
            <h4><span className="bar" />{zh ? "已知异常样本验证（可选 · 弱监督）" : "Known anomaly validation (optional)"}
              <span className="more">{zh ? "上传少量已确认异常样本（10–50 行，特征列与训练数据一致），S4 门禁通过后用冠军模型打分验证检出率——观察项，不一票否决" : "score known anomalies with the champion model"}</span></h4>
            <input type="file" accept=".csv" aria-label={zh ? "上传已知异常样本" : "known anomaly csv"}
              style={{ fontSize: 12 }} onChange={(e) => {
                const file = e.target.files?.[0];
                if (!file) return;
                const reader = new FileReader();
                reader.onload = () => {
                  const text = String(reader.result || "").replace(/^\uFEFF/, "");
                  const lines = text.split(/\r?\n/).filter((line) => line.trim());
                  if (lines.length < 2) { setKnownAnomalyRows([]); return; }
                  const headers = lines[0].split(",").map((h) => h.trim());
                  const parsed = lines.slice(1, 51).map((line) => {
                    const cells = line.split(",");
                    return Object.fromEntries(headers.map((h, i) => [h, cells[i] ?? ""]));
                  });
                  setKnownAnomalyRows(parsed);
                };
                reader.readAsText(file, "utf-8");
              }} />
            {knownAnomalyRows.length > 0 && (
              <div style={{ fontSize: 12, marginTop: 6, color: "var(--v2-sub)" }}>
                已载入 {knownAnomalyRows.length} 行已知异常样本（S4 验收时用冠军模型验证检出率）
                {knownAnomalyRows.length < 10 && (
                  <span style={{ color: "var(--v2-danger, #e66f75)", marginLeft: 8 }}>
                    {zh ? "少于 10 行——后端契约要求 10–50 行，提交会被拒" : "fewer than 10 rows — backend requires 10–50"}
                  </span>
                )}
                <button type="button" style={{ marginLeft: 8, cursor: "pointer" }}
                  onClick={() => setKnownAnomalyRows([])}>{zh ? "清除" : "clear"}</button>
              </div>
            )}
          </div>
          )}
          <div className="v2-panel">
            <h4><span className="bar" />{zh ? "评审重点提示词（可选）" : "Review focus (optional)"}</h4>
            <input className="v2-select" style={{ width: "100%", minWidth: 0 }} value={reviewFocus}
              placeholder={zh ? "例如：重点解释假阴性样本的共同特征；对比上一版配方是否退化" : "e.g. explain false negatives"}
              onChange={(e) => setReviewFocus(e.target.value)} />
          </div>
          {error ? <div className="v2-note" style={{ borderColor: "rgba(230,111,117,.4)", background: "rgba(230,111,117,.07)" }}>注意：{error}</div> : null}
        </>
      )}

      {/* Step 5 启动与服务化 */}
      {step === 5 && (
        <>
          <div className="v2-note" style={{ marginBottom: 12 }}>
            {zh ? "提交后智能体将开始迭代（S1 分析 → S2 特征脚本（沙箱）→ S3 建模 → S4 双门禁评审）；全自动迭代至终态，仅评审升级需人工决策时暂停。"
              : "The agent iterates S1→S4 with sandboxed scripts and hard gates; fully automatic, pausing only when a human decision is required."}
          </div>
          <div className="v2-panel">
            <h4><span className="bar" />{zh ? "验收通过后的服务化（届时在此确认）" : "Post-acceptance serving (confirmed later)"}</h4>
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
              <div style={{ flex: 1, minWidth: 240, border: "1px solid var(--v2-line)", borderRadius: 10, padding: 12 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6 }}>
                  <b style={{ fontSize: 13 }}>① {zh ? "模型上线" : "Model serving"}</b>
                  <span className="v2-badge v2-bg">{zh ? "将执行" : "will run"}</span>
                </div>
                <div style={{ fontSize: 12, color: "var(--v2-sub)", lineHeight: 1.7 }}>
                  {zh ? "最优模型注册 → 批准 → 部署启动；模型 API 进市场前保持 draft（offline）"
                    : "Best model register → approve → deploy; the model API stays offline until approval"}
                </div>
              </div>
              <div style={{ flex: 1, minWidth: 240, border: "1px solid var(--v2-line)", borderRadius: 10, padding: 12 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6 }}>
                  <b style={{ fontSize: 13 }}>② {zh ? "闭环自动化任务" : "Closed loop"}</b>
                  <span className="v2-badge v2-bb">{zh ? "将创建" : "will create"}</span>
                </div>
                <div style={{ fontSize: 12, color: "var(--v2-sub)", lineHeight: 1.7 }}>
                  {zh ? "按配方创建（特征脚本 script 模式）；缺陷类从目标语义推导（无语义描述时取少数类，发布前可在服务化草稿核对）："
                    : "Created from the recipe (script-mode features); defect classes derived from target semantics (minority class when undescribed): "}
                  <b style={{ color: "var(--v2-gold)" }}>
                    {profileStats.minority !== undefined
                      ? (zh ? `将把「${profileStats.minority}」（少数类）判为报错回流` : `「${profileStats.minority}」 (minority) will be treated as error backflow`)
                      : (zh ? "将把少数类判为报错回流" : "the minority class will be treated as error backflow")}
                  </b>
                </div>
              </div>
              <div style={{ flex: 1, minWidth: 240, border: "1px solid var(--v2-line)", borderRadius: 10, padding: 12 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6 }}>
                  <b style={{ fontSize: 13 }}>③ {zh ? "应用编排 API" : "Orchestration API"}</b>
                  <span className="v2-badge v2-bp">{zh ? "将发布" : "will publish"}</span>
                </div>
                <div style={{ fontSize: 12, color: "var(--v2-sub)", lineHeight: 1.7 }}>
                  {zh ? "从全局闭环模板生成（工具自动特征对齐）；dry_run 冒烟零回流后，人工批准一次即全部对外"
                    : "From the closed-loop template; after a zero-backflow dry-run smoke, one approval lists everything"}
                </div>
              </div>
            </div>
            <div style={{ color: "var(--v2-dim)", fontSize: 11.5, marginTop: 8 }}>
              {zh ? "提交后智能体迭代；验收通过 → 任务档案页「固化配方」→「一键服务化」（draft 三资产 → 批准发布）。"
                : "After acceptance: fixate the recipe in the run archive, then one-click servitize (draft → approve)."}
            </div>
          </div>
          {error ? <div className="v2-note" style={{ borderColor: "rgba(230,111,117,.4)", background: "rgba(230,111,117,.07)" }}>注意：{error}</div> : null}
        </>
      )}

      {/* 导航 */}
      <div style={{ display: "flex", justifyContent: "space-between", marginTop: 6, gap: 10 }}>
        <button type="button" className="v2-btn ghost" disabled={step === 1 || submitting}
          onClick={() => setStep((step - 1) as StepId)}>{zh ? "上一步" : "Back"}</button>
        {step < 5 ? (
          <button type="button" className="v2-btn primary" disabled={!datasetId || (taskType !== "anomaly" && !targetColumn)}
            onClick={() => setStep((step + 1) as StepId)}>{zh ? "下一步" : "Next"} →</button>
        ) : (
          <div style={{ display: "flex", gap: 10 }}>
            <button type="button" className="v2-btn primary" disabled={submitting || !datasetId || (taskType !== "anomaly" && !targetColumn)} onClick={() => void submit(false)}>
              <RocketOutlined />{submitting ? (zh ? "提交中…" : "Submitting…") : (zh ? "启动智能体" : "Launch agent")}
            </button>
            <button
              type="button"
              className="v2-btn primary"
              style={{ background: "linear-gradient(135deg, #52c41a, #389e0d)", borderColor: "#52c41a" }}
              disabled={submitting || !datasetId || (taskType !== "anomaly" && !targetColumn)} onClick={() => void submit(true)}
            >
              <RocketOutlined />{zh ? "启动并服务化" : "Launch & servitize"}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
