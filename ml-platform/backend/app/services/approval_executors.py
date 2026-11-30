"""Approval executor registry (补齐路线第二批 S1, D5/D7).

按类型注册审批执行器：fingerprint（当前状态指纹，E06 批准时复算）、
on_reject（拒绝侧回调，E05 水位线）、perform（批准后平台动作）。
新类型接入 = 注册一项，不改队列（decide/perform 通用逻辑不变）。
S1 落地 disposition 与 retrain_proposal（R4）；model_release / recipe_change /
exemption 为保留类型（生产者随 S2b / B4-04 接入）。
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.models.approvals import ApprovalRequest


class RetrainProposalExecutor:
    """发起重训提案（E05 拒绝水位线；批准触发部署绑定的闭环重训轮）。"""

    def fingerprint(self, db: Session, payload: dict) -> str:
        """身份对指纹：(deployment_id, report_id)——载荷被换即失效（E06）。"""
        from app.services.approvals import fingerprint_payload

        return fingerprint_payload({
            "deployment_id": payload.get("deployment_id"),
            "report_id": payload.get("report_id"),
        })

    def validate_create(self, db: Session, payload: dict) -> None:
        from app.services.approvals import ApprovalError, WATERMARK

        count = _proposal_sample_count(db, payload)
        watermark = _latest_rejection_watermark(db, payload)
        if watermark is not None and count <= watermark["sample_count"]:
            raise ApprovalError(WATERMARK)

    def on_reject(self, db: Session, *, approval: ApprovalRequest, note: str) -> None:
        count = _proposal_sample_count(db, approval.payload)
        approval.payload = dict(approval.payload or {}) | {
            "watermark": {
                "sample_count": count,
                "recorded_at": approval.decided_at.isoformat()
                if approval.decided_at
                else None,
            }
        }

    def perform(self, db: Session, *, approval: ApprovalRequest, actor_id) -> dict:
        """批准 → 经部署绑定的闭环配置触发重训轮（D7/D9；未绑定闭环的部署
        诚实执行失败——重训合同依赖闭环配置的数据集与目标列，凭空构建是
        假执行）。"""
        from app.models.demo_loop import DemoLoopConfig
        from app.services.demo_loop import DemoLoopService

        deployment_id = (approval.payload or {}).get("deployment_id")
        if not deployment_id:
            raise ValueError("payload missing deployment_id")
        import uuid as _uuid

        if not isinstance(deployment_id, _uuid.UUID):
            deployment_id = _uuid.UUID(str(deployment_id))
        config = (
            db.query(DemoLoopConfig)
            .filter(DemoLoopConfig.deployment_id == deployment_id)
            .first()
        )
        if config is None:
            raise ValueError("deployment has no closed-loop retrain config")
        service = DemoLoopService(db)
        return service.trigger_retrain_from_approval(config, actor_id)


def _proposal_sample_count(db: Session, payload: dict) -> int:
    """该部署自报告产出时刻起的推理结果明细行数（D9 口径，按 occurred_at 复算）。"""
    import uuid as _uuid
    from datetime import datetime

    from app.models.inference_result import InferenceResult

    deployment_id = payload.get("deployment_id")
    report_created_at = payload.get("report_created_at")
    if not deployment_id:
        return 0
    query = db.query(InferenceResult).filter(
        InferenceResult.deployment_id
        == (_uuid.UUID(str(deployment_id)) if not isinstance(deployment_id, _uuid.UUID) else deployment_id)
    )
    if report_created_at:
        try:
            anchor = datetime.fromisoformat(str(report_created_at))
        except ValueError:
            return 0
        query = query.filter(InferenceResult.occurred_at >= anchor)
    return int(query.count())


def _latest_rejection_watermark(db: Session, payload: dict) -> dict | None:
    from app.models.approvals import ApprovalRequest

    deployment_id = payload.get("deployment_id")
    if not deployment_id:
        return None
    rows = (
        db.query(ApprovalRequest)
        .filter(
            ApprovalRequest.type == "retrain_proposal",
            ApprovalRequest.status == "rejected",
        )
        .order_by(ApprovalRequest.decided_at.desc())
        .limit(20)
        .all()
    )
    for row in rows:
        row_payload = row.payload or {}
        if str(row_payload.get("deployment_id")) == str(deployment_id):
            watermark = row_payload.get("watermark") or {}
            if watermark.get("sample_count") is not None:
                return watermark
    return None


class DispositionExecutor:
    """异常处置（D8）：critical 关闭走审批；执行器复用 transition_alert 关闭。"""

    def fingerprint(self, db: Session, payload: dict) -> str:
        """状态型指纹：(alert_id, alert 当前状态)——创建后预警又流转/被关闭
        会让批准时的复算不匹配 → invalidated（E06 的具体形态）。"""
        from app.services.approvals import fingerprint_payload

        alert = _disposition_alert(db, payload)
        status = alert.status if alert is not None else None
        return fingerprint_payload({
            "alert_id": payload.get("alert_id"),
            "alert_status": status,
        })

    def validate_create(self, db: Session, payload: dict) -> None:
        from app.models.quality_alerts import ALERT_RESOLUTIONS
        from app.services.approvals import ApprovalError
        from app.services.quality_alerts import ALERT_STATUS_FLOW

        alert = _disposition_alert(db, payload)
        if alert is None:
            raise ApprovalError("DISPOSITION_ALERT_NOT_FOUND")
        if "closed" not in ALERT_STATUS_FLOW.get(alert.status, set()):
            raise ApprovalError("DISPOSITION_TRANSITION_INVALID")
        resolution = payload.get("resolution") or "confirmed_issue"
        if resolution not in ALERT_RESOLUTIONS:
            raise ApprovalError("DISPOSITION_RESOLUTION_INVALID")

    def on_reject(self, db: Session, *, approval: ApprovalRequest, note: str) -> None:
        return None

    def perform(self, db: Session, *, approval: ApprovalRequest, actor_id) -> dict:
        from app.services.quality_alerts import transition_alert

        alert = _disposition_alert(db, approval.payload)
        if alert is None:
            raise ValueError("alert no longer exists")
        resolution = (approval.payload or {}).get("resolution") or "confirmed_issue"
        transition_alert(
            db,
            alert,
            "closed",
            actor_id=actor_id,
            resolution=resolution,
            note="审批通过关闭（" + str(approval.id) + "）",
        )
        result = {"alert_id": str(alert.id), "closed": True}
        # 〔第三轮复审 2026-11-28〕审批关闭与处置流同一钩子：critical 确认异常
        # 关闭自动开案（曾只挂在 submit_disposition——经审批关闭不开案）。
        if resolution == "confirmed_issue":
            from app.services.quality_alerts import auto_open_case_for_critical

            auto_case_id = auto_open_case_for_critical(db, alert=alert, actor_id=actor_id)
            if auto_case_id:
                result["auto_case_id"] = auto_case_id
        return result


def _disposition_alert(db: Session, payload: dict):
    import uuid as _uuid
    from sqlalchemy import select as _select

    from app.models.quality_alerts import QualityAlert

    alert_id = payload.get("alert_id")
    if not alert_id:
        return None
    if not isinstance(alert_id, _uuid.UUID):
        try:
            alert_id = _uuid.UUID(str(alert_id))
        except (TypeError, ValueError):
            return None
    return db.execute(
        _select(QualityAlert).where(QualityAlert.id == alert_id)
    ).scalar_one_or_none()


class ModelReleaseExecutor:
    """模型发布（B2-03/G2/G3）：批准 → 影子窗口前置 → 预授权或灰度链。

    门禁检查（release_checks）在 release-request 端点创建审批单时已评估落档；
    本执行器在批准时执行发布动作（create_candidate 灰度链）。
    """

    def fingerprint(self, db: Session, payload: dict) -> str:
        from app.services.approvals import fingerprint_payload

        return fingerprint_payload({
            "deployment_id": payload.get("deployment_id"),
            "model_version_id": payload.get("model_version_id"),
        })

    def validate_create(self, db: Session, payload: dict) -> None:
        from app.services.approvals import ApprovalError
        from app.services.release_governance import evaluate_release_gates

        deployment, version = _release_subjects(db, payload)
        from app.models.approvals import ApprovalRequest

        approval = ApprovalRequest(
            project_id=deployment.project_id, type="model_release",
            title="release-gates-probe", payload={},
            payload_fingerprint="0" * 64,
            created_by_id=None, expires_at=_datetime_now(),
        )
        db.add(approval)
        db.flush()
        checks = evaluate_release_gates(db, deployment=deployment, version=version,
                                        approval=approval)
        db.flush()
        for check in checks:
            db.delete(check)
        db.delete(approval)
        db.flush()
        failed = [c for c in checks if c.verdict == "failed"]
        if failed:
            # E01 回退豁免（第三轮复审 2026-11-28 接线——豁免曾「批准后无路
            # 可发」）：存在已批准豁免时仅 no_regression 失败放行，其余硬失败
            # 仍然拦截（豁免范围不可扩大）。豁免**依据**（failed checks）由
            # release-request 端点在 409 分支回滚后重新评估落档为 rejected
            # 存档单——探测对象在本层即造即删，且端点审计上下文的回滚会撤销
            # 本层落档（project_action except 分支 db.rollback，三批复审根因）。
            if _has_approved_no_regression_exemption(
                db, deployment_id=deployment.id, version_id=version.id,
            ):
                failed = [c for c in failed if c.check_key != "no_regression"]
        if failed:
            raise ApprovalError(
                "RELEASE_GATE_FAILED",
                "、".join(f"{c.check_key}" for c in failed),
            )

    def on_reject(self, db: Session, *, approval: ApprovalRequest, note: str) -> None:
        return None

    def perform(self, db: Session, *, approval: ApprovalRequest, actor_id) -> dict:
        """批准后发布：预授权命中 → 直接灰度（留痕）；否则按发布单走灰度链。"""
        import uuid as _uuid  # 预授权分支解析 auth_id 用（三批复审 U2：缺此导入曾 NameError）
        from app.services.release_governance import (
            GovernanceError,
            check_preauthorization,
            shadow_window_gate,
        )

        payload = approval.payload or {}
        deployment, version = _release_subjects(db, payload)
        # G3 影子观察窗前置。〔第四波 2026-11-30 人工接管收口〕曾硬拦
        # （docstring 说「API 层放行」但入口不存在——名存实亡）：发布单
        # payload 带 override_shadow_gate=true 时经 quality.manage 权限
        # 发起（端点已挡）+ 批准四眼已过，此处审计留痕后放行。
        gate = shadow_window_gate(db, deployment=deployment)
        if not gate.get("passed"):
            if payload.get("override_shadow_gate"):
                from app.services.release_governance import _audit

                _audit(db, project_id=deployment.project_id,
                       actor_id=actor_id, action="shadow_gate.override",
                       resource_type="deployment",
                       resource_id=str(deployment.id),
                       changes={"reason": str(gate.get("reason")),
                                "agreement_rate": gate.get("agreement_rate")})
            else:
                raise ValueError(
                    "shadow window gate not passed: " + str(gate.get("reason"))
                )
        auth_id = payload.get("preauthorization_id")
        if auth_id:
            check_preauthorization(
                db, auth_id=_uuid.UUID(str(auth_id)),
                deployment_id=deployment.id,
                gates_fingerprint=str(payload.get("acceptance_gates_fingerprint") or ""),
                applicant_id=approval.created_by_id,
            )
        from app.services.inference_rollout import InferenceRolloutService

        service = InferenceRolloutService(db)
        rollout = service.create_candidate(
            db,
            deployment.id,
            actor_id,
            targets=[{
                "model_version_id": version.id,
                "weight_bps": int(payload.get("weight_bps") or 10000),
            }],
            strategy=str(payload.get("strategy") or "canary"),
        )
        return {
            "rollout_id": str(rollout.id),
            "released_via": "preauthorization" if auth_id else "approval",
        }


def _release_subjects(db: Session, payload: dict):
    import uuid as _uuid

    from app.models.model_registry import InferenceDeployment, ModelVersion
    from app.services.approvals import ApprovalError

    deployment_id = payload.get("deployment_id")
    version_id = payload.get("model_version_id")
    if not deployment_id or not version_id:
        raise ApprovalError("RELEASE_PAYLOAD_INCOMPLETE")
    deployment = db.get(InferenceDeployment, _uuid.UUID(str(deployment_id)))
    version = db.get(ModelVersion, _uuid.UUID(str(version_id)))
    if deployment is None or version is None:
        raise ApprovalError("RELEASE_SUBJECT_NOT_FOUND")
    return deployment, version


class ExemptionExecutor:
    """发布豁免（E01）：仅「终验通过、仅不回退未过」可发起；理由≥10 字；
    豁免人≠发起人（四眼在队列层强制）。其余硬检查不可豁免。"""

    def fingerprint(self, db: Session, payload: dict) -> str:
        from app.services.approvals import fingerprint_payload

        return fingerprint_payload(payload)

    def validate_create(self, db: Session, payload: dict) -> None:
        from app.services.approvals import ApprovalError

        note = str(payload.get("reason") or "")
        if len(note.strip()) < 10:
            raise ApprovalError("EXEMPTION_REASON_TOO_SHORT")
        latest = _latest_release_checks(db, payload)
        if latest is None:
            raise ApprovalError("EXEMPTION_NO_RELEASE_CHECKS")
        verdicts = {c.check_key: c.verdict for c in latest}
        hard_failures = [
            key for key, verdict in verdicts.items()
            if verdict == "failed" and key != "no_regression"
        ]
        if "blind_final_validation" in verdicts and verdicts["blind_final_validation"] != "passed":
            raise ApprovalError("EXEMPTION_FINAL_VALIDATION_NOT_PASSED")
        if hard_failures:
            raise ApprovalError("EXEMPTION_HARD_CHECKS_FAILED")

    def on_reject(self, db: Session, *, approval: ApprovalRequest, note: str) -> None:
        return None

    def perform(self, db: Session, *, approval: ApprovalRequest, actor_id) -> dict:
        """豁免批准（第三轮复审 2026-11-28 补实现——曾空操作，「批准后无路
        可发」）：放行判定在 ModelReleaseExecutor 的门禁探测——查「同部署+
        版本存在已批准豁免」时跳过 no_regression 失败；本方法锁定豁免生效
        对象并返回结果。"""
        payload = approval.payload or {}
        return {
            "exemption_granted": True,
            "deployment_id": str(payload.get("deployment_id") or ""),
            "model_version_id": str(payload.get("model_version_id") or ""),
            "exempted_check": "no_regression",
            "reason": str(payload.get("reason") or "")[:200],
        }


def _has_approved_no_regression_exemption(db: Session, *, deployment_id, version_id) -> bool:
    """同部署+同版本存在**已批准**的豁免单 → 不回退失败可放行（E01）。"""
    from sqlalchemy import select

    from app.models.approvals import ApprovalRequest

    rows = db.execute(
        select(ApprovalRequest).where(
            ApprovalRequest.type == "exemption",
            ApprovalRequest.status == "approved",
        )
    ).scalars().all()
    for row in rows:
        payload = row.payload or {}
        if (str(payload.get("deployment_id") or "") == str(deployment_id)
                and str(payload.get("model_version_id") or "") == str(version_id)):
            return True
    return False


def _latest_release_checks(db: Session, payload: dict):
    import uuid as _uuid

    from app.models.release_governance import ReleaseCheck

    release_approval_id = payload.get("release_approval_id")
    if not release_approval_id:
        return None
    return (
        db.query(ReleaseCheck)
        .filter(ReleaseCheck.approval_id == _uuid.UUID(str(release_approval_id)))
        .all()
    )


def _datetime_now():
    from datetime import datetime

    return datetime.utcnow()


class RecipeChangeExecutor:
    """工艺配方变更（B3-10/D10，第三批 FMEA 同步）：批准 → 高 RPN 项写入
    控制计划质量点并记决策流水。

    payload（来自 services/qms_tools.sync_fmea_to_control_plan）：
    {fmea_id, plan_id, items: [{failure_mode, rpn, prevention}]}。
    三批复审：该类型曾是保留类型——审批批准后 APPROVAL_EXECUTOR_NOT_READY，
    「同步到控制计划」从未落地（6492de79 报告；本执行器补实现）。
    """

    def fingerprint(self, db: Session, payload: dict) -> str:
        from app.services.approvals import fingerprint_payload

        return fingerprint_payload({
            "plan_id": payload.get("plan_id"),
            "fmea_id": payload.get("fmea_id"),
            "items": payload.get("items") or [],
        })

    def validate_create(self, db: Session, payload: dict) -> None:
        import uuid as _uuid

        from app.models.qms import QmsControlPlan
        from app.services.approvals import ApprovalError

        plan_id = payload.get("plan_id")
        plan = db.get(QmsControlPlan, _uuid.UUID(str(plan_id))) if plan_id else None
        if plan is None:
            raise ApprovalError("QMS_SYNC_TARGET_NOT_FOUND")
        if plan.status != "active":
            raise ApprovalError("QMS_SYNC_TARGET_ARCHIVED")
        # 两种变更形态：FMEA 质量点同步（items）或 加严乘数（suggested_multiplier）
        if payload.get("suggested_multiplier") is not None:
            return
        if not (payload.get("items") or []):
            raise ApprovalError("QMS_SYNC_ITEMS_EMPTY")

    def on_reject(self, db: Session, *, approval: ApprovalRequest, note: str) -> None:
        return None

    def perform(self, db: Session, *, approval: ApprovalRequest, actor_id) -> dict:
        """批准：FMEA 形态 → 高 RPN 项并入质量点；加严形态 → 乘数生效。
        两种形态均记决策流水。"""
        import uuid as _uuid

        from app.models.qms import QmsControlPlan

        payload = approval.payload or {}
        plan = db.get(QmsControlPlan, _uuid.UUID(str(payload["plan_id"])))
        decision_log = list(plan.decision_log or [])

        if payload.get("suggested_multiplier") is not None:
            # 加严形态：建议乘数生效（B3-06/D8——乘数曾永不生效，6492de79 报告）
            multiplier = float(payload["suggested_multiplier"])
            plan.tightening_multiplier = round(multiplier, 2)
            decision_log.append({
                "at": _datetime_now().isoformat(),
                "source": "tightening_approval",
                "approval_id": str(approval.id),
                "multiplier": plan.tightening_multiplier,
                "factors": payload.get("factors") or {},
            })
            plan.decision_log = decision_log
            db.flush()
            return {"plan_id": str(plan.id), "multiplier": plan.tightening_multiplier}

        points = list(plan.quality_points or [])
        existing = {str(point.get("name") or "") for point in points}
        added = updated = 0
        for item in payload.get("items") or []:
            name = str(item.get("prevention") or item.get("failure_mode") or "").strip()
            if not name:
                continue
            point = {
                "name": name[:64],
                "sample": None,
                "from_fmea": item.get("failure_mode"),
                "rpn": item.get("rpn"),
            }
            if name[:64] in existing:
                for point_row in points:
                    if str(point_row.get("name") or "") == name[:64]:
                        point_row.update(point)
                updated += 1
            else:
                points.append(point)
                existing.add(name[:64])
                added += 1
        plan.quality_points = points
        decision_log.append({
            "at": _datetime_now().isoformat(),
            "source": "fmea_approval",
            "approval_id": str(approval.id),
            "added": added, "updated": updated,
        })
        plan.decision_log = decision_log
        db.flush()
        return {"plan_id": str(plan.id), "added": added, "updated": updated}


# 类型 → 执行器实例（新类型在此注册一项）
_EXECUTORS = {
    "retrain_proposal": RetrainProposalExecutor(),
    "disposition": DispositionExecutor(),
    "model_release": ModelReleaseExecutor(),
    "exemption": ExemptionExecutor(),
    "recipe_change": RecipeChangeExecutor(),
}

_RESERVED_TYPES = tuple()


def get_executor(approval_type: str):
    """保留类型返回 None → 队列侧给 EXECUTOR_NOT_READY（诚实降级，不假装执行）。"""
    return _EXECUTORS.get(approval_type)
