"""Project-scoped model registry and basic inference API."""

import logging
from datetime import datetime
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel, ConfigDict, StrictBool
from sqlalchemy.orm import Session, sessionmaker

from app.api.auth import get_current_user
from app.api.project_security import audit_service, require_project_access, resolve_project_access
from app.database import SessionLocal, get_db
from app.models.api_model import PlatformAPI
from app.models.artifact import Artifact
from app.models.drift import DriftBaseline
from app.models.quality_domain import QualityScene, QualityStation
from app.models.training import TrainingJob
from app.models.model_registry import (
    DeploymentRevision, DeploymentRollout, DeploymentTarget,
    InferenceDeployment, ModelCard,
    ModelVersion, RegisteredModel,
)
from app.models.user import User
from app.schemas.model_registry import (
    DeploymentCreate,
    ApiKeyCreate,
    DerivedSupervisedDatasetRequest,
    DeviceRecalibrateRequest,
    LabelRecalibrateRequest,
    FleetShardCreate,
    LifecycleComment,
    MetricQuery,
    ModelCardGuidanceUpdate,
    OnnxVersionCreate,
    PlatformVersionCreate,
    PredictRequest,
    RequestLogQuery,
    RegisteredModelCreate,
    RolloutCommand,
    RolloutCreate,
    VersionCreate,
)
from app.services.artifact_service import ArtifactAccessError, build_artifact_service
from app.services.api_publication import APIPublicationError, sync_deployment_publication
from app.services.audit import AuditIntent
from app.services.inference_deployment import InferenceDeploymentError, InferenceDeploymentService
from app.services.inference_api_keys import InferenceApiKeyError, InferenceApiKeyService
from app.services.inference_results import resolve_context_rows
from app.api.inference_production import _count_market_call, schedule_result_persist
from app.services.inference_observability import InferenceObservability, InferenceObservabilityError
from app.services.inference_rollout import InferenceRolloutError, InferenceRolloutService
from app.services.inference_runtime_client import InferenceRuntimeClient
from app.services.model_cards import ModelCardError, ModelCardService
from app.services.model_registry import ModelRegistryError, ModelRegistryService


PROJECT_WRITE_ACTIONS = {
    "POST /api/projects/{project_id}/registered-models": "registered_model.create",
    "POST /api/projects/{project_id}/automl-jobs/{job_id}/results/{algorithm_id}/register": "model_version.register",
    "POST /api/projects/{project_id}/model-artifacts": "model_artifact.upload",
    "POST /api/registered-models/{model_id}/versions": "model_version.register",
    "POST /api/model-versions/{version_id}/approve": "model_version.approve",
    "POST /api/model-versions/{version_id}/reject": "model_version.reject",
    "POST /api/model-versions/{version_id}/archive": "model_version.archive",
    # 无监督重标定（会改变生产判定）必须有审计留痕——2026-11-14 第八轮审计 B8
    "POST /api/model-versions/{version_id}/recalibrate-labels": "model_version.recalibrate_labels",
    "POST /api/model-versions/{version_id}/recalibrate-device": "model_version.recalibrate_device",
    "POST /api/projects/{project_id}/inference-deployments": "inference_deployment.create",
    "POST /api/inference-deployments/{deployment_id}/start": "inference_deployment.start",
    "DELETE /api/registered-models/{model_id}": "registered_model.delete",
    "DELETE /api/inference-deployments/{deployment_id}": "inference_deployment.delete",
    "POST /api/inference-deployments/{deployment_id}/stop": "inference_deployment.stop",
    "POST /api/inference-deployments/{deployment_id}/rollouts": "inference_rollout.create",
    "POST /api/inference-deployments/{deployment_id}/rollouts/{rollout_id}/pause": "inference_rollout.pause",
    "POST /api/inference-deployments/{deployment_id}/rollouts/{rollout_id}/resume": "inference_rollout.resume",
    "POST /api/inference-deployments/{deployment_id}/rollouts/{rollout_id}/rollback": "inference_rollout.rollback",
    "POST /api/inference-deployments/{deployment_id}/api-keys": "inference_api_key.create",
    "POST /api/inference-api-keys/{key_id}/rotate": "inference_api_key.rotate",
    "POST /api/inference-api-keys/{key_id}/revoke": "inference_api_key.revoke",
    "PATCH /api/model-cards/{card_id}/guidance": "model_card.guidance.update",
}

logger = logging.getLogger(__name__)

ROLLOUT_AUDIT_ACTIONS = {
    "pause": "inference_rollout.pause",
    "resume": "inference_rollout.resume",
    "rollback": "inference_rollout.rollback",
}


# M6 半监督档 1（技术方案 §6.2）服务错误码 → HTTP 状态映射。稳定码原样进
# 响应体（{"code": ..., "message": ...}），调用方可按码分支；未登记码默认 409。
LABEL_RECALIBRATION_ERROR_STATUS = {
    "MODEL_VERSION_NOT_FOUND": 404,
    "LABELED_DATASET_NOT_FOUND": 404,
    # 非 anomaly 版本不支持阈值重标定 = 请求语义不合法（422）
    "RECALIBRATE_REQUIRES_ANOMALY_VERSION": 422,
    # 前置门槛未达（confirmed<50 或形态<2）= 与当前状态冲突，调用方顺延
    "M6_GATE_NOT_UNLOCKED": 409,
    "RECALIBRATION_INSUFFICIENT_DATA": 409,
    "MODEL_BUNDLE_INVALID": 422,
}


# M6 档 1 标签阈值重标定请求契约统一在 `app/schemas/model_registry.py`
# （`LabelRecalibrateRequest`）——2026-11-14 第八轮审计 B4/B19 修：此前此处
# 另有一份同名本地定义，遮蔽了 schemas 版并造成契约分叉（前端 TS 仍按
# positive_label 声明 → 按契约调用会被 extra=forbid 判 422）。此处只导入。


def _error(error):
    code = getattr(error, "code", "MODEL_REGISTRY_FAILED")
    message = getattr(error, "detail_message", None) or code
    status = 409
    if code.endswith("NOT_FOUND"):
        status = 404
    elif code == "IDEMPOTENCY_KEY_REQUIRED":
        status = 400
    elif code in {
        "MODEL_SCHEMA_INVALID",
        "MODEL_NAME_INVALID",
        "DEPLOYMENT_NAME_INVALID",
    }:
        status = 422
    elif code == "INFERENCE_LIMIT_EXCEEDED":
        status = 413
    raise HTTPException(status, {"code": code, "message": message})


def _recalibration_error(error):
    """M6 档 1 服务错误（ThresholdRecalibrationError）→ HTTP 响应。

    稳定码原样进 body（与 `_error` 同一形状），状态按
    LABEL_RECALIBRATION_ERROR_STATUS 映射：未登记码一律 409（冲突）。
    """
    code = getattr(error, "code", "RECALIBRATION_FAILED")
    message = getattr(error, "detail_message", None) or code
    status = LABEL_RECALIBRATION_ERROR_STATUS.get(code, 409)
    raise HTTPException(status, {"code": code, "message": message})


def _actor_uuid(value):
    try:
        return UUID(str(value))
    except (TypeError, ValueError, AttributeError):
        return None


def _merged_feedback_marks(db, labeled_artifact, requested_marks):
    """请求级行标记 → 服务层 ``apply_feedback_marks`` 的嵌套形态。

    服务层用 ``apply_feedback_marks`` 打 feedback 列：该函数一旦应用了任何
    合法标记就**整列覆盖**（未标记行被清空）。所以这里先把数据集自带的
    feedback 列合并进请求标记（请求优先，``none`` 清除该行），避免调用方
    只补一条标记就把已有标签全冲掉。无请求标记时返回 None——服务层直接用
    数据集自带的 feedback 列。
    """
    if not requested_marks:
        return None
    import pandas as pd

    from app.services.artifact_service import build_artifact_service

    service = build_artifact_service(db)
    with service.materialize(
        labeled_artifact.id, labeled_artifact.project_id, expected_type="dataset",
    ) as path:
        frame = pd.read_csv(path)
    merged: dict[str, str] = {}
    if "feedback" in frame.columns:
        for index, value in enumerate(frame["feedback"].fillna("").astype(str).str.strip()):
            if value in {"confirmed_fault", "false_alarm"}:
                merged[str(index)] = value
    for raw_index, mark in requested_marks.items():
        if str(mark) == "none":
            merged.pop(str(raw_index), None)
        else:
            merged[str(raw_index)] = str(mark)
    return {str(labeled_artifact.id): merged}


def _mount_recalibrated_version(
    db, *, source_version, new_version, actor_id, registry, deployment_service,
):
    """把重标定后的新版本替换进源版本所在部署（闭环换模同款语义）。

    新版本与源版本**同一检测器主体**（同 source/onnx artifact），只差阈值 →
    挂载语义是「替换」而不是「新增分片」：新 stable revision 的 targets 复制
    现有 targets 并把源版本替换为新版本（权重/工况值不变），deployment 的
    model_version_id 同步指向新版本。推理侧按服务版本取阈值
    （anomaly_threshold_for_version），新阈值即刻生效；运行时别名由
    reconcile ≤60s 预载，期间回落旧键（与闭环换模同口径）。

    审批：新版本默认 pending。只有**源版本已 approved 且正在该部署服役**时
    才沿用源版本的审批结论（同一检测器主体，阈值已过 M6 门槛）并完成替换；
    否则不审批不挂载，响应给出「需审批 + 需挂载」的明确下一步。
    """
    result = {
        "requested": True,
        "status": "not_mounted",
        "deployment_id": None,
        "revision_id": None,
        "condition_value": None,
        "reason": "SOURCE_VERSION_NOT_MOUNTED",
        "approval": {
            "status": "unchanged",
            "source_version_id": str(source_version.id),
        },
        "runtime_reload": "skipped",
        "targets": [],
        "deployments": [],
    }
    if new_version is None:
        result["reason"] = "NEW_VERSION_NOT_FOUND"
        return result
    project_id = source_version.registered_model.project_id
    deployments: dict[str, dict] = {}
    rows = db.query(DeploymentTarget, DeploymentRevision, InferenceDeployment).join(
        DeploymentRevision, DeploymentTarget.revision_id == DeploymentRevision.id,
    ).join(
        InferenceDeployment, DeploymentRevision.deployment_id == InferenceDeployment.id,
    ).filter(
        DeploymentTarget.model_version_id == source_version.id,
        DeploymentRevision.status.in_(("stable", "candidate", "draft")),
        InferenceDeployment.project_id == project_id,
    ).all()
    for target, _revision, deployment in rows:
        deployments.setdefault(str(deployment.id), {
            "deployment": deployment,
            "condition_value": getattr(target, "condition_value", None),
        })
    for deployment in db.query(InferenceDeployment).filter(
        InferenceDeployment.model_version_id == source_version.id,
        InferenceDeployment.project_id == project_id,
    ).all():
        deployments.setdefault(str(deployment.id), {
            "deployment": deployment,
            "condition_value": None,
        })
    if not deployments:
        return result
    result["deployment_id"] = sorted(deployments)[0]
    if source_version.approval_status != "approved":
        # 源版本尚未审批 → 不审批新版本、不挂载（审批门禁不绕过）
        result["status"] = "requires_approval"
        result["reason"] = "SOURCE_VERSION_NOT_APPROVED"
        return result
    mounted = False
    for deployment_id in sorted(deployments):
        info = deployments[deployment_id]
        deployment = info["deployment"]
        stable = db.query(DeploymentRevision).filter(
            DeploymentRevision.deployment_id == deployment.id,
            DeploymentRevision.status == "stable",
        ).order_by(DeploymentRevision.revision_number.desc()).first()
        existing_targets = list(stable.targets or ()) if stable is not None else []
        if not existing_targets and str(deployment.model_version_id) != str(source_version.id):
            continue
        # 审批：新版本沿用源版本的审批结论（同一检测器主体，仅阈值重标定）
        if new_version.approval_status != "approved":
            registry.transition_model_version(
                db, new_version.id, "approve", actor_id, commit=False,
            )
            result["approval"] = {
                "status": "inherited_from_source",
                "source_version_id": str(source_version.id),
            }
        # 轮换 stable revision：targets 全量复制 + 源版本替换为新版本
        if stable is not None:
            stable.status = "superseded"
        latest = db.query(DeploymentRevision.revision_number).filter(
            DeploymentRevision.deployment_id == deployment.id,
        ).order_by(DeploymentRevision.revision_number.desc()).first()
        revision = DeploymentRevision(
            deployment_id=deployment.id,
            revision_number=(int(latest[0]) + 1) if latest is not None else 1,
            strategy="immediate",
            status="stable",
            created_by_id=_actor_uuid(actor_id),
        )
        db.add(revision)
        db.flush()
        targets = []
        for target in existing_targets:
            replaced = str(target.model_version_id) == str(source_version.id)
            db.add(DeploymentTarget(
                revision_id=revision.id,
                model_version_id=(
                    new_version.id if replaced else target.model_version_id
                ),
                weight_bps=int(target.weight_bps),
                role="stable",
                condition_value=getattr(target, "condition_value", None),
            ))
            targets.append({
                "model_version_id": str(
                    new_version.id if replaced else target.model_version_id
                ),
                "condition_value": getattr(target, "condition_value", None),
                "weight_bps": int(target.weight_bps),
                "replaced_source_version": replaced,
            })
        if not existing_targets:
            db.add(DeploymentTarget(
                revision_id=revision.id,
                model_version_id=new_version.id,
                weight_bps=10000,
                role="stable",
                condition_value=info.get("condition_value"),
            ))
            targets.append({
                "model_version_id": str(new_version.id),
                "condition_value": info.get("condition_value"),
                "weight_bps": 10000,
                "replaced_source_version": True,
            })
        if str(deployment.model_version_id) == str(source_version.id):
            deployment.model_version_id = new_version.id
        db.flush()
        mounted = True
        result["deployments"].append({
            "deployment_id": deployment_id,
            "revision_id": str(revision.id),
            "revision_number": int(revision.revision_number),
            "condition_value": info.get("condition_value"),
            "targets": targets,
        })
        result["revision_id"] = str(revision.id)
        result["condition_value"] = info.get("condition_value")
        result["targets"] = targets
        # 运行中部署：预载新 stable revision 的运行时别名（失败不阻断——别名
        # 由 reconcile ≤60s 补齐，期间回落旧键，与闭环换模同口径）
        if (
            deployment_service is not None
            and deployment.desired_state == "running"
            and deployment.observed_state == "running"
        ):
            try:
                deployment_service.start(db, deployment.id)
                result["runtime_reload"] = "loaded"
            except Exception:  # noqa: BLE001 - 运行时预载失败不阻断挂载结果
                result["runtime_reload"] = "failed"
    if not mounted:
        return result
    db.commit()
    result["status"] = "mounted"
    result["reason"] = None
    return result


def _recalibration_next_steps(new_version, mount):
    """响应里的「下一步」：审批 → 挂载 → 复核（操作员可直接照做）。"""
    version_id = str(new_version.id) if new_version is not None else ""
    steps = []
    if new_version is not None and new_version.approval_status != "approved":
        steps.append(f"审批新版本：POST /api/model-versions/{version_id}/approve")
    if mount.get("status") == "mounted":
        steps.append(
            f"已挂载：部署 {mount.get('deployment_id')} 的 stable revision "
            f"{mount.get('revision_id')} 已指向新版本，阈值在推理侧生效"
        )
    elif mount.get("requested"):
        steps.append(
            f"挂载：POST /api/inference-deployments/{mount.get('deployment_id')}"
            f"/fleet-shards（body: model_version_id={version_id}, "
            f"condition_value={mount.get('condition_value')}）"
        )
    else:
        steps.append(
            "如需让新阈值生效：审批后把新版本挂到部署"
            "（POST /api/inference-deployments/{deployment_id}/fleet-shards）"
        )
    return steps


def _model_view(model):
    latest = max(model.versions, key=lambda item: item.version_number, default=None)
    return {
        "id": str(model.id), "project_id": str(model.project_id),
        "name": model.name, "description": model.description,
        "latest_version": latest.version_number if latest else None,
        "latest_approval_status": latest.approval_status if latest else None,
        "created_at": model.created_at.isoformat() if model.created_at else None,
    }


def _version_view(version):
    return {
        "id": str(version.id),
        "registered_model_id": str(version.registered_model_id),
        "version_number": version.version_number,
        "source_kind": version.source_kind,
        "framework": version.framework,
        "algorithm": version.algorithm,
        "feature_schema": version.feature_schema,
        "output_schema": version.output_schema,
        "metrics": version.metrics,
        "conversion_metadata": version.conversion_metadata,
        "approval_status": version.approval_status,
        "lifecycle_state": getattr(version, "lifecycle_state", "pending_review"),
        "approval_comment": version.approval_comment,
        "created_at": version.created_at.isoformat() if version.created_at else None,
    }


def _deployment_view(deployment, target_columns=None):
    view = {
        "id": str(deployment.id), "project_id": str(deployment.project_id),
        "name": deployment.name, "model_version_id": str(deployment.model_version_id),
        "desired_state": deployment.desired_state,
        "observed_state": deployment.observed_state,
        "last_error_code": deployment.last_error_code,
        "last_checked_at": deployment.last_checked_at.isoformat() if deployment.last_checked_at else None,
        "created_at": deployment.created_at.isoformat() if deployment.created_at else None,
    }
    if target_columns is not None:
        # 模型的 label 列（AutoML 注册时写入），闭环等场景的目标列默认值
        view["target_columns"] = target_columns
    return view


def _release_view(release):
    return {
        "id": str(release.id), "deployment_id": str(release.deployment_id),
        "from_revision_id": str(release.from_revision_id) if release.from_revision_id else None,
        "to_revision_id": str(release.to_revision_id), "state": release.state,
        "current_step": release.current_step, "lock_version": release.lock_version,
        "step_schedule": release.step_schedule, "thresholds": release.thresholds,
        "last_error_code": release.last_error_code,
        "created_at": release.created_at, "started_at": release.started_at,
        "completed_at": release.completed_at,
        "targets": [
            {"model_version_id": str(target.model_version_id), "weight_bps": target.weight_bps}
            for target in (release.to_revision.targets or ())
        ],
    }


def _api_key_view(key):
    return {
        "id": str(key.id), "prefix": key.prefix, "scopes": list(key.scopes),
        "expires_at": key.expires_at, "last_used_at": key.last_used_at,
        "revoked_at": key.revoked_at, "created_at": key.created_at,
    }


def _card_view(card):
    return {
        "id": str(card.id), "model_version_id": str(card.model_version_id),
        "operational_guidance": card.operational_guidance,
        "guidance_revision": card.guidance_revision,
        "approval_status": card.approval_status, "release_status": card.release_status,
        "created_at": card.created_at, "updated_at": card.updated_at,
    }


def _strict_query(request: Request, schema):
    values = dict(request.query_params)
    unknown = set(values) - set(schema.model_fields)
    if unknown:
        raise HTTPException(422, {"code": "INFERENCE_QUERY_INVALID"})
    try:
        return schema.model_validate(values)
    except Exception:
        raise HTTPException(422, {"code": "INFERENCE_QUERY_INVALID"}) from None


def _require_role(access, allowed):
    if access.role.value not in allowed:
        raise HTTPException(403, {"code": "PROJECT_PERMISSION_DENIED"})


def _registry_access(db, model_id, user_id):
    try:
        uid = UUID(str(model_id))
    except ValueError:
        raise HTTPException(404, {"code": "REGISTERED_MODEL_NOT_FOUND"})
    model = db.query(RegisteredModel).filter(RegisteredModel.id == uid).first()
    if model is None:
        raise HTTPException(404, {"code": "REGISTERED_MODEL_NOT_FOUND"})
    access = resolve_project_access(db, model.project_id, user_id)
    if access is None:
        raise HTTPException(404, {"code": "REGISTERED_MODEL_NOT_FOUND"})
    return model, access


def _version_access(db, version_id, user_id):
    try:
        uid = UUID(str(version_id))
    except ValueError:
        raise HTTPException(404, {"code": "MODEL_VERSION_NOT_FOUND"})
    version = db.query(ModelVersion).filter(ModelVersion.id == uid).first()
    if version is None:
        raise HTTPException(404, {"code": "MODEL_VERSION_NOT_FOUND"})
    access = resolve_project_access(db, version.registered_model.project_id, user_id)
    if access is None:
        raise HTTPException(404, {"code": "MODEL_VERSION_NOT_FOUND"})
    return version, access


def _deployment_access(db, deployment_id, user_id):
    try:
        uid = UUID(str(deployment_id))
    except ValueError:
        raise HTTPException(404, {"code": "INFERENCE_DEPLOYMENT_NOT_FOUND"})
    deployment = db.query(InferenceDeployment).filter(InferenceDeployment.id == uid).first()
    if deployment is None:
        raise HTTPException(404, {"code": "INFERENCE_DEPLOYMENT_NOT_FOUND"})
    access = resolve_project_access(db, deployment.project_id, user_id)
    if access is None:
        raise HTTPException(404, {"code": "INFERENCE_DEPLOYMENT_NOT_FOUND"})
    return deployment, access


def _default_services(db):
    from app.config import settings
    artifact_service = build_artifact_service(db)
    registry = ModelRegistryService(
        artifact_service=artifact_service,
        conversion_timeout_seconds=settings.inference_conversion_timeout_seconds,
    )
    secret = settings.resolved_inference_internal_secret
    if settings.inference_runtime_url and secret is not None:
        client = InferenceRuntimeClient(
            settings.inference_runtime_url,
            secret.get_secret_value(),
            load_timeout_seconds=settings.inference_load_timeout_seconds,
            predict_timeout_seconds=settings.inference_predict_timeout_seconds,
        )
        deployment = InferenceDeploymentService(client, SessionLocal)
    else:
        deployment = None
    return registry, deployment


def build_model_registry_router(
    *, registry_service=None, deployment_service=None, session_factory=None,
):
    router = APIRouter(tags=["model_registry"])

    def services(db):
        if registry_service is not None and deployment_service is not None:
            return registry_service, deployment_service
        default_registry, default_deployment = _default_services(db)
        return registry_service or default_registry, deployment_service or default_deployment

    @router.get("/api/projects/{project_id}/registered-models")
    def list_models(project_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        require_project_access(db, project_id, current_user.id, "project.read")
        items = db.query(RegisteredModel).filter(RegisteredModel.project_id == project_id).order_by(RegisteredModel.created_at.desc()).all()
        return {"items": [_model_view(item) for item in items], "total": len(items)}

    @router.post("/api/projects/{project_id}/registered-models", status_code=201)
    def create_model(project_id: UUID, data: RegisteredModelCreate, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        access = resolve_project_access(db, project_id, current_user.id)
        registry, _ = services(db)
        with audit_service(db).project_action(
            db, request=request, actor=current_user, access=access,
            permission="model.register",
            intent=AuditIntent(project_id=project_id, action="registered_model.create", resource_type="registered_model", changes={"name": data.name}),
            allowed_changes={"name"},
        ):
            model = registry.create_registered_model(db, project_id=project_id, actor_id=current_user.id, name=data.name, description=data.description)
        return _model_view(model)

    @router.post("/api/projects/{project_id}/automl-jobs/{job_id}/results/{algorithm_id}/register")
    def register_automl_result(
        project_id: UUID,
        job_id: str,
        algorithm_id: str,
        request: Request,
        response: Response,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
    ):
        try:
            job_uuid = UUID(str(job_id))
        except ValueError:
            raise HTTPException(404, {"code": "AUTOML_JOB_NOT_FOUND"})
        job = db.query(TrainingJob).filter(
            TrainingJob.id == job_uuid,
            TrainingJob.project_id == project_id,
        ).first()
        if job is None:
            raise HTTPException(404, {"code": "AUTOML_JOB_NOT_FOUND"})
        access = resolve_project_access(db, project_id, current_user.id)
        registry, _ = services(db)
        compensation_uri = None
        try:
            with audit_service(db).project_action(
                db,
                request=request,
                actor=current_user,
                access=access,
                permission="model.register",
                intent=AuditIntent(
                    project_id=project_id,
                    action="model_version.register",
                    resource_type="automl_result",
                    resource_id=str(job.id),
                    changes={"algorithm_id": algorithm_id},
                ),
                allowed_changes={"algorithm_id"},
            ):
                model, version, created = registry.register_automl_result(
                    db,
                    job=job,
                    algorithm_id=algorithm_id,
                    actor_id=current_user.id,
                    commit=False,
                )
                if created:
                    generated = db.query(Artifact).filter(Artifact.id == version.onnx_artifact_id).one()
                    compensation_uri = generated.storage_uri
        except (ModelRegistryError, ArtifactAccessError) as error:
            db.rollback()
            if compensation_uri:
                registry.compensate_version_artifact(compensation_uri)
            _error(error)
        except Exception:
            db.rollback()
            if compensation_uri:
                registry.compensate_version_artifact(compensation_uri)
            raise
        db.refresh(model)
        db.refresh(version)
        response.status_code = 201 if created else 200
        return {
            "created": created,
            "registered_model": _model_view(model),
            "version": _version_view(version),
        }

    @router.post("/api/automl-tasks/{task_id}/register", status_code=201)
    def register_automl_candidate(task_id: UUID, data: dict, request: Request, response: Response, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        job = db.query(TrainingJob).filter(TrainingJob.id == task_id).first()
        if job is None:
            _error(ModelRegistryError("AUTOML_JOB_NOT_FOUND"))
        access = resolve_project_access(db, job.project_id, current_user.id)
        key = request.headers.get("Idempotency-Key")
        if not isinstance(key, str) or not key.strip():
            _error(ModelRegistryError("IDEMPOTENCY_KEY_REQUIRED"))
        registry, _ = services(db)
        try:
            with audit_service(db).project_action(db, request=request, actor=current_user, access=access, permission="model.register", intent=AuditIntent(project_id=job.project_id, action="model_version.register", resource_type="automl_candidate", resource_id=str(task_id), changes={"candidate_id": data.get("candidate_id")}), allowed_changes={"candidate_id"}):
                version, created = registry.register_automl_candidate(db, task_id=task_id, candidate_id=data.get("candidate_id"), model_name=data.get("model_name"), actor_id=current_user.id, idempotency_key=key)
        except ModelRegistryError as error:
            db.rollback(); _error(error)
        response.status_code = 201 if created else 200
        return {"created": created, "model_version_id": str(version.id), "version": _version_view(version)}

    @router.get("/api/automl-tasks/{task_id}/registerable-candidates")
    def registerable_candidates(task_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        job = db.query(TrainingJob).filter(TrainingJob.id == task_id).first()
        if job is None:
            raise HTTPException(404, {"code": "AUTOML_JOB_NOT_FOUND", "message": "AUTOML_JOB_NOT_FOUND"})
        require_project_access(db, job.project_id, current_user.id, "project.read")
        registry, _ = services(db)
        try:
            items = registry.list_registerable_candidates(db, task_id)
        except ModelRegistryError as error:
            _error(error)
        return {"items": items, "total": len(items)}

    @router.post("/api/projects/{project_id}/model-artifacts", status_code=201)
    def upload_onnx(project_id: UUID, request: Request, file: UploadFile = File(...), db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        access = resolve_project_access(db, project_id, current_user.id)
        filename = Path(file.filename or "").name
        if not filename.lower().endswith(".onnx"):
            raise HTTPException(422, {"code": "MODEL_SOURCE_UNSUPPORTED"})
        artifact_service = build_artifact_service(db) if registry_service is None else registry_service.artifact_service
        uri = None
        try:
            with audit_service(db).project_action(
                db, request=request, actor=current_user, access=access,
                permission="model.register",
                intent=AuditIntent(project_id=project_id, action="model_artifact.upload", resource_type="model_artifact", changes={"filename": filename}),
                allowed_changes={"filename"},
            ):
                artifact = artifact_service.create_from_stream(project_id, file.file, filename, "model", metadata={"source": "upload"}, max_bytes=256 * 1024 * 1024, commit=False)
                uri = artifact.storage_uri
        except Exception:
            if uri:
                artifact_service.storage.delete(uri)
            raise
        return {"id": str(artifact.id), "name": artifact.name, "format": artifact.format, "file_size": artifact.file_size, "sha256": (artifact.metadata_ or {}).get("sha256")}

    @router.get("/api/registered-models/{model_id}")
    def model_detail(model_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        model, _access = _registry_access(db, model_id, current_user.id)
        return {**_model_view(model), "versions": [_version_view(item) for item in sorted(model.versions, key=lambda value: value.version_number, reverse=True)]}

    @router.delete("/api/registered-models/{model_id}")
    def delete_model(model_id: str, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        model, access = _registry_access(db, model_id, current_user.id)
        deleted_model_id = str(model.id)
        try:
            with audit_service(db).project_action(
                db, request=request, actor=current_user, access=access,
                permission="model.register",
                intent=AuditIntent(project_id=model.project_id, action="registered_model.delete", resource_type="registered_model", resource_id=deleted_model_id, changes={"name": model.name}),
                allowed_changes={"name"},
            ):
                # 占用判定只看"活"引用：部署主版本，或 stable/candidate/draft
                # 修订上的发布目标。闭环自动重训会在同一部署上留下大量
                # superseded/failed 修订目标，那只是死历史，随模型删除一并
                # 清理（否则换模过的旧模型永远删不掉）。
                version_ids = [version.id for version in model.versions]
                deployment_exists = None
                if version_ids:
                    deployment_exists = (
                        db.query(InferenceDeployment)
                        .filter(
                            InferenceDeployment.model_version_id.in_(version_ids)
                            | InferenceDeployment.id.in_(
                                db.query(DeploymentRevision.deployment_id)
                                .join(
                                    DeploymentTarget,
                                    DeploymentTarget.revision_id == DeploymentRevision.id,
                                )
                                .filter(
                                    DeploymentTarget.model_version_id.in_(version_ids),
                                    DeploymentRevision.status.in_(("stable", "candidate", "draft")),
                                )
                            )
                        )
                        .first()
                    )
                if deployment_exists is not None:
                    raise ModelRegistryError(
                        "MODEL_DEPLOYMENT_EXISTS",
                        deployment_exists.name,
                    )
                stale_target_ids = [
                    row.id for row in (
                        db.query(DeploymentTarget.id)
                        .join(
                            DeploymentRevision,
                            DeploymentTarget.revision_id == DeploymentRevision.id,
                        )
                        .filter(
                            DeploymentTarget.model_version_id.in_(version_ids),
                            DeploymentRevision.status.in_(("superseded", "failed")),
                        )
                        .all()
                    )
                ]
                for target_id in stale_target_ids:
                    stale_target = db.get(DeploymentTarget, target_id)
                    if stale_target is not None:
                        db.delete(stale_target)
                for version in list(model.versions):
                    db.delete(version)
                db.delete(model)
        except ModelRegistryError as error:
            _error(error)
        return {"id": deleted_model_id}

    @router.get("/api/registered-models/{model_id}/versions")
    def list_versions(model_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        model, _access = _registry_access(db, model_id, current_user.id)
        items = sorted(model.versions, key=lambda value: value.version_number, reverse=True)
        return {"items": [_version_view(item) for item in items], "total": len(items)}

    @router.post("/api/registered-models/{model_id}/versions", status_code=201)
    def register_version(model_id: str, data: VersionCreate, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        model, access = _registry_access(db, model_id, current_user.id)
        registry, _ = services(db)
        compensation_uri = None
        try:
            with audit_service(db).project_action(
                db, request=request, actor=current_user, access=access,
                permission="model.register",
                intent=AuditIntent(project_id=model.project_id, action="model_version.register", resource_type="model_version", changes={"source_kind": data.source_kind}),
                allowed_changes={"source_kind"},
            ):
                if isinstance(data, PlatformVersionCreate):
                    version = registry.register_platform_version(db, model_id=model.id, source_model_library_id=data.source_model_library_id, actor_id=current_user.id, commit=False)
                    generated = db.query(Artifact).filter(
                        Artifact.id == version.onnx_artifact_id,
                    ).one()
                    compensation_uri = generated.storage_uri
                else:
                    version = registry.register_onnx_version(db, model_id=model.id, source_artifact_id=data.source_artifact_id, actor_id=current_user.id, feature_schema=[item.model_dump() for item in data.feature_schema], output_schema=data.output_schema.model_dump(), commit=False)
        except (ModelRegistryError, ArtifactAccessError) as error:
            # ArtifactAccessError 无 code 属性——曾经 getattr 兜底映射成
            # MODEL_REGISTRY_FAILED 409 掩盖真实原因（2026-12-16 r21 门禁实证）
            logger.exception(
                "register_version rejected for model %s: %s", model_id, error,
            )
            if compensation_uri:
                registry.compensate_version_artifact(compensation_uri)
            _error(error)
        except Exception:
            if compensation_uri:
                registry.compensate_version_artifact(compensation_uri)
            # 兜底 409 曾吞真实异常（前端只见 MODEL_REGISTRY_FAILED 无从排查）
            logger.exception("register_version failed for model %s", model_id)
            raise
        return _version_view(version)

    @router.get("/api/model-versions/{version_id}")
    def version_detail(version_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        version, _access = _version_access(db, version_id, current_user.id)
        return _version_view(version)

    def lifecycle(version_id, data, request, db, current_user, action, audit_action):
        version, access = _version_access(db, version_id, current_user.id)
        registry, _ = services(db)
        with audit_service(db).project_action(
            db, request=request, actor=current_user, access=access,
            permission="model.approve",
            intent=AuditIntent(project_id=version.registered_model.project_id, action=audit_action, resource_type="model_version", resource_id=str(version.id), changes={"comment": data.comment}),
            allowed_changes={"comment"},
        ):
            try:
                version = getattr(registry, action)(db, version.id, current_user.id, data.comment, commit=False)
            except ModelRegistryError as error:
                _error(error)
        return _version_view(version)

    @router.post("/api/model-versions/{version_id}/recalibrate-device", status_code=201)
    def recalibrate_device(version_id: str, data: DeviceRecalibrateRequest, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        """新设备重标定（技术方案 §7.2，三期 M9）：不动检测器主体，只重跑
        标定层并注册迁移版本；响应带机群形态判定（unfit 不硬迁）与合成基准
        回测。注册在 `{action}` 通配路由之前——FastAPI 按顺序匹配，通配在
        前会把本路由吞成 LifecycleComment body（422 extra_forbidden）。"""
        version, access = _version_access(db, version_id, current_user.id)
        from app.services.anomaly_device_calibration import (
            DeviceCalibrationError,
            recalibrate_device_version,
        )

        try:
            with audit_service(db).project_action(
                db, request=request, actor=current_user, access=access,
                permission="model.register",
                intent=AuditIntent(
                    project_id=version.registered_model.project_id,
                    action="model_version.recalibrate_device",
                    resource_type="model_version",
                    resource_id=str(version.id),
                    changes={"calibration_artifact_id": str(data.calibration_artifact_id),
                             "condition_value": data.condition_value},
                ),
                allowed_changes={"calibration_artifact_id", "condition_value"},
            ):
                result = recalibrate_device_version(
                    db,
                    source_version_id=version.id,
                    calibration_artifact_id=data.calibration_artifact_id,
                    condition_value=data.condition_value,
                    actor_id=current_user.id,
                    contamination=data.contamination,
                )
        except DeviceCalibrationError as error:
            _error(error)
        return result

    @router.post("/api/model-versions/{version_id}/recalibrate-labels", status_code=201)
    def recalibrate_labels(
        version_id: str,
        data: LabelRecalibrateRequest,
        request: Request,
        db: Session = Depends(get_db),
        current_user: User = Depends(get_current_user),
    ):
        """M6 半监督档 1（技术方案 §6.2）标签阈值重标定：confirmed_fault /
        false_alarm 两组回流分数 → 加权损失最小（漏报罚 2×误报）求最优阈值 →
        新 score_stats 产物 + 迁移形态新版本（同源 artifact，分片阈值指针指向
        新 stats）。只动阈值，不动特征表示与检测器主体（ONNX 零重训）。

        与三期 M9 `recalibrate-device` 同骨架：请求 schema + 鉴权 + 错误→HTTP
        映射 + 响应形状。注册在 `{action}` 通配路由之前——FastAPI 按顺序匹配，
        通配在前会把本路由吞成 LifecycleComment body（422 extra_forbidden）。

        挂载（mount=true）：新版本与源版本同一检测器主体 → 挂载=「替换」：把
        源版本从所在部署的 stable revision 替换为新版本（权重/工况值不变）。
        源版本已 approved 且正在服役时才沿用其审批结论并完成替换；否则不审批
        不挂载，响应给出「需审批 + 需挂载」的明确下一步。
        """
        version, access = _version_access(db, version_id, current_user.id)
        project_id = version.registered_model.project_id
        require_project_access(db, project_id, current_user.id, "model.register")
        if data.mount:
            require_project_access(db, project_id, current_user.id, "model.approve")

        from app.services.anomaly_threshold_recalibration import (
            ThresholdRecalibrationError,
            label_recalibrate_version,
        )

        labeled_artifact = db.query(Artifact).filter(
            Artifact.id == data.labeled_artifact_id,
            Artifact.project_id == project_id,
        ).first()
        if labeled_artifact is None:
            raise HTTPException(404, {
                "code": "LABELED_DATASET_NOT_FOUND",
                "message": "LABELED_DATASET_NOT_FOUND",
            })
        try:
            feedback_marks = _merged_feedback_marks(
                db, labeled_artifact, data.feedback_marks,
            )
        except ArtifactAccessError as error:
            raise HTTPException(404, {
                "code": "LABELED_DATASET_NOT_FOUND",
                "message": str(error),
            })

        try:
            with audit_service(db).project_action(
                db, request=request, actor=current_user, access=access,
                permission="model.register",
                intent=AuditIntent(
                    project_id=project_id,
                    action="model_version.recalibrate_labels",
                    resource_type="model_version",
                    resource_id=str(version.id),
                    changes={"labeled_artifact_id": str(data.labeled_artifact_id),
                             "mount": bool(data.mount)},
                ),
                allowed_changes={"labeled_artifact_id", "mount"},
            ):
                result = label_recalibrate_version(
                    db,
                    source_version_id=version.id,
                    labeled_artifact_id=labeled_artifact.id,
                    actor_id=current_user.id,
                    feedback_marks=feedback_marks,
                )
        except ThresholdRecalibrationError as error:
            _recalibration_error(error)

        new_version = db.query(ModelVersion).filter(
            ModelVersion.id == UUID(str(result["version_id"])),
        ).first()
        registry, deployment_service = services(db)
        if data.mount:
            mount = _mount_recalibrated_version(
                db,
                source_version=version,
                new_version=new_version,
                actor_id=current_user.id,
                registry=registry,
                deployment_service=deployment_service,
            )
        else:
            mount = {
                "requested": False,
                "status": "skipped",
                "deployment_id": None,
                "revision_id": None,
                "condition_value": None,
                "reason": "MOUNT_NOT_REQUESTED",
                "approval": {
                    "status": "unchanged",
                    "source_version_id": str(version.id),
                },
                "runtime_reload": "skipped",
                "targets": [],
                "deployments": [],
            }
        return {
            "version_id": result["version_id"],
            "version_number": (
                int(new_version.version_number) if new_version is not None else None
            ),
            "registered_model_id": result["registered_model_id"],
            "registered_model_name": result["registered_model_name"],
            "approval_status": (
                new_version.approval_status if new_version is not None else None
            ),
            "lifecycle_state": (
                new_version.lifecycle_state if new_version is not None else None
            ),
            "stats_artifact_id": result["stats_artifact_id"],
            "source_version_id": str(version.id),
            "threshold_score": {
                "old": result.get("old_threshold"),
                "new": result.get("new_threshold"),
            },
            "old_threshold": result.get("old_threshold"),
            "new_threshold": result.get("new_threshold"),
            "gate": result.get("gate"),
            "false_alarm_report": result.get("false_alarm_report"),
            "metrics": {
                "loss": result.get("loss"),
                "fnr": result.get("fnr"),
                "fpr": result.get("fpr"),
                "confirmed_count": result.get("confirmed_count"),
                "false_alarm_count": result.get("false_alarm_count"),
            },
            "mount": mount,
            "next_steps": _recalibration_next_steps(new_version, mount),
        }

    @router.post("/api/model-versions/{version_id}/approve")
    def approve(version_id: str, data: LifecycleComment, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        return lifecycle(version_id, data, request, db, current_user, "approve", "model_version.approve")

    @router.post("/api/model-versions/{version_id}/reject")
    def reject(version_id: str, data: LifecycleComment, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        return lifecycle(version_id, data, request, db, current_user, "reject", "model_version.reject")

    @router.post("/api/model-versions/{version_id}/archive")
    def archive(version_id: str, data: LifecycleComment, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        return lifecycle(version_id, data, request, db, current_user, "archive", "model_version.archive")

    @router.post("/api/model-versions/{version_id}/derive-supervised-dataset", status_code=201)
    def derive_supervised_dataset(version_id: UUID, data: DerivedSupervisedDatasetRequest, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        """弱监督演进派生导出（技术方案 §2.3.3）：回流行带标签导出为监督
        数据集（confirmed→1 其余→0，预填部署版本特征列），现场可直接创建
        监督分类任务（并存对比、达标切换）。

        **路由注册必须在 `{action}` 通配路由之前**——FastAPI 按注册顺序匹配，
        通配在前会把本路由吞成 LifecycleComment body（422 extra_forbidden），
        端点直接不可用（2026-11-14 第八轮审计发现）。
        """
        version, access = _version_access(db, version_id, current_user.id)
        from app.services.anomaly_threshold_recalibration import (
            ThresholdRecalibrationError,
            export_labeled_reflow_dataset,
        )

        try:
            with audit_service(db).project_action(
                db, request=request, actor=current_user, access=access,
                # 权限键取自 project_access.PERMISSIONS（model.register=产出新
                # 工件；model_version.* 是审计 action 名不是权限键，写错会被
                # 判 PROJECT_PERMISSION_DENIED 403）
                permission="model.register",
                intent=AuditIntent(project_id=version.registered_model.project_id, action="model_version.derive_supervised_dataset", resource_type="model_version", resource_id=str(version.id), changes={"labeled_artifact_id": str(data.labeled_artifact_id)}),
                allowed_changes={"labeled_artifact_id"},
            ):
                return export_labeled_reflow_dataset(
                    db,
                    source_version_id=version.id,
                    labeled_artifact_id=data.labeled_artifact_id,
                    actor_id=current_user.id,
                    positive_label=data.positive_label,
                )
        except ThresholdRecalibrationError as error:
            _error(error)

    @router.post("/api/model-versions/{version_id}/{action}")
    def transition(version_id: str, action: str, data: LifecycleComment, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        if action not in {"disable", "revoke"}:
            raise HTTPException(404, {"code": "MODEL_VERSION_NOT_FOUND", "message": "MODEL_VERSION_NOT_FOUND"})
        version, access = _version_access(db, version_id, current_user.id)
        registry, _ = services(db)
        with audit_service(db).project_action(
            db, request=request, actor=current_user, access=access,
            permission="model.approve",
            intent=AuditIntent(project_id=version.registered_model.project_id, action=f"model_version.{action}", resource_type="model_version", resource_id=str(version.id), changes={"comment": data.comment}),
            allowed_changes={"comment"},
        ):
            try:
                version = registry.transition_model_version(db, version.id, action, current_user.id, commit=False)
            except ModelRegistryError as error:
                _error(error)
        return _version_view(version)

    @router.get("/api/projects/{project_id}/inference-deployments")
    def list_deployments(project_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        require_project_access(db, project_id, current_user.id, "project.read")
        items = db.query(InferenceDeployment).filter(InferenceDeployment.project_id == project_id).order_by(InferenceDeployment.created_at.desc()).all()
        # 批量取各部署当前模型版本的 label 列，供闭环配置默认目标列使用
        version_ids = [item.model_version_id for item in items if item.model_version_id]
        targets_by_version: dict = {}
        if version_ids:
            versions = db.query(ModelVersion).filter(ModelVersion.id.in_(version_ids)).all()
            def _targets(version):
                schema = version.output_schema or {}
                columns = schema.get("target_columns")
                if isinstance(columns, list) and columns:
                    return columns
                # 扁平结构（目标列名直接在 name 键）的注册路径兼容
                name = schema.get("name")
                return [str(name)] if name else []
            targets_by_version = {
                str(version.id): _targets(version)
                for version in versions
            }
        return {"items": [
            _deployment_view(item, targets_by_version.get(str(item.model_version_id)))
            for item in items
        ], "total": len(items)}

    @router.post("/api/projects/{project_id}/inference-deployments", status_code=201)
    def create_deployment(project_id: UUID, data: DeploymentCreate, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        access = resolve_project_access(db, project_id, current_user.id)
        _, deployment_service_value = services(db)
        if deployment_service_value is None:
            raise HTTPException(503, {"code": "INFERENCE_RUNTIME_UNAVAILABLE"})
        with audit_service(db).project_action(
            db, request=request, actor=current_user, access=access,
            permission="deployment.create",
            intent=AuditIntent(project_id=project_id, action="inference_deployment.create", resource_type="inference_deployment", changes={"name": data.name, "model_version_id": str(data.model_version_id)}),
            allowed_changes={"name", "model_version_id"},
        ):
            try:
                deployment = deployment_service_value.create(db, project_id=project_id, version_id=data.model_version_id, actor_id=current_user.id, name=data.name, commit=False)
            except InferenceDeploymentError as error:
                _error(error)
        return _deployment_view(deployment)

    @router.get("/api/inference-deployments/{deployment_id}")
    def deployment_detail(deployment_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        deployment, _access = _deployment_access(db, deployment_id, current_user.id)
        return _deployment_view(deployment)

    @router.get("/api/inference-deployments/{deployment_id}/test-template")
    def deployment_test_template(deployment_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        """「在线测试」弹窗的填参模板（2026-12-11 用户反馈：全 0 预填+缺 context
        区块，用户不知道该填什么）。

        按模型版本的训练分布基线生成每特征的**典型值**与**参考范围**（训练时
        该特征的分布边界），context 给出工位选项与批次/样本键示例——用户打开
        弹窗即看到「正常数据长什么样」，改几个数值就能发真实调用。"""
        deployment, _access = _deployment_access(db, deployment_id, current_user.id)
        version = db.get(ModelVersion, deployment.model_version_id)
        if version is None:
            raise HTTPException(404, {"code": "MODEL_VERSION_NOT_FOUND"})
        baselines = {
            row.feature_name: row
            for row in db.query(DriftBaseline).filter(
                DriftBaseline.model_version_id == deployment.model_version_id,
            ).all()
        }
        stations = (
            db.query(QualityStation)
            .join(QualityScene, QualityScene.id == QualityStation.scene_id)
            .filter(QualityScene.project_id == deployment.project_id)
            .order_by(QualityStation.code)
            .all()
        )
        records_row: dict = {}
        features = []
        for field in version.feature_schema or []:
            name = field.get("name") if isinstance(field, dict) else getattr(field, "name", None)
            dtype = (field.get("dtype") if isinstance(field, dict) else getattr(field, "dtype", None)) or ""
            baseline = baselines.get(name)
            edges = [float(e) for e in (baseline.bin_edges or [])] if baseline is not None and baseline.bin_edges else []
            probs = [float(p) for p in (baseline.bin_probs or [])] if baseline is not None and baseline.bin_probs else []
            typical = 0.0
            reference_min = reference_max = None
            if len(edges) >= 2 and len(probs) == len(edges) - 1:
                reference_min, reference_max = edges[0], edges[-1]
                top = max(range(len(probs)), key=lambda i: probs[i])
                mid = (edges[top] + edges[top + 1]) / 2
                typical = round(mid) if "int" in dtype else round(mid, 4)
            records_row[name] = typical
            features.append({
                "name": name, "dtype": dtype, "typical": typical,
                "reference_min": reference_min, "reference_max": reference_max,
                "has_baseline": baseline is not None,
            })
        return {
            "deployment_id": str(deployment.id),
            "model_version_id": str(deployment.model_version_id),
            "records_template": [records_row],
            "features": features,
            "context_template": {
                "sample_key": "VIN-DEMO-000001",
                "batch_no": "B" + datetime.utcnow().strftime("%Y%m%d") + "-01",
                "shift": "day",
                "collected_at": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
                "stations": [
                    {"id": str(station.id), "code": station.code, "name": station.name}
                    for station in stations
                ],
            },
        }

    @router.post("/api/inference-deployments/{deployment_id}/fleet-shards", status_code=201)
    def add_fleet_shard(deployment_id: str, data: FleetShardCreate, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        """迁移版本挂载为部署分片 target（§7.1.4，三期 M9）：新 stable
        revision = 现有分片全量复制 + 新分片。"""
        deployment, access = _deployment_access(db, deployment_id, current_user.id)
        from app.services.anomaly_device_calibration import (
            DeviceCalibrationError,
            add_fleet_shard_to_deployment,
        )

        try:
            with audit_service(db).project_action(
                db, request=request, actor=current_user, access=access,
                permission="deployment.create",
                intent=AuditIntent(
                    project_id=deployment.project_id,
                    action="inference_deployment.fleet_shard.create",
                    resource_type="inference_deployment",
                    resource_id=str(deployment.id),
                    changes={"model_version_id": str(data.model_version_id),
                             "condition_value": data.condition_value,
                             "condition_column": data.condition_column},
                ),
                allowed_changes={"model_version_id", "condition_value", "weight_bps",
                                 "condition_column"},
            ):
                result = add_fleet_shard_to_deployment(
                    db,
                    deployment_id=deployment.id,
                    version_id=data.model_version_id,
                    condition_value=data.condition_value,
                    actor_id=current_user.id,
                    weight_bps=data.weight_bps,
                    condition_column=data.condition_column,
                    rows=data.rows,
                    total_rows=data.total_rows,
                )
        except DeviceCalibrationError as error:
            _error(error)
        return result

    @router.get("/api/inference-deployments/{deployment_id}/fleet-overview")
    def fleet_overview(deployment_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        """机群监控聚合（技术方案 §7 三-3，三期 M10）：部署面 per-device
        分片概览（阈值/机群兼容性/回测）+ PSI 分片明细。"""
        deployment, _access = _deployment_access(db, deployment_id, current_user.id)
        from app.services.anomaly_device_calibration import (
            DeviceCalibrationError,
            fleet_overview as fleet_overview_service,
        )

        try:
            return fleet_overview_service(db, deployment_id=deployment.id)
        except DeviceCalibrationError as error:
            _error(error)

    @router.delete("/api/inference-deployments/{deployment_id}")
    def delete_deployment(deployment_id: str, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        deployment, access = _deployment_access(db, deployment_id, current_user.id)
        deleted_deployment_id = str(deployment.id)
        try:
            with audit_service(db).project_action(
                db, request=request, actor=current_user, access=access,
                permission="deployment.create",
                intent=AuditIntent(project_id=deployment.project_id, action="inference_deployment.delete", resource_type="inference_deployment", resource_id=deleted_deployment_id, changes={"name": deployment.name}),
                allowed_changes={"name"},
            ):
                if deployment.desired_state != "stopped" or deployment.observed_state != "stopped":
                    raise InferenceDeploymentError("DEPLOYMENT_NOT_STOPPED")
                # 市场里的模型 API 行是部署的派生数据；部署删除后必须一并清除，
                # 否则残留一条指向不存在部署的 published 孤儿行。
                db.query(PlatformAPI).filter(
                    PlatformAPI.source_kind == "model",
                    PlatformAPI.source_id == deployment.id,
                ).delete(synchronize_session=False)
                db.delete(deployment)
        except InferenceDeploymentError as error:
            _error(error)
        return {"id": deleted_deployment_id}

    def operate(deployment_id, request, db, current_user, action, audit_action):
        deployment, access = _deployment_access(db, deployment_id, current_user.id)
        _, deployment_service_value = services(db)
        if deployment_service_value is None:
            raise HTTPException(503, {"code": "INFERENCE_RUNTIME_UNAVAILABLE"})
        with audit_service(db).project_action(
            db, request=request, actor=current_user, access=access,
            permission="inference.operate",
            intent=AuditIntent(project_id=deployment.project_id, action=audit_action, resource_type="inference_deployment", resource_id=str(deployment.id), changes={"desired_state": "running" if action == "start" else "stopped"}),
            allowed_changes={"desired_state"},
        ):
            pass
        try:
            result = getattr(deployment_service_value, action)(db, deployment.id)
        except InferenceDeploymentError as error:
            _error(error)
        try:
            sync_deployment_publication(
                db,
                result.id,
                current_user.id,
                running=action == "start",
            )
        except APIPublicationError as error:
            raise HTTPException(
                500,
                {
                    "code": "API_PUBLICATION_SYNC_FAILED",
                    "message": str(error),
                    "deployment_state": result.observed_state,
                },
            ) from error
        return _deployment_view(result)

    @router.post("/api/inference-deployments/{deployment_id}/start")
    def start(deployment_id: str, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        return operate(deployment_id, request, db, current_user, "start", "inference_deployment.start")

    @router.post("/api/inference-deployments/{deployment_id}/stop")
    def stop(deployment_id: str, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        return operate(deployment_id, request, db, current_user, "stop", "inference_deployment.stop")

    @router.post("/api/inference-deployments/{deployment_id}/predict")
    def predict(deployment_id: str, data: PredictRequest, background_tasks: BackgroundTasks, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        deployment, _access = _deployment_access(db, deployment_id, current_user.id)
        require_project_access(db, deployment.project_id, current_user.id, "inference.operate")
        _, deployment_service_value = services(db)
        if deployment_service_value is None:
            raise HTTPException(503, {"code": "INFERENCE_RUNTIME_UNAVAILABLE"})
        # 追溯 context（2026-12-11 在线测试）：契约校验+保留键换算与 v1 生产
        # 端点同一套（resolve_context_rows）；校验失败 422 显式暴露不静默丢。
        context_rows = None
        if data.context is not None:
            try:
                context_rows = resolve_context_rows(db, data.context, record_count=len(data.records))
            except ValueError as error:
                if str(error) == "INFERENCE_CONTEXT_INVALID":
                    raise HTTPException(422, {"code": "INFERENCE_CONTEXT_INVALID"})
                raise
        # Market statistics: every predict through a published model API counts
        # into its catalog row (the orchestration invoke endpoint does the same).
        # 与 v1 端点同口径内存聚合回刷（2026-12-16 r21 门禁三轮实证：每请求
        # 一次 DB 写即使后台执行也会经共享连接池与推理主路径争抢）。
        try:
            result = deployment_service_value.predict(db, deployment.id, data.records)
        except InferenceDeploymentError as error:
            background_tasks.add_task(
                _count_market_call, deployment.id, ok=False, error_code=error.code,
            )
            _error(error)
        background_tasks.add_task(
            _count_market_call, deployment.id, ok=True,
        )
        if context_rows:
            # 带追溯信息的在线测试结果异步落库（生产记录/批次追溯可查）；
            # 留空 context 则仅推理不落明细——演示/冒烟不污染追溯链。
            schedule_result_persist(
                background_tasks,
                request_id=str(uuid4()),
                project_id=deployment.project_id,
                deployment_id=deployment.id,
                revision_id=None,
                model_version_id=deployment.model_version_id,
                condition_values=result.get("condition_values"),
                context_rows=context_rows,
                result=result,
                records=data.records,
            )
        return result

    def rollout_service_for(db, request):
        _, deployment_service_value = services(db)
        if deployment_service_value is None:
            raise HTTPException(503, {"code": "INFERENCE_RUNTIME_UNAVAILABLE"})
        return InferenceRolloutService(
            deployment_service_value.runtime,
            event_recorder=getattr(
                request.app.state,
                "domain_event_recorder",
                None,
            ),
        )

    def release_access(db, deployment_id, release_id, user_id):
        deployment, access = _deployment_access(db, deployment_id, user_id)
        try:
            release_uuid = UUID(str(release_id))
        except (TypeError, ValueError, AttributeError):
            raise HTTPException(404, {"code": "ROLLOUT_NOT_FOUND"})
        release = db.query(DeploymentRollout).filter(
            DeploymentRollout.id == release_uuid,
            DeploymentRollout.deployment_id == deployment.id,
        ).first()
        if release is None:
            raise HTTPException(404, {"code": "ROLLOUT_NOT_FOUND"})
        return deployment, access, release

    def rollout_error(error):
        code = error.code
        status = 404 if code.endswith("NOT_FOUND") else 409
        raise HTTPException(status, {"code": code, "message": code})

    @router.get("/api/inference-deployments/{deployment_id}/rollouts")
    def list_releases(deployment_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        deployment, _access = _deployment_access(db, deployment_id, current_user.id)
        require_project_access(db, deployment.project_id, current_user.id, "project.read")
        releases = db.query(DeploymentRollout).filter(
            DeploymentRollout.deployment_id == deployment.id,
        ).order_by(DeploymentRollout.created_at.desc()).all()
        return {"items": [_release_view(item) for item in releases], "total": len(releases)}

    @router.get("/api/inference-deployments/{deployment_id}/rollouts/{release_id}")
    def release_detail(deployment_id: str, release_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        deployment, _access, release = release_access(db, deployment_id, release_id, current_user.id)
        require_project_access(db, deployment.project_id, current_user.id, "project.read")
        return _release_view(release)

    @router.post("/api/inference-deployments/{deployment_id}/rollouts", status_code=201)
    def create_release(deployment_id: str, data: RolloutCreate, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        deployment, access = _deployment_access(db, deployment_id, current_user.id)
        with audit_service(db).project_action(
            db, request=request, actor=current_user, access=access,
            permission="inference.operate",
            intent=AuditIntent(project_id=deployment.project_id, action="inference_rollout.create", resource_type="deployment_rollout", resource_id=str(deployment.id), changes={"strategy": data.strategy}),
            allowed_changes={"strategy"},
        ):
            _require_role(access, {"owner", "editor"})
            try:
                release = rollout_service_for(db, request).create_candidate(
                    db, deployment.id, current_user.id,
                    [item.model_dump() for item in data.targets], data.strategy,
                    data.step_schedule,
                    {key: value for key, value in {
                        "max_error_rate": data.max_error_rate, "max_p95_ms": data.max_p95_ms,
                    }.items() if value is not None} or None,
                    commit=False,
                )
            except InferenceRolloutError as error:
                rollout_error(error)
        return _release_view(release)

    def command_release(deployment_id, release_id, data, request, db, current_user, command):
        deployment, access, release = release_access(db, deployment_id, release_id, current_user.id)
        service = rollout_service_for(db, request)
        runtime_mutated = False
        failure_code = None
        try:
            with audit_service(db).project_action(
                db, request=request, actor=current_user, access=access,
                permission="inference.operate",
                intent=AuditIntent(project_id=deployment.project_id, action=ROLLOUT_AUDIT_ACTIONS[command], resource_type="deployment_rollout", resource_id=str(release.id), changes={}),
                allowed_changes=set(),
            ):
                try:
                    release = getattr(service, command)(
                        db, release.id, data.expected_lock_version, commit=False,
                    )
                    runtime_mutated = command == "rollback"
                except InferenceRolloutError as error:
                    if command == "rollback" and error.code in {
                        "ROLLOUT_ROLLBACK_FAILED", "ROLLOUT_LEGACY_REFRESH_FAILED",
                        "ROLLOUT_LEGACY_RECOVERY_FAILED", "INFERENCE_RUNTIME_UNAVAILABLE",
                    }:
                        failure_code = error.code
                    else:
                        rollout_error(error)
        except Exception:
            if command == "rollback" and runtime_mutated:
                service.reconcile_persisted_runtime(db, deployment.id)
            raise
        if failure_code is not None:
            rollout_error(InferenceRolloutError(failure_code))
        return _release_view(release)

    @router.post("/api/inference-deployments/{deployment_id}/rollouts/{release_id}/pause")
    def pause_release(deployment_id: str, release_id: str, data: RolloutCommand, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        return command_release(deployment_id, release_id, data, request, db, current_user, "pause")

    @router.post("/api/inference-deployments/{deployment_id}/rollouts/{release_id}/resume")
    def resume_release(deployment_id: str, release_id: str, data: RolloutCommand, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        return command_release(deployment_id, release_id, data, request, db, current_user, "resume")

    @router.post("/api/inference-deployments/{deployment_id}/rollouts/{release_id}/rollback")
    def rollback_release(deployment_id: str, release_id: str, data: RolloutCommand, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        return command_release(deployment_id, release_id, data, request, db, current_user, "rollback")

    @router.get("/api/inference-deployments/{deployment_id}/api-keys")
    def list_api_keys(deployment_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        deployment, _access = _deployment_access(db, deployment_id, current_user.id)
        _require_role(_access, {"owner", "editor"})
        require_project_access(db, deployment.project_id, current_user.id, "inference.operate")
        items = InferenceApiKeyService().list_for_deployment(db, deployment.id)
        return {"items": [_api_key_view(item) for item in items], "total": len(items)}

    @router.post("/api/inference-deployments/{deployment_id}/api-keys", status_code=201)
    def create_api_key(deployment_id: str, data: ApiKeyCreate, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        deployment, access = _deployment_access(db, deployment_id, current_user.id)
        _require_role(access, {"owner", "editor"})
        with audit_service(db).project_action(
            db, request=request, actor=current_user, access=access,
            permission="inference.operate",
            intent=AuditIntent(project_id=deployment.project_id, action="inference_api_key.create", resource_type="inference_api_key", resource_id=str(deployment.id), changes={"scopes": data.scopes}),
            allowed_changes={"scopes"},
        ):
            try:
                created = InferenceApiKeyService().create(db, deployment.id, current_user.id, data.scopes, data.expires_at)
            except InferenceApiKeyError as error:
                raise HTTPException(422, {"code": error.code, "message": error.code})
        return {**_api_key_view(created.record), "plaintext": created.plaintext}

    def key_access(db, key_id, user_id):
        try:
            key_uuid = UUID(str(key_id))
        except (TypeError, ValueError, AttributeError):
            raise HTTPException(404, {"code": "INFERENCE_API_KEY_NOT_FOUND"})
        from app.models.model_registry import InferenceApiKey
        key = db.query(InferenceApiKey).filter(InferenceApiKey.id == key_uuid).first()
        if key is None:
            raise HTTPException(404, {"code": "INFERENCE_API_KEY_NOT_FOUND"})
        if key.kb_id is not None:
            # 对话 API 令牌（2026-12-23）：归属=知识库所有者，无项目上下文；
            # 404 隐藏与发布/调用口径一致。access=None 供端点分流属主动作审计。
            from app.models.knowledge import KnowledgeBase
            kb = db.query(KnowledgeBase).filter(KnowledgeBase.id == key.kb_id).first()
            if kb is None or kb.owner_id != user_id:
                raise HTTPException(404, {"code": "INFERENCE_API_KEY_NOT_FOUND"})
            return key, kb, None
        deployment, access = _deployment_access(db, key.deployment_id, user_id)
        return key, deployment, access

    @router.post("/api/inference-api-keys/{key_id}/rotate")
    def rotate_api_key(key_id: str, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        key, owner, access = key_access(db, key_id, current_user.id)
        if access is None:
            # 对话 API 令牌：kb 所有者路径（owner 即知识库），属主动作审计
            with audit_service(db).owner_action(
                db, request=request, actor=current_user,
                intent=AuditIntent(project_id=None, action="chat_api_key.rotate", resource_type="inference_api_key", resource_id=str(key.id), changes={}), allowed_changes=set(),
            ):
                created = InferenceApiKeyService().rotate(db, key.id, current_user.id)
            return {**_api_key_view(created.record), "plaintext": created.plaintext}
        _require_role(access, {"owner", "editor"})
        with audit_service(db).project_action(
            db, request=request, actor=current_user, access=access, permission="inference.operate",
            intent=AuditIntent(project_id=owner.project_id, action="inference_api_key.rotate", resource_type="inference_api_key", resource_id=str(key.id), changes={}), allowed_changes=set(),
        ):
            created = InferenceApiKeyService().rotate(db, key.id, current_user.id)
        return {**_api_key_view(created.record), "plaintext": created.plaintext}

    @router.post("/api/inference-api-keys/{key_id}/revoke")
    def revoke_api_key(key_id: str, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        key, owner, access = key_access(db, key_id, current_user.id)
        if access is None:
            # 对话 API 令牌：kb 所有者路径（owner 即知识库），属主动作审计
            with audit_service(db).owner_action(
                db, request=request, actor=current_user,
                intent=AuditIntent(project_id=None, action="chat_api_key.revoke", resource_type="inference_api_key", resource_id=str(key.id), changes={}), allowed_changes=set(),
            ):
                record = InferenceApiKeyService().revoke(db, key.id, current_user.id)
            return _api_key_view(record)
        _require_role(access, {"owner", "editor"})
        with audit_service(db).project_action(
            db, request=request, actor=current_user, access=access, permission="inference.operate",
            intent=AuditIntent(project_id=owner.project_id, action="inference_api_key.revoke", resource_type="inference_api_key", resource_id=str(key.id), changes={}), allowed_changes=set(),
        ):
            record = InferenceApiKeyService().revoke(db, key.id, current_user.id)
        return _api_key_view(record)

    @router.get("/api/inference-deployments/{deployment_id}/request-logs")
    def request_logs(deployment_id: str, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        deployment, _access = _deployment_access(db, deployment_id, current_user.id)
        require_project_access(db, deployment.project_id, current_user.id, "project.read")
        query = _strict_query(request, RequestLogQuery)
        try:
            items = InferenceObservability().query_logs(db, deployment.id, query.since, query.until, page=query.page, page_size=query.page_size)
        except InferenceObservabilityError as error:
            raise HTTPException(422, {"code": error.code, "message": error.code})
        return {"items": items, "page": query.page, "page_size": query.page_size}

    @router.get("/api/inference-deployments/{deployment_id}/metrics")
    def metrics(deployment_id: str, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        deployment, _access = _deployment_access(db, deployment_id, current_user.id)
        require_project_access(db, deployment.project_id, current_user.id, "project.read")
        query = _strict_query(request, MetricQuery)
        observer = InferenceObservability()
        try:
            buckets = observer.query_metrics(db, deployment.id, query.since, query.until, page=query.page, page_size=query.page_size)
        except InferenceObservabilityError as error:
            raise HTTPException(422, {"code": error.code, "message": error.code})
        return {"items": [
            {"bucket_start": item.bucket_start, "request_count": item.request_count, "success_count": item.success_count, "error_count": item.error_count, "limited_count": item.limited_count, "load_failure_count": item.load_failure_count, "latency_buckets": item.latency_buckets, "traffic_weights": item.traffic_weights}
            for item in buckets
        ], "summary": observer.summarize_metrics(buckets), "page": query.page, "page_size": query.page_size}

    def card_access(db, card_id, user_id):
        try:
            card_uuid = UUID(str(card_id))
        except (TypeError, ValueError, AttributeError):
            raise HTTPException(404, {"code": "MODEL_CARD_NOT_FOUND"})
        card = db.query(ModelCard).filter(ModelCard.id == card_uuid).first()
        if card is None:
            raise HTTPException(404, {"code": "MODEL_CARD_NOT_FOUND"})
        version, access = _version_access(db, card.model_version_id, user_id)
        return card, version, access

    @router.get("/api/model-versions/{version_id}/model-card")
    def model_card(version_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        version, _access = _version_access(db, version_id, current_user.id)
        require_project_access(db, version.registered_model.project_id, current_user.id, "project.read")
        card = ModelCardService().ensure_for_version(db, version)
        db.commit()
        return _card_view(card)

    @router.patch("/api/model-cards/{card_id}/guidance")
    def update_model_card_guidance(card_id: str, data: ModelCardGuidanceUpdate, request: Request, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        card, version, access = card_access(db, card_id, current_user.id)
        with audit_service(db).project_action(
            db, request=request, actor=current_user, access=access, permission="model.approve",
            intent=AuditIntent(project_id=version.registered_model.project_id, action="model_card.guidance.update", resource_type="model_card", resource_id=str(card.id), changes={"operational_guidance": data.operational_guidance}), allowed_changes={"operational_guidance"},
        ):
            try:
                card = ModelCardService().update_guidance(db, card.id, data.operational_guidance)
            except ModelCardError as error:
                raise HTTPException(422, {"code": error.code, "message": error.code})
        return _card_view(card)

    @router.get("/api/model-cards/{card_id}/export")
    def export_model_card(card_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
        card, version, _access = card_access(db, card_id, current_user.id)
        require_project_access(db, version.registered_model.project_id, current_user.id, "project.read")
        try:
            return ModelCardService().export(db, card.id)
        except ModelCardError as error:
            raise HTTPException(404, {"code": error.code, "message": error.code})

    return router


router = build_model_registry_router()
