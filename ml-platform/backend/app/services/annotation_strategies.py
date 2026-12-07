"""Generic automatic annotation strategy evaluation."""

from __future__ import annotations

from copy import deepcopy
from contextlib import nullcontext
from dataclasses import asdict
from dataclasses import dataclass, field
import hashlib
import logging
from itertools import islice
import json
import math
from typing import Callable, Iterable, Mapping, Sequence
import uuid

import joblib
import numpy as np
import pandas as pd

from app.models.artifact import Artifact
from app.models.data_version import DatasetSample
from app.models.labeling import AnnotationStrategyArtifact, AnnotationStrategyDecision
from app.services.label_schema import LabelColumnContract, LabelSchemaContract, validate_label_value
from app.services.rule_dsl import RuleEvaluationError, evaluate_rule
from app.services.weighted_clustering import (
    CLUSTER_METHODS,
    FeatureMap,
    InputContract,
    _persist_cluster_model_bundle,
    aggregate_model_importance,
    build_weighted_clusters,
    build_weighted_clusters_streaming,
)

logger = logging.getLogger(__name__)


def _replay_feature_frame(package: Mapping[str, object], frame: pd.DataFrame) -> pd.DataFrame:
    """流式聚类批次的特征重放（与 _replay_feature_rows 同口径，输入输出都是
    DataFrame）：原始数据缺 S2 生成列时按随冠军工件的特征脚本同沙箱重放补齐。
    重放产物必须行数一致且特征列齐全，否则原样返回 frame（保留真实报错）。"""
    contract = package.get("input_contract") or {}
    if not isinstance(contract, Mapping):
        return frame
    feature_columns = contract.get("feature_columns") or contract.get("input_columns")
    if not isinstance(feature_columns, (list, tuple)) or not feature_columns or frame.empty:
        return frame
    missing = [column for column in feature_columns if column not in frame.columns]
    script = str(package.get("feature_script") or "").strip()
    if not missing or not script:
        return frame
    from app.services.agent.sandbox import run_sandbox

    replay = run_sandbox(script, frame.copy(), timeout_seconds=300)
    if (
        replay.ok
        and isinstance(replay.output, pd.DataFrame)
        and len(replay.output) == len(frame)
        and all(column in replay.output.columns for column in feature_columns)
    ):
        try:
            out = replay.output.loc[:, list(feature_columns)].apply(pd.to_numeric, errors="raise")
            out.index = frame.index
            return out
        except (KeyError, TypeError, ValueError):
            logger.warning("cluster feature replay output not numeric-capable", exc_info=True)
    else:
        logger.warning(
            "cluster feature replay failed: ok=%s rows_match=%s",
            replay.ok,
            isinstance(replay.output, pd.DataFrame) and len(replay.output) == len(frame),
        )
    return frame


def _replay_feature_rows(package: Mapping[str, object], rows: Mapping[str, Mapping[str, object]]) -> Mapping[str, Mapping[str, object]]:
    """弱监督聚类路径的特征重放（2026-12-02 用户实测 CLUSTER_FEATURE_MISSING）：
    聚类在模型特征空间中进行——原始数据缺 S2 生成列时按随冠军工件的特征脚本
    同沙箱重放补齐（与模型输出路径 _model_outputs_from_package 同口径）。
    重放产物必须行数一致且特征列齐全且可数值化，否则原样返回 rows（保留真实
    报错，不吞异常伪装成功）。"""
    if not rows:
        return rows
    contract = package.get("input_contract") or {}
    feature_columns = (
        contract.get("feature_columns") or contract.get("input_columns")
        if isinstance(contract, Mapping) else None
    )
    first = next(iter(rows.values())) or {}
    if not isinstance(feature_columns, (list, tuple)) or not feature_columns:
        return rows
    if not any(column not in first for column in feature_columns):
        # 数据已是特征表（无缺列）：原对象透传，不做帧往返
        return rows
    if not str(package.get("feature_script") or "").strip():
        # 缺列但无特征脚本（历史注册版本/平台引擎模型）：原样透传，保留真实缺列报错
        return rows
    replayed = _replay_feature_frame(package, pd.DataFrame.from_dict(rows, orient="index"))
    if isinstance(replayed, pd.DataFrame):
        return replayed.to_dict(orient="index")
    return rows


class StrategyConfigError(ValueError):
    def __init__(self, message: str, code: str = "STRATEGY_CONFIG_INVALID"):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class AutomaticAnnotationConfig:
    clustering: bool = False
    strategy: str | None = None
    cluster_labels: Mapping[str, Mapping[str, object]] = field(default_factory=dict)
    rules: Sequence[Mapping[str, object]] = field(default_factory=tuple)
    other_values: Mapping[str, object] = field(default_factory=dict)
    selected_clusters: Sequence[str] | None = None
    cluster_discovery: bool = False
    cluster_method: str = "weighted_kmeans"
    # all = 全部样本进入标注任务（未命中的用兜底值或转人工）；strategy_hits = 只有
    # 策略命中的样本进入标注任务（配置保存时任务范围即收窄到命中样本）
    annotation_scope: str = "all"


@dataclass(frozen=True)
class AnnotationDecision:
    values: dict[str, object]
    provenance: dict[str, dict[str, object]]
    status: str = "ready"
    model_output: dict[str, object] = field(default_factory=dict)
    cluster_id: int | None = None
    matched_rule_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class PreviewStrategyResult:
    decisions: dict[str, AnnotationDecision]
    artifact: AnnotationStrategyArtifact


_RULE_OPERATORS = {"eq", "==", "neq", "!=", "ne", "gt", ">", "gte", ">=", "lt", "<", "lte", "<=", "in", "not_in", "is_null", "not_null"}
_NUMERIC_RULE_OPERATORS = {"gt", ">", "gte", ">=", "lt", "<", "lte", "<="}


def _rule_source_value_type(dtype: object) -> str:
    normalized = str(dtype or "").strip().lower()
    if "int" in normalized or "uint" in normalized:
        return "int"
    if any(token in normalized for token in ("float", "double", "decimal", "number")):
        return "float"
    if normalized in {"bool", "boolean"}:
        return "boolean"
    return "string"


def _validate_rule_expected_value(operator: str, expected: object, value_type: str) -> None:
    if operator in {"is_null", "not_null"}:
        if expected not in (None, True):
            raise StrategyConfigError("null operators require a null marker", "RULE_VALUE_TYPE_INVALID")
        return
    if operator in _NUMERIC_RULE_OPERATORS and value_type not in {"int", "float"}:
        raise StrategyConfigError("numeric comparison requires a numeric source column", "RULE_VALUE_TYPE_INVALID")
    values = expected if operator in {"in", "not_in"} else [expected]
    if operator in {"in", "not_in"} and (not isinstance(values, (list, tuple, set, frozenset)) or not values):
        raise StrategyConfigError("membership comparison requires a non-empty list", "RULE_VALUE_TYPE_INVALID")
    for value in values:
        if value_type == "string":
            if not isinstance(value, str):
                raise StrategyConfigError("string source column requires a string rule value", "RULE_VALUE_TYPE_INVALID")
        elif value_type == "boolean":
            if not isinstance(value, bool):
                raise StrategyConfigError("boolean source column requires a boolean rule value", "RULE_VALUE_TYPE_INVALID")
        elif value_type == "int":
            if isinstance(value, bool) or not isinstance(value, int):
                raise StrategyConfigError("integer source column requires an integer rule value", "RULE_VALUE_TYPE_INVALID")
        elif value_type == "float":
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                raise StrategyConfigError("numeric source column requires a finite numeric rule value", "RULE_VALUE_TYPE_INVALID")


def _validate_rule_expression(expression: Mapping[str, object], source_column_types: Mapping[str, object] | None) -> None:
    if not isinstance(expression, Mapping) or not expression:
        raise StrategyConfigError("rule condition must be an object", "RULE_INVALID")
    grouped = [key for key in ("all", "any", "not") if key in expression]
    if grouped:
        if len(expression) != 1:
            raise StrategyConfigError("rule group cannot mix with field conditions", "RULE_INVALID")
        key = grouped[0]
        nested = expression[key]
        if key == "not":
            if not isinstance(nested, Mapping):
                raise StrategyConfigError("not requires one rule condition", "RULE_INVALID")
            _validate_rule_expression(nested, source_column_types)
            return
        if not isinstance(nested, (list, tuple)) or not nested:
            raise StrategyConfigError(f"{key} requires a non-empty condition list", "RULE_INVALID")
        for item in nested:
            if not isinstance(item, Mapping):
                raise StrategyConfigError("rule condition must be an object", "RULE_INVALID")
            _validate_rule_expression(item, source_column_types)
        return
    for column, raw_condition in expression.items():
        if not isinstance(column, str) or not column:
            raise StrategyConfigError("rule source column is invalid", "RULE_INVALID")
        if source_column_types is not None and column not in source_column_types:
            raise StrategyConfigError("rule source column is not present in the frozen dataset version", "RULE_SOURCE_COLUMN_UNKNOWN")
        condition = raw_condition if isinstance(raw_condition, Mapping) else {"eq": raw_condition}
        if not condition:
            raise StrategyConfigError("rule condition is empty", "RULE_INVALID")
        value_type = _rule_source_value_type(source_column_types[column]) if source_column_types is not None else None
        for operator, expected in condition.items():
            if str(operator) not in _RULE_OPERATORS:
                raise StrategyConfigError("rule operator is unsupported", "RULE_OPERATOR_INVALID")
            if value_type is not None:
                _validate_rule_expected_value(str(operator), expected, value_type)


def validate_strategy_config(
    config: AutomaticAnnotationConfig,
    schema: LabelSchemaContract,
    *,
    source_column_types: Mapping[str, object] | None = None,
) -> None:
    if not config.clustering:
        if config.annotation_scope not in {"all", "strategy_hits"}:
            raise StrategyConfigError("annotation scope must be all or strategy_hits", "ANNOTATION_SCOPE_INVALID")
        if config.cluster_discovery:
            raise StrategyConfigError("cluster discovery requires clustering", "STRATEGY_CONFIG_INVALID")
        if config.strategy not in (None, "model"):
            raise StrategyConfigError("strategy is ignored when clustering is disabled")
        if config.annotation_scope == "strategy_hits":
            # 模型原始输出路径没有「策略命中」概念：每个样本都得到模型标签
            raise StrategyConfigError("strategy hits scope requires a clustering strategy", "ANNOTATION_SCOPE_INVALID")
        return
    if config.cluster_discovery:
        if config.annotation_scope not in {"all", "strategy_hits"}:
            raise StrategyConfigError("annotation scope must be all or strategy_hits", "ANNOTATION_SCOPE_INVALID")
        if config.strategy is not None or config.cluster_labels or config.rules or config.other_values or config.selected_clusters is not None:
            raise StrategyConfigError("cluster discovery must run before strategy configuration", "CLUSTER_DISCOVERY_CONFIG_INVALID")
        if config.annotation_scope == "strategy_hits":
            raise StrategyConfigError("annotation scope applies to the strategy configuration, not cluster discovery", "ANNOTATION_SCOPE_INVALID")
        if config.cluster_method not in CLUSTER_METHODS:
            raise StrategyConfigError("cluster method must be weighted_kmeans or umap_hdbscan", "CLUSTER_METHOD_INVALID")
        return
    if config.annotation_scope not in {"all", "strategy_hits"}:
        raise StrategyConfigError("annotation scope must be all or strategy_hits", "ANNOTATION_SCOPE_INVALID")
    if config.cluster_method not in CLUSTER_METHODS:
        raise StrategyConfigError("cluster method must be weighted_kmeans or umap_hdbscan", "CLUSTER_METHOD_INVALID")
    if config.strategy not in {"cluster", "rule", "cluster_rule"}:
        raise StrategyConfigError("exactly one clustering strategy is required", "STRATEGY_EXCLUSIVE")
    if not isinstance(config.cluster_labels, Mapping):
        raise StrategyConfigError("cluster labels must be an object", "STRATEGY_CONFIG_INVALID")
    other_values = config.other_values or {}
    if not isinstance(other_values, Mapping):
        raise StrategyConfigError("other fallback must be an object", "CLUSTER_FALLBACK_REQUIRED")
    if not isinstance(config.rules, (list, tuple)):
        raise StrategyConfigError("rules must be a list", "RULE_INVALID")
    if config.selected_clusters is not None and (not isinstance(config.selected_clusters, (list, tuple)) or any(isinstance(value, bool) or not isinstance(value, (str, int)) for value in config.selected_clusters)):
        raise StrategyConfigError("selected clusters must be a list of cluster identifiers")
    for key, value in other_values.items():
        if key not in schema.by_key:
            raise StrategyConfigError("unknown fallback label column", "LABEL_COLUMN_UNKNOWN")
        try:
            validate_label_value(schema.by_key[key], value)
        except ValueError as error:
            raise StrategyConfigError(str(error), "LABEL_VALUE_INVALID") from error
    if config.strategy in {"cluster", "cluster_rule"}:
        selected = {str(value) for value in config.selected_clusters or ()}
        if not selected:
            raise StrategyConfigError("at least one cluster must be selected", "CLUSTER_SELECTION_REQUIRED")
        for cluster_id, cluster_values in config.cluster_labels.items():
            if not isinstance(cluster_values, Mapping):
                raise StrategyConfigError("cluster label mapping must be an object", "CLUSTER_MAPPING_REQUIRED")
            _validate_values(cluster_values, schema)
            if str(cluster_id) in selected:
                missing_cluster_values = [key for key in schema.by_key if key not in cluster_values]
                if missing_cluster_values:
                    raise StrategyConfigError("selected cluster requires every label value", "CLUSTER_MAPPING_REQUIRED")
    if config.strategy in {"rule", "cluster_rule"}:
        for rule in config.rules:
            if not isinstance(rule, Mapping):
                raise StrategyConfigError("invalid rule definition", "RULE_INVALID")
            if type(rule.get("priority", 0)) is not int:
                raise StrategyConfigError("rule priority must be an integer", "RULE_INVALID")
            if rule.get("cluster_ids") is not None and (not isinstance(rule["cluster_ids"], (list, tuple)) or any(isinstance(value, bool) or not isinstance(value, (str, int)) for value in rule["cluster_ids"])):
                raise StrategyConfigError("rule cluster filter must be a list", "RULE_INVALID")
            if not rule.get("id") or not isinstance(rule.get("when"), Mapping) or not isinstance(rule.get("values"), Mapping):
                raise StrategyConfigError("invalid rule definition", "RULE_INVALID")
            _validate_rule_expression(rule["when"], source_column_types)
            _validate_values(rule["values"], schema)


def _validate_values(values: Mapping[str, object], schema: LabelSchemaContract) -> None:
    if not isinstance(values, Mapping):
        raise StrategyConfigError("label values must be an object", "LABEL_VALUE_INVALID")
    for key, value in values.items():
        if key not in schema.by_key:
            raise StrategyConfigError("unknown label column", "LABEL_COLUMN_UNKNOWN")
        try:
            validate_label_value(schema.by_key[key], value)
        except ValueError as error:
            raise StrategyConfigError(str(error), "LABEL_VALUE_INVALID") from error


def _matching_rules(config: AutomaticAnnotationConfig, row: Mapping[str, object]) -> tuple[list[Mapping[str, object]], list[str]]:
    matches: list[Mapping[str, object]] = []
    ids: list[str] = []
    for rule in config.rules:
        try:
            matched = evaluate_rule(rule["when"], row)
        except RuleEvaluationError as error:
            raise StrategyConfigError(str(error), "RULE_INVALID") from error
        if matched:
            matches.append(rule)
            ids.append(str(rule["id"]))
    return matches, ids


def strategy_matched_scope_entries(
    db,
    task,
    configuration: Mapping[str, object],
    *,
    snapshot: Mapping[str, object],
) -> list[tuple[str, int]]:
    """按初始冻结范围顺序返回「自动标注策略」命中的样本 (sample_id, row_index)。

    标注范围=仅策略命中（annotation_scope="strategy_hits"）时，配置保存即把
    任务新 revision 的冻结范围收窄到这些样本，预览/执行/指派随之只覆盖命中
    样本。命中语义与 apply_annotation_strategy 的打标来源一致：簇与簇加规则
    策略=样本属于选中簇（直接复用发现阶段持久化的逐样本簇分配，零推理）；
    规则策略=任一规则在冻结源数据上匹配。空命中由调用方拒绝（任务不能为空）。
    始终基于初始 revision 的范围求值，重复保存或切换选中簇/范围都稳定。
    """
    from app.services.annotation_scope import iter_scope_batches

    config = _config_from_snapshot(configuration)
    entries = [
        (str(sample_id), int(row_index))
        for batch in iter_scope_batches(db, task, task_revision=0, snapshot=snapshot)
        for sample_id, row_index in batch
    ]
    hit: set[str] = set()
    cluster_hit: set[str] = set()
    if config.strategy in {"cluster", "cluster_rule"}:
        frozen = _frozen_discovery_artifact(db, task.id)
        if frozen is None:
            raise StrategyConfigError("run a cluster discovery preview before saving mappings", "CLUSTER_DISCOVERY_REQUIRED")
        discovery_payload, discovery_artifact = frozen
        # 逐样本簇分配来自发现阶段持久化的决策；密度聚类噪声（cluster_id 为空）
        # 不属于任何簇 → 不命中。与 _frozen_cluster_ids 不同，这里不允许因噪声
        # 样本中断：命中计算只筛「属于选中簇」的样本。
        cluster_ids: dict[str, int | None] = {}
        scope_ids = [sample_id for sample_id, _ in entries]
        for start in range(0, len(scope_ids), 500):
            batch = scope_ids[start:start + 500]
            for item in db.query(AnnotationStrategyDecision).filter(
                AnnotationStrategyDecision.strategy_artifact_id == discovery_artifact.id,
                AnnotationStrategyDecision.sample_id.in_(batch),
            ).all():
                cluster_ids[str(item.sample_id)] = int(item.cluster_id) if item.cluster_id is not None else None
        legacy_artifact = discovery_payload.get("cluster_artifact")
        legacy_assignments = legacy_artifact.get("assignments") if isinstance(legacy_artifact, Mapping) else None
        if isinstance(legacy_assignments, Mapping):
            # 决策表之前的旧产物：assignments 直接映射 sample_id → 簇 id
            for sample_id in scope_ids:
                if sample_id not in cluster_ids and sample_id in legacy_assignments:
                    value = legacy_assignments[sample_id]
                    cluster_ids[sample_id] = int(value) if value is not None else None
        selected = {str(value) for value in config.selected_clusters or ()}
        cluster_hit = {
            sample_id
            for sample_id, cluster_id in cluster_ids.items()
            if cluster_id is not None and str(cluster_id) in selected
        }
        # 按簇：簇命中即命中；按规则：见下方规则求值；簇加规则：必须簇与规则同时命中
        if config.strategy == "cluster":
            hit |= cluster_hit
    if config.strategy == "rule":
        rule_hit: set[str] = set()
        batch_size = 500
        for start in range(0, len(entries), batch_size):
            batch = entries[start:start + batch_size]
            rows = db.query(DatasetSample).filter(
                DatasetSample.dataset_version_id == task.dataset_version_id,
                DatasetSample.sample_id.in_([sample_id for sample_id, _ in batch]),
            ).all()
            values_by_id = {str(row.sample_id): dict(row.values or {}) for row in rows}
            for sample_id, _row_index in batch:
                matches, _rule_ids = _matching_rules(config, values_by_id.get(sample_id, {}))
                if matches:
                    rule_hit.add(sample_id)
        hit |= rule_hit
    if config.strategy == "cluster_rule":
        # 簇加规则：簇命中且规则匹配（与 apply_annotation_strategy 的打标来源
        # 一致——规则未匹配的选中簇样本不算命中，走兜底值/人工）。
        selected = {str(value) for value in config.selected_clusters or ()}
        rule_hit: set[str] = set()
        batch_size = 500
        for start in range(0, len(entries), batch_size):
            batch = entries[start:start + batch_size]
            rows = db.query(DatasetSample).filter(
                DatasetSample.dataset_version_id == task.dataset_version_id,
                DatasetSample.sample_id.in_([sample_id for sample_id, _ in batch]),
            ).all()
            values_by_id = {str(row.sample_id): dict(row.values or {}) for row in rows}
            for sample_id, _row_index in batch:
                if sample_id not in cluster_hit:
                    continue
                cluster_id = cluster_ids.get(sample_id)
                matches, _rule_ids = _matching_rules(config, values_by_id.get(sample_id, {}))
                matches = [
                    rule for rule in matches
                    if rule.get("cluster_ids") is None or (cluster_id is not None and str(cluster_id) in {str(value) for value in rule["cluster_ids"]})
                ]
                if matches:
                    rule_hit.add(sample_id)
        hit |= cluster_hit & rule_hit
    return [(sample_id, row_index) for sample_id, row_index in entries if sample_id in hit]


def _internal_model_output_value(value: object) -> object:
    """Lighten model outputs to finite scalars for internal provenance storage."""
    if hasattr(value, "item") and not isinstance(value, (str, bytes)):
        value = value.item()
    if isinstance(value, bool) or isinstance(value, str) or value is None:
        return value
    if isinstance(value, (int, float)):
        if not math.isfinite(float(value)):
            raise StrategyConfigError("model output contains a non-finite value", "MODEL_OUTPUT_INVALID")
        return value
    raise StrategyConfigError("model output values must be scalars", "MODEL_OUTPUT_INVALID")


def _internal_model_outputs(model_outputs: Mapping[str, object], rows: Mapping[str, Mapping[str, object]]) -> dict[str, dict[str, object]]:
    result: dict[str, dict[str, object]] = {}
    for sample_id in rows:
        values = model_outputs.get(sample_id)
        if not isinstance(values, Mapping):
            raise StrategyConfigError("model output is missing for a preview sample", "MODEL_OUTPUT_INVALID")
        result[sample_id] = {
            str(key): _internal_model_output_value(value)
            for key, value in values.items()
        }
    return result


def apply_annotation_strategy(
    model_output: Mapping[str, object],
    cluster_id: int | None,
    frame_row: Mapping[str, object],
    config: AutomaticAnnotationConfig,
    schema: LabelSchemaContract | None = None,
) -> AnnotationDecision:
    if schema is None:
        raise StrategyConfigError("label schema is required", "LABEL_SCHEMA_REQUIRED")
    validate_strategy_config(config, schema)
    if config.cluster_discovery:
        raise StrategyConfigError("cluster discovery does not produce final labels", "CLUSTER_DISCOVERY_INCOMPLETE")
    if not isinstance(model_output, Mapping):
        raise StrategyConfigError("model output must be an object", "MODEL_OUTPUT_INVALID")
    if not config.clustering:
        model_values = dict(model_output)
        expected_keys = set(schema.by_key)
        if set(model_values) != expected_keys:
            raise StrategyConfigError("model output does not match frozen label schema", "MODEL_OUTPUT_INVALID")
        try:
            model_values = {
                key: validate_label_value(schema.by_key[key], model_values[key])
                for key in schema.by_key
            }
        except ValueError as error:
            raise StrategyConfigError("model output violates frozen label schema", "MODEL_OUTPUT_INVALID") from error
        values = {key: model_values.get(key) for key in schema.by_key}
        return AnnotationDecision(values, {key: {"source": "model"} for key in values}, model_output=model_values, cluster_id=cluster_id)

    # Clustering keeps the model output as internal provenance only; its keys
    # follow the model output contract and may differ from user-specified
    # label columns (spec 7.1 step 5).
    model_values = {
        str(key): _internal_model_output_value(value)
        for key, value in model_output.items()
    }

    selected = config.selected_clusters is None or str(cluster_id) in {str(value) for value in config.selected_clusters}
    matched_rules, rule_ids = _matching_rules(config, frame_row) if config.strategy in {"rule", "cluster_rule"} and (config.strategy == "rule" or selected) else ([], [])
    matched_rules = [rule for rule in matched_rules if rule.get("cluster_ids") is None or str(cluster_id) in {str(value) for value in rule["cluster_ids"]}]
    rule_ids = [str(rule["id"]) for rule in matched_rules]
    cluster_values = config.cluster_labels.get(str(cluster_id), {}) if cluster_id is not None else {}
    if not selected:
        cluster_values = {}
    if config.strategy == "cluster_rule" and not matched_rules:
        # 簇加规则要求「簇」与「规则」同时命中：只落在选中簇但没有任何规则
        # 匹配的样本不算命中——簇映射不作为其列值来源，样本走兜底值或人工
        # （needs_review）。不能仅按簇打标。
        cluster_values = {}
    values: dict[str, object] = {}
    provenance: dict[str, dict[str, object]] = {}
    needs_review = False
    for key in schema.by_key:
        candidates: list[tuple[str, object]] = []
        if config.strategy in {"rule", "cluster_rule"}:
            column_rules = [rule for rule in matched_rules if key in rule["values"]]
            highest_priority = min((rule.get("priority", 0) for rule in column_rules), default=0)
            rule_values = [rule["values"][key] for rule in column_rules if rule.get("priority", 0) == highest_priority]
            if rule_values:
                if len(set(map(repr, rule_values))) > 1:
                    needs_review = True
                    values[key] = None
                    provenance[key] = {"source": "rule", "rule_ids": rule_ids, "conflict": True}
                    continue
                candidates.append(("rule", rule_values[0]))
        if config.strategy in {"cluster", "cluster_rule"} and key in cluster_values:
            candidates.append(("cluster", cluster_values[key]))
        if not candidates:
            # The fallback is optional; without it an unmatched sample stays in
            # needs_review instead of being assigned an automatic value.
            if key in (config.other_values or {}):
                candidates.append(("other", config.other_values[key]))
            else:
                needs_review = True
                values[key] = None
                provenance[key] = {"source": "none"}
                continue
        source, value = candidates[0]
        try:
            values[key] = validate_label_value(schema.by_key[key], value)
        except ValueError:
            needs_review = True
            values[key] = None
        provenance[key] = {"source": source}
    return AnnotationDecision(values, provenance, status="needs_review" if needs_review else "ready", model_output=model_values, cluster_id=cluster_id, matched_rule_ids=tuple(rule_ids))


def label_schema_contract_from_snapshot(snapshot: Mapping[str, object], *, allow_empty: bool = False) -> LabelSchemaContract:
    columns = snapshot.get("columns", [])
    if not isinstance(columns, list) or not columns:
        if allow_empty:
            # Cluster discovery runs before labels are defined; the strategy
            # editor supplies the user schema together with the mapping.
            return LabelSchemaContract([])
        raise StrategyConfigError("frozen label schema is required", "LABEL_SCHEMA_REQUIRED")
    return LabelSchemaContract([
        LabelColumnContract(
            machine_key=str(column["machine_key"]),
            value_type=str(column.get("value_type", "string")),
            required=bool(column.get("required", False)),
            enum_values=tuple(column.get("enum_values") or ()),
            min_value=column.get("min_value"),
            max_value=column.get("max_value"),
            max_length=column.get("max_length"),
        )
        for column in columns
        if isinstance(column, Mapping) and column.get("machine_key")
    ])


def _config_from_snapshot(configuration: Mapping[str, object]) -> AutomaticAnnotationConfig:
    return AutomaticAnnotationConfig(
        clustering=bool(configuration.get("clustering", False)),
        strategy=configuration.get("strategy") if configuration.get("strategy") != "model" else None,
        cluster_labels=configuration.get("cluster_labels") or {},
        rules=configuration.get("rules") or (),
        other_values=configuration.get("other_values") or {},
        selected_clusters=configuration.get("selected_clusters"),
        cluster_discovery=bool(configuration.get("cluster_discovery", False)),
        cluster_method=str(configuration.get("cluster_method") or "weighted_kmeans"),
        annotation_scope=str(configuration.get("annotation_scope") or "all"),
    )


def _review_decision(model_output: Mapping[str, object], reason: str) -> AnnotationDecision:
    return AnnotationDecision(
        values={},
        provenance={},
        status="needs_review",
        model_output=dict(model_output),
        matched_rule_ids=(),
    )


def _artifact_model_package(db, project_id, artifact_id):
    try:
        artifact_uuid = artifact_id if isinstance(artifact_id, uuid.UUID) else uuid.UUID(str(artifact_id))
    except (TypeError, ValueError, AttributeError) as error:
        raise StrategyConfigError("model artifact id is invalid", "MODEL_ARTIFACT_INVALID") from error
    artifact = db.query(Artifact).filter_by(id=artifact_uuid, project_id=project_id, type="model").one_or_none()
    if artifact is None:
        raise StrategyConfigError("model artifact is not available in this project", "MODEL_ARTIFACT_NOT_FOUND")
    if artifact.storage_uri:
        from app.services.artifact_service import build_artifact_service
        materialized = build_artifact_service(db).materialize(artifact.id, project_id, "model")
    else:
        from pathlib import Path
        path = Path(artifact.storage_path or "")
        if not path.is_file():
            raise StrategyConfigError("model artifact content is unavailable", "MODEL_ARTIFACT_UNAVAILABLE")
        materialized = nullcontext(path)
    with materialized as path:
        package = joblib.load(path)
    if not isinstance(package, Mapping) or package.get("model") is None:
        raise StrategyConfigError("model artifact package is invalid", "MODEL_ARTIFACT_INVALID")
    # 智能体 S3 冠军 bundle 无 input_contract 键（只有 model/feature_schema/
    # target_schema）——从 feature_schema 合成特征列合同，否则预览链
    # _model_outputs_from_package 直接 MODEL_CONTRACT_INVALID（2026-12-01
    # 流程实测：冠军模型自动标注预览恒失败）。
    contract = package.get("input_contract")
    if not isinstance(contract, Mapping) or not (
        contract.get("feature_columns") or contract.get("input_columns")
    ):
        schema_names = [
            str(item.get("name")) if isinstance(item, dict) else str(item)
            for item in (package.get("feature_schema") or [])
        ]
        if schema_names:
            package = {**package, "input_contract": {"feature_columns": schema_names}}
    # S2 特征工程脚本随工件 metadata 落盘（runner._persist_s3_champion）：
    # 注入预览包供 _model_outputs_from_package 缺列时同沙箱重放（与执行期
    # load_registered_annotation_model 同口径）。
    source_script = str((artifact.metadata_ or {}).get("feature_script") or "").strip()
    if source_script and not package.get("feature_script"):
        package = {**package, "feature_script": source_script}
    return package


def _package_target_keys(package: Mapping[str, object], schema: LabelSchemaContract) -> tuple[str, ...]:
    """Prediction target keys come from the model contract, falling back to the
    frozen label schema for packages that never recorded explicit targets."""
    contract = package.get("input_contract") or {}
    if isinstance(contract, Mapping):
        target_columns = contract.get("target_columns")
        if isinstance(target_columns, (list, tuple)) and target_columns:
            return tuple(str(column) for column in target_columns)
        target_schema = contract.get("target_schema")
        entries = target_schema if isinstance(target_schema, list) else ([target_schema] if isinstance(target_schema, Mapping) else [])
        names = [
            str(item.get("name")).strip()
            for item in entries
            if isinstance(item, Mapping) and str(item.get("name") or "").strip()
        ]
        if names:
            return tuple(names)
    return tuple(schema.by_key)


def _model_outputs_from_package(package: Mapping[str, object], rows: Mapping[str, Mapping[str, object]], schema: LabelSchemaContract) -> dict[str, dict[str, object]]:
    if not schema.by_key:
        # 簇发现阶段标签 schema 允许为空（先聚类后定义标签）：此时没有目标键，
        # 逐目标键的推理与形状校验无从谈起——返回逐行空输出（仅作内部来源占位），
        # 决策保持待配置；标签定义并绑定后由最终预览生成真实模型输出。
        return {str(sample_id): {} for sample_id in rows}
    contract = package.get("input_contract") or {}
    feature_columns = (
        contract.get("feature_columns") or contract.get("input_columns")
        if isinstance(contract, Mapping) else None
    )
    if not isinstance(feature_columns, (list, tuple)) or not feature_columns:
        raise StrategyConfigError("model artifact input contract is invalid", "MODEL_CONTRACT_INVALID")
    frame = pd.DataFrame.from_dict(rows, orient="index")
    missing = [column for column in feature_columns if column not in frame.columns]
    if missing and str(package.get("feature_script") or "").strip():
        # S2 特征工程重放（2026-12-01）：原始数据缺生成列时按随冠军工件落盘的
        # 定稿脚本同沙箱重放补齐（与执行期 annotation_feature_frame 同口径）。
        # 重放产物必须行数一致且特征列齐全且可数值化，否则视为失败保留原报错。
        from app.services.agent.sandbox import run_sandbox

        replay = run_sandbox(str(package["feature_script"]), frame, timeout_seconds=300)
        replay_ok = (
            replay.ok
            and isinstance(replay.output, pd.DataFrame)
            and len(replay.output) == len(frame)
            and all(column in replay.output.columns for column in feature_columns)
        )
        if replay_ok:
            try:
                frame = replay.output.loc[:, list(feature_columns)].apply(
                    pd.to_numeric, errors="raise"
                )
                # 重放产物索引是沙箱自建的 RangeIndex——必须还原为预览样本键
                # （rows 的 index），否则输出 dict 的键变成 "0/1/2…" 而非样本
                # id，预览逐样本取值全部 miss（MODEL_OUTPUT_INVALID 实证）。
                frame.index = pd.Index(list(rows.keys()))
                missing = []
            except (KeyError, TypeError, ValueError):
                logger.warning(
                    "preview feature replay output not numeric-capable", exc_info=True,
                )
        else:
            logger.warning(
                "preview feature replay failed: ok=%s rows_match=%s",
                replay.ok,
                isinstance(replay.output, pd.DataFrame) and len(replay.output) == len(frame),
            )
    if missing:
        listed = ", ".join(str(column) for column in missing[:10]) + (" ..." if len(missing) > 10 else "")
        raise StrategyConfigError(
            f"preview rows are missing {len(missing)} model input columns: {listed}",
            "MODEL_INPUT_MISSING",
        )
    try:
        predictions = package["model"].predict(frame.loc[:, list(feature_columns)])
    except StrategyConfigError:
        raise
    except Exception as error:
        raise StrategyConfigError(
            "model inference failed for the frozen preview rows",
            "MODEL_INFERENCE_FAILED",
        ) from error
    target_keys = _package_target_keys(package, schema)
    try:
        predictions = np.asarray(predictions, dtype=object)
    except (TypeError, ValueError) as error:
        raise StrategyConfigError("model output shape is invalid", "MODEL_OUTPUT_INVALID") from error
    expected_shape = (len(frame), len(target_keys))
    if len(target_keys) == 1 and predictions.shape == (len(frame),):
        predictions = predictions.reshape(expected_shape)
    if predictions.shape != expected_shape:
        raise StrategyConfigError("model output row or target count is invalid", "MODEL_OUTPUT_INVALID")
    values: dict[str, dict[str, object]] = {}
    for sample_id, prediction in zip(frame.index, predictions):
        candidate = {
            key: value.item() if hasattr(value, "item") and not isinstance(value, (str, bytes)) else value
            for key, value in zip(target_keys, prediction)
        }
        values[str(sample_id)] = candidate
    return values


def _encoded_feature_map(package: Mapping[str, object]) -> FeatureMap | None:
    """Restore the frozen one-hot mapping a training package may carry."""
    payload = package.get("feature_map")
    if not isinstance(payload, Mapping):
        return None
    source_columns = payload.get("source_columns")
    dimensions = payload.get("one_hot_dimensions")
    if not isinstance(source_columns, (list, tuple)) or not source_columns or not isinstance(dimensions, Mapping):
        return None
    return FeatureMap(
        tuple(str(column) for column in source_columns),
        {
            str(column): tuple(int(index) for index in dims)
            for column, dims in dimensions.items()
        },
    )


def _encoded_width(feature_map: FeatureMap) -> int:
    listed = {index for dims in feature_map.one_hot_dimensions.values() for index in dims}
    return len(listed) + (len(feature_map.source_columns) - len(feature_map.one_hot_dimensions))


def _aggregate_encoded_importance(
    per_target: Mapping[str, Sequence[float]],
    feature_map: FeatureMap,
) -> ImportanceVector:
    try:
        return aggregate_model_importance(per_target, feature_map)
    except ValueError as error:
        message = str(error)
        code = message.split(":", 1)[0] if message.startswith("FEATURE_IMPORTANCE_") else "FEATURE_IMPORTANCE_UNAVAILABLE"
        raise StrategyConfigError(message, code) from error


def _cluster_package_contract(package: Mapping[str, object]) -> tuple[tuple[str, ...], object, str, Mapping[str, object] | None, FeatureMap | None, str]:
    contract = package.get("input_contract") or {}
    feature_columns = (
        contract.get("feature_columns") or contract.get("input_columns")
        if isinstance(contract, Mapping) else None
    )
    if not isinstance(feature_columns, (list, tuple)) or not feature_columns:
        raise StrategyConfigError("model artifact input contract is invalid", "MODEL_CONTRACT_INVALID")
    frozen_importance: object = None
    importance_method = "estimator_native"
    importance_encoding = "per_column"
    feature_map = _encoded_feature_map(package)
    importance_report = package.get("feature_importance_report")
    if "feature_importance" in package:
        frozen_importance = package.get("feature_importance")
        if isinstance(importance_report, Mapping):
            importance_method = str(importance_report.get("source") or "frozen_artifact")
        else:
            importance_method = "frozen_artifact"
    elif isinstance(importance_report, Mapping) and "by_feature" in importance_report:
        frozen_importance = importance_report.get("by_feature")
        importance_method = str(importance_report.get("source") or "frozen_artifact")
    if feature_map is not None:
        per_target: Mapping[str, Sequence[float]] | None = None
        if isinstance(importance_report, Mapping) and isinstance(importance_report.get("per_target"), Mapping):
            per_target = importance_report.get("per_target")
        encoded_width = _encoded_width(feature_map)
        encoded_vectors: dict[str, Sequence[float]] | None = None
        if per_target and all(
            isinstance(vector, (list, tuple)) and len(vector) >= encoded_width
            for vector in per_target.values()
        ):
            encoded_vectors = dict(per_target)
        elif isinstance(frozen_importance, (list, tuple)) and len(frozen_importance) >= encoded_width:
            encoded_vectors = {"target": frozen_importance}
        if encoded_vectors is not None:
            aggregated = _aggregate_encoded_importance(encoded_vectors, feature_map)
            frozen_importance = aggregated.values
            importance_encoding = "one_hot_aggregated"
            if isinstance(importance_report, Mapping):
                importance_method = str(importance_report.get("source") or "frozen_artifact")
    return (
        tuple(str(column) for column in feature_columns),
        frozen_importance,
        importance_method,
        importance_report,
        feature_map,
        importance_encoding,
    )


def _cluster_artifact_payload(
    artifact,
    *,
    importance_method: str,
    importance_report: Mapping[str, object] | None,
    assignment_count: int,
    feature_map: FeatureMap | None = None,
    importance_encoding: str = "per_column",
) -> dict[str, object]:
    payload = asdict(artifact)
    # Labels are one value per frozen sample. They belong in the indexed
    # decision table, never in the immutable metadata JSON artifact.
    payload.pop("labels", None)
    resolved_map = feature_map or artifact.feature_map
    payload.update(
        {
            "feature_map": {
                "source_columns": list(resolved_map.source_columns),
                "one_hot_dimensions": {
                    str(column): list(dimensions)
                    for column, dimensions in resolved_map.one_hot_dimensions.items()
                },
            },
            "evaluation_mode": artifact.sampling_mode,
            "evaluation_sample_count": artifact.sample_count_evaluated,
            "evaluation_sample_hash": artifact.sampling_hash,
            "total_sample_count": artifact.total_sample_count,
            "importance_method": importance_method or artifact.importance_method,
            "importance_encoding": importance_encoding,
            "feature_importance_report": deepcopy(dict(importance_report)) if isinstance(importance_report, Mapping) else None,
            "assignment_storage": "annotation_strategy_decisions",
            "assignment_count": int(assignment_count),
        }
    )
    return payload


def _cluster_artifact_from_package(
    package: Mapping[str, object],
    rows: Mapping[str, Mapping[str, object]],
    seed: int,
    task_revision: int,
    cluster_method: str = "weighted_kmeans",
):
    feature_columns, frozen_importance, importance_method, importance_report, feature_map, importance_encoding = _cluster_package_contract(package)
    frame = pd.DataFrame.from_dict(rows, orient="index")
    artifact = build_weighted_clusters(
        frame,
        package["model"],
        InputContract(feature_columns=feature_columns),
        seed=seed,
        task_revision=task_revision,
        feature_importance=frozen_importance,
        importance_method_hint=importance_method if frozen_importance is not None else None,
        cluster_method=cluster_method,
        model_store=_persist_cluster_model_bundle if cluster_method != "weighted_kmeans" else None,
    )
    return artifact, _cluster_artifact_payload(
        artifact,
        importance_method=artifact.importance_method,
        importance_report=importance_report,
        assignment_count=len(artifact.labels),
        feature_map=feature_map if feature_map is not None else None,
        importance_encoding=importance_encoding,
    )


def build_streaming_cluster_artifact_from_package(
    package: Mapping[str, object],
    batches: Callable[[], Iterable[tuple[Sequence[object], pd.DataFrame]]],
    *,
    seed: int,
    task_revision: int,
    total_sample_count: int,
    on_batch: Callable[[], None] | None = None,
    on_phase: Callable[[str], None] | None = None,
    cluster_method: str = "weighted_kmeans",
    cluster_params: Mapping[str, object] | None = None,
):
    """Freeze weighted-cluster metadata without materializing all source rows."""
    feature_columns, frozen_importance, importance_method, importance_report, feature_map, importance_encoding = _cluster_package_contract(package)
    artifact = build_weighted_clusters_streaming(
        batches,
        package["model"],
        InputContract(feature_columns=feature_columns),
        seed=seed,
        task_revision=task_revision,
        total_sample_count=total_sample_count,
        feature_importance=frozen_importance,
        importance_method_hint=importance_method if frozen_importance is not None else None,
        on_batch=on_batch,
        on_phase=on_phase,
        cluster_method=cluster_method,
        cluster_params=cluster_params,
        # The density route persists its fitted models so later batches and
        # re-run previews can assign without refitting.
        model_store=_persist_cluster_model_bundle if cluster_method != "weighted_kmeans" else None,
    )
    return artifact, _cluster_artifact_payload(
        artifact,
        importance_method=artifact.importance_method,
        importance_report=importance_report,
        assignment_count=total_sample_count,
        feature_map=feature_map if feature_map is not None else None,
        importance_encoding=importance_encoding,
    )


def _frozen_discovery_artifact(db, task_id) -> tuple[dict[str, object], AnnotationStrategyArtifact] | None:
    artifacts = db.query(AnnotationStrategyArtifact).filter(
        AnnotationStrategyArtifact.task_id == task_id,
    ).order_by(
        AnnotationStrategyArtifact.task_revision.desc(),
        AnnotationStrategyArtifact.created_at.desc(),
    ).yield_per(100)
    for artifact in artifacts:
        payload = dict(artifact.artifact or {})
        cluster_artifact = payload.get("cluster_artifact")
        assignments = cluster_artifact.get("assignments") if isinstance(cluster_artifact, Mapping) else None
        has_persisted_decisions = db.query(AnnotationStrategyDecision.id).filter(
            AnnotationStrategyDecision.strategy_artifact_id == artifact.id,
        ).first() is not None
        if payload.get("configuration_complete") is False and (
            has_persisted_decisions or (isinstance(assignments, Mapping) and assignments)
        ):
            return payload, artifact
    return None


def _decision_payload(sample_id: object, decision: AnnotationDecision) -> dict[str, object]:
    return {
        "sample_id": str(sample_id),
        "status": str(decision.status),
        "values": deepcopy(dict(decision.values)),
        "provenance": deepcopy(dict(decision.provenance)),
        "model_output": deepcopy(dict(decision.model_output)),
        "cluster_id": int(decision.cluster_id) if decision.cluster_id is not None else None,
        "matched_rule_ids": [str(rule_id) for rule_id in decision.matched_rule_ids],
    }


def _decision_hash(payload: Mapping[str, object]) -> str:
    encoded = json.dumps(
        payload,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


def _mapping_batches(values: Mapping[str, AnnotationDecision], size: int = 500):
    iterator = iter(values.items())
    while batch := list(islice(iterator, size)):
        yield batch


def _value_batches(values: Iterable[str], size: int = 500):
    iterator = iter(values)
    while batch := list(islice(iterator, size)):
        yield batch


def _persist_strategy_decisions(
    db,
    artifact: AnnotationStrategyArtifact,
    decisions: Mapping[str, AnnotationDecision],
    *,
    row_indexes: Mapping[str, int] | None = None,
) -> None:
    """Write immutable decisions in bounded batches and verify retries match."""
    row_indexes = row_indexes or {}
    default_row_index = 0
    for batch in _mapping_batches(decisions):
        sample_ids = [str(sample_id) for sample_id, _ in batch]
        existing = {
            item.sample_id: item
            for item in db.query(AnnotationStrategyDecision).filter(
                AnnotationStrategyDecision.strategy_artifact_id == artifact.id,
                AnnotationStrategyDecision.sample_id.in_(sample_ids),
            ).all()
        }
        for offset, (sample_id, decision) in enumerate(batch):
            payload = _decision_payload(sample_id, decision)
            digest = _decision_hash(payload)
            persisted = existing.get(str(sample_id))
            if persisted is not None:
                if persisted.decision_hash != digest:
                    raise StrategyConfigError(
                        "frozen strategy decision does not match the persisted retry result",
                        "STRATEGY_DECISION_CONFLICT",
                    )
                continue
            db.add(AnnotationStrategyDecision(
                strategy_artifact_id=artifact.id,
                sample_id=str(sample_id),
                row_index=int(row_indexes.get(str(sample_id), default_row_index + offset)),
                status=payload["status"],
                values=payload["values"],
                provenance=payload["provenance"],
                model_output=payload["model_output"],
                cluster_id=payload["cluster_id"],
                matched_rule_ids=payload["matched_rule_ids"],
                decision_hash=digest,
            ))
        db.flush()
        default_row_index += len(batch)


def _frozen_cluster_ids(
    db,
    artifact: AnnotationStrategyArtifact,
    payload: Mapping[str, object],
    sample_ids: Sequence[str],
) -> dict[str, int | None]:
    """Resolve frozen cluster ids only for the caller's current batch.

    决策行 cluster_id 为 NULL（HDBSCAN 噪声/±inf 弃用行）→ 返回 None：
    策略层按「无簇」处理（兜底值或 needs_review），不算范围不匹配。"""
    resolved: dict[str, int | None] = {}
    seen: set[str] = set()
    for ids in _value_batches((str(sample_id) for sample_id in sample_ids)):
        for item in db.query(AnnotationStrategyDecision).filter(
            AnnotationStrategyDecision.strategy_artifact_id == artifact.id,
            AnnotationStrategyDecision.sample_id.in_(ids),
        ).all():
            seen.add(item.sample_id)
            if item.cluster_id is not None:
                resolved[item.sample_id] = int(item.cluster_id)

    # Existing strategy artifacts predate the normalized decision table. They
    # remain readable, but all newly created artifacts use the bounded table.
    cluster_artifact = payload.get("cluster_artifact")
    legacy_assignments = cluster_artifact.get("assignments") if isinstance(cluster_artifact, Mapping) else None
    if isinstance(legacy_assignments, Mapping):
        for sample_id in sample_ids:
            if sample_id not in resolved and sample_id in legacy_assignments:
                resolved[sample_id] = int(legacy_assignments[sample_id])
    missing = [sample_id for sample_id in sample_ids if sample_id not in seen and sample_id not in resolved]
    if missing:
        raise StrategyConfigError(
            "cluster discovery artifact does not match the frozen sample scope",
            "CLUSTER_DISCOVERY_REQUIRED",
        )
    return {sample_id: resolved.get(sample_id) for sample_id in sample_ids}


def _validated_model_output(values: Mapping[str, object], schema: LabelSchemaContract) -> dict[str, object]:
    if set(values) != set(schema.by_key):
        raise StrategyConfigError("model output does not match frozen label schema", "MODEL_OUTPUT_INVALID")
    try:
        return {
            key: validate_label_value(schema.by_key[key], values[key])
            for key in schema.by_key
        }
    except ValueError as error:
        raise StrategyConfigError("model output violates frozen label schema", "MODEL_OUTPUT_INVALID") from error


def _validated_model_outputs(
    model_outputs: Mapping[str, object],
    rows: Mapping[str, Mapping[str, object]],
    schema: LabelSchemaContract,
) -> dict[str, dict[str, object]]:
    result: dict[str, dict[str, object]] = {}
    for sample_id in rows:
        values = model_outputs.get(sample_id)
        if not isinstance(values, Mapping):
            raise StrategyConfigError("model output is missing for a preview sample", "MODEL_OUTPUT_INVALID")
        result[sample_id] = _validated_model_output(values, schema)
    return result


def apply_preview_annotation_strategy(
    db,
    *,
    task_id,
    task_revision: int,
    config_hash: str,
    actor_id,
    project_id=None,
    schema_snapshot: Mapping[str, object],
    configuration: Mapping[str, object],
    rows: Mapping[str, Mapping[str, object]],
    row_indexes: Mapping[str, int] | None = None,
    scope_sample_count: int | None = None,
    model_package: Mapping[str, object] | None = None,
    precomputed_cluster_artifact: Mapping[str, object] | None = None,
    precomputed_cluster_ids: Mapping[str, int] | None = None,
) -> PreviewStrategyResult:
    """Evaluate a frozen automatic strategy and persist its immutable metadata.

    The caller supplies only frozen snapshot data. A clustering configuration
    without a verified importance vector is intentionally closed as
    ``needs_review``; it never substitutes equal weights.
    """
    config = _config_from_snapshot(configuration)
    schema = label_schema_contract_from_snapshot(schema_snapshot, allow_empty=config.cluster_discovery)
    validate_strategy_config(config, schema)
    model_outputs = configuration.get("model_outputs") or {}
    if not isinstance(model_outputs, Mapping):
        raise StrategyConfigError("model outputs must be an object", "MODEL_OUTPUT_INVALID")

    importance = configuration.get("feature_importance")
    importance_source = "not_required"
    cluster_ids: Mapping[str, int] = precomputed_cluster_ids or configuration.get("cluster_ids") or {}
    cluster_artifact_payload = None
    package = model_package
    model_artifact_id = configuration.get("model_artifact_id")
    if model_artifact_id is not None and package is None:
        if project_id is None:
            raise StrategyConfigError("project context is required for a model artifact", "MODEL_ARTIFACT_CONTEXT_REQUIRED")
        package = _artifact_model_package(db, project_id, model_artifact_id)
    if package is not None and not model_outputs:
        model_outputs = _model_outputs_from_package(package, rows, schema)
    if config.clustering:
        # Weak supervision keeps model outputs as internal provenance; the
        # frozen label schema may be user-specified and diverge from them.
        # 无模型任务（2026-12-07）：raw 簇发现完全不依赖模型——内部溯源按
        # 逐行空输出处理，不得误报 MODEL_OUTPUT_INVALID（有模型任务仍严格校验）
        if not model_outputs and model_artifact_id is None and package is None:
            model_outputs = {sample_id: {} for sample_id in rows}
        model_outputs = _internal_model_outputs(model_outputs, rows)
    else:
        model_outputs = _validated_model_outputs(model_outputs, rows, schema)
    if config.clustering:
        if config.cluster_discovery:
            if precomputed_cluster_artifact is not None:
                cluster_artifact_payload = deepcopy(dict(precomputed_cluster_artifact))
                cluster_artifact_payload.pop("assignments", None)
                cluster_artifact_payload.pop("labels", None)
                cluster_artifact_payload["assignment_storage"] = "annotation_strategy_decisions"
                raw_weights = cluster_artifact_payload.get("weights")
                if isinstance(raw_weights, Mapping):
                    importance = list(raw_weights.values())
                importance_source = "model_artifact"
            elif package is not None:
                try:
                    cluster_artifact, cluster_artifact_payload = _cluster_artifact_from_package(
                        package,
                        _replay_feature_rows(package, rows),
                        int(configuration.get("random_seed", 42)),
                        task_revision,
                        cluster_method=str(configuration.get("cluster_method") or "weighted_kmeans"),
                    )
                    importance = list(cluster_artifact.weights.values())
                    cluster_ids = {
                        str(sample_id): (int(cluster_id) if cluster_id >= 0 else None)
                        for sample_id, cluster_id in zip(rows, cluster_artifact.labels)
                    }
                    importance_source = "model_artifact"
                except StrategyConfigError:
                    raise
                except (ValueError, TypeError, KeyError) as error:
                    code = str(error).split(":", 1)[0]
                    raise StrategyConfigError(
                        "weighted clustering cannot complete for this task range",
                        code if code.startswith(("CLUSTER_", "FEATURE_IMPORTANCE_")) else "CLUSTERING_FAILED",
                    ) from error
            elif isinstance(cluster_ids, Mapping) and cluster_ids:
                cluster_ids = {str(key): int(value) for key, value in cluster_ids.items()}
                cluster_artifact_payload = {
                    "assignment_storage": "annotation_strategy_decisions",
                    "assignment_count": len(cluster_ids),
                }
            if importance_source == "unavailable" or not isinstance(importance, (list, tuple)) or not importance:
                raise StrategyConfigError(
                    "weighted clustering requires a valid model feature-importance vector",
                    "FEATURE_IMPORTANCE_UNAVAILABLE",
                )
            if importance_source == "not_required":
                importance_source = "model"
            missing_assignments = [sample_id for sample_id in rows if sample_id not in cluster_ids]
            if missing_assignments:
                raise StrategyConfigError("cluster discovery did not assign every preview sample", "CLUSTERING_FAILED")
            decisions = {
                sample_id: AnnotationDecision(
                    values={},
                    provenance={},
                    status="pending_configuration",
                    model_output=model_outputs[sample_id],
                    # Density noise arrives as None: it belongs to no cluster
                    # and stays out of cluster selection entirely.
                    cluster_id=(int(cluster_ids[sample_id]) if cluster_ids[sample_id] is not None else None),
                )
                for sample_id in rows
            }
        else:
            frozen = _frozen_discovery_artifact(db, task_id)
            if frozen is None:
                raise StrategyConfigError("run a cluster discovery preview before generating final labels", "CLUSTER_DISCOVERY_REQUIRED")
            discovery_payload, discovery_artifact = frozen
            original_cluster_artifact = discovery_payload.get("cluster_artifact")
            if not isinstance(original_cluster_artifact, Mapping):
                raise StrategyConfigError("cluster discovery artifact is invalid", "CLUSTER_DISCOVERY_REQUIRED")
            cluster_artifact_payload = deepcopy(dict(original_cluster_artifact))
            cluster_artifact_payload.pop("assignments", None)
            cluster_artifact_payload.pop("labels", None)
            cluster_artifact_payload["assignment_storage"] = "annotation_strategy_decisions"
            cluster_ids = _frozen_cluster_ids(
                db,
                discovery_artifact,
                discovery_payload,
                tuple(str(sample_id) for sample_id in rows),
            )
            importance = discovery_payload.get("feature_importance")
            importance_source = str(discovery_payload.get("importance_source") or "frozen_discovery")
            if not isinstance(importance, (list, tuple)) or not importance:
                raise StrategyConfigError("cluster discovery artifact has no valid feature importance", "FEATURE_IMPORTANCE_UNAVAILABLE")
            decisions = {
                sample_id: apply_annotation_strategy(
                    model_outputs[sample_id],
                    cluster_ids[sample_id],
                    row,
                    config,
                    schema,
                )
                for sample_id, row in rows.items()
            }
    else:
        decisions = {
            sample_id: apply_annotation_strategy(
                model_outputs[sample_id],
                None,
                row,
                config,
                schema,
            )
            for sample_id, row in rows.items()
        }

    cluster_counts: dict[str, int] = {}
    for decision in decisions.values():
        if decision.cluster_id is not None:
            key = str(decision.cluster_id)
            cluster_counts[key] = cluster_counts.get(key, 0) + 1
    artifact_payload = {
        "strategy": "cluster_discovery" if config.cluster_discovery else config.strategy or "model",
        "clustering": config.clustering,
        "importance_source": importance_source,
        "feature_importance": list(importance) if isinstance(importance, (list, tuple)) else [],
        "model_artifact_id": str(model_artifact_id) if model_artifact_id is not None else None,
        "model_version_id": configuration.get("model_version_id"),
        "model_output_contract_hash": (configuration.get("model_output_contract") or {}).get("contract_hash") if isinstance(configuration.get("model_output_contract"), Mapping) else None,
        "cluster_artifact": cluster_artifact_payload,
        "clusters": (
            [
                {
                    "cluster_id": int(cluster_id) if cluster_id.lstrip("-").isdigit() else cluster_id,
                    "sample_count": cluster_counts[cluster_id],
                }
                for cluster_id in sorted(cluster_counts, key=lambda value: (not value.lstrip("-").isdigit(), value))
            ]
            if scope_sample_count is None else []
        ),
        "cluster_counts_storage": "annotation_strategy_decisions" if scope_sample_count is not None else None,
        "configuration_complete": not config.cluster_discovery,
        "review_count": (
            sum(decision.status == "needs_review" for decision in decisions.values())
            if scope_sample_count is None else None
        ),
        "review_count_storage": "annotation_strategy_decisions" if scope_sample_count is not None else None,
        "sample_count": int(scope_sample_count) if scope_sample_count is not None else len(decisions),
    }
    artifact = db.query(AnnotationStrategyArtifact).filter_by(
        task_id=task_id,
        task_revision=task_revision,
        config_hash=config_hash,
    ).one_or_none()
    if artifact is None:
        artifact = AnnotationStrategyArtifact(
            task_id=task_id,
            task_revision=task_revision,
            config_hash=config_hash,
            strategy="cluster_discovery" if config.cluster_discovery else config.strategy or "model",
            artifact=artifact_payload,
            created_by=actor_id,
        )
        db.add(artifact)
        db.flush()
    _persist_strategy_decisions(db, artifact, decisions, row_indexes=row_indexes)
    return PreviewStrategyResult(decisions=decisions, artifact=artifact)
