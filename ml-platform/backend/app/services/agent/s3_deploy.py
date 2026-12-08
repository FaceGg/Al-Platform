"""智能体 S3 冠军直部署服务（注册→ONNX 转换→批准→部署→启动）。

2026-12-01 从 agent_extras._deploy_s3_champion 迁出为任务可调用模块：该链在
uvicorn 进程内执行时会确定性段错误杀掉 worker（三次复现、仅 HTTP 现场触发、
独立进程/线程探针全通，根因未定位）——现由 celery worker 执行（见
app/tasks/agent_s3_deploy_tasks.py），web 进程只做入队与状态查询。
"""

import uuid as uuid_module

from app.models.model_library import ModelLibrary
from app.models.model_registry import InferenceDeployment, RegisteredModel
from app.services.model_registry import ModelRegistryService


class S3DeployError(Exception):
    """部署链失败（携带稳定错误码，任务侧落配方元数据供前端展示）。"""

    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code
        self.message = message or code


# 算法族中文名（智能体 S3 训练器 families 键 → 展示名；监督族对齐 trainer
# families，无监督族对齐 automl_catalog 目录官方名——与引擎注册链
# 「AutoML 模型结果：{算法名}」的副文本风格一致）
_ALGORITHM_LABELS = {
    "random_forest": "随机森林",
    "hist_gb": "直方图梯度提升",
    "gbdt": "梯度提升决策树",
    "extra_trees": "极端随机树",
    "mlp": "多层感知机",
    "lightgbm": "LightGBM",
    "xgboost": "XGBoost",
    "catboost": "CatBoost",
    "logistic": "逻辑回归",
    "ensemble": "集成学习",
    # 无监督（anomaly 白名单族，目录名见 automl_catalog）
    "iforest": "IsolationForest 隔离森林",
    "ocsvm": "One-Class SVM 单类支持向量机",
}


def _registered_name_and_description(run_id, recipe_name: str, algorithm_label: str,
                                     task_label: str, target_column: str) -> tuple[str, str]:
    """注册模型名与描述（对齐引擎链三段命名风格）。

    名 = agent-s3-{run8} - {固化配方名} - {算法中文名}（同一 run 重部署
    配方与冠军算法不变 → 名字稳定，同项目同名复用逻辑不受影响）；
    描述 = 智能体 S3 验收冠军 · 任务类型 · 固化配方 · 目标列。
    """
    segments = [f"agent-s3-{str(run_id)[:8]}"]
    if recipe_name:
        segments.append(str(recipe_name)[:48])
    segments.append(algorithm_label)
    name = " - ".join(segments)[:128]
    parts = [f"智能体 S3 验收冠军 · {task_label}建模"]
    if recipe_name:
        parts.append(f"固化配方：{str(recipe_name)[:80]}")
    if target_column:
        parts.append(f"目标列：{str(target_column)[:60]}")
    return name, "；".join(parts)


def deploy_s3_champion(db, *, project_uuid, champion_artifact_id: str,
                       actor_id, recipe_row, run_row) -> str:
    """S3 冠军工件 → 库 → 注册（ONNX 端口）→ 批准 → 新建部署 → 启动。幂等：
    同工件重复部署复用已建部署（配方 cast_deployment 元数据锚定）。

    在 celery worker 进程内执行——不要在 uvicorn 进程内调用（段错误 P1）。
    """
    from app.services.agent.recipe import get_current_version
    from app.services.artifact_service import build_artifact_service

    version_row = get_current_version(db, recipe_row.id)
    meta = dict((version_row.content_json or {}).get("cast_deployment") or {})
    # s3 直部署的幂等锚独立于 engine 铸造（deployment_id）——两种模式
    # 各自的产物互不顶替：s3 部署记 s3_deployment_id，重复调用复用。
    existing = str(meta.get("s3_deployment_id") or "")
    if existing and _is_uuid(existing):
        dep = db.get(InferenceDeployment, uuid_module.UUID(existing))
        if dep is not None:
            return str(dep.id)

    artifact_service = build_artifact_service(db)
    artifact = artifact_service.resolve(
        uuid_module.UUID(champion_artifact_id), project_uuid, expected_type="model")
    artifact_meta = dict(artifact.metadata_ or {})
    # 算法/任务/配方展示标签（注册名与描述、模型库名共用——2026-12-08
    # 用户反馈：agent-s3-{run[:8]} 信息量不足）
    algorithm_label = _ALGORITHM_LABELS.get(
        str(artifact_meta.get("algorithm") or ""),
        str(artifact_meta.get("algorithm") or "S3 冠军"),
    )
    task_label = (
        "无监督"
        if str(((run_row.guidance_json or {}).get("task_type")) or "supervised") == "anomaly"
        else "有监督"
    )
    recipe_name = str(getattr(recipe_row, "name", "") or "").strip()
    target_column = str(run_row.target_column or "").strip()
    library = ModelLibrary(
        name=f"智能体S3冠军-{str(run_row.id)[:8]} - {algorithm_label}",
        project_id=project_uuid,
        owner_id=actor_id,
        status="completed",
        format="joblib",
        framework="sklearn",
        backbone=str(artifact_meta.get("algorithm") or "s3-champion"),
        metrics=dict(artifact_meta.get("metrics") or {}),
        params={},
    )
    db.add(library)
    db.flush()
    library.model_artifact_id = artifact.id
    db.commit()

    # 注册名带语义说明（2026-12-08 用户反馈：agent-s3-{run[:8]} 信息量不足）
    model_name, registered_description = _registered_name_and_description(
        run_row.id, recipe_name, algorithm_label, task_label, target_column,
    )
    # 同项目同名注册模型复用（重部署/重试场景）：同 run 同名唯一约束
    # （uq_registered_models_project_name）曾使重试恒 UniqueViolation。
    registered = db.query(RegisteredModel).filter(
        RegisteredModel.project_id == project_uuid,
        RegisteredModel.name == model_name,
    ).one_or_none()
    if registered is None:
        registered = RegisteredModel(
            project_id=project_uuid, name=model_name,
            description=registered_description,
            created_by_id=actor_id)
        db.add(registered)
        db.flush()
    registry = ModelRegistryService(artifact_service=artifact_service)
    try:
        version = registry.register_platform_version(
            db, model_id=registered.id,
            source_model_library_id=library.id, actor_id=actor_id)
    except Exception as error:  # noqa: BLE001 - 转换失败原样上抛（错误码落锚呈现）
        db.rollback()
        raise S3DeployError(
            "S3_DEPLOY_CONVERSION_FAILED",
            f"S3 冠军模型注册/ONNX 转换失败：{error}",
        ) from error
    if version.approval_status != "approved":
        registry.transition_model_version(db, version.id, "approve", actor_id)

    from app.services.demo_loop import _deployment_service

    dep_service = _deployment_service()
    if dep_service is None:
        from app.config import settings
        from app.database import SessionLocal as _SessionLocal
        from app.services.inference_deployment import InferenceDeploymentService
        from app.services.inference_runtime_client import InferenceRuntimeClient

        dep_service = InferenceDeploymentService(
            InferenceRuntimeClient(
                settings.inference_runtime_url,
                settings.resolved_inference_internal_secret.get_secret_value(),
            ), _SessionLocal)
    deployment = dep_service.create(
        db, project_id=project_uuid, version_id=version.id, actor_id=actor_id,
        name=f"智能体部署-{str(run_row.id)[:8]}-{uuid_module.uuid4().hex[:6]}",
        commit=True)
    dep_service.start(db, deployment.id)
    db.refresh(deployment)
    # 配方锚定（幂等）+ 留档：s3 部署写独立锚，不覆盖 engine 铸造锚。
    # 注册模型信息随锚落档（2026-12-01 用户反馈「部署模型也应在注册模型
    # 可见」）：注册在本链内同步完成（agent-s3-{run[:8]} + 版本 + 批准），
    # 前端第②步完成态据此展示注册去向，用户不必到注册模型页猜名字。
    updated = dict(version_row.content_json or {})
    cast_meta = dict(updated.get("cast_deployment") or {})
    cast_meta["s3_deployment_id"] = str(deployment.id)
    cast_meta["mode"] = "s3"
    cast_meta["s3_run_id"] = str(run_row.id)
    cast_meta["s3_registered_model_id"] = str(registered.id)
    cast_meta["s3_registered_model_name"] = registered.name
    cast_meta["s3_model_version"] = int(version.version_number)
    updated["cast_deployment"] = cast_meta
    from app.services.agent.recipe import update_recipe

    update_recipe(db, recipe_row.id, content=updated,
                  change_note="s3 champion deployed (direct)")
    return str(deployment.id)


def _is_uuid(value) -> bool:
    try:
        uuid_module.UUID(str(value))
        return True
    except (TypeError, ValueError, AttributeError):
        return False
