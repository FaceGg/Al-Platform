"""Audit QA reports + metric-registry ask-data (补齐路线第二批 S4, B2-01).

十类模板的结构化取数+证据清单+引用编号全局唯一+生成后「引用提示与证据
清单同表」校验（竞品 E1/E2 编号跨小节重复是反面教材）；问数只走指标
注册表（LLM 只做意图识别与参数抽取、不生成 SQL；未命中注册表拒绝）。
叙述生成经网关调用自动入 B2-08 动作审计。
"""
from __future__ import annotations

import logging
import re
import time

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.audit_qa import AuditReport, REPORT_TEMPLATES

logger = logging.getLogger(__name__)

# 指标注册表内置条目（qa.metric_registry PlatformOption 可扩展）：
# 指标名 → SQL 模板（命名占位符 :project_id）+ 口径脚注
BUILTIN_METRIC_REGISTRY = {
    "预警总量": {
        "sql": "SELECT COUNT(*) AS value FROM quality_alerts WHERE project_id = :project_id",
        "params": [],
        "footnote": "统计项目全部预警行数（含已关闭）",
    },
    "未处理预警数": {
        "sql": ("SELECT COUNT(*) AS value FROM quality_alerts "
                "WHERE project_id = :project_id AND status IN ('open','acknowledged','processing')"),
        "params": [],
        "footnote": "状态 ∈ open/acknowledged/processing",
    },
    "已关闭预警数": {
        "sql": ("SELECT COUNT(*) AS value FROM quality_alerts "
                "WHERE project_id = :project_id AND status = 'closed'"),
        "params": [],
        "footnote": "status = closed",
    },
    "推理量": {
        "sql": ("SELECT COUNT(*) AS value FROM inference_results "
                "WHERE project_id = :project_id AND channel = 'online'"),
        "params": [],
        "footnote": "保留期内的 online 推理明细行数",
    },
    "误报率": {
        "sql": ("SELECT CAST(SUM(CASE WHEN resolution = 'false_positive' THEN 1 ELSE 0 END) AS FLOAT) "
                "/ NULLIF(CAST(COUNT(*) AS FLOAT), 0) AS value FROM quality_alerts "
                "WHERE project_id = :project_id AND status = 'closed'"),
        "params": [],
        "footnote": "已关闭预警中 resolution=false_positive 占比",
    },
    "处置均时": {
        "sql": ("SELECT AVG(CAST(julianday(closed_at) - julianday(created_at) AS REAL)) AS value "
                "FROM quality_alerts WHERE project_id = :project_id AND status = 'closed' "
                "AND closed_at IS NOT NULL"),
        "params": [],
        "footnote": "closed − created 天数均值（SQLite julianday 口径；PG 由 CI 背书）",
    },
    "盲测样本量": {
        "sql": ("SELECT COUNT(*) AS value FROM dataset_split_members "
                "WHERE role = 'blind' AND split_id IN ("
                "  SELECT split_id FROM modeling_rounds WHERE project_id = :project_id)"),
        "params": [],
        "footnote": "项目全部轮次的盲测成员行数",
    },
    "最近漂移等级": {
        "sql": ("SELECT level AS value FROM drift_reports WHERE project_id = :project_id "
                "ORDER BY created_at DESC LIMIT 1"),
        "params": [],
        "footnote": "最近一份漂移报告的 level",
    },
}

_METRIC_ALIASES = {
    "预警总量": ["预警总量"],
    "未处理": ["未处理预警数"],
    "已关闭": ["已关闭预警数"],
    "推理量": ["推理量"],
    "推理次数": ["推理量"],
    "误报率": ["误报率"],
    "误报": ["误报率"],
    "处置均时": ["处置均时"],
    "盲测样本量": ["盲测样本量"],
    "盲测": ["盲测样本量"],
    "漂移等级": ["最近漂移等级"],
}


class AuditQAError(Exception):
    def __init__(self, code: str, message: str | None = None):
        super().__init__(message or code)
        self.code = code
        self.message = message or code


def _citation_renumber(items: list[dict]) -> list[dict]:
    """引用编号全局唯一编号器：E1..En 单调，不允许跨节复用。"""
    for index, item in enumerate(items, start=1):
        item["ref"] = f"E{index}"
    return items


def validate_citations(content_markdown: str, evidence: list[dict]) -> list[str]:
    """生成后校验：正文引用编号 ⊆ 证据清单（竞品反面教材防线）。"""
    cited = set(re.findall(r"\[(E\d+)\]", content_markdown or ""))
    known = {item.get("ref") for item in evidence}
    errors = [f"引用 {ref} 不在证据清单" for ref in sorted(cited - known)]
    unused = sorted(known - cited)
    if unused:
        errors.append(f"证据未被引用: {','.join(sorted(unused))}")
    return errors


def build_report(
    db: Session,
    *,
    project_id,
    template_key: str,
    params: dict | None = None,
    created_by_id=None,
    skill_ids=None,
    stats: dict | None = None,
) -> AuditReport:
    """十类模板：结构化取数 → 证据清单（全局唯一编号）→ 叙述（LLM 经网关，
    失败回退纯数据版）→ 生成后校验。

    skill_ids：用户手选的技能（接口已严格校验），只作叙述的口径参考；不传不注入。
    stats（可选）：回填 ``narrative_from_model`` / ``narrative_attempts``，调用方据此
    决定是否给所选技能计一次使用（见 :func:`_narrative`）。
    """
    if template_key not in REPORT_TEMPLATES:
        raise AuditQAError("AUDIT_TEMPLATE_INVALID")
    params = dict(params or {})
    evidence = _citation_renumber(_collect_evidence(
        db, project_id=project_id, template_key=template_key, params=params,
    ))
    narrative = _narrative(
        db, project_id=project_id, template_key=template_key, evidence=evidence,
        actor_id=created_by_id, skill_ids=skill_ids, stats=stats,
    )
    content = _render_markdown(template_key, evidence, narrative)
    citation_errors = validate_citations(content, evidence)
    report = AuditReport(
        project_id=project_id, template_key=template_key,
        params=params, content_markdown=content,
        evidence=evidence, citation_errors=citation_errors,
        status="final" if not citation_errors else "draft",
        created_by_id=created_by_id,
    )
    db.add(report)
    db.flush()
    return report


def _collect_evidence(db: Session, *, project_id, template_key: str, params: dict) -> list[dict]:
    """按模板聚合证据行（引用清单：表名+记录 id+摘要）。

    〔第四波 2026-11-30 专属取数收口〕曾 4 组共用取数（quality/alerts/
    disposition/root_cause 同用 alerts 全量；spc/drift/labeling/
    process_window 同用 drift_reports）——复审口径「十类模板 4 种取数」：
    五类模板证据与语义错位。现各模板专属：disposition=处置事件留痕、
    root_cause=有结论预警、spc=SPC 判异预警、labeling=一致性轮、
    process_window=参数超限预警（过程窗口判异语义）。"""
    from app.models.agent_audit import AgentActionAudit
    from app.models.approvals import ApprovalRequest
    from app.models.label_quality import ConsistencyRound
    from app.models.quality_alerts import QualityAlert, QualityAlertEvent
    from app.models.release_governance import ReleaseCheck

    items: list[dict] = []

    def _alert_rows(query):
        for alert in query:
            items.append({
                "table": "quality_alerts", "record_id": str(alert.id),
                "summary": f"[{alert.severity}] {alert.title}（{alert.status}）",
            })

    if template_key in {"quality", "alerts"}:
        _alert_rows(
            db.query(QualityAlert)
            .filter(QualityAlert.project_id == project_id)
            .order_by(QualityAlert.created_at.desc())
            .limit(10)
            .all()
        )
    elif template_key == "disposition":
        # 处置动作留痕（事件表 action 语义化；曾与 quality 共用全量预警）
        events = (
            db.query(QualityAlertEvent)
            .join(QualityAlert, QualityAlertEvent.alert_id == QualityAlert.id)
            .filter(
                QualityAlert.project_id == project_id,
                QualityAlertEvent.action.in_(
                    ("disposition_submitted", "status_changed", "assigned", "acknowledged"),
                ),
            )
            .order_by(QualityAlertEvent.created_at.desc())
            .limit(10)
            .all()
        )
        for event in events:
            items.append({
                "table": "quality_alert_events", "record_id": str(event.id),
                "summary": f"{event.action} → {event.to_status or '-'}"
                           f"（{event.note or '无备注'}）",
            })
    elif template_key == "root_cause":
        # 有结论（已关闭带 resolution）的预警=根因已定的样本
        _alert_rows(
            db.query(QualityAlert)
            .filter(
                QualityAlert.project_id == project_id,
                QualityAlert.resolution.isnot(None),
            )
            .order_by(QualityAlert.closed_at.desc())
            .limit(10)
            .all()
        )
    elif template_key == "spc":
        # SPC 判异专属（曾与 quality 共用全量预警，语义错位）
        _alert_rows(
            db.query(QualityAlert)
            .filter(
                QualityAlert.project_id == project_id,
                QualityAlert.source_type == "spc_violation",
            )
            .order_by(QualityAlert.created_at.desc())
            .limit(10)
            .all()
        )
    elif template_key == "process_window":
        # 过程窗口判异=参数超限类（过程窗口无独立表，参数超限是其判定产物）
        _alert_rows(
            db.query(QualityAlert)
            .filter(
                QualityAlert.project_id == project_id,
                QualityAlert.source_type == "param_exceed",
            )
            .order_by(QualityAlert.created_at.desc())
            .limit(10)
            .all()
        )
    if template_key in {"agent_actions"}:
        # 按项目过滤（三批复审：曾全表查询把他项目动作写进本项目报告）
        rows = (
            db.query(AgentActionAudit)
            .filter(AgentActionAudit.project_id == project_id)
            .order_by(AgentActionAudit.created_at.desc())
            .limit(10)
            .all()
        )
        for row in rows:
            items.append({
                "table": "agent_action_audits", "record_id": str(row.id),
                "summary": f"{row.agent_type}/{row.tool_name} {row.status} {row.duration_ms}ms",
            })
    if template_key in {"model"}:
        # 按项目过滤（ModelLibrary 无 project_id，经本项目的 model_release
        # 审批单关联——与 S1 存量投影口径一致）
        checks = (
            db.query(ReleaseCheck)
            .filter(ReleaseCheck.approval_id.in_(
                db.query(ApprovalRequest.id).filter(
                    ApprovalRequest.project_id == project_id,
                    ApprovalRequest.type == "model_release",
                )
            ))
            .limit(10)
            .all()
        )
        for check in checks:
            items.append({
                "table": "release_checks", "record_id": str(check.id),
                "summary": f"{check.check_key}={check.verdict}",
            })
    if template_key == "drift":
        from app.models.drift import DriftReport

        rows = (
            db.query(DriftReport)
            .filter(DriftReport.project_id == project_id)
            .order_by(DriftReport.created_at.desc())
            .limit(10)
            .all()
        )
        for row in rows:
            items.append({
                "table": "drift_reports", "record_id": str(row.id),
                "summary": f"漂移 {row.level}（样本 {row.sample_count}）",
            })
    if template_key == "labeling":
        # 标注质量专属（曾与 spc/drift 共用漂移数据，语义错位）
        from app.models.label_quality import ConsistencyRound

        rounds = (
            db.query(ConsistencyRound)
            .filter(ConsistencyRound.project_id == project_id)
            .order_by(ConsistencyRound.created_at.desc())
            .limit(10)
            .all()
        )
        for row in rounds:
            items.append({
                "table": "consistency_rounds", "record_id": str(row.id),
                "summary": f"一致性轮 {row.status}（κ={row.kappa_average}）",
            })
    if not items:
        items.append({
            "table": "none", "record_id": None,
            "summary": "窗口内无记录（空态如实呈现）",
        })
    return items


# 审计叙述技能参考预算（字符）：参考性注入、非主驱动，预算从紧。
# max_skills 同时是接口对 skill_ids 的上限。
AUDIT_SKILL_BUDGET = {"per_skill": 2000, "total": 4000, "max_skills": 2}

# 技能引述块的禁区措辞（format_skill_block 块头）：审计结论与数字只依据证据。
AUDIT_SKILL_FORBIDDEN = (
    "用于审计口径参考，结论与数字仍只依据证据清单，资料与证据冲突时以证据为准"
)

# 叙述生成的调用口径（2026-12-31）：首次失败后再试一次。上游流偶发卡住（出字后
# 60s 无数据才判定）或返回空文本，换一次调用多半能成；此前单次调用直接回退。
# 两次尝试最坏约 130s（各卡满 60s）——前端对本请求单独放宽超时、反向代理读超时
# 300s，都留有余量。正文预算 400 是「3–5 句中文概述」的量（网关再按推理余量放大）。
AUDIT_NARRATIVE_ATTEMPTS = 2
AUDIT_NARRATIVE_MAX_TOKENS = 400


def _selected_skill_reference(db: Session, skill_ids) -> str | None:
    """审计叙述的技能参考（2026-12-30 用户裁定：不自动匹配，只注入手选的技能）。

    ``skill_ids`` 来自生成报告请求（接口已按
    :func:`skill_runtime.load_selected_skills` 严格校验：已启用、≤2 个）。同步调用、
    与校验同一事务，这里按 id 重新取一遍只为统一口径（停用/卸载的跳过，不阻断
    叙述）。没选 → None，提示词与未接入技能时逐字节一致（缺省不注入）。"""
    from app.services.agent.skill_runtime import (
        build_selected_skill_context,
        format_skill_block,
        skills_by_ids_lenient,
    )

    skills = skills_by_ids_lenient(db, skill_ids)
    if not skills:
        return None
    context, _records = build_selected_skill_context(skills, AUDIT_SKILL_BUDGET)
    if not context:
        return None
    return format_skill_block(context, AUDIT_SKILL_FORBIDDEN)


def _narrative(db: Session, *, project_id, template_key: str, evidence: list[dict],
               actor_id=None, skill_ids=None, stats: dict | None = None) -> str:
    """叙述生成（三批复审补实现——曾恒返回回退文案，「LLM 叙述 not_run」实为
    未实现）：LLM 经网关（自动入 B2-08 动作审计，purpose=audit_report）；
    不可用回退纯数据版。actor_id 随调用传入——〔第三轮复审 2026-11-28〕
    曾不传 actor 致审计行 actor_id/project_id 空（口径 5 同族）。

    skill_ids（2026-12-30）：用户手选的技能，作为审计口径参考注入；不自动匹配。

    重试（2026-12-31）：此前单次调用，上游流偶发卡住或返回空文本就直接回退，
    且兜底 except 不留痕。现在首次失败后再试一次——只重试暂态失败（判定与智能体
    管线同源 ``_is_retryable_error``，认证/契约类确定性失败不重试）；空回复重试时
    把正文预算翻倍（推理型模型的思考与正文共享上游预算，空回复多半是思考挤占了
    正文）。每次失败与最终回退都记 warning。``stats``（可选）回填
    ``narrative_from_model``（叙述是否真由模型生成，技能使用统计据此计数）与
    ``narrative_attempts``。
    """
    summary_lines = [
        f"- [{item.get('table')}] {item.get('summary')}"
        for item in evidence[:10]
    ]
    fallback = (
        f"（LLM 叙述不可用，以下为结构化要点）模板 {template_key} 共 "
        f"{len(evidence)} 条证据：\n" + "\n".join(summary_lines)
    )
    if stats is not None:
        stats["narrative_from_model"] = False
        stats["narrative_attempts"] = 0
    try:
        from app.services.llm_gateway import chat_completion, resolve_profile

        config = resolve_profile(db, purpose="audit_report")
    except Exception as error:  # noqa: BLE001 - 档案解析失败：回退结构化要点
        logger.warning(
            "audit narrative fell back: profile unresolved template=%s error=%s: %s",
            template_key, type(error).__name__, str(error)[:300],
        )
        return fallback
    # 技能注入：只注入请求里手选的技能，没选不注入
    skill_reference = _selected_skill_reference(db, skill_ids)
    prompt = (
        f"你是质量审计助手。基于以下结构化证据，为「{template_key}」审计报告"
        f"写 3–5 句中文概述（先结论后依据；引用证据时使用 [E编号] 格式；"
        f"不要编造证据清单之外的数字）：\n" + "\n".join(summary_lines)
    )
    if skill_reference:
        prompt = f"{skill_reference}\n\n{prompt}"

    from app.services.agent.llm_client import _is_retryable_error, _settle_caller_transaction

    max_tokens = AUDIT_NARRATIVE_MAX_TOKENS
    failure = "unknown reason"
    attempt = 0
    for attempt in range(1, AUDIT_NARRATIVE_ATTEMPTS + 1):
        if stats is not None:
            stats["narrative_attempts"] = attempt
        started = time.monotonic()
        try:
            reply, _usage, _reasoning = chat_completion(
                db, config=config,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.2, max_tokens=max_tokens, purpose="audit_report",
                actor=actor_id,
            )
        except Exception as error:  # noqa: BLE001 - 单次调用失败：暂态的再试一次
            failure = f"{type(error).__name__}: {str(error)[:300]}"
            retryable = _is_retryable_error(error)
            logger.warning(
                "audit narrative attempt %d/%d failed template=%s elapsed=%.1fs skills=%d "
                "retryable=%s error=%s",
                attempt, AUDIT_NARRATIVE_ATTEMPTS, template_key,
                time.monotonic() - started, len(skill_ids or []), retryable, failure,
            )
            if not retryable:
                break
        else:
            if reply and reply.strip():
                if attempt > 1:
                    logger.info(
                        "audit narrative recovered on attempt %d template=%s",
                        attempt, template_key,
                    )
                if stats is not None:
                    stats["narrative_from_model"] = True
                return reply.strip()
            failure = "empty completion"
            max_tokens *= 2
            logger.warning(
                "audit narrative attempt %d/%d returned empty text template=%s "
                "elapsed=%.1fs skills=%d; retry budget max_tokens=%d",
                attempt, AUDIT_NARRATIVE_ATTEMPTS, template_key,
                time.monotonic() - started, len(skill_ids or []), max_tokens,
            )
        if attempt < AUDIT_NARRATIVE_ATTEMPTS:
            # 重试前先提交调用方会话：失败的那次调用已把出口审计行写进本会话，审计链
            # 行锁随之持有——不提交就把锁带进下一次网络调用（流卡住要 60s 才判定），
            # 期间全平台写审计的请求都在锁后排队。审计报告端点在调用叙述之前没有
            # 任何业务写入，这里提交的只有审计行（同 agent.llm_client 重试回路的处理）。
            _settle_caller_transaction(db)
    logger.warning(
        "audit narrative fell back to structured summary template=%s attempts=%d reason=%s",
        template_key, attempt, failure,
    )
    return fallback


def _render_markdown(template_key: str, evidence: list, narrative: str) -> str:
    lines = [f"# 审计报告：{template_key}", "", narrative, "", "## 证据清单", ""]
    for item in evidence:
        lines.append(
            f"- [{item['ref']}] {item['table']}#{item['record_id'] or '-'}：{item['summary']}"
        )
    return "\n".join(lines)


def ask_metrics(db: Session, *, project_id, question: str, override_registry: dict | None = None):
    """问数：只走指标注册表（SQL 模板 + 命名绑定参数，不拼接、不生成）。
    返回 status ∈ answered/clarify/denied。"""
    registry = dict(BUILTIN_METRIC_REGISTRY)
    registry.update(dict(override_registry or {}))
    question_text = (question or "").strip()
    if not question_text:
        raise AuditQAError("ASK_QUESTION_REQUIRED")
    candidates: list[str] = []
    for alias, metric_names in _METRIC_ALIASES.items():
        if alias in question_text:
            candidates.extend(metric_names)
    # 〔第三轮复审 2026-11-28〕注册表键名（含 PlatformOption 自定义指标）
    # 本身出现在问题里也命中——曾只走固定别名表，option 注册的自定义指标
    # 即使接线也永远问不到。
    candidates.extend(
        name for name in registry
        if isinstance(name, str) and name and name in question_text
    )
    candidates = [name for name in candidates if name in registry]
    if not candidates:
        # 〔第四波 2026-11-30〕LLM 意图识别（S4 复审开放项收口）：别名表与
        # 注册表键名直查都不中时，经网关让 LLM 从注册表清单里**选一个指标
        # 名**（结构化契约；LLM 不生成 SQL——执行仍走注册表的 SQL 模板 +
        # 命名绑定参数）。网关不可用/契约失败回退既有 denied（诚实降级，
        # 不编造数值）。purpose=ask_metrics 自动入动作审计。
        matched = _llm_metric_intent(db, project_id=project_id,
                                     question=question_text,
                                     registry=registry)
        if matched:
            candidates = [matched]
    if not candidates:
        return {
            "status": "denied",
            "code": "METRIC_NOT_IN_REGISTRY",
            "message": "未命中指标注册表（问数只走注册表，不生成 SQL）",
            "known_metrics": sorted(registry),
        }
    if len(set(candidates)) > 1:
        return {
            "status": "clarify",
            "message": "问题指代多个指标，请明确要问哪一个",
            "candidates": sorted(set(candidates)),
        }
    metric_name = candidates[0]
    entry = registry[metric_name]
    result = db.execute(
        text(entry["sql"]),
        {"project_id": str(project_id)},
    )
    row = result.first()
    value = getattr(row, "value", None) if row is not None else None
    return {
        "status": "answered",
        "metric": metric_name,
        "value": value,
        "footnote": entry["footnote"],
    }


def _llm_metric_intent(db: Session, *, project_id, question: str,
                       registry: dict) -> str | None:
    """LLM 意图识别：从注册表清单里选一个指标名（只选名，不生成 SQL）。

    契约：LLM 必须原样返回清单中的某个指标名（trim 后完全相等才采纳）；
    网关不可用/无配置/返回不在清单内 → None（回退 denied 诚实失败）。
    脚注随指标带出，注册表口径不被 LLM 改写。"""
    try:
        from app.services.llm_gateway import chat_completion, resolve_profile

        config = resolve_profile(db, purpose="ask_metrics")
        metric_lines = "\n".join(
            f"- {name}：{(registry[name] or {}).get('footnote', '')}"
            for name in sorted(registry)
            if isinstance(name, str) and name
        )
        prompt = (
            "你是质量指标问答助手。只能从下面的指标清单里选择最匹配用户问题的"
            "一个指标名，原样输出该指标名本身，不要输出其他任何文字，"
            "不要生成 SQL；清单里没有能回答的指标时原样输出「UNKNOWN」。\n"
            f"指标清单：\n{metric_lines}\n\n用户问题：{question}"
        )
        reply, _usage, _reasoning = chat_completion(
            db, config=config,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.0, max_tokens=60, purpose="ask_metrics",
            actor=None,
        )
        if not reply:
            return None
        candidate = reply.strip().strip("`\"'。 ")
        if candidate in registry:
            return candidate
        return None
    except Exception:  # noqa: BLE001 - 网关不可用回退 denied（不阻塞问数）
        return None


def registry_metrics(override_registry: dict | None = None) -> list[dict]:
    registry = dict(BUILTIN_METRIC_REGISTRY)
    registry.update(dict(override_registry or {}))
    return [
        {"name": name, "footnote": entry["footnote"], "params": entry["params"]}
        for name, entry in sorted(registry.items())
    ]
