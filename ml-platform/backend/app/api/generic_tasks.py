"""Industry-neutral annotation and AutoML task entrypoints."""

from __future__ import annotations

GENERICIZATION_BRIDGE_ONLY = True

import hashlib
import json
import math
import re
import uuid
from datetime import datetime, timezone
from copy import deepcopy
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import or_, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.auth import get_current_user
from app.api.project_security import require_project_access
from app.database import get_db
from app.models.platform_models import AnnotationTaskRevisionSnapshot, GenericAnnotationTask
from app.models.access import AuditEvent
from app.models.data_version import DatasetSample, DatasetSchemaColumn, DatasetVersion
from app.models.artifact import Artifact
from app.models.labeling import AnnotationStrategyArtifact, AnnotationStrategyDecision, LabelColumn, LabelSchema
from app.models.labeling import AnnotationAssignment, AnnotationTaskLabel
from app.models.model_registry import ModelVersion, RegisteredModel
from app.models.project import Project
from app.models.user import User
from app.services.annotation_tasks import migrate_legacy_quality_run
from app.services.annotation_task_state import current_annotation_task_preview, current_annotation_task_snapshot, list_annotation_tasks, serialize_annotation_task
from app.services.annotation_strategies import (
    StrategyConfigError,
    _config_from_snapshot,
    label_schema_contract_from_snapshot,
    strategy_matched_scope_entries,
    validate_strategy_config,
)
from app.services.label_schema import (
    bind_label_schema_to_task,
    create_label_schema,
    label_schema_snapshot,
    source_column_label_type,
)
from app.services.annotation_concurrency import AssignmentError, create_assignments
from app.services.annotation_scope import iter_scope_batches, persist_scope_entries, scope_descriptor, scope_digest
from app.services.rule_dsl import RuleEvaluationError, evaluate_rule
from app.schemas.annotator import AssignmentCreate, AssignmentPatchRequest

router = APIRouter(tags=["generic-tasks"])


class GenericTaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: uuid.UUID
    dataset_version_id: uuid.UUID
    label_schema_id: uuid.UUID | None = None
    model_version_id: uuid.UUID | None = None
    name: str = Field(default="", max_length=200)
    mode: Literal["manual", "automatic"] = "manual"
    sample_scope: dict = Field(default_factory=lambda: {"kind": "all"})
    label_snapshot: dict = Field(default_factory=dict)
    visible_columns: list[str] = Field(default_factory=list)
    instructions: str = ""
    completion_criteria: str = ""
    due_at: datetime | None = None
    configuration: dict = Field(default_factory=dict)
    field_descriptions: dict[str, str] = Field(default_factory=dict)

    @field_validator("field_descriptions")
    @classmethod
    def validate_field_descriptions(cls, value: dict[str, str]) -> dict[str, str]:
        encoded = json.dumps(value, ensure_ascii=True, separators=(",", ":"))
        if len(encoded) > 65536:
            raise ValueError("field_descriptions exceeds 64 KiB")
        for name, description in value.items():
            if not str(name).strip() or len(str(name)) > 256:
                raise ValueError("field description names must be 1-256 characters")
            if len(str(description)) > 2000:
                raise ValueError("field description entries must be at most 2000 characters")
        return value

    @field_validator("sample_scope")
    @classmethod
    def validate_sample_scope(cls, value: dict) -> dict:
        if set(value) - {"kind", "sample_ids", "filters"} or value.get("kind") not in {"all", "ids", "filter"}:
            raise ValueError("sample_scope must declare kind all, ids, or filter")
        if value.get("kind") == "ids" and not isinstance(value.get("sample_ids"), list):
            raise ValueError("sample_scope.ids must be a list")
        if len(json.dumps(value, ensure_ascii=True, separators=(",", ":"))) > 16384:
            raise ValueError("sample_scope exceeds 16 KiB")
        return value

    @field_validator("label_snapshot")
    @classmethod
    def validate_label_snapshot(cls, value: dict) -> dict:
        if len(json.dumps(value, ensure_ascii=True, separators=(",", ":"))) > 65536:
            raise ValueError("label_snapshot exceeds 64 KiB")
        return value


class GenericTaskConfigurationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_revision: int = Field(ge=0)
    name: str | None = Field(default=None, max_length=200)
    label_schema_id: uuid.UUID | None = None
    visible_columns: list[str] = Field(default_factory=list)
    instructions: str = ""
    completion_criteria: str = ""
    due_at: datetime | None = None
    configuration: dict = Field(default_factory=dict)


def _uuid(value, field: str) -> uuid.UUID:
    try:
        return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
    except (TypeError, ValueError, AttributeError) as error:
        raise HTTPException(status_code=422, detail={"code": "INVALID_UUID", "field": field}) from error


def _unique_task_name(db: Session, project_id, name: str, *, exclude_task_id=None) -> str:
    """Annotation task names must stay unique within a project; append -2, -3, ...
    when the requested name is already taken by another live task."""
    query = db.query(GenericAnnotationTask.name).filter(
        GenericAnnotationTask.project_id == project_id,
        GenericAnnotationTask.archived_at.is_(None),
    )
    if exclude_task_id is not None:
        query = query.filter(GenericAnnotationTask.id != exclude_task_id)
    existing = {row[0] for row in query.all()}
    if name not in existing:
        return name
    counter = 2
    while f"{name}-{counter}" in existing:
        counter += 1
    return f"{name}-{counter}"


def _serialize(db: Session, task: GenericAnnotationTask) -> dict:
    payload = serialize_annotation_task(task, current_annotation_task_preview(db, task), current_annotation_task_snapshot(db, task))
    payload["created_at"] = task.created_at.isoformat() if task.created_at else None
    payload["name"] = task.name or ""
    payload["completion_criteria"] = task.completion_criteria or ""
    payload["due_at"] = task.due_at.isoformat() if task.due_at else None
    return payload


def _require_project(db: Session, project_id: uuid.UUID, user: User) -> Project:
    project = db.query(Project).filter(Project.id == project_id).first()
    if project is None or project.owner_id != user.id:
        raise HTTPException(status_code=404, detail={"code": "PROJECT_NOT_FOUND"})
    return project


def _contract_error(request: Request, code: str, message: str, status_code: int = 400, details: dict | None = None):
    request_id = str(getattr(request.state, "request_id", "")) or None
    return HTTPException(
        status_code=status_code,
        detail={"request_id": request_id, "code": code, "message": message, "details": details or {}},
    )


def _model_output_value_type(dtype: object) -> str:
    normalized = str(dtype or "").strip().lower()
    if not normalized:
        raise StrategyConfigError("model output type is missing", "MODEL_OUTPUT_CONTRACT_INVALID")
    if "int" in normalized or "uint" in normalized:
        return "int"
    if any(token in normalized for token in ("float", "double", "decimal", "number")):
        return "float"
    if normalized in {"str", "string", "object", "category", "bool", "boolean"}:
        return "string"
    raise StrategyConfigError("model output type is unsupported", "MODEL_OUTPUT_CONTRACT_INVALID")


def _output_contract_columns(model_version: ModelVersion) -> list[dict[str, object]]:
    """Normalize old and new registry records into an immutable label contract."""
    output_schema = dict(model_version.output_schema or {})
    metadata = dict(model_version.conversion_metadata or {})
    input_contract = metadata.get("input_contract")
    input_contract = dict(input_contract) if isinstance(input_contract, dict) else {}
    target_schema = input_contract.get("target_schema")
    target_entries = target_schema if isinstance(target_schema, list) else [target_schema]
    target_by_name = {
        str(item.get("name")): item
        for item in target_entries
        if isinstance(item, dict) and str(item.get("name") or "").strip()
    }

    raw_columns = output_schema.get("columns")
    if not isinstance(raw_columns, list):
        if output_schema.get("name") and output_schema.get("dtype"):
            raw_columns = [output_schema]
        else:
            target_columns = output_schema.get("target_columns") or input_contract.get("target_columns")
            if not isinstance(target_columns, list) or not target_columns:
                raise StrategyConfigError("model output contract has no label columns", "MODEL_OUTPUT_CONTRACT_INVALID")
            raw_columns = []
            for name in target_columns:
                key = str(name or "").strip()
                source = target_by_name.get(key)
                if not key or source is None:
                    raise StrategyConfigError("model output column type is unavailable", "MODEL_OUTPUT_CONTRACT_INVALID")
                raw_columns.append({
                    "machine_key": key,
                    "display_name": source.get("display_name") or key,
                    "dtype": source.get("dtype"),
                    "classes": source.get("classes"),
                })

    columns: list[dict[str, object]] = []
    keys: set[str] = set()
    for raw in raw_columns:
        if not isinstance(raw, dict):
            raise StrategyConfigError("model output contract column is invalid", "MODEL_OUTPUT_CONTRACT_INVALID")
        key = str(raw.get("machine_key") or raw.get("name") or "").strip()
        display_name = str(raw.get("display_name") or raw.get("name") or key).strip()
        value_type = _model_output_value_type(raw.get("value_type") or raw.get("dtype"))
        if not key or not display_name or key in keys:
            raise StrategyConfigError("model output contract has duplicate or empty labels", "MODEL_OUTPUT_CONTRACT_INVALID")
        keys.add(key)
        column: dict[str, object] = {
            "machine_key": key,
            "display_name": display_name,
            "value_type": value_type,
            "required": True,
        }
        # Classification contracts declare the model's class list. Carrying it
        # into the frozen label schema lets annotators pick a class instead of
        # free-typing a value the model never produces.
        enum_values = _contract_enum_values(value_type, raw.get("classes"))
        if enum_values:
            column["enum_values"] = enum_values
        columns.append(column)
    if not columns:
        raise StrategyConfigError("model output contract has no label columns", "MODEL_OUTPUT_CONTRACT_INVALID")
    return columns


def _contract_enum_values(value_type: str, classes: object) -> list[object]:
    """Coerce declared model classes to the column's value type; drop the rest."""
    if not isinstance(classes, (list, tuple)):
        return []
    values: list[object] = []
    seen: set[str] = set()
    for item in classes:
        if item is None or isinstance(item, bool):
            continue
        coerced: object | None = None
        if value_type == "int":
            if isinstance(item, int):
                coerced = item
            elif isinstance(item, float) and item.is_integer():
                coerced = int(item)
            elif isinstance(item, str) and re.fullmatch(r"[-+]?\d+", item.strip()):
                coerced = int(item.strip())
        elif value_type == "float":
            if isinstance(item, (int, float)) and math.isfinite(float(item)):
                coerced = float(item)
            elif isinstance(item, str):
                try:
                    number = float(item.strip())
                except ValueError:
                    number = None
                coerced = number if number is not None and math.isfinite(number) else None
        else:
            coerced = str(item)
            if coerced == "":
                coerced = None
        if coerced is None:
            continue
        marker = str(coerced)
        if marker in seen:
            continue
        seen.add(marker)
        values.append(coerced)
    return values


def _model_output_contract(model_version: ModelVersion, columns: list[dict[str, object]]) -> dict[str, object]:
    payload = {
        "model_version_id": str(model_version.id),
        "registered_model_id": str(model_version.registered_model_id),
        "model_name": model_version.registered_model.name,
        "version_number": model_version.version_number,
        "columns": deepcopy(columns),
    }
    canonical = json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return {**payload, "contract_hash": "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()}


def _annotation_model_version(db: Session, project_id: uuid.UUID, model_version_id: uuid.UUID) -> ModelVersion:
    version = db.query(ModelVersion).join(
        RegisteredModel, ModelVersion.registered_model_id == RegisteredModel.id,
    ).filter(
        ModelVersion.id == model_version_id,
        RegisteredModel.project_id == project_id,
    ).one_or_none()
    if version is None:
        raise StrategyConfigError("model version does not belong to this project", "MODEL_VERSION_NOT_FOUND")
    if version.approval_status != "approved" or version.lifecycle_state != "enabled":
        raise StrategyConfigError("model version is not enabled", "MODEL_VERSION_NOT_ENABLED")
    if version.source_kind != "platform_joblib":
        raise StrategyConfigError("automatic annotation requires a platform joblib model", "MODEL_SOURCE_UNSUPPORTED")
    artifact = db.query(Artifact).filter(
        Artifact.id == version.source_artifact_id,
        Artifact.project_id == project_id,
        Artifact.type == "model",
    ).one_or_none()
    if artifact is None:
        raise StrategyConfigError("model version source artifact is unavailable", "MODEL_ARTIFACT_NOT_FOUND")
    return version


def _model_input_columns(version: ModelVersion) -> list[str]:
    """Model inference input columns from the frozen registration contract."""
    metadata = dict(version.conversion_metadata or {})
    contract = metadata.get("input_contract")
    contract = dict(contract) if isinstance(contract, dict) else {}
    raw = contract.get("feature_columns") or contract.get("input_columns")
    if not isinstance(raw, (list, tuple)) or not raw:
        raw = [
            item.get("name")
            for item in (version.feature_schema or [])
            if isinstance(item, dict)
        ]
    names: list[str] = []
    for item in raw:
        name = str(item or "").strip()
        if name and name not in names:
            names.append(name)
    return names


def _annotation_model_view(version: ModelVersion) -> dict[str, object]:
    columns = _output_contract_columns(version)
    return {
        "id": str(version.id),
        "registered_model_id": str(version.registered_model_id),
        "model_name": version.registered_model.name,
        "version_number": version.version_number,
        "algorithm": version.algorithm,
        "feature_schema": version.feature_schema or [],
        "output_contract": _model_output_contract(version, columns),
    }


def _automatic_configuration(
    configuration: dict,
    model_version: ModelVersion,
    output_contract: dict[str, object],
) -> dict:
    forbidden = {"model_artifact_id", "model_outputs", "feature_importance", "cluster_ids", "model_output_contract", "model_version_id"}
    supplied = set(configuration)
    internal = sorted(supplied & forbidden)
    if internal:
        raise StrategyConfigError(
            "automatic model binding is controlled by the server",
            "AUTOMATIC_CONFIG_INTERNAL_FIELD",
        )
    return {
        **deepcopy(configuration),
        "model_version_id": str(model_version.id),
        "model_artifact_id": str(model_version.source_artifact_id),
        "model_output_contract": output_contract,
    }


def _automatic_schema_name(model_version: ModelVersion) -> str:
    return f"automatic-output-{model_version.registered_model_id}-{model_version.version_number}"[:128]


def _scope_filter_expression(scope: dict) -> dict | None:
    if scope.get("kind") != "filter":
        return None
    filters = scope.get("filters")
    if not isinstance(filters, dict) or not filters:
        raise ValueError("SAMPLE_SCOPE_FILTER_INVALID")
    expression = filters.get("when") if set(filters) == {"when"} else filters
    if not isinstance(expression, dict) or not expression:
        raise ValueError("SAMPLE_SCOPE_FILTER_INVALID")
    return expression


def _selected_scope_entries(samples_query, scope: dict, matched_ids: set[str] | None = None):
    """Yield one controlled, source-ordered scope without accumulating rows."""
    expression = _scope_filter_expression(scope)
    query = samples_query.order_by(DatasetSample.row_index.asc(), DatasetSample.id.asc()).yield_per(500)
    for sample in query:
        if expression is not None:
            try:
                if not evaluate_rule(expression, dict(sample.values or {})):
                    continue
            except RuleEvaluationError as error:
                raise ValueError("SAMPLE_SCOPE_FILTER_INVALID") from error
        sample_id = str(sample.sample_id)
        if matched_ids is not None:
            matched_ids.add(sample_id)
        yield sample_id, int(sample.row_index)


def _cluster_discovery_ids(db: Session, task: GenericAnnotationTask) -> set[str]:
    artifacts = db.query(AnnotationStrategyArtifact).filter(
        AnnotationStrategyArtifact.task_id == task.id,
    ).order_by(
        AnnotationStrategyArtifact.task_revision.desc(),
        AnnotationStrategyArtifact.created_at.desc(),
    ).all()
    for artifact in artifacts:
        payload = dict(artifact.artifact or {})
        cluster_artifact = payload.get("cluster_artifact")
        assignments = cluster_artifact.get("assignments") if isinstance(cluster_artifact, dict) else None
        if payload.get("configuration_complete") is not False:
            continue
        persisted = db.query(AnnotationStrategyDecision.cluster_id).filter(
            AnnotationStrategyDecision.strategy_artifact_id == artifact.id,
            AnnotationStrategyDecision.cluster_id.isnot(None),
        ).distinct().order_by(AnnotationStrategyDecision.cluster_id.asc()).limit(16).all()
        if persisted:
            return {str(cluster_id) for (cluster_id,) in persisted}
        # Artifacts created before normalized decision storage remain readable.
        if isinstance(assignments, dict):
            return {str(value) for value in assignments.values()}
    return set()


def _validate_output_contract_label_schema(db: Session, schema: LabelSchema, contract_columns: list[dict]) -> None:
    """非聚类（模型原始输出）自动任务的标签 schema 校验：模型输出按 machine_key
    写入标签值，schema 的 machine_key 集合与值类型必须与模型输出契约逐列一致，
    仅 display_name（验收生成数据版本的物理列名）可改名——2026-12-04 用户需求
    「标签列名称可选修改，不改则沿用契约」；改键/改类型会让模型输出映射失配，
    一律拒绝（fail-closed）。"""
    provided = db.query(LabelColumn).filter(
        LabelColumn.schema_id == schema.id,
    ).order_by(LabelColumn.ordinal.asc()).all()
    contract_by_key = {str(column.get("machine_key")): column for column in contract_columns}
    provided_by_key = {str(column.machine_key): column for column in provided}
    if set(provided_by_key) != set(contract_by_key):
        raise StrategyConfigError(
            "label schema machine keys must match the model output contract exactly",
            "AUTOMATIC_SCHEMA_CONTRACT_MISMATCH",
        )
    display_names: list[str] = []
    for key, contract_column in contract_by_key.items():
        column = provided_by_key[key]
        if str(column.value_type) != str(contract_column.get("value_type")):
            raise StrategyConfigError(
                f"label column {key} value type must stay {contract_column.get('value_type')}",
                "AUTOMATIC_SCHEMA_CONTRACT_MISMATCH",
            )
        # 契约枚举（如分类模型类别表）必须原样保留：标注员门户按它渲染点选值
        contract_enum = list(contract_column.get("enum_values") or [])
        if contract_enum != list(column.enum_values or []):
            raise StrategyConfigError(
                f"label column {key} enum values must match the model output contract",
                "AUTOMATIC_SCHEMA_CONTRACT_MISMATCH",
            )
        name = str(column.display_name or "").strip()
        if not name:
            raise StrategyConfigError(
                f"label column {key} requires a display name",
                "AUTOMATIC_SCHEMA_CONTRACT_MISMATCH",
            )
        display_names.append(name)
    if len(set(display_names)) != len(display_names):
        raise StrategyConfigError(
            "label display names must be unique: they become the acceptance dataset column names",
            "AUTOMATIC_SCHEMA_CONTRACT_MISMATCH",
        )


def _validated_cluster_params(raw: object) -> dict[str, object] | None:
    """密度聚类（UMAP+HDBSCAN）可选参数覆盖校验（2026-12-04 用户拍板：固定
    参数对不同粒度的数据不合理）。仅接受五个已知键且在允许区间内——未知键
    （拼写错误）与越界值一律 CLUSTER_PARAMS_INVALID（fail-closed，避免静默
    忽略用户意图）。"""
    from app.services.weighted_clustering import CLUSTER_PARAM_SPECS, _cluster_param_value

    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise StrategyConfigError("cluster params must be an object", "CLUSTER_PARAMS_INVALID")
    unknown = [str(key) for key in raw if str(key) not in CLUSTER_PARAM_SPECS]
    if unknown:
        raise StrategyConfigError(
            f"unknown cluster params: {', '.join(unknown)}",
            "CLUSTER_PARAMS_INVALID",
        )
    cleaned: dict[str, object] = {}
    for key in CLUSTER_PARAM_SPECS:
        value = raw.get(key)
        if value in (None, ""):
            continue
        try:
            cleaned[key] = _cluster_param_value({key: value}, key)
        except ValueError as error:
            raise StrategyConfigError(
                f"cluster param {key} out of range or not a number",
                "CLUSTER_PARAMS_INVALID",
            ) from error
    return cleaned or None


def _validate_automatic_configuration(
    db: Session,
    task: GenericAnnotationTask | None,
    configuration: dict,
    schema_snapshot: dict,
    dataset_version: DatasetVersion | None = None,
) -> None:
    config = _config_from_snapshot(configuration)
    # Cluster discovery runs before the user defines label columns, so the
    # frozen snapshot may still carry the empty placeholder schema.
    schema = label_schema_contract_from_snapshot(schema_snapshot, allow_empty=config.cluster_discovery)
    version = dataset_version or (db.get(DatasetVersion, task.dataset_version_id) if task is not None else None)
    source_column_types = {
        str(column.name): str(column.dtype)
        for column in (version.schema_columns if version is not None else [])
    }
    validate_strategy_config(config, schema, source_column_types=source_column_types)
    if task is not None and config.cluster_discovery:
        # 2026-12-04 用户裁定「一次新建意图无论失败重试多少次只落一个任务」：
        # 尚未产生任何持久化决策（策略未应用、标注未发生）的簇发现任务允许
        # 原位更新发现参数（cluster_source/cluster_method）后重跑发现；
        # 一旦决策行已落库（簇 → 标签的映射已冻结），改发现会作废已有决策，
        # 仍然拒绝并要求新建任务。
        decisions_exist = db.query(AnnotationStrategyDecision.id).join(
            AnnotationStrategyArtifact,
            AnnotationStrategyDecision.strategy_artifact_id == AnnotationStrategyArtifact.id,
        ).filter(
            AnnotationStrategyArtifact.task_id == task.id,
        ).first() is not None
        if decisions_exist:
            raise StrategyConfigError("create a new automatic task to re-run cluster discovery", "CLUSTER_DISCOVERY_IMMUTABLE")
    if (
        task is not None
        and config.clustering
        and not config.cluster_discovery
        and config.strategy in {"cluster", "cluster_rule"}
    ):
        known = _cluster_discovery_ids(db, task)
        selected = {str(value) for value in config.selected_clusters or ()}
        if not known:
            raise StrategyConfigError("run a cluster discovery preview before saving mappings", "CLUSTER_DISCOVERY_REQUIRED")
        if not selected <= known:
            raise StrategyConfigError("selected cluster is not present in the discovery preview", "CLUSTER_SELECTION_INVALID")
        for rule in config.rules:
            rule_clusters = {str(value) for value in rule.get("cluster_ids") or ()}
            if not rule_clusters <= known:
                raise StrategyConfigError("rule cluster filter is not present in the discovery preview", "CLUSTER_SELECTION_INVALID")


@router.get("/api/projects/{project_id}/annotation-model-versions")
def list_annotation_model_versions(
    project_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _require_project(db, project_id, current_user)
    versions = db.query(ModelVersion).join(
        RegisteredModel, ModelVersion.registered_model_id == RegisteredModel.id,
    ).filter(
        RegisteredModel.project_id == project_id,
        or_(
            ModelVersion.lifecycle_state.is_(None),
            ModelVersion.lifecycle_state.notin_(("archived", "revoked")),
        ),
    ).order_by(RegisteredModel.name.asc(), ModelVersion.version_number.desc()).all()
    # 特征工程标记（2026-12-03 用户需求，与 /spot-weld/models 同语义）：智能体
    # 冠军工件随身携带定稿特征脚本——通用自动标注执行时同样按「模型+特征工程」
    # 一体重放（原始数据缺生成列也能用）。标记回查源工件 metadata，与消费路径
    # 同一事实源；前端据此在创建页标注「会自动做特征工程」。
    from app.models.artifact import Artifact
    from app.models.model_library import ModelLibrary

    library_ids = [v.source_model_library_id for v in versions if v.source_model_library_id]
    feature_map: dict = {}
    if library_ids:
        libraries = db.query(ModelLibrary).filter(ModelLibrary.id.in_(library_ids)).all()
        artifact_ids = [lib.model_artifact_id for lib in libraries if lib.model_artifact_id]
        artifacts = (
            db.query(Artifact).filter(Artifact.id.in_(artifact_ids)).all()
            if artifact_ids else []
        )
        artifact_by_id = {artifact.id: artifact for artifact in artifacts}
        for library in libraries:
            artifact = artifact_by_id.get(library.model_artifact_id)
            feature_map[library.id] = bool(
                artifact
                and str((artifact.metadata_ or {}).get("feature_script") or "").strip()
            )
    items = []
    for version in versions:
        # Registered models must stay visible in the picker so users can see
        # why a version cannot back an automatic task; execution itself still
        # requires an approved, enabled platform-joblib version with a usable
        # frozen output contract.
        reason = None
        if version.approval_status != "approved" or (version.lifecycle_state or "pending_review") != "enabled":
            reason = "MODEL_VERSION_NOT_ENABLED"
        elif version.source_kind != "platform_joblib":
            reason = "MODEL_SOURCE_UNSUPPORTED"
        try:
            view = _annotation_model_view(version)
        except StrategyConfigError:
            view = {
                "id": str(version.id),
                "registered_model_id": str(version.registered_model_id),
                "model_name": version.registered_model.name,
                "version_number": version.version_number,
                "algorithm": version.algorithm,
                "feature_schema": version.feature_schema or [],
                "output_contract": None,
            }
            if reason is None:
                reason = "MODEL_OUTPUT_CONTRACT_INVALID"
        items.append({
            **view,
            "selectable": reason is None,
            "ineligible_reason": reason,
            "feature_engineering": feature_map.get(version.source_model_library_id, False),
        })
    return {"items": items, "total": len(items)}


@router.get("/api/annotation-tasks")
def list_generic_annotation_tasks(
    project_id: uuid.UUID | None = Query(default=None), cursor: str | None = Query(default=None), limit: int = Query(default=50, ge=1, le=200), db: Session = Depends(get_db), current_user: User = Depends(get_current_user)
):
    if project_id is not None:
        # Project task lists surface every task in the project, so membership
        # must be verified before the wider query runs.
        require_project_access(db, project_id, current_user.id, "project.read")
    try:
        return list_annotation_tasks(db, project_id, current_user.id, cursor, limit)
    except ValueError as error:
        raise HTTPException(status_code=422, detail={"code": str(error)}) from error


def _assignment_view(assignment: AnnotationAssignment) -> dict[str, object]:
    return {
        "id": str(assignment.id),
        "task_id": str(assignment.task_id),
        "annotator_subject_id": str(assignment.annotator_subject_id),
        "sample_scope": assignment.sample_scope or {},
        "scope_hash": assignment.scope_hash,
        "state": assignment.state,
        "task_revision": assignment.task_revision,
        "due_at": assignment.due_at.isoformat() if assignment.due_at else None,
    }


@router.get("/api/annotation-tasks/{task_id}/assignments")
def list_generic_annotation_assignments(
    task_id: uuid.UUID,
    request: Request,
    cursor: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    task = db.query(GenericAnnotationTask).filter(
        GenericAnnotationTask.id == task_id,
        GenericAnnotationTask.owner_id == current_user.id,
        GenericAnnotationTask.archived_at.is_(None),
    ).one_or_none()
    if task is None:
        raise _contract_error(request, "TASK_NOT_FOUND", "The task was not found.", status_code=404)
    query = db.query(AnnotationAssignment).filter(
        AnnotationAssignment.task_id == task_id,
    )
    total = query.count()
    if cursor:
        try:
            marker_id = uuid.UUID(str(cursor))
        except (TypeError, ValueError, AttributeError) as error:
            raise _contract_error(request, "INVALID_CURSOR", "The cursor is invalid.", status_code=422) from error
        marker = query.filter(AnnotationAssignment.id == marker_id).one_or_none()
        if marker is None:
            raise _contract_error(request, "INVALID_CURSOR", "The cursor is invalid.", status_code=422)
        query = query.filter(AnnotationAssignment.id < marker.id)
    rows = query.order_by(AnnotationAssignment.id.desc()).limit(limit + 1).all()
    has_next = len(rows) > limit
    rows = rows[:limit]
    return {
        "items": [_assignment_view(row) for row in rows],
        "total": total,
        "next_cursor": str(rows[-1].id) if has_next and rows else None,
    }


@router.post("/api/annotation-tasks/{task_id}/assignments", status_code=status.HTTP_202_ACCEPTED)
def create_generic_annotation_assignments(
    task_id: uuid.UUID,
    data: AssignmentCreate,
    request: Request,
    x_request_id: str | None = Header(default=None, alias="X-Request-ID"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    task = db.query(GenericAnnotationTask).filter(
        GenericAnnotationTask.id == task_id,
        GenericAnnotationTask.owner_id == current_user.id,
        GenericAnnotationTask.archived_at.is_(None),
    ).one_or_none()
    if task is None:
        raise _contract_error(request, "TASK_NOT_FOUND", "The task was not found.", status_code=404)
    if not idempotency_key:
        raise _contract_error(request, "IDEMPOTENCY_KEY_REQUIRED", "Idempotency-Key is required.", status_code=400)
    if not x_request_id or str(getattr(request.state, "request_id", "")) != x_request_id:
        raise _contract_error(request, "REQUEST_ID_REQUIRED", "X-Request-ID is required.", status_code=400)
    try:
        assignments = create_assignments(
            db,
            task_id=task_id,
            annotator_ids=data.annotator_ids,
            sample_scope=data.sample_scope,
            due_at=data.due_at,
            actor=current_user.id,
            idempotency_key=idempotency_key,
        )
    except (ValueError, AssignmentError) as error:
        raise _contract_error(
            request,
            getattr(error, "code", "ASSIGNMENT_INVALID"),
            str(error),
            status_code=422,
        ) from error
    return {
        "assignment_ids": [str(item.id) for item in assignments],
        "items": [_assignment_view(item) for item in assignments],
        "sample_scope_hash": assignments[0].scope_hash if assignments else None,
        "task_revision": task.task_revision,
    }


@router.patch("/api/annotation-tasks/{task_id}/assignments/{assignment_id}")
def patch_generic_annotation_assignment(
    task_id: uuid.UUID,
    assignment_id: uuid.UUID,
    data: AssignmentPatchRequest,
    request: Request,
    x_request_id: str | None = Header(default=None, alias="X-Request-ID"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    _request_context(request, x_request_id, idempotency_key)
    assignment = db.query(AnnotationAssignment).join(
        GenericAnnotationTask,
        GenericAnnotationTask.id == AnnotationAssignment.task_id,
    ).filter(
        AnnotationAssignment.id == assignment_id,
        AnnotationAssignment.task_id == task_id,
        GenericAnnotationTask.owner_id == current_user.id,
        GenericAnnotationTask.archived_at.is_(None),
    ).one_or_none()
    if assignment is None:
        raise _contract_error(request, "ASSIGNMENT_NOT_FOUND", "The assignment was not found.", status_code=404)
    try:
        from app.services.annotation_concurrency import transition_assignment
        updated = transition_assignment(
            db,
            assignment.id,
            action=data.action,
            task_revision=data.task_revision,
            actor=current_user,
            idempotency_key=idempotency_key,
            request_id=getattr(request.state, "request_id", None),
        )
    except (ValueError, AssignmentError) as error:
        raise _contract_error(
            request,
            getattr(error, "code", "ASSIGNMENT_STATE_INVALID"),
            str(error),
            status_code=409,
        ) from error
    stored = getattr(updated, "_command_response_payload", None)
    return stored if isinstance(stored, dict) else _assignment_view(updated)


@router.delete("/api/annotation-tasks/{task_id}", status_code=204)
def delete_generic_annotation_task(
    task_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    task = db.query(GenericAnnotationTask).filter(
        GenericAnnotationTask.id == task_id,
        GenericAnnotationTask.owner_id == current_user.id,
        GenericAnnotationTask.archived_at.is_(None),
    ).one_or_none()
    if task is None:
        raise _contract_error(request, "TASK_NOT_FOUND", "The task was not found.", status_code=404)
    if task.status in {"executing", "awaiting_annotation", "in_progress", "awaiting_return"}:
        raise _contract_error(
            request,
            "TASK_ACTIVE",
            "Cancel the active task before deleting it.",
            status_code=409,
        )
    task.archived_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()


@router.post("/api/annotation-tasks/{task_id}/restore")
def restore_generic_annotation_task(
    task_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    task = db.query(GenericAnnotationTask).filter(
        GenericAnnotationTask.id == task_id,
        GenericAnnotationTask.owner_id == current_user.id,
        GenericAnnotationTask.archived_at.is_not(None),
    ).one_or_none()
    if task is None:
        raise _contract_error(request, "TASK_NOT_FOUND", "The task was not found.", status_code=404)
    task.archived_at = None
    db.commit()
    return serialize_annotation_task(task)


def _request_context(request: Request, x_request_id: str | None, idempotency_key: str | None):
    request_id = getattr(request.state, "request_id", None)
    if not x_request_id or request_id is None or str(request_id) != x_request_id:
        raise _contract_error(request, "REQUEST_ID_REQUIRED", "X-Request-ID is required")
    if not idempotency_key or len(idempotency_key) > 128:
        raise _contract_error(request, "IDEMPOTENCY_KEY_REQUIRED", "Idempotency-Key is required")
    return idempotency_key


def _validated_visible_columns(
    source_columns: list[DatasetSchemaColumn],
    requested_columns: list[str],
) -> list[str]:
    visible_columns = list(requested_columns)
    source_names = {str(column.name) for column in source_columns}
    if len(visible_columns) != len(set(visible_columns)) or any(
        column not in source_names for column in visible_columns
    ):
        raise ValueError("VISIBLE_COLUMN_INVALID")
    return visible_columns


def _validate_manual_source_label_columns(
    schema: LabelSchema,
    source_columns: list[DatasetSchemaColumn],
) -> None:
    source_by_name = {str(column.name): column for column in source_columns}
    for label_column in schema.columns:
        source_column = source_by_name.get(str(label_column.machine_key))
        if source_column is None:
            continue
        source_type = source_column_label_type(source_column.dtype)
        if source_type is None:
            raise ValueError("LABEL_SOURCE_COLUMN_TYPE_UNSUPPORTED")
        if source_type != str(label_column.value_type).lower():
            raise ValueError("LABEL_SOURCE_COLUMN_TYPE_MISMATCH")


def _snapshot_with_configuration(
    task: GenericAnnotationTask,
    data: GenericTaskConfigurationUpdate,
    previous: dict,
    configuration: dict,
    visible_columns: list[str],
    label_schema: dict | None = None,
    scope_entries: list[tuple[str, int]] | None = None,
) -> dict:
    if scope_entries is not None:
        # 标注范围=仅策略命中：新 revision 的范围描述符取自命中样本
        scope = scope_descriptor(*scope_digest(scope_entries))
    else:
        scope = dict(previous.get("scope") or {})
        if not scope:
            scope = scope_descriptor(*scope_digest(
                (str(sample_id), index)
                for index, sample_id in enumerate(previous.get("sample_ids") or [])
            ))
    snapshot = {
        "dataset_version": dict(previous.get("dataset_version") or {}),
        "scope": scope,
        "visible_columns": list(visible_columns),
        "label_schema": label_schema if label_schema is not None else dict(previous.get("label_schema") or task.label_snapshot or {}),
        "instructions": data.instructions,
        "completion_criteria": data.completion_criteria,
        "configuration": deepcopy(configuration),
        # Field explanations are captured at creation; a strategy update
        # rewrites the snapshot and must not drop them.
        "field_descriptions": dict(previous.get("field_descriptions") or {}),
    }
    canonical = json.dumps(snapshot, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    snapshot["config_hash"] = "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return snapshot


@router.post("/api/annotation-tasks", status_code=status.HTTP_201_CREATED)
def create_generic_annotation_task(
    data: GenericTaskCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    x_request_id: str | None = Header(default=None, alias="X-Request-ID"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    key = _request_context(request, x_request_id, idempotency_key)
    project_id = data.project_id
    require_project_access(db, project_id, current_user.id, "resource.create")
    existing = db.query(GenericAnnotationTask).filter(
        GenericAnnotationTask.idempotency_key == key,
        GenericAnnotationTask.owner_id == current_user.id,
    ).first()
    if existing is not None:
        return _serialize(db, existing)
    version = db.query(DatasetVersion).filter(
        DatasetVersion.id == data.dataset_version_id,
        DatasetVersion.project_id == project_id,
        DatasetVersion.status == "ready",
    ).one_or_none()
    if version is None:
        raise _contract_error(request, "DATASET_VERSION_NOT_FOUND", "The dataset version does not belong to this project.", status_code=404)
    source_columns = db.query(DatasetSchemaColumn).filter(
        DatasetSchemaColumn.dataset_version_id == version.id,
    ).order_by(DatasetSchemaColumn.position.asc()).all()
    try:
        visible_columns = _validated_visible_columns(source_columns, data.visible_columns)
    except ValueError as error:
        raise _contract_error(
            request,
            str(error),
            "Visible columns must be unique source dataset columns.",
            status_code=422,
        ) from error
    schema: LabelSchema
    configuration = deepcopy(data.configuration)
    if data.mode == "automatic":
        try:
            # 无模型自动任务（2026-12-07 用户需求）：仅「聚类簇发现+原始数据列」
            # 可不带模型——模型完全不参与，标签由用户在簇发现后定义；其余路径
            # （模型原始输出/模型特征空间聚类）模型必选。
            cluster_only = bool(configuration.get("clustering")) and str(
                configuration.get("cluster_source") or "raw"
            ) == "raw"
            model_version: ModelVersion | None = None
            contract_columns: list[dict[str, object]] = []
            output_contract: dict[str, object] = {}
            if data.model_version_id is None:
                if not cluster_only:
                    raise StrategyConfigError(
                        "automatic tasks without a model require cluster discovery with raw source columns",
                        "MODEL_VERSION_REQUIRED",
                    )
            else:
                model_version = _annotation_model_version(db, project_id, data.model_version_id)
                # Automatic annotation runs the model on the selected dataset, so
                # the dataset schema must cover the frozen model input contract
                # (fail fast here instead of an opaque preview failure).
                source_column_names = {column.name for column in source_columns}
                missing_inputs = [
                    name for name in _model_input_columns(model_version)
                    if name not in source_column_names
                ]
                if missing_inputs:
                    # S2 特征工程重放（2026-12-01 流程实测缺口）：智能体冠军的输入
                    # 是特征工程后的表，标注数据集往往是原始数据（缺 S2 生成列）。
                    # 模型随身携带定稿特征脚本（conversion_metadata.feature_script，
                    # 注册时随冠军工件透传）时可对原始数据同沙箱重放补齐——执行期
                    # annotation_feature_frame 已按「行数一致+特征列齐全」验收，此处
                    # 不再硬拦（否则智能体冠军只能标注特征表自身，原始数据不可标注）。
                    # 无脚本仍快速失败，行为不变。
                    conversion_meta = getattr(model_version, "conversion_metadata", None)
                    replayable = isinstance(conversion_meta, dict) and bool(
                        str(conversion_meta.get("feature_script") or "").strip()
                    )
                    if not replayable:
                        listed = ", ".join(missing_inputs[:10]) + (" ..." if len(missing_inputs) > 10 else "")
                        raise StrategyConfigError(
                            f"the dataset version is missing {len(missing_inputs)} model input columns: {listed}",
                            "MODEL_INPUT_MISSING",
                        )
                contract_columns = _output_contract_columns(model_version)
                output_contract = _model_output_contract(model_version, contract_columns)
            if data.label_schema_id is not None:
                # Spec 7.1 step 5: weak-supervision (clustering) tasks may pin
                # user-specified label columns. Non-clustering (model raw output)
                # tasks may also bind a user schema since 2026-12-04: the model
                # output contract stays authoritative — machine keys and value
                # types must match the contract exactly, only display_name (the
                # physical acceptance column name) may be renamed.
                schema = db.get(LabelSchema, data.label_schema_id)
                if schema is None or schema.project_id != project_id:
                    raise StrategyConfigError(
                        "the label schema does not belong to this project",
                        "LABEL_SCHEMA_NOT_FOUND",
                    )
                if not configuration.get("clustering"):
                    _validate_output_contract_label_schema(db, schema, contract_columns)
            elif configuration.get("clustering"):
                if not configuration.get("cluster_discovery"):
                    raise StrategyConfigError(
                        "weak-supervision tasks require a user-specified label schema",
                        "WEAK_SUPERVISION_SCHEMA_REQUIRED",
                    )
                # Labels are defined after clustering: the discovery task is
                # created with an empty placeholder schema that the strategy
                # configuration step replaces with the user-specified one.
                schema = create_label_schema(
                    db,
                    project_id=project_id,
                    name=f"{data.name.strip() or 'cluster-discovery'}-pending-labels",
                    columns=[],
                    commit=False,
                )
            else:
                schema = create_label_schema(
                    db,
                    project_id=project_id,
                    name=_automatic_schema_name(model_version),
                    columns=contract_columns,
                    commit=False,
                )
            # 无模型任务不合并模型键：快照无 model_version_id/model_output_contract，
            # 预览 worker 按纯原始数据列聚类（model_package=None → raw 分支）
            if model_version is not None:
                configuration = _automatic_configuration(configuration, model_version, output_contract)
            # 密度聚类可选参数覆盖：清洗校验后回写（快照携带归一化值，配置哈希
            # 随参数变化——改参数=新 revision 语义自然成立）
            cluster_params_clean = _validated_cluster_params(configuration.get("cluster_params"))
            if cluster_params_clean is not None:
                configuration["cluster_params"] = cluster_params_clean
            else:
                configuration.pop("cluster_params", None)
            _validate_automatic_configuration(
                db,
                None,
                configuration,
                {"columns": contract_columns},
                version,
            )
        except StrategyConfigError as error:
            raise _contract_error(request, error.code, str(error), status_code=422) from error
    else:
        if data.label_schema_id is None:
            raise _contract_error(request, "LABEL_SCHEMA_REQUIRED", "A manual task requires a label schema.", status_code=422)
        schema = db.get(LabelSchema, data.label_schema_id)
        if schema is None or schema.project_id != project_id:
            raise _contract_error(
                request,
                "LABEL_SCHEMA_NOT_FOUND",
                "The label schema does not belong to this project.",
                status_code=404,
            )
        try:
            _validate_manual_source_label_columns(schema, source_columns)
        except ValueError as error:
            raise _contract_error(
                request,
                str(error),
                "A source-backed label column must preserve its source data type.",
                status_code=422,
            ) from error
    requested_ids = (
        {str(sample_id) for sample_id in data.sample_scope.get("sample_ids", []) if str(sample_id)}
        if data.sample_scope.get("kind") == "ids" else None
    )
    samples_query = db.query(DatasetSample).filter(DatasetSample.dataset_version_id == version.id)
    if requested_ids is not None:
        samples_query = samples_query.filter(DatasetSample.sample_id.in_(requested_ids))
    matched_ids: set[str] = set()
    try:
        scope_count, scope_hash = scope_digest(_selected_scope_entries(
            samples_query,
            data.sample_scope,
            matched_ids,
        ))
    except ValueError as error:
        raise _contract_error(request, str(error), "The sample scope filter is invalid.", status_code=422) from error
    if requested_ids is not None and matched_ids != requested_ids:
        raise _contract_error(request, "SAMPLE_SCOPE_INVALID", "The sample scope contains unknown sample ids.", status_code=422)
    schema_snapshot = label_schema_snapshot(schema)
    if data.mode == "automatic":
        try:
            _validate_automatic_configuration(db, None, configuration, schema_snapshot, version)
        except StrategyConfigError as error:
            raise _contract_error(
                request,
                error.code,
                str(error),
                status_code=422,
            ) from error
    task_snapshot = {
        "dataset_version": {
            "id": str(version.id),
            "version": version.version,
            "content_hash": version.content_hash,
            "schema_hash": version.schema_hash,
            "columns": [
                {"name": column.name, "dtype": column.dtype, "nullable": column.nullable, "position": column.position}
                for column in source_columns
            ],
        },
        "scope": scope_descriptor(scope_count, scope_hash),
        "visible_columns": visible_columns,
        "label_schema": schema_snapshot,
        "instructions": data.instructions,
        "completion_criteria": data.completion_criteria,
        "configuration": configuration,
        "field_descriptions": data.field_descriptions,
    }
    canonical = json.dumps(task_snapshot, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    task_snapshot["config_hash"] = "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    task = GenericAnnotationTask(
        project_id=project_id,
        dataset_version_id=data.dataset_version_id,
        label_schema_id=schema.id,
        owner_id=current_user.id,
        name=_unique_task_name(db, project_id, data.name.strip()),
        completion_criteria=data.completion_criteria,
        due_at=data.due_at,
        mode=data.mode,
        status="draft",
        sample_scope=data.sample_scope,
        label_snapshot=schema_snapshot,
        task_snapshot=task_snapshot,
        idempotency_key=key,
    )
    db.add(task)
    try:
        db.flush()
        persisted_count = persist_scope_entries(
            db,
            task.id,
            task.task_revision,
            _selected_scope_entries(samples_query, data.sample_scope),
        )
        if persisted_count != scope_count:
            raise RuntimeError("SAMPLE_SCOPE_PERSISTENCE_MISMATCH")
        bind_label_schema_to_task(db, task_id=task.id, schema=schema)
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.query(GenericAnnotationTask).filter(
            GenericAnnotationTask.idempotency_key == key,
            GenericAnnotationTask.owner_id == current_user.id,
        ).first()
        if existing is None:
            raise
        return _serialize(db, existing)
    db.refresh(task)
    return _serialize(db, task)


@router.put("/api/annotation-tasks/{task_id}/configuration")
def update_generic_annotation_task_configuration(
    task_id: uuid.UUID,
    data: GenericTaskConfigurationUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    task = db.query(GenericAnnotationTask).filter(
        GenericAnnotationTask.id == task_id,
        GenericAnnotationTask.owner_id == current_user.id,
    ).one_or_none()
    if task is None:
        raise _contract_error(request, "TASK_NOT_FOUND", "The task was not found.", status_code=404)
    if task.task_revision != data.task_revision:
        raise _contract_error(request, "TASK_REVISION_CONFLICT", "The task revision has changed.", status_code=409)
    if task.status not in {"draft", "failed", "needs_review"}:
        raise _contract_error(request, "TASK_STATE_INVALID", "The task configuration cannot be changed in its current state.", status_code=409)
    source_columns = db.query(DatasetSchemaColumn).filter(
        DatasetSchemaColumn.dataset_version_id == task.dataset_version_id,
    ).order_by(DatasetSchemaColumn.position.asc()).all()
    try:
        visible_columns = _validated_visible_columns(source_columns, data.visible_columns)
    except ValueError as error:
        raise _contract_error(
            request,
            str(error),
            "Visible columns must be unique source dataset columns.",
            status_code=422,
        ) from error
    previous = current_annotation_task_snapshot(db, task)
    configuration = deepcopy(data.configuration)
    # 标注范围=仅策略命中（仅自动任务）：先按初始冻结范围算出命中样本，新
    # revision 的范围行只写这些样本（预览/执行/指派随之只覆盖命中样本）；
    # 命中为空直接拒绝，任务不能没有任何样本。
    narrowed_scope_entries: list[tuple[str, int]] | None = None
    # Labels defined after clustering replace the discovery placeholder
    # schema; the frozen snapshot and config hash follow the new binding.
    effective_schema_snapshot = dict(previous.get("label_schema") or task.label_snapshot or {})
    replacement_schema: LabelSchema | None = None
    if "label_schema_id" in data.model_fields_set and data.label_schema_id is not None:
        if task.mode != "automatic":
            raise _contract_error(
                request,
                "LABEL_SCHEMA_IMMUTABLE",
                "Only automatic clustering tasks may replace their label schema.",
                status_code=422,
            )
        replacement_schema = db.get(LabelSchema, data.label_schema_id)
        if replacement_schema is None or replacement_schema.project_id != task.project_id:
            raise _contract_error(
                request,
                "LABEL_SCHEMA_NOT_FOUND",
                "The label schema does not belong to this project.",
                status_code=404,
            )
        column_count = db.query(LabelColumn).filter(LabelColumn.schema_id == replacement_schema.id).count()
        if not column_count:
            raise _contract_error(
                request,
                "LABEL_SCHEMA_REQUIRED",
                "The replacement label schema has no label columns.",
                status_code=422,
            )
        effective_schema_snapshot = label_schema_snapshot(replacement_schema)
    if task.mode == "automatic":
        frozen = dict(previous.get("configuration") or {})
        protected = {key: frozen.get(key) for key in ("model_version_id", "model_artifact_id", "model_output_contract")}
        for key, value in protected.items():
            if key in configuration and configuration[key] != value:
                raise _contract_error(request, "MODEL_VERSION_IMMUTABLE", "The automatic task model version is frozen.", status_code=422)
        configuration = {**configuration, **protected}
        if replacement_schema is not None and not configuration.get("clustering"):
            # 非聚类（模型原始输出）任务经 PUT 换绑 schema 时同样只允许改名：
            # machine_key/值类型必须与冻结的模型输出契约逐列一致。
            frozen_contract_columns = list(
                ((protected.get("model_output_contract") or {}).get("columns")) or []
            )
            try:
                _validate_output_contract_label_schema(db, replacement_schema, frozen_contract_columns)
            except StrategyConfigError as error:
                raise _contract_error(request, error.code, str(error), status_code=422) from error
        try:
            if configuration.get("cluster_params") is not None:
                cluster_params_clean = _validated_cluster_params(configuration.get("cluster_params"))
                if cluster_params_clean is not None:
                    configuration["cluster_params"] = cluster_params_clean
                else:
                    configuration.pop("cluster_params", None)
            _validate_automatic_configuration(
                db,
                task,
                configuration,
                effective_schema_snapshot,
            )
        except StrategyConfigError as error:
            raise _contract_error(request, error.code, str(error), status_code=422) from error
        if configuration.get("annotation_scope") == "strategy_hits":
            try:
                narrowed_scope_entries = strategy_matched_scope_entries(
                    db,
                    task,
                    configuration,
                    snapshot=previous,
                )
            except StrategyConfigError as error:
                raise _contract_error(request, error.code, str(error), status_code=422) from error
            if not narrowed_scope_entries:
                raise _contract_error(
                    request,
                    "ANNOTATION_SCOPE_EMPTY",
                    "The annotation strategy matched no sample in the frozen scope.",
                    status_code=422,
                )
    # 新 revision 的冻结范围：仅策略命中=命中样本；全量/手动=始终取初始
    # revision（0）的范围——上一 revision 可能已被收窄，不能作为全量来源。
    if narrowed_scope_entries is not None:
        revision_scope_entries = narrowed_scope_entries
    else:
        revision_scope_entries = [
            (str(sample_id), int(row_index))
            for batch in iter_scope_batches(db, task, task_revision=0, snapshot=previous)
            for sample_id, row_index in batch
        ]
    snapshot = _snapshot_with_configuration(
        task,
        data,
        previous,
        configuration,
        visible_columns,
        label_schema=effective_schema_snapshot,
        scope_entries=revision_scope_entries,
    )
    if data.name is not None:
        task.name = _unique_task_name(db, task.project_id, data.name.strip(), exclude_task_id=task.id)
    if replacement_schema is not None:
        task.label_schema_id = replacement_schema.id
        task.label_snapshot = effective_schema_snapshot
        # ORM events treat annotation label history as immutable, but the
        # discovery placeholder swap happens before any annotation exists
        # (the task is still draft/needs_review); update the binding at the
        # Core level so the immutability guard is not triggered.
        db.execute(
            update(AnnotationTaskLabel)
            .where(AnnotationTaskLabel.task_id == task.id)
            .values(schema_id=replacement_schema.id, schema_snapshot=effective_schema_snapshot)
        )
    task.completion_criteria = data.completion_criteria
    task.due_at = data.due_at
    task.task_revision += 1
    if task.status != "draft":
        task.status = "draft"
    db.add(AnnotationTaskRevisionSnapshot(task_id=task.id, task_revision=task.task_revision, snapshot=snapshot))
    persist_scope_entries(db, task.id, task.task_revision, revision_scope_entries)
    db.add(AuditEvent(
        project_id=task.project_id,
        actor_id=current_user.id,
        actor_username=current_user.username,
        action="annotation_task.configuration_updated",
        resource_type="annotation_task",
        resource_id=str(task.id),
        result="success",
        request_id=uuid.uuid4(),
        changes={"from_revision": data.task_revision, "to_revision": task.task_revision, "config_hash": snapshot["config_hash"]},
    ))
    db.commit()
    db.refresh(task)
    payload = _serialize(db, task)
    payload["task_snapshot"] = snapshot
    return payload


@router.post("/api/projects/{project_id}/spot-weld/runs", status_code=status.HTTP_410_GONE)
def reject_legacy_spot_weld_write(
    project_id: uuid.UUID,
    request: Request,
    data: dict | None = None,
    current_user: User = Depends(get_current_user),
    x_request_id: str | None = Header(default=None, alias="X-Request-ID"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    """Close the industry-specific write path during generic migration."""
    _request_context(request, x_request_id, idempotency_key)
    request_id = str(getattr(request.state, "request_id", "")) or None
    raise HTTPException(
        status_code=status.HTTP_410_GONE,
        detail={
            "request_id": request_id,
            "code": "GENERIC_API_REQUIRED",
            "message": "Use /api/annotation-tasks or /api/automl-tasks.",
            "details": {},
            "legacy_route": f"/api/projects/{project_id}/spot-weld/runs",
        },
    )


@router.post("/api/annotation-tasks/{legacy_run_id}/migrate", status_code=status.HTTP_201_CREATED)
def migrate_legacy_task(
    legacy_run_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    x_request_id: str | None = Header(default=None, alias="X-Request-ID"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    _request_context(request, x_request_id, idempotency_key)
    from app.models.spot_weld_quality import SpotWeldQualityRun
    run = db.query(SpotWeldQualityRun).filter(SpotWeldQualityRun.id == legacy_run_id).first()
    if run is None:
        raise HTTPException(status_code=404, detail={"code": "LEGACY_QUALITY_RUN_NOT_FOUND", "message": "Legacy run not found"})
    if run.created_by_id != current_user.id or run.project_id is None:
        raise HTTPException(status_code=404, detail={"code": "LEGACY_QUALITY_RUN_NOT_FOUND", "message": "Legacy run not found"})
    _require_project(db, run.project_id, current_user)
    task = migrate_legacy_quality_run(db, legacy_run_id)
    return _serialize(db, task)
