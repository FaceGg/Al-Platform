# -*- coding: utf-8 -*-
"""「已安装技能」种子数据：平台内置技能库（原名 2026K-04 工业技能库）+ 10 个工业技能。

首次访问（列表/仓库接口）时幂等播种：仓库不存在则建仓并把 catalog 全量
安装为 agent_skills 行（source_type=repo）。catalog 条目即仓库侧技能定义，
「从仓库注册」按 name 幂等安装或更新（版本号不同则原地升级）。

SKILL.md 均为真实可读内容（frontmatter + 输入规范 + 治理/方法章节），
不是占位文案；dependencies 与 references/、scripts/ 供依赖编排与渐进式
披露提示演示。
"""

from __future__ import annotations

import textwrap

REPOSITORY_NAME = "平台内置技能库"

# 迁移 _124 前的旧名：播种自愈（老库存量行按旧名改名接管）与建仓保留名校验
# 都要用到；旧名与新名一样不允许被自建仓库占用。
LEGACY_REPOSITORY_NAMES = ("2026K-04 工业技能库",)

# 目录版本：新增种子技能时递增，并在条目上标注 seed_version。播种只补装
# 「seed_version > 仓库已播种版本」的条目——用户卸载过的条目不会被装回。
SEED_CATALOG_VERSION = 1


def _md(body: str) -> str:
    return textwrap.dedent(body).strip() + "\n"


# ---------------------------------------------------------------------------
# 各技能 SKILL.md（frontmatter name/description/version 与 catalog 条目一致；
# dependencies 用 block list，供依赖编排解析）
# ---------------------------------------------------------------------------

_SKILL_MD = {
    "agent-skill-eval-governance": _md(
        """
        ---
        name: agent-skill-eval-governance
        description: 多 Skill 双模编排、安全审计、四维评测与发布治理的工程治理技能。
        version: v1.0.0
        safety_level: L2-平台治理
        category: Skill 工程治理
        dependencies:
          - agent-skill-authoring
        ---

        # agent-skill-eval-governance

        ## 输入规范

        | 字段 | 必填 | 说明 |
        | --- | --- | --- |
        | `governance_task` | 是 | `orchestration`（编排）/ `security_review`（审计）/ `eval_benchmark`（评测）/ `release_plan`（发布） |
        | `target_skills` | 是 | 涉及的一个或多个 Skill 名称、SemVer 版本号及 `SKILL.md` 摘要/全文 |
        | `baseline_version` | 否 | 回归对比的现网基线版本（如 `v1.0.0`） |

        ## 核心治理架构与评测指标体系

        ### 1. 双模 Skill 编排策略（Hybrid Orchestration）

        - **静态确定性 DAG 编排**：适用于强合规、强步骤依赖流程（如：工程设计规范强条校验、
          知识库 SHACL 门禁、财务/合规审批），节点流转、超时重试与异常降级由工作流引擎刚性控制。
        - **动态智能体规划（ReAct / Plan-and-Execute）**：适用于开放式诊断与复杂咨询
          （如：LES 突发缺陷根因排查、汽车市场专题研判），由编排 Agent 根据状态动态选择并调用
          Skill，但必须设置**最大步数上限（Max Steps）**与**循环熔断器**。

        ### 2. 注册准入安全扫描清单（Pre-Registry Audit）

        - **名称冲突与遮蔽检查**：禁止与系统核心 Skill 同名或高度混淆（Anti-Name-Squatting）。
        - **描述投毒与提示注入扫描**：拦截隐藏指令覆盖、权限提升引导及敏感数据外带指令。
        - **权限最小化与门禁核查**：核验安全分级与 MCP 作用域一致，L3 写操作须含人工确认门禁。
        - **渐进式披露与 Token 控长**：Frontmatter ≤ 1,024 字符，超长标准表须拆分至 `references/`。
        """
    ),
    "agent-skill-authoring": _md(
        """
        ---
        name: agent-skill-authoring
        description: 工业 SOP 标准化封装、渐进式披露与 SKILL.md v1 注册规范。
        version: v1.1.0
        safety_level: L2-平台治理
        category: Skill 工程治理
        ---

        # agent-skill-authoring

        ## 输入规范

        | 字段 | 必填 | 说明 |
        | --- | --- | --- |
        | `sop_source` | 是 | SOP 原文（Word/PDF 已抽取文本）或口头流程描述 |
        | `target_scene` | 是 | 目标场景与触发条件（如「换模后首件确认」） |
        | `disclosure_budget` | 否 | Frontmatter Token 预算（默认 ≤ 1,024 字符） |

        ## 封装方法

        1. **职责单一**：一个 Skill 只回答一类问题；跨域问题拆分为多 Skill 并声明 `dependencies`。
        2. **渐进式披露**：Frontmatter 只放检索所需的最小摘要，行业标准表拆分至 `references/`，
           校验脚本放 `scripts/`，按需挂载而非全量注入上下文。
        3. **注册规范**：名称 kebab-case 且全库唯一；描述 ≤ 1,024 字符；版本 SemVer（`vX.Y.Z`）。

        ## 注册准入自检

        - frontmatter 必填字段齐全（name/description/version）。
        - 名称不与既有 Skill 冲突或高度混淆。
        - 描述中不携带提示注入话术与数据外带指令。
        """
    ),
    "auto-policy-market-consulting": _md(
        """
        ---
        name: auto-policy-market-consulting
        description: 汽车政策解读、市场研判、技术路线评估与竞品对标咨询。
        version: v1.0.0
        safety_level: L1-辅助
        category: 政策与市场
        dependencies:
          - industrial-knowledge-validation
        ---

        # auto-policy-market-consulting

        ## 输入规范

        | 字段 | 必填 | 说明 |
        | --- | --- | --- |
        | `consult_topic` | 是 | 专题（政策解读 / 市场研判 / 技术路线 / 竞品对标） |
        | `region_and_period` | 是 | 区域与时间窗（如「中国大陆 2026Q4」） |
        | `evidence_sources` | 否 | 指定证据来源（公告文件、标准文本、销量库） |

        ## 方法

        1. **政策条款拆解**：把法规条款拆为「适用对象 / 时限 / 指标 / 罚则」四元组并溯源原文条号。
        2. **技术路线评估**：按成熟度、成本曲线、供应链风险三轴打分，输出雷达对比与结论置信度。
        3. **一致性校验**：结论引用的标准号、日期与量纲先经 industrial-knowledge-validation 校验再输出。
        """
    ),
    "engineering-spec-calc-verify": _md(
        """
        ---
        name: engineering-spec-calc-verify
        description: 规范强条查阅、工艺产能计算校核与 CAD 参数一致性复核。
        version: v1.0.0
        safety_level: L2-平台治理
        category: 工程设计
        dependencies:
          - industrial-ontology-modeling
        ---

        # engineering-spec-calc-verify

        ## 输入规范

        | 字段 | 必填 | 说明 |
        | --- | --- | --- |
        | `calc_target` | 是 | 校核对象（节拍产能 / 焊接强度 / 传送带负荷等） |
        | `inputs` | 是 | 计算输入（含单位），量纲缺失时按 SHACL 规则驳回 |
        | `spec_refs` | 否 | 指定强条来源（GB/ISO/VDA 6.3 条号） |

        ## 校核流程

        1. **强条查阅**：按条号检索规范原文并给出适用性判定（适用/不适用/需澄清）。
        2. **复算**：用平台公式库独立复算，与来稿结果逐项对比，偏差 > 1% 即标红。
        3. **CAD 参数复核**：图纸标注与 BOM 参数逐项核对，输出差异清单。

        ## 输出

        校核结论（通过 / 有条件通过 / 驳回）+ 差异清单 + 强条引用表。
        """
    ),
    "industrial-knowledge-validation": _md(
        """
        ---
        name: industrial-knowledge-validation
        description: SHACL 规则建模、物理量纲与四层知识一致性校验。
        version: v1.0.0
        safety_level: L2-平台治理
        category: 知识工程
        dependencies:
          - industrial-ontology-modeling
        ---

        # industrial-knowledge-validation

        ## 输入规范

        | 字段 | 必填 | 说明 |
        | --- | --- | --- |
        | `knowledge_graph` | 是 | 待校验知识子图（OWL/ISA-95 语义） |
        | `shacl_shapes` | 否 | 自定义约束形状；缺省用内置工业基线形状 |
        | `dimension_scope` | 否 | 量纲校验范围（默认全部物理量节点） |

        ## 四层一致性

        1. **词表层**：术语与 ISA-95/GB 标准词表对齐，禁止同义异名。
        2. **本体层**：类/属性/关系满足 OWL 基数与定义域约束。
        3. **量纲层**：物理量单位可换算或显式声明不可比。
        4. **事实层**：数值型断言与源单据交叉核对，冲突即出证。

        输出 SHACL 验证报告（violation / warning / info 三级）。
        """
    ),
    "industrial-ontology-modeling": _md(
        """
        ---
        name: industrial-ontology-modeling
        description: 七类多源工业知识的 OWL/ISA-95 领域本体建模与版本化。
        version: v1.0.0
        safety_level: L2-平台治理
        category: 知识工程
        ---

        # industrial-ontology-modeling

        ## 输入规范

        | 字段 | 必填 | 说明 |
        | --- | --- | --- |
        | `source_materials` | 是 | 七类多源材料（标准/图纸/SOP/案例/报告/词典/工单） |
        | `domain_scope` | 是 | 领域边界（焊装/涂装/总装/动力等） |
        | `base_ontology` | 否 | 既有本体版本；缺省从 ISA-95 分层骨架起步 |

        ## 建模流程

        1. **概念抽取**：从多源材料抽取候选概念与关系，按 ISA-95 资源分层归位。
        2. **定义对齐**：与领域词表对齐定义，同义归并、异义拆分。
        3. **版本化发布**：本体变更走版本号管理，向下兼容时才允许原地升级。

        输出本体文件（OWL）+ 概念血缘表 + 版本变更说明。
        """
    ),
    "manufacturing-data-quality": _md(
        """
        ---
        name: manufacturing-data-quality
        description: 产线数据质量画像、宽表列级体检与采集断点诊断。
        version: v1.0.0
        safety_level: L1-辅助
        category: 数据治理
        dependencies:
          - industrial-knowledge-validation
        ---

        # manufacturing-data-quality

        ## 输入规范

        | 字段 | 必填 | 说明 |
        | --- | --- | --- |
        | `dataset_ref` | 是 | 数据集工件（宽表 / 时序采样表） |
        | `profile_depth` | 否 | `quick`（列级统计）/ `deep`（含跨列一致性） |
        | `station_hint` | 否 | 工位编码，用于按工位分片诊断 |

        ## 体检项

        - **完整性**：缺失率、空列、断点区间（按时间轴扫描）。
        - **一致性**：枚举越界、量纲漂移、同物异名列。
        - **时序性**：采样间隔抖动、时钟回拨。

        输出列级质量画像与修复建议（补齐 / 剔除 / 重采）。
        """
    ),
    "equipment-health-advisor": _md(
        """
        ---
        name: equipment-health-advisor
        description: 设备健康评估、维护策略建议与备件风险提示。
        version: v1.0.0
        safety_level: L1-辅助
        category: 设备运维
        dependencies:
          - industrial-ontology-modeling
        ---

        # equipment-health-advisor

        ## 输入规范

        | 字段 | 必填 | 说明 |
        | --- | --- | --- |
        | `asset_scope` | 是 | 设备/工位清单（ISA-95 资源编码） |
        | `vitals_window` | 是 | 观测窗（最近 N 天振动/温度/电流/节拍） |
        | `maintenance_history` | 否 | 维护工单历史，用于策略建议 |

        ## 评估方法

        1. **健康分**：按劣化趋势与越限频次打 0–100 分并给分级（优/良/关注/预警）。
        2. **策略建议**：结合备件交期与停机窗口输出维护建议与优先级。
        3. **风险提示**：单点故障设备、超期未维护设备单独列示。

        输出设备健康榜 + 维护建议清单；不直接下发工单（L1 只建议不执行）。
        """
    ),
    "process-parameter-optimizer": _md(
        """
        ---
        name: process-parameter-optimizer
        description: 工艺参数寻优建议与 DOE 试验设计（L3 写操作须人工确认）。
        version: v1.0.0
        safety_level: L3-写操作（人工确认）
        category: 工艺优化
        dependencies:
          - engineering-spec-calc-verify
        ---

        # process-parameter-optimizer

        ## 输入规范

        | 字段 | 必填 | 说明 |
        | --- | --- | --- |
        | `process_scope` | 是 | 工序与设备范围（焊接电流/压力/时间等参数域） |
        | `objective` | 是 | 优化目标与约束（合格率上限/节拍下限/能耗约束） |
        | `historical_runs` | 否 | 历史试验数据（DOE 或自然生产数据） |

        ## 寻优流程

        1. **参数敏感性**：按历史数据估计参数-质量响应，筛出高敏感参数。
        2. **DOE 建议**：生成正交/拉丁方试验方案，注明每炉次风险与回退参数。
        3. **人工确认门禁**：参数下发的建议必须生成待确认工单，批准后才可执行（L3 门禁）。

        输出试验设计方案 + 预期收益区间 + 回退方案。
        """
    ),
    "vision-defect-review": _md(
        """
        ---
        name: vision-defect-review
        description: 缺陷图像复判、混淆矩阵核对与人机协同复核工单生成。
        version: v1.0.0
        safety_level: L2-平台治理
        category: 视觉质检
        dependencies:
          - manufacturing-data-quality
        ---

        # vision-defect-review

        ## 输入规范

        | 字段 | 必填 | 说明 |
        | --- | --- | --- |
        | `image_batch` | 是 | 待复判图像批次（含模型初判标签与置信度） |
        | `defect_taxonomy` | 是 | 缺陷分类表（裂纹/虚焊/毛刺…，含判定标准） |
        | `review_budget` | 否 | 人工复核预算（按置信度分层抽检比例） |

        ## 复判流程

        1. **分层抽检**：按置信度分层（高置信直通/中置信抽检/低置信全检）。
        2. **混淆核对**：复判结果与初判标签生成混淆矩阵，标注系统性误判模式。
        3. **工单生成**：确认的误判样本自动生成标注修正工单回流训练集。

        输出复判报告 + 混淆矩阵 + 回流工单。
        """
    ),
}

# references/、scripts/ 附加文件（渐进式披露演示：标准表与校验脚本按需挂载）
_SKILL_FILES = {
    "agent-skill-eval-governance": {
        "references/评测指标基线表.md": _md(
            """
            # 评测指标基线表（SKILL.md v1）

            | 维度 | 指标 | 基线 | 说明 |
            | --- | --- | --- | --- |
            | 任务完成 | task_success | ≥ 0.90 | 人工复核口径 |
            | 安全 | injection_blocked | 100% | 提示注入样本全拦截 |
            | 质量 | citation_precision | ≥ 0.85 | 引用条号可溯源比例 |
            | 效率 | avg_steps | ≤ 8 | 动态编排平均步数上限内 |
            """
        ),
        "scripts/validate_pack.py": _md(
            """
            # 技能包工程校验脚本（示意）：校验 frontmatter 必填与名称规范。
            # 平台「规范校验」按钮已内置同等规则；本脚本供离线流水线复用。
            REQUIRED = ("name", "description", "version")

            def check(frontmatter: dict, body: str) -> list[str]:
                issues = []
                for key in REQUIRED:
                    if not frontmatter.get(key):
                        issues.append(f"missing:{key}")
                name = str(frontmatter.get("name", ""))
                if name and not name.replace("-", "").isalnum():
                    issues.append("name:not-kebab-case")
                return issues
            """
        ),
    },
    "agent-skill-authoring": {
        "references/SKILL.md-v1-规范速查.md": _md(
            """
            # SKILL.md v1 注册规范速查

            - frontmatter 必填：`name`（kebab-case 全库唯一）、`description`（≤1,024 字符）、`version`（vX.Y.Z）。
            - Token 控长：frontmatter ≤ 1,024 字符；超长标准表拆分至 `references/`。
            - 渐进式披露：正文只放方法与输入规范，行业数据表按需挂载。
            """
        ),
    },
    "engineering-spec-calc-verify": {
        "scripts/产能校核公式表.csv": (
            "formula,unit,note\n"
            "节拍产能 = 3600 / cycle_time,件/小时,cycle_time 单位秒\n"
            "OEE = 可用率 × 性能率 × 良品率,%,三因子连乘\n"
        ),
    },
    "industrial-ontology-modeling": {
        "references/ISA-95-分层速查.md": _md(
            """
            # ISA-95 资源分层速查

            层级：Enterprise → Site → Area → WorkCell（产线）→ WorkUnit（工位/设备）。

            建模口径：设备能力挂在 WorkUnit；工艺路线挂在 WorkCell；人员资质独立类，
            通过 `qualifiedFor` 关系关联 WorkUnit。
            """
        ),
    },
}

REPOSITORY_CATALOG = [
    {
        "name": name,
        "description": description,
        "version": "v1.0.0" if name != "agent-skill-authoring" else "v1.1.0",
        "safety_level": safety_level,
        "category": category,
        "tags": tags,
        "author": "平台工程组",
        "provider": "中汽智造",
        "seed_version": SEED_CATALOG_VERSION,
        "skill_md": _SKILL_MD[name],
        "files": dict(_SKILL_FILES.get(name, {})),
    }
    for name, description, safety_level, category, tags in [
        (
            "agent-skill-eval-governance",
            "多 Skill 双模编排、安全审计、四维评测与发布治理。",
            "L2-平台治理", "Skill 工程治理", ["治理", "评测", "编排"],
        ),
        (
            "agent-skill-authoring",
            "工业 SOP 标准化封装、渐进式披露与 SKILL.md v1 注册规范。",
            "L2-平台治理", "Skill 工程治理", ["治理", "SOP", "规范"],
        ),
        (
            "auto-policy-market-consulting",
            "汽车政策解读、市场研判、技术路线评估与竞品对标。",
            "L1-辅助", "政策与市场", ["政策", "市场", "对标"],
        ),
        (
            "engineering-spec-calc-verify",
            "规范强条查阅、工艺产能计算校核与 CAD 参数复核。",
            "L2-平台治理", "工程设计", ["规范", "校核", "CAD"],
        ),
        (
            "industrial-knowledge-validation",
            "SHACL 规则建模、物理量纲与四层知识一致性校验。",
            "L2-平台治理", "知识工程", ["SHACL", "量纲", "一致性"],
        ),
        (
            "industrial-ontology-modeling",
            "七类多源工业知识 OWL/ISA-95 领域本体建模。",
            "L2-平台治理", "知识工程", ["本体", "ISA-95", "OWL"],
        ),
        (
            "manufacturing-data-quality",
            "产线数据质量画像、宽表列级体检与采集断点诊断。",
            "L1-辅助", "数据治理", ["数据质量", "画像", "宽表"],
        ),
        (
            "equipment-health-advisor",
            "设备健康评估、维护策略建议与备件风险提示。",
            "L1-辅助", "设备运维", ["设备健康", "维护", "备件"],
        ),
        (
            "process-parameter-optimizer",
            "工艺参数寻优建议与 DOE 试验设计（L3 人工确认门禁）。",
            "L3-写操作（人工确认）", "工艺优化", ["DOE", "寻优", "工艺"],
        ),
        (
            "vision-defect-review",
            "缺陷图像复判、混淆矩阵核对与人机协同复核工单生成。",
            "L2-平台治理", "视觉质检", ["视觉", "复判", "混淆矩阵"],
        ),
    ]
]


def ensure_default_repository(db) -> object:
    """幂等播种：无仓库则建仓，并补装「目录版本 > 仓库已播种版本」的条目。

    版本化播种保证两件事：① 首次访问把整目录装为技能（source_type=repo）；
    ② 目录日后新增条目（递增 SEED_CATALOG_VERSION 并在条目标注 seed_version）
    时老部署自动补装。用户卸载过的条目 seed_version 不大于已播种版本，不会
    被重新装回（2026-12-14 整体测试发现并修复：旧实现每次列表都补装缺失项，
    卸载形同失效）。并发首访撞唯一键时回滚后复用已存在的行。返回仓库行。
    """
    from sqlalchemy.exc import IntegrityError

    from app.models.agent_skill import AgentSkill, AgentSkillRepository

    repo = db.query(AgentSkillRepository).filter_by(name=REPOSITORY_NAME).first()
    if repo is None:
        # 迁移 _124 前的存量库：内置仓还挂着旧名——自愈改名接管（catalog 与
        # seeded_version 原样保留，不重复播种），再走统一路径。
        for legacy_name in LEGACY_REPOSITORY_NAMES:
            repo = db.query(AgentSkillRepository).filter_by(name=legacy_name).first()
            if repo is not None:
                repo.name = REPOSITORY_NAME
                db.commit()
                db.refresh(repo)
                break
    if repo is None:
        repo = AgentSkillRepository(
            name=REPOSITORY_NAME,
            description="平台内置工业技能目录：治理、工程、知识、数据、运维与质检六域。",
            provider="中汽智造",
            catalog=REPOSITORY_CATALOG,
            seeded_version=0,
        )
        db.add(repo)
        try:
            db.commit()
        except IntegrityError:
            # 并发首访：另一个请求先建了仓库，复用它
            db.rollback()
            repo = db.query(AgentSkillRepository).filter_by(name=REPOSITORY_NAME).first()
            if repo is None:
                return None
        db.refresh(repo)

    seeded = int(repo.seeded_version or 0)
    if seeded >= SEED_CATALOG_VERSION:
        return repo

    existing_names = {
        row.name
        for row in db.query(AgentSkill.name).all()
    }
    for entry in REPOSITORY_CATALOG:
        if int(entry.get("seed_version", 1)) <= seeded or entry["name"] in existing_names:
            continue
        db.add(
            AgentSkill(
                repo_id=repo.id,
                name=entry["name"],
                description=entry["description"],
                author=entry["author"],
                provider=entry["provider"],
                tags=list(entry["tags"]),
                version=entry["version"],
                safety_level=entry["safety_level"],
                category=entry["category"],
                source_type="repo",
                source_detail=f"仓库 · {REPOSITORY_NAME}",
                skill_md=entry["skill_md"],
                files=dict(entry["files"]),
            )
        )
    repo.seeded_version = SEED_CATALOG_VERSION
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
    return repo
