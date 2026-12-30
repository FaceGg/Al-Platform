"""Idempotent publication of executable platform resources as internal APIs."""

import uuid
from datetime import datetime, timezone

from app.models.api_model import PlatformAPI
from app.models.model_registry import InferenceDeployment
from app.models.workflow import Workflow
from app.models.workflow_version import WorkflowVersion
from app.services.project_access import ProjectAccessError, ProjectAccessService


class APIPublicationError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


# Serving workflows must not (re)train per invoke call; the model comes from a
# frozen artifact via the load_model_artifact operator instead.
TRAINING_OPERATOR_IDS = frozenset({
    "xgboost_train", "random_forest_train", "random_forest_regression",
    "linear_model_train", "decision_tree", "naive_bayes", "knn", "svm",
    "logistic_regression", "svm_regression", "kmeans_clustering", "dbscan",
    "apriori", "fp_growth", "optimize_grid", "optimize_evolutionary",
})


def _deployment(db, deployment_id: str | uuid.UUID, actor_id: uuid.UUID) -> InferenceDeployment:
    try:
        source_uuid = deployment_id if isinstance(deployment_id, uuid.UUID) else uuid.UUID(str(deployment_id))
    except (TypeError, ValueError) as error:
        raise APIPublicationError("DEPLOYMENT_NOT_FOUND", "Deployment not found") from error
    deployment = db.query(InferenceDeployment).filter(InferenceDeployment.id == source_uuid).first()
    if deployment is None:
        raise APIPublicationError("DEPLOYMENT_NOT_FOUND", "Deployment not found")
    try:
        ProjectAccessService().require(db, deployment.project_id, actor_id, "inference.operate")
    except ProjectAccessError as error:
        code = "DEPLOYMENT_NOT_FOUND" if error.hidden else "DEPLOYMENT_PERMISSION_DENIED"
        raise APIPublicationError(code, "Deployment is not accessible") from error
    return deployment


def publish_deployment(db, deployment_id: str | uuid.UUID, actor_id: uuid.UUID) -> PlatformAPI:
    deployment = _deployment(db, deployment_id, actor_id)
    if deployment.desired_state != "running" or deployment.observed_state != "running":
        raise APIPublicationError("DEPLOYMENT_NOT_READY", "Only running deployments can be published")
    version = deployment.model_version
    api_version = f"v{version.version_number}"
    existing = db.query(PlatformAPI).filter(
        PlatformAPI.source_kind == "model",
        PlatformAPI.source_id == deployment.id,
        PlatformAPI.version == api_version,
    ).first()
    now = datetime.now(timezone.utc)
    if existing is not None:
        existing.status = "published"
        existing.published_at = now
        existing.last_error = None
        db.commit()
        db.refresh(existing)
        return existing
    api = PlatformAPI(
        name=deployment.name, api_type="model", algorithm_type=version.algorithm or "",
        endpoint=f"/api/inference-deployments/{deployment.id}/predict", method="POST",
        version=api_version, status="published", source_kind="model", source_id=deployment.id,
        description=f"Inference API for deployment {deployment.name}",
        request_schema={"records": version.feature_schema or []}, response_schema=version.output_schema or {},
        owner_id=actor_id, is_public=False, published_at=now,
    )
    db.add(api)
    db.commit()
    db.refresh(api)
    return api


def unpublish_deployment(db, deployment_id: str | uuid.UUID, actor_id: uuid.UUID) -> PlatformAPI:
    deployment = _deployment(db, deployment_id, actor_id)
    api = db.query(PlatformAPI).filter(
        PlatformAPI.source_kind == "model", PlatformAPI.source_id == deployment.id,
    ).order_by(PlatformAPI.created_at.desc()).first()
    if api is None:
        raise APIPublicationError("API_NOT_FOUND", "Published deployment API not found")
    api.status = "offline"
    db.commit()
    db.refresh(api)
    return api


def sync_deployment_publication(
    db,
    deployment_id: str | uuid.UUID,
    actor_id: uuid.UUID,
    *,
    running: bool,
) -> PlatformAPI | None:
    """Synchronize the API catalog after a committed runtime state change."""
    if running:
        return publish_deployment(db, deployment_id, actor_id)

    deployment = _deployment(db, deployment_id, actor_id)
    api = db.query(PlatformAPI).filter(
        PlatformAPI.source_kind == "model",
        PlatformAPI.source_id == deployment.id,
    ).order_by(PlatformAPI.created_at.desc()).first()
    if api is None:
        return None
    api.status = "offline"
    db.commit()
    db.refresh(api)
    return api


def _workflow_version(db, workflow_id, version_number, actor_id) -> tuple[Workflow, WorkflowVersion]:
    try:
        workflow_uuid = workflow_id if isinstance(workflow_id, uuid.UUID) else uuid.UUID(str(workflow_id))
    except (TypeError, ValueError) as error:
        raise APIPublicationError("WORKFLOW_NOT_FOUND", "Workflow not found") from error
    workflow = db.query(Workflow).filter(Workflow.id == workflow_uuid).first()
    if workflow is None:
        raise APIPublicationError("WORKFLOW_NOT_FOUND", "Workflow not found")
    try:
        ProjectAccessService().require(db, workflow.project_id, actor_id, "resource.create")
    except ProjectAccessError as error:
        code = "WORKFLOW_NOT_FOUND" if error.hidden else "WORKFLOW_PERMISSION_DENIED"
        raise APIPublicationError(code, "Workflow is not accessible") from error
    version = db.query(WorkflowVersion).filter(
        WorkflowVersion.workflow_id == workflow_uuid,
        WorkflowVersion.version == version_number,
    ).first()
    if version is None:
        raise APIPublicationError("WORKFLOW_VERSION_NOT_FOUND", "Published workflow version not found")
    return workflow, version


def _validate_serving_graph(version: WorkflowVersion) -> None:
    nodes = version.nodes_snapshot or []
    operator_ids = {str(node.get("operator_id") or "") for node in nodes}
    if "api_input" not in operator_ids:
        raise APIPublicationError(
            "SERVING_GRAPH_INVALID",
            "服务图缺少 api_input 节点：编排 API 的每行调用由该节点接收输入",
        )
    if "apply_model" not in operator_ids:
        raise APIPublicationError(
            "SERVING_GRAPH_INVALID",
            "服务图缺少 apply_model 节点：推理由该节点完成",
        )
    training = sorted(operator_ids & TRAINING_OPERATOR_IDS)
    if training:
        raise APIPublicationError(
            "SERVING_GRAPH_HAS_TRAINING",
            "服务图不能包含训练/搜索算子（" + ", ".join(training) + "）；"
            "请用 load_model_artifact 绑定已训练的模型制品",
        )


def _serving_io_info(db, version: WorkflowVersion) -> tuple[dict, dict]:
    """Best-effort IO metadata for a serving graph, read from the bound model
    artifact: (record sample from feature_schema, target info from
    target_schema). Both degrade to empty on any problem."""
    for node in version.nodes_snapshot or []:
        if node.get("operator_id") != "load_model_artifact":
            continue
        artifact_id = (node.get("params") or {}).get("model_artifact_id")
        if not artifact_id:
            continue
        try:
            import io
            import joblib

            from app.models.artifact import Artifact
            from app.services.artifact_service import build_artifact_service

            art = db.query(Artifact).filter(
                Artifact.id == uuid.UUID(str(artifact_id)),
            ).first()
            if art is None:
                continue
            storage = build_artifact_service(db).storage
            with storage.open(art.storage_uri) as handle:
                payload = handle.read()
            loaded = joblib.load(io.BytesIO(payload))
            if not isinstance(loaded, dict):
                continue
            record: dict = {}
            feats = loaded.get("feature_schema")
            if isinstance(feats, list) and feats:
                names = []
                for feat in feats:
                    # AutoML schemas carry dicts ({name, dtype}); plain lists
                    # of names pass through unchanged.
                    if isinstance(feat, dict):
                        name = feat.get("name")
                        if name:
                            names.append(str(name))
                    elif str(feat).strip():
                        names.append(str(feat))
                if names:
                    # Full feature list: the invoke record must carry every
                    # training column or the model rejects the prediction.
                    record = {name: 0 for name in names}
            target = loaded.get("target_schema")
            target_info = {}
            if isinstance(target, dict) and target.get("name"):
                target_info = {
                    "name": str(target["name"]),
                    "task": str(target.get("task") or ""),
                    "classes": [str(c) for c in (target.get("classes") or [])],
                }
            return record, target_info
        except Exception:
            continue
    return {}, {}


def publish_workflow_version(
    db, workflow_id, version_number: int, actor_id: uuid.UUID,
) -> PlatformAPI:
    workflow, version = _workflow_version(db, workflow_id, version_number, actor_id)
    # Publication gate = serving-graph shape: the invoke runtime validates the
    # rest at call time, and serving graphs (api_input) can never succeed in a
    # normal canvas run, so a run-record gate would be unreachable here.
    _validate_serving_graph(version)
    api_version = f"v{version_number}"
    record_sample, target_info = _serving_io_info(db, version)
    request_schema = (
        {"record": record_sample} if record_sample else {"record": "single row object"}
    )
    response_schema: dict = {"records": "output rows"}
    if target_info:
        response_schema["target"] = target_info
    existing = db.query(PlatformAPI).filter(
        PlatformAPI.source_kind == "orchestration",
        PlatformAPI.source_id == version.id,
        PlatformAPI.version == api_version,
    ).first()
    now = datetime.now(timezone.utc)
    if existing is not None:
        existing.status = "published"
        existing.published_at = now
        existing.last_error = None
        # Refresh the schema samples: the bound artifact's IO metadata may have
        # been unknown at first publish (or the catalog predates enrichment).
        existing.request_schema = request_schema
        existing.response_schema = response_schema
        db.commit()
        db.refresh(existing)
        return existing
    api = PlatformAPI(
        name=f"{workflow.name} {api_version}", api_type="orchestration",
        endpoint=f"/api/platform/apis/orchestration/{version.id}/invoke", method="POST",
        version=api_version, status="published", source_kind="orchestration",
        source_id=version.id, workflow_id=workflow.id,
        description=f"Orchestration invoke API for {workflow.name} {api_version}",
        request_schema=request_schema,
        response_schema=response_schema,
        owner_id=actor_id, is_public=False, published_at=now,
    )
    db.add(api)
    db.commit()
    db.refresh(api)
    return api


def unpublish_workflow_version(db, workflow_id, version_number: int, actor_id: uuid.UUID) -> PlatformAPI:
    workflow, version = _workflow_version(db, workflow_id, version_number, actor_id)
    api = db.query(PlatformAPI).filter(
        PlatformAPI.source_kind == "orchestration", PlatformAPI.source_id == version.id,
    ).order_by(PlatformAPI.created_at.desc()).first()
    if api is None:
        raise APIPublicationError("API_NOT_FOUND", "Published workflow API not found")
    api.status = "offline"
    db.commit()
    db.refresh(api)
    return api


def sync_workflow_publication(db, workflow_id) -> int:
    """Take orchestration APIs offline when their workflow disappears.

    Best-effort: used from delete paths where the workflow rows may already be
    gone (PlatformAPI.workflow_id is SET NULL by then, so match by endpoints).
    """
    try:
        workflow_uuid = uuid.UUID(str(workflow_id))
    except (TypeError, ValueError):
        return 0
    apis = db.query(PlatformAPI).filter(
        PlatformAPI.source_kind == "orchestration",
        PlatformAPI.status == "published",
    ).all()
    affected = 0
    for api in apis:
        belongs = api.workflow_id == workflow_uuid
        if not belongs and api.source_id is not None:
            version = db.query(WorkflowVersion).filter(
                WorkflowVersion.id == api.source_id).first()
            belongs = version is None or version.workflow_id == workflow_uuid
        if belongs:
            api.status = "offline"
            affected += 1
    if affected:
        db.commit()
    return affected


def _chat_kb(db, kb_id, actor_id):
    """Owner-checked knowledge-base lookup for chat publication.

    Knowledge bases are owner-private across the knowledge module, so unlike
    deployment/workflow sources there is no project-access indirection here.
    Ownership mismatches return the same hidden 404 as a missing KB, matching
    the knowledge endpoints' convention.
    """
    from app.models.knowledge import KnowledgeBase

    try:
        kb_uuid = kb_id if isinstance(kb_id, uuid.UUID) else uuid.UUID(str(kb_id))
    except (TypeError, ValueError) as error:
        raise APIPublicationError("KNOWLEDGE_BASE_NOT_FOUND", "Knowledge base not found") from error
    kb = db.query(KnowledgeBase).filter(KnowledgeBase.id == kb_uuid).first()
    if kb is None or kb.owner_id != actor_id:
        raise APIPublicationError("KNOWLEDGE_BASE_NOT_FOUND", "Knowledge base not found")
    return kb


def publish_chat_api(db, kb_ids, actor_id: uuid.UUID, *, llm_profile_id=None, gen_params=None,
                     skill_ids=None) -> PlatformAPI:
    """发布对话 API（2026-12-23 扩展：多知识库联合 + 大模型档案绑定）。

    kb_ids：1–10 个知识库 id（同属主，去重保序）。单库=既有语义完全兼容
    （source_id=该库、名称「{库名} 对话」）；多库组合 source_id 为空（规避
    唯一约束冲突），kb_ids JSON 承载列表，名称「{库1}+{库2} 对话」。
    同属主+同库集合（排序后一致）的既有条目复用激活（可更新模型绑定）；
    不同集合新建——一个库可同时出现在多个组合里。
    llm_profile_id：绑定的大模型档案（可空=平台默认解析链），须为已存在档案。
    skill_ids（2026-12-30 技能拓展）：绑定的技能 id 列表（≤5，须存在且启用）；
    None=不动既有绑定，[]/列表=覆盖（与 gen_params 同语义）。
    """
    from app.models.knowledge import KnowledgeBase
    from app.models.llm_profile import LLMProfile

    seen: set = set()
    ordered_ids: list[uuid.UUID] = []
    for raw in kb_ids or []:
        try:
            kb_uuid = raw if isinstance(raw, uuid.UUID) else uuid.UUID(str(raw))
        except (TypeError, ValueError) as error:
            raise APIPublicationError("KNOWLEDGE_BASE_NOT_FOUND", "Knowledge base not found") from error
        if kb_uuid not in seen:
            seen.add(kb_uuid)
            ordered_ids.append(kb_uuid)
    if not ordered_ids:
        raise APIPublicationError("KNOWLEDGE_BASE_NOT_FOUND", "Knowledge base not found")
    if len(ordered_ids) > 10:
        raise APIPublicationError("CHAT_API_TOO_MANY_KBS", "最多联合发布 10 个知识库")

    kbs = []
    for kb_uuid in ordered_ids:
        kb = db.query(KnowledgeBase).filter(KnowledgeBase.id == kb_uuid).first()
        if kb is None or kb.owner_id != actor_id:
            raise APIPublicationError("KNOWLEDGE_BASE_NOT_FOUND", "Knowledge base not found")
        kbs.append(kb)

    profile_uuid = None
    if llm_profile_id:
        try:
            profile_uuid = (
                llm_profile_id if isinstance(llm_profile_id, uuid.UUID) else uuid.UUID(str(llm_profile_id))
            )
        except (TypeError, ValueError) as error:
            raise APIPublicationError("LLM_PROFILE_NOT_FOUND", "LLM profile not found") from error
        if db.query(LLMProfile).filter(LLMProfile.id == profile_uuid).first() is None:
            raise APIPublicationError("LLM_PROFILE_NOT_FOUND", "LLM profile not found")

    # 技能绑定（2026-12-30 技能拓展）：≤5 个、须存在且启用；None=不动既有绑定，
    # []/列表=覆盖（与 gen_params 同语义）
    normalized_skills: list[str] | None = None
    if skill_ids is not None:
        from app.models.agent_skill import AgentSkill

        if len(skill_ids) > 5:
            raise APIPublicationError("CHAT_SKILL_TOO_MANY", "最多绑定 5 个技能")
        seen_skills: set = set()
        normalized_skills = []
        for raw in skill_ids:
            try:
                skill_uuid = raw if isinstance(raw, uuid.UUID) else uuid.UUID(str(raw))
            except (TypeError, ValueError) as error:
                raise APIPublicationError("CHAT_SKILL_INVALID", f"技能不存在: {raw}") from error
            if skill_uuid in seen_skills:
                continue
            seen_skills.add(skill_uuid)
            skill_row = db.query(AgentSkill).filter(AgentSkill.id == skill_uuid).first()
            if skill_row is None or not skill_row.enabled:
                raise APIPublicationError(
                    "CHAT_SKILL_INVALID", f"技能不存在或已停用: {getattr(skill_row, 'name', raw)}"
                )
            normalized_skills.append(str(skill_uuid))

    api_version = "v1"
    signature = sorted(str(kb.id) for kb in kbs)
    existing_match = None
    for candidate in db.query(PlatformAPI).filter(
        PlatformAPI.source_kind == "chat",
        PlatformAPI.owner_id == actor_id,
    ).all():
        candidate_ids = sorted(str(item) for item in (candidate.kb_ids or ([candidate.source_id] if candidate.source_id else [])))
        if candidate_ids == signature:
            existing_match = candidate
            break
    now = datetime.now(timezone.utc)
    # 生成参数（2026-12-24 用户需求：思考档位/温度/最大输出可配置）：
    # 发布请求携带 gen_params（可为空对象=清空为跟随默认）才覆盖；缺省不动
    normalized_gen = None
    if gen_params is not None:
        normalized_gen = {key: value for key, value in gen_params.items() if value is not None}
    if existing_match is not None:
        existing_match.status = "published"
        existing_match.published_at = now
        existing_match.last_error = None
        if profile_uuid is not None:
            existing_match.llm_profile_id = profile_uuid
        if normalized_gen is not None:
            existing_match.gen_params = normalized_gen or None
        if skill_ids is not None:
            existing_match.skill_ids = normalized_skills or None
        db.commit()
        db.refresh(existing_match)
        return existing_match

    single = len(kbs) == 1
    name = f"{kbs[0].name} 对话" if single else ("+".join(kb.name for kb in kbs)[:200] + " 对话")
    api_id = uuid.uuid4()
    api = PlatformAPI(
        id=api_id,
        name=name, api_type="chat",
        endpoint=(
            f"/api/platform/apis/chat/{kbs[0].id}/invoke" if single
            else f"/api/platform/apis/chat-api/{api_id}/invoke"
        ),
        method="POST",
        version=api_version, status="published", source_kind="chat",
        source_id=(kbs[0].id if single else None),
        kb_ids=[str(kb.id) for kb in kbs],
        llm_profile_id=profile_uuid,
        gen_params=(normalized_gen or None),
        skill_ids=(normalized_skills or None),
        description=(
            f"RAG chat API bound to knowledge base {kbs[0].name}" if single
            else f"RAG chat API across {len(kbs)} knowledge bases: {'、'.join(kb.name for kb in kbs)[:400]}"
        ),
        request_schema={
            "message": "string (required, non-empty)",
            "top_k": "integer 1-10 (optional)",
            "system_prompt": "string (optional)",
            "temperature": "number 0-1 (optional)",
        },
        response_schema={"reply": "string", "sources": "list", "usage": "object"},
        owner_id=actor_id, is_public=False, published_at=now,
    )
    db.add(api)
    db.commit()
    db.refresh(api)
    return api


def unpublish_chat_api(db, kb_id, actor_id: uuid.UUID) -> PlatformAPI:
    _chat_kb(db, kb_id, actor_id)
    api = db.query(PlatformAPI).filter(
        PlatformAPI.source_kind == "chat", PlatformAPI.source_id == _chat_source_id(db, kb_id),
    ).order_by(PlatformAPI.created_at.desc()).first()
    if api is None:
        raise APIPublicationError("API_NOT_FOUND", "Published chat API not found")
    api.status = "offline"
    db.commit()
    db.refresh(api)
    return api


def _chat_source_id(db, kb_id) -> uuid.UUID:
    return kb_id if isinstance(kb_id, uuid.UUID) else uuid.UUID(str(kb_id))


def sync_chat_publication(db, kb_id) -> int:
    """Take chat APIs offline when their knowledge base disappears.

    Best-effort: matches by source_id so it also works from delete paths after
    the knowledge-base row is gone.
    """
    try:
        kb_uuid = uuid.UUID(str(kb_id))
    except (TypeError, ValueError):
        return 0
    affected = db.query(PlatformAPI).filter(
        PlatformAPI.source_kind == "chat",
        PlatformAPI.source_id == kb_uuid,
        PlatformAPI.status == "published",
    ).update({"status": "offline"}, synchronize_session=False)
    if affected:
        db.commit()
    return affected
