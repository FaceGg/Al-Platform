"""Finite, deterministic AutoML execution with MLflow child Runs."""

import json
import logging
import math
import tempfile
import time
import uuid
from dataclasses import dataclass
from itertools import product
from pathlib import Path
from typing import Callable, Sequence

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import (
    ExtraTreesClassifier,
    ExtraTreesRegressor,
    GradientBoostingClassifier,
    GradientBoostingRegressor,
    HistGradientBoostingClassifier,
    HistGradientBoostingRegressor,
    RandomForestClassifier,
    RandomForestRegressor,
)
from sklearn.base import clone
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    get_scorer,
    mean_absolute_error,
    mean_squared_error,
    r2_score,
    roc_auc_score,
)
from sklearn.model_selection import KFold, StratifiedKFold, cross_val_predict, cross_val_score, train_test_split
from sklearn.multioutput import MultiOutputClassifier, MultiOutputRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import LabelEncoder, StandardScaler

from app.database import SessionLocal
from app.models.experiment import Experiment
from app.models.model_library import ModelLibrary
from app.models.training import TrainingJob
from app.services.artifact_service import build_artifact_service
from app.services.automl_anomaly import (
    ANOMALY_HOLDOUT_RATIO,
    ANOMALY_MIN_ROWS,
    ANOMALY_OCSVM_MAX_TRAIN_ROWS,
    ANOMALY_ACCEPTANCE_FPR_TOLERANCE,
    ANOMALY_SEGMENT_MIN_ROWS,
    build_synthetic_benchmark,
    evaluate_anomaly_candidate,
    evaluate_anomaly_gates,
    normalize_anomaly_contamination,
)
from app.services.automl_catalog import AlgorithmUnavailable, family_for_strength, resolve_algorithm_families
from app.services.automl_search import (
    AllFamilySearchesFailed,
    CandidateSummary,
    SearchConfig,
    TrialSummary,
    automl_metric_order_key,
    automl_metric_sort_key,
    classification_metrics,
    choose_family_winner,
    family_result_sort_key,
    _evaluate_estimator,
    rank_candidates,
    run_family_search,
    normalize_task_type,
    SEARCH_STRENGTH_TRIALS,
)
from app.services.training_execution import build_training_tracking, claim_training_job, utcnow

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AutoMLCandidate:
    name: str
    factory: Callable[[], object]
    params: dict


@dataclass(frozen=True)
class AutoMLDependencies:
    session_factory: Callable = SessionLocal
    artifact_service_factory: Callable = build_artifact_service
    tracking_factory: Callable = build_training_tracking
    worker_id: str = "worker"
    task_id: str = "unknown"
    family_search: Callable = run_family_search
    monotonic: Callable[[], float] = time.monotonic
    cancellation_requested: Callable[[uuid.UUID], bool] | None = None


@dataclass(frozen=True)
class AutoMLExecutionResult:
    job_id: str
    status: str
    best_candidate: str | None = None
    error_code: str | None = None


class AllCandidatesFailed(RuntimeError):
    pass


class AutoMLCancelled(RuntimeError):
    pass


def _rank_multioutput_trials(trials: Sequence[dict], task_type: str) -> list[dict]:
    """Apply the canonical candidate ranking contract to worker trial records."""
    completed = [trial for trial in trials if trial.get("status") == "completed"]
    pending = [trial for trial in trials if trial.get("status") != "completed"]
    summaries: list[CandidateSummary] = []
    for trial in completed:
        aggregate = trial.get("aggregate")
        aggregate = aggregate if isinstance(aggregate, dict) else {}
        summaries.append(CandidateSummary(
            algorithm_id=str(trial.get("algorithm_id") or ""),
            auc=aggregate.get("auc"),
            macro_f1=aggregate.get("macro_f1"),
            accuracy=aggregate.get("accuracy"),
            runtime_s=float(trial.get("training_time_seconds", trial.get("runtime_s", float("inf")))),
            r2=aggregate.get("r2"),
            rmse=aggregate.get("rmse"),
            mae=aggregate.get("mae"),
        ))
    ranked_summaries = rank_candidates(summaries, task_type)
    by_summary = {id(summary): trial for summary, trial in zip(summaries, completed)}
    return [by_summary[id(summary)] for summary in ranked_summaries] + pending


def _aggregate_multioutput_metrics(task: str, per_target: dict[str, dict[str, float | None]]) -> dict[str, float | None]:
    """Aggregate per-target reports without changing the task-specific metric contract."""
    values = list(per_target.values())
    if task == "multioutput_classification":
        auc_values = [item.get("auc") for item in values if item.get("auc") is not None]
        return {
            "macro_f1": float(np.mean([item["macro_f1"] for item in values])),
            "accuracy": float(np.mean([item["accuracy"] for item in values])),
            "auc": float(np.mean(auc_values)) if len(auc_values) == len(values) and values else None,
        }
    return {
        "r2": float(np.mean([item["r2"] for item in values])),
        "rmse": float(np.mean([item["rmse"] for item in values])),
        "mae": float(np.mean([item["mae"] for item in values])),
    }


def _build_multioutput_estimator(task: str, family, family_params: dict, *, class_weight: bool):
    """Build the fold-wrapped estimator used both for CV and candidate artifacts."""
    raw_estimator = family.build(task, family_params)
    if task == "multioutput_classification" and class_weight and "class_weight" in raw_estimator.get_params():
        raw_estimator.set_params(class_weight="balanced")
    base = make_pipeline(SimpleImputer(strategy="median"), StandardScaler(), raw_estimator)
    return MultiOutputClassifier(base) if task == "multioutput_classification" else MultiOutputRegressor(base)


def _apply_search_strength(family, params: dict, strength: str, *, preserve_existing: bool = False) -> dict:
    values = {"light": 0.25, "medium": 0.5, "high": 0.75, "ultra": 1.0}
    fraction = values[strength]
    if family.resource_parameter in family.search_space:
        spec = family.search_space[family.resource_parameter]
        if spec.kind == "int" and spec.low is not None and spec.high is not None:
            if preserve_existing and family.resource_parameter in params:
                params[family.resource_parameter] = int(float(params[family.resource_parameter]) * (0.5 + fraction / 2))
            else:
                params[family.resource_parameter] = int(spec.low + (spec.high - spec.low) * fraction)
            if spec.step:
                params[family.resource_parameter] = max(spec.low, min(spec.high, round(params[family.resource_parameter] / spec.step) * spec.step))
    return params


def _build_trial_specs(families, *, method: str, max_trials: int, search_strength: str):
    """Build a bounded task-level trial plan while covering every family.

    multioutput 与 anomaly_detection 共用（per-family 轮转 + strength/grid/
    random/bayesian/evolutionary；multi_fidelity 由各任务分支自行限制）。"""
    if max_trials < len(families):
        raise ValueError("AUTOML_SEARCH_CONFIG_INVALID")
    if method not in {"strength", "grid", "random", "bayesian", "evolutionary", "multi_fidelity"}:
        raise ValueError("AUTOML_SEARCH_CONFIG_INVALID")

    def sample_value(spec, rng):
        if spec.kind == "categorical":
            return spec.choices[int(rng.integers(0, len(spec.choices)))]
        if spec.kind == "int":
            low, high = int(spec.low), int(spec.high)
            step = int(spec.step or 1)
            return int(rng.integers(low, high + 1)) // step * step
        if spec.kind == "float":
            low, high = float(spec.low), float(spec.high)
            if spec.log:
                return float(np.exp(rng.uniform(np.log(low), np.log(high))))
            return float(rng.uniform(low, high))
        raise ValueError("AUTOML_SEARCH_CONFIG_INVALID")

    grouped = {family.id: [] for family in families}
    for family in families:
        if method == "grid":
            names = tuple(family.grid)
            combinations = product(*(family.grid[name] for name in names))
            for values in combinations:
                params = dict(zip(names, values))
                grouped[family.id].append((family, _apply_search_strength(family, params, search_strength, preserve_existing=True)))
        else:
            rng = np.random.default_rng(42 + list(families).index(family))
            previous = _apply_search_strength(family, dict(family.default_params), search_strength)
            grouped[family.id].append((family, dict(previous)))
            if method == "strength":
                continue
            for trial_no in range(1, max_trials):
                candidate = dict(previous)
                if method == "multi_fidelity":
                    rungs = tuple(sorted({
                        max(family.min_resource, min(family.max_resource, int(family.max_resource * fraction)))
                        for fraction in (0.25, 0.5, 1.0)
                    }))
                    candidate[family.resource_parameter] = rungs[(trial_no - 1) % len(rungs)]
                elif method == "evolutionary":
                    parameter = list(family.search_space)[(trial_no - 1) % len(family.search_space)]
                    candidate[parameter] = sample_value(family.search_space[parameter], rng)
                elif method == "bayesian":
                    # Deterministic exploitation around the default, then exploration.
                    parameter = list(family.search_space)[(trial_no - 1) % len(family.search_space)]
                    spec = family.search_space[parameter]
                    candidate[parameter] = sample_value(spec, rng)
                else:  # random
                    for parameter, spec in family.search_space.items():
                        candidate[parameter] = sample_value(spec, rng)
                candidate = _apply_search_strength(family, candidate, search_strength, preserve_existing=True)
                grouped[family.id].append((family, candidate))
    selected = [grouped[family.id].pop(0) for family in families if grouped[family.id]]
    while len(selected) < max_trials and any(grouped.values()):
        for family in families:
            if grouped[family.id] and len(selected) < max_trials:
                selected.append(grouped[family.id].pop(0))
    return selected


def _aggregate_fold_classification_metrics(target, predictions, fold_scores):
    """Compute metrics from complete out-of-fold predictions and scores."""
    target = np.asarray(target)
    predictions = np.asarray(predictions).astype(target.dtype, copy=False)
    classes = np.unique(target)
    score_rows = None
    complete_scores = bool(fold_scores)
    for fold_score in fold_scores:
        if len(fold_score) == 2:
            test_index, scores = fold_score
            fold_classes = None
        else:
            test_index, scores, fold_classes = fold_score[:3]
        if scores is None:
            complete_scores = False
            continue
        values = np.asarray(scores)
        if fold_classes is not None:
            fold_classes = np.asarray(fold_classes)
            expected_class_count = values.shape[1] if values.ndim == 2 else len(classes)
            if len(fold_classes) != expected_class_count:
                complete_scores = False
                continue
            if values.ndim == 2:
                positions = []
                for label in classes:
                    matches = np.flatnonzero(fold_classes == label)
                    if len(matches) != 1:
                        complete_scores = False
                        positions = []
                        break
                    positions.append(int(matches[0]))
                if not positions:
                    continue
                values = values[:, positions]
        if len(classes) == 2:
            if values.ndim == 2:
                if values.shape[1] != 2:
                    complete_scores = False
                    continue
                values = values[:, 1]
            if values.ndim != 1:
                complete_scores = False
                continue
            if score_rows is None:
                score_rows = np.full(len(target), np.nan)
            score_rows[np.asarray(test_index)] = values
        else:
            if values.ndim != 2 or values.shape[1] != len(classes):
                complete_scores = False
                continue
            if score_rows is None:
                score_rows = np.full((len(target), len(classes)), np.nan)
            score_rows[np.asarray(test_index), :] = values
    auc = None
    if complete_scores and score_rows is not None and np.isfinite(score_rows).all():
        try:
            auc = float(roc_auc_score(
                target,
                score_rows,
                multi_class="ovr" if len(classes) > 2 else "raise",
                average="macro",
            ))
        except ValueError:
            auc = None
    return {
        "macro_f1": float(f1_score(target, predictions, average="macro")),
        "accuracy": float(accuracy_score(target, predictions)),
        "auc": auc,
    }


def _native_feature_importance(estimator, expected_width: int) -> list[float]:
    """Read native importances through a preprocessing pipeline when present."""
    steps = getattr(estimator, "steps", None)
    if steps:
        estimator = steps[-1][1]
    values = getattr(estimator, "feature_importances_", None)
    if values is None:
        values = getattr(estimator, "coef_", None)
    if values is None:
        return []
    array = np.asarray(values, dtype=float)
    if array.ndim > 1:
        array = np.mean(np.abs(array), axis=0)
    else:
        array = np.abs(array)
    if array.ndim != 1 or len(array) != expected_width or not np.isfinite(array).all():
        return []
    total = float(array.sum())
    if total <= 0:
        return []
    return (array / total).tolist()


VALID_CROSS_VALIDATION_FOLDS = frozenset({2, 3, 4, 5})


def _ensemble_metric_key(auc, f1, accuracy) -> tuple[float, float, float]:
    """与家族排序同构的三元比较键（None 视为 -1，即缺席不占优）。"""
    return (
        float(auc) if auc is not None else -1.0,
        float(f1) if f1 is not None else -1.0,
        float(accuracy) if accuracy is not None else -1.0,
    )


def _build_ensemble_candidate(
    *,
    winner,
    family_results,
    task,
    features,
    target,
    evaluation,
    ensemble_config,
):
    """终选层集成（方案一）：Top-K 完成家族 soft-voting 加权投票。

    权重按各家族主指标（auc 缺席退 best_score）占比自动分配；评估走与
    单模型同一 CV 协议（classification_metrics/_evaluate_estimator，无泄漏）。
    采纳规则镜像家族排序键 (auc, f1, accuracy)——集成不低于最佳单模型才
    采纳（持平取集成，多模型平均更稳），绝不降低现有水平。回归任务不支持
    （soft-voting 依赖 predict_proba），返回未采纳；失败同样退回单模型冠军。

    返回 (model, info, members, member_weights)：评估成功即返回已拟合的投票器
    （未采纳也返回——持久化后可单独注册，用户可按业务偏好选用集成）；是否
    替换任务冠军由 info["adopted"] 决定。评估失败/不适用时 model 为 None，
    members/member_weights 为空。
    """
    info: dict = {"enabled": True}
    if task != "classification":
        info.update({"adopted": False, "reason": "classification_only"})
        return None, info, [], []
    # family_result_sort_key 是"越大越好"（choose_family_winner 用 max），
    # 取前 K 名必须降序——升序会选到最差家族（测试抓住）。
    successful = sorted(
        (item for item in family_results
         if item.status == "completed" and item.best_estimator is not None),
        key=family_result_sort_key,
        reverse=True,
    )
    try:
        requested = max(2, min(int(ensemble_config.get("top_k") or 3), 5))
    except (TypeError, ValueError):
        requested = 3
    members = successful[:requested]
    if len(members) < 2:
        info.update({"adopted": False, "reason": "fewer_than_2_candidates"})
        return None, info, [], []
    from sklearn.ensemble import VotingClassifier

    primary = [
        (item.auc if item.auc is not None else item.best_score) or 0.0
        for item in members
    ]
    total = sum(primary)
    member_weights = (
        [value / total for value in primary]
        if total > 0
        else [1.0 / len(members)] * len(members)
    )
    # weights 必须真正传入投票器——此前只算不传，实际是等权平均，界面显示的
    # 权重与模型行为不一致（三成员权重恰好≈1/3 时看不出来）。
    vote = VotingClassifier(
        estimators=[(item.algorithm_id, item.best_estimator) for item in members],
        voting="soft",
        weights=member_weights,
        n_jobs=-1,
    )
    try:
        auc, f1, recall_minority = classification_metrics(
            vote, features=features, target=target, evaluation=evaluation,
        )
        accuracy = _evaluate_estimator(
            vote, task=task, features=features, target=target, evaluation=evaluation,
        )
        vote.fit(features, target)
    except Exception:  # noqa: BLE001 - 集成失败退回单模型冠军，不拖垮任务
        info.update({
            "adopted": False,
            "reason": "ensemble_fit_failed",
            "members": [
                {"name": item.algorithm_id, "weight": round(weight, 4)}
                for item, weight in zip(members, member_weights)
            ],
        })
        return None, info, [], []
    info.update({
        "adopted": bool(
            _ensemble_metric_key(auc, f1, accuracy)
            >= _ensemble_metric_key(winner.auc, winner.f1, winner.best_score)
        ),
        "voting": "soft",
        "members": [
            {"name": item.algorithm_id, "weight": round(weight, 4)}
            for item, weight in zip(members, member_weights)
        ],
        "metrics": {
            "auc": round(auc, 4) if auc is not None else None,
            "recall_minority": round(recall_minority, 4) if recall_minority is not None else None,
            "f1": round(f1, 4) if f1 is not None else None,
            "accuracy": round(accuracy, 4),
        },
    })
    return vote, info, members, member_weights


def _ensemble_feature_importance(members, member_weights, expected_width: int):
    """集成特征重要性 = 各成员原生重要性按集成权重加权平均。

    无重要性向量的成员（如 HGB）自动跳过，权重仅在贡献者内归一；全部缺失
    时返回空（与单模型 HGB importance 不可用的现状一致）。"""
    contributions = []
    norm = 0.0
    for member, weight in zip(members, member_weights):
        vector = _native_feature_importance(member.best_estimator, expected_width)
        if vector:
            contributions.append((weight, np.asarray(vector, dtype=float)))
            norm += weight
    if not contributions or norm <= 0:
        return []
    merged = np.zeros(expected_width, dtype=float)
    for weight, vector in contributions:
        merged += (weight / norm) * vector
    return merged.tolist()


def normalize_evaluation_config(
    cross_validation_enabled: bool = True,
    cross_validation_folds: int | None = 5,
) -> dict[str, bool | int | None]:
    """Return the persisted evaluation contract used by request and worker paths."""
    if not isinstance(cross_validation_enabled, bool):
        raise ValueError("AUTOML_CONFIG_INVALID")
    if not cross_validation_enabled:
        return {
            "cross_validation_enabled": False,
            "cross_validation_folds": None,
        }
    if (
        isinstance(cross_validation_folds, bool)
        or cross_validation_folds not in VALID_CROSS_VALIDATION_FOLDS
    ):
        raise ValueError("AUTOML_CONFIG_INVALID")
    return {
        "cross_validation_enabled": True,
        "cross_validation_folds": int(cross_validation_folds),
    }


def _optional_boosting_factory(
    task: str,
    library: str,
    overrides: dict | None = None,
) -> Callable[[], object]:
    """Use the requested library when installed and a deterministic sklearn fallback otherwise."""
    def factory():
        is_classifier = task == "classification"
        if library == "lightgbm":
            try:
                from lightgbm import LGBMClassifier, LGBMRegressor
                estimator = LGBMClassifier if is_classifier else LGBMRegressor
                params = {
                    "n_estimators": 160,
                    "learning_rate": 0.05,
                    "num_leaves": 31,
                    "random_state": 42,
                    "verbosity": -1,
                }
                params.update(overrides or {})
                return estimator(**params)
            except ImportError:
                return GradientBoostingClassifier(random_state=42) if is_classifier else GradientBoostingRegressor(random_state=42)
        if library == "xgboost":
            try:
                from xgboost import XGBClassifier, XGBRegressor
                estimator = XGBClassifier if is_classifier else XGBRegressor
                params = {
                    "n_estimators": 160,
                    "learning_rate": 0.05,
                    "max_depth": 5,
                    "subsample": 0.85,
                    "colsample_bytree": 0.85,
                    "random_state": 42,
                    "n_jobs": 1,
                }
                params.update(overrides or {})
                if is_classifier:
                    params["eval_metric"] = "logloss"
                else:
                    params["objective"] = "reg:squarederror"
                return estimator(**params)
            except ImportError:
                return GradientBoostingClassifier(random_state=42) if is_classifier else GradientBoostingRegressor(random_state=42)
        if library == "catboost":
            try:
                from catboost import CatBoostClassifier, CatBoostRegressor
                estimator = CatBoostClassifier if is_classifier else CatBoostRegressor
                params = {
                    "iterations": 160,
                    "learning_rate": 0.05,
                    "depth": 6,
                    "random_seed": 42,
                    "verbose": False,
                    "allow_writing_files": False,
                }
                params.update(overrides or {})
                return estimator(**params)
            except ImportError:
                return GradientBoostingClassifier(random_state=42) if is_classifier else GradientBoostingRegressor(random_state=42)
        raise ValueError(f"Unknown optional AutoML library: {library}")
    return factory


def _legacy_candidates(task: str) -> tuple[AutoMLCandidate, ...]:
    """Compatibility aliases for jobs created before the report candidate catalog."""
    is_classifier = task == "classification"
    return (
        AutoMLCandidate(
            "random_forest",
            (lambda: RandomForestClassifier(n_estimators=160, random_state=42, n_jobs=1))
            if is_classifier else (lambda: RandomForestRegressor(n_estimators=160, random_state=42, n_jobs=1)),
            {"n_estimators": 160, "random_state": 42},
        ),
        AutoMLCandidate(
            "gradient_boosting",
            (lambda: GradientBoostingClassifier(random_state=42))
            if is_classifier else (lambda: GradientBoostingRegressor(random_state=42)),
            {"random_state": 42},
        ),
        AutoMLCandidate(
            "logistic_regression" if is_classifier else "linear_regression",
            (lambda: make_pipeline(StandardScaler(), LogisticRegression(max_iter=500, random_state=42)))
            if is_classifier else LinearRegression,
            {"max_iter": 500, "random_state": 42} if is_classifier else {},
        ),
    )


def default_candidates(task: str) -> tuple[AutoMLCandidate, ...]:
    if normalize_task_type(task) not in {"classification", "regression"}:
        raise ValueError("AUTOML_CONFIG_INVALID")
    is_classifier = task == "classification"
    return (
        AutoMLCandidate(
            "LGB_v1",
            _optional_boosting_factory(task, "lightgbm", {"n_estimators": 200, "learning_rate": 0.05, "num_leaves": 31}),
            {"n_estimators": 200, "learning_rate": 0.05, "num_leaves": 31},
        ),
        AutoMLCandidate(
            "LGB_v2",
            _optional_boosting_factory(task, "lightgbm", {"n_estimators": 500, "learning_rate": 0.03, "num_leaves": 63, "subsample": 0.7, "colsample_bytree": 0.7, "reg_alpha": 0.1, "reg_lambda": 0.1}),
            {"n_estimators": 500, "learning_rate": 0.03, "num_leaves": 63, "subsample": 0.7, "colsample_bytree": 0.7, "reg_alpha": 0.1, "reg_lambda": 0.1},
        ),
        AutoMLCandidate(
            "XGB_v1",
            _optional_boosting_factory(task, "xgboost", {"n_estimators": 200, "learning_rate": 0.05, "max_depth": 5}),
            {"n_estimators": 200, "learning_rate": 0.05, "max_depth": 5},
        ),
        AutoMLCandidate(
            "XGB_v2",
            _optional_boosting_factory(task, "xgboost", {"n_estimators": 500, "learning_rate": 0.03, "max_depth": 7}),
            {"n_estimators": 500, "learning_rate": 0.03, "max_depth": 7},
        ),
        AutoMLCandidate(
            "CAT_v1",
            _optional_boosting_factory(task, "catboost", {"iterations": 200, "learning_rate": 0.05, "depth": 6}),
            {"iterations": 200, "learning_rate": 0.05, "depth": 6},
        ),
        AutoMLCandidate(
            "CAT_v2",
            _optional_boosting_factory(task, "catboost", {"iterations": 500, "learning_rate": 0.03, "depth": 8}),
            {"iterations": 500, "learning_rate": 0.03, "depth": 8},
        ),
        AutoMLCandidate(
            "GBDT_v1",
            (lambda: GradientBoostingClassifier(n_estimators=200, learning_rate=0.1, max_depth=5, random_state=42))
            if is_classifier else (lambda: GradientBoostingRegressor(n_estimators=200, learning_rate=0.1, max_depth=5, random_state=42)),
            {"n_estimators": 200, "learning_rate": 0.1, "max_depth": 5},
        ),
        AutoMLCandidate(
            "RF_v1",
            (lambda: RandomForestClassifier(n_estimators=300, random_state=42, n_jobs=1))
            if is_classifier else (lambda: RandomForestRegressor(n_estimators=300, random_state=42, n_jobs=1)),
            {"n_estimators": 300},
        ),
        AutoMLCandidate(
            "ET_v1",
            (lambda: ExtraTreesClassifier(n_estimators=300, random_state=42, n_jobs=1))
            if is_classifier else (lambda: ExtraTreesRegressor(n_estimators=300, random_state=42, n_jobs=1)),
            {"n_estimators": 300},
        ),
        AutoMLCandidate(
            "HGB_v1",
            (lambda: HistGradientBoostingClassifier(max_iter=300, learning_rate=0.05, random_state=42))
            if is_classifier else (lambda: HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, random_state=42)),
            {"max_iter": 300, "learning_rate": 0.05},
        ),
    )


def resolve_candidates(
    task: str,
    candidate_ids: Sequence[str] | None = None,
) -> tuple[AutoMLCandidate, ...]:
    if normalize_task_type(task) not in {"classification", "regression"}:
        raise ValueError("AUTOML_CONFIG_INVALID")
    catalog = {
        candidate.name: candidate
        for candidate in (*default_candidates(task), *_legacy_candidates(task))
    }
    requested = tuple(candidate_ids or ())
    if len(set(requested)) != len(requested) or any(name not in catalog for name in requested):
        raise ValueError("AUTOML_CONFIG_INVALID")
    return tuple(catalog[name] for name in requested) if requested else default_candidates(task)


def read_automl_dataset(path: str | Path) -> pd.DataFrame:
    return (
        pd.read_excel(path)
        if Path(path).suffix.lower() in {".xls", ".xlsx"}
        else pd.read_csv(path)
    )


def resolve_automl_feature_columns(
    frame: pd.DataFrame,
    target_column: str | None,
    requested_input_columns: Sequence[str] | None,
    *,
    target_columns: Sequence[str] | None = None,
    excluded_columns: Sequence[str] | None = None,
) -> list[str]:
    # 字段角色排除挂钩（补齐路线第一批 D5）：excluded_columns 为 None/空时
    # 与原行为完全等价（默认零变化）；给出时对候选特征列做差集——排除列
    # 必须在数据集中存在、不可为目标列，差集后为空显式报错。
    excluded: list[str] = []
    if excluded_columns:
        if not isinstance(excluded_columns, (list, tuple)):
            raise ValueError("AutoML excluded columns must be a list")
        excluded = [str(column) for column in excluded_columns]
        if len(set(excluded)) != len(excluded):
            raise ValueError("AutoML excluded columns must be unique")
        missing_excluded = [column for column in excluded if column not in frame.columns]
        if missing_excluded:
            raise ValueError(
                f"AutoML excluded columns are missing: {', '.join(missing_excluded)}",
            )
    all_targets = [str(column) for column in (target_columns or ([target_column] if target_column else []))]
    if excluded and any(column in excluded for column in all_targets):
        raise ValueError("AutoML target column cannot be excluded")
    if all_targets and any(column not in frame.columns for column in all_targets):
        raise ValueError("AutoML target column is missing")
    if requested_input_columns is None:
        # 无目标列（anomaly_detection）时默认特征 = 全数值列；
        # 全 NaN/常数列的无监督专项剔除由执行层承担。
        base_frame = frame.drop(columns=all_targets) if all_targets else frame
        candidates = base_frame.select_dtypes(include=["number"]).columns.tolist()
        if excluded:
            remaining = [column for column in candidates if column not in excluded]
            if not remaining:
                raise ValueError(
                    "AutoML requires at least one input column after exclusions",
                )
            return remaining
        return candidates
    if not isinstance(requested_input_columns, (list, tuple)):
        raise ValueError("AutoML input columns must be a list")
    feature_columns = [
        str(column) for column in requested_input_columns
        if str(column) not in excluded
    ]
    if not feature_columns:
        raise ValueError("AutoML requires at least one input column after exclusions")
    if len(set(feature_columns)) != len(feature_columns):
        raise ValueError("AutoML input columns must be unique")
    if all_targets and any(column in feature_columns for column in all_targets):
        raise ValueError("AutoML target column cannot be an input column")
    missing_columns = [column for column in feature_columns if column not in frame.columns]
    if missing_columns:
        raise ValueError(f"AutoML input columns are missing: {', '.join(missing_columns)}")
    non_numeric_columns = [
        column for column in feature_columns
        if not pd.api.types.is_numeric_dtype(frame[column])
    ]
    if non_numeric_columns:
        raise ValueError(
            f"AutoML input columns must be numeric: {', '.join(non_numeric_columns)}",
        )
    return feature_columns


def _family_summary(result) -> dict:
    return {
        "algorithm_id": result.algorithm_id,
        "name": result.display_name,
        "status": result.status,
        "best_score": result.best_score,
        "auc": result.auc,
        "f1": result.f1,
        "recall_minority": getattr(result, "recall_minority", None),
        "best_params": result.best_params,
        "completed_trials": result.completed_trials,
        "pruned_trials": result.pruned_trials,
        "failed_trials": result.failed_trials,
        "training_time_seconds": result.training_time_seconds,
        "error_code": result.error_code,
        "error_message": result.error_message,
        "budget_exhausted": result.budget_exhausted,
        "trials": [
            {
                "number": trial.number,
                "state": trial.state,
                "score": trial.score,
                "auc": trial.auc,
                "f1": trial.f1,
                "accuracy": trial.accuracy,
                "params": trial.params,
                "duration_seconds": trial.duration_seconds,
                "error_code": trial.error_code,
            }
            for trial in result.trials
        ],
    }


def _persist_family_models(
    *,
    job,
    db,
    artifact_service,
    dataset,
    features,
    target,
    target_column,
    target_classes,
    evaluation,
    search_method,
    family_results,
) -> dict[str, ModelLibrary]:
    """Persist one trusted joblib source for every completed AutoML family."""
    persisted: dict[str, ModelLibrary] = {}
    feature_schema = [
        {"name": str(name), "dtype": str(features[name].dtype)}
        for name in features.columns
    ]
    target_schema = {
        "name": target_column,
        "dtype": str(target.dtype),
        "task": "classification" if target_classes else "regression",
        "classes": target_classes,
    }
    task_type = "classification" if target_classes is not None else "regression"
    input_contract = {
        "task_type": task_type,
        "target_columns": [target_column],
        "input_columns": [str(name) for name in features.columns],
        "cross_validation_enabled": bool(evaluation.get("cross_validation_enabled", True)),
        "cross_validation_folds": evaluation.get("cross_validation_folds"),
        "random_seed": 42,
        "missing_policy": "drop_rows_before_training",
    }
    # Single-output estimators currently receive the already validated numeric
    # frame directly. Persist that fact explicitly so consumers do not infer a
    # hidden imputer/scaler from an artifact that does not contain one.
    preprocessing = {
        "version": "automl-v1",
        "feature_columns": [str(name) for name in features.columns],
        "steps": ["drop_rows_before_training"],
        "fold_local": False,
    }
    for result in family_results:
        if result.status != "completed" or result.best_estimator is None:
            continue
        importance = _native_feature_importance(result.best_estimator, len(features.columns))
        feature_importance = {
            str(name): float(importance[index])
            for index, name in enumerate(features.columns)
        } if importance else {}
        feature_importance_report = {
            "source": "model_native" if importance else "unavailable",
            "by_feature": feature_importance,
            "per_target": {target_column: feature_importance},
            "unavailable_targets": [] if importance else [target_column],
        }
        with tempfile.TemporaryDirectory() as temporary:
            model_path = Path(temporary) / f"{job.id}-{result.algorithm_id}.joblib"
            joblib.dump({
                "model": result.best_estimator,
                "feature_schema": feature_schema,
                "target_schema": target_schema,
                "input_contract": input_contract,
                "preprocessing": preprocessing,
                "feature_importance": feature_importance,
                "feature_importance_report": feature_importance_report,
            }, model_path)
            model_artifact = artifact_service.create_from_file(
                job.project_id,
                model_path,
                f"{job.name}-{result.algorithm_id}.joblib",
                "model",
                metadata={
                    "source": "automl",
                    "training_job_id": str(job.id),
                    "dataset_artifact_id": str(dataset.id),
                    "best_algorithm": result.algorithm_id,
                    "best_score": result.best_score,
                    "best_params": result.best_params,
                    "evaluation": evaluation,
                    "input_contract": input_contract,
                    "preprocessing": preprocessing,
                    "feature_importance_report": feature_importance_report,
                },
            )
        persisted[result.algorithm_id] = model_artifact
    return persisted


def _execute_optuna_job(
    *,
    job,
    db,
    tracking,
    parent,
    artifact_service,
    dataset,
    features,
    target,
    target_column,
    target_classes,
    task,
    params,
    evaluation,
    dependencies: AutoMLDependencies,
) -> AutoMLExecutionResult:
    families = resolve_algorithm_families(params.get("algorithm_ids"))
    # Search strength narrows each family's hyper-parameter space breadth
    # (resource budget, continuous ranges, categorical candidates) in addition
    # to the trial budget. User-pinned algorithm_params bypass narrowing via
    # the pin mechanism and always keep their explicit values.
    optuna_search_strength = str(params.get("search_strength", "medium")).lower()
    families = [family_for_strength(family, optuna_search_strength) for family in families]
    method = str(params.get("search_method", "bayesian"))
    max_trials = int(params.get("max_trials", 20))
    time_budget = int(params.get("time_budget", 3600))
    planned_trials = sum(
        min(max_trials, math.prod(len(values) for values in family.grid.values()))
        if method == "grid" else max_trials
        for family in families
    )
    completed_trials = 0
    family_results = []
    all_results = []
    deadline = dependencies.monotonic() + time_budget
    job.metrics = {
        "evaluation": evaluation,
        "search": {"method": method, "max_trials": max_trials, "time_budget": time_budget, "budget_exhausted": False},
        "progress": {
            "completed": 0, "total": planned_trials, "percent": 0,
            "current_algorithm": None, "current_trial": None,
            "search_method": method, "budget_exhausted": False,
        },
        "algorithm_results": [],
        "all_results": [],
    }
    db.commit()

    for catalog_index, family in enumerate(families):
        if dependencies.cancellation_requested and dependencies.cancellation_requested(job.id):
            raise AutoMLCancelled("AutoML cancellation requested")
        with dependencies.session_factory() as control_db:
            if control_db.query(TrainingJob.status).filter(
                TrainingJob.id == job.id,
            ).scalar() == "cancel_requested":
                raise AutoMLCancelled("AutoML cancellation requested")
        remaining_families = len(families) - catalog_index
        remaining_seconds = deadline - dependencies.monotonic()
        if remaining_seconds <= 0:
            break

        def record_progress(progress_event) -> None:
            nonlocal completed_trials
            completed_trials += 1
            progress = {
                "completed": completed_trials,
                "total": planned_trials,
                "percent": round((completed_trials / planned_trials) * 100, 2) if planned_trials else 100,
                "current_algorithm": family.id,
                "current_trial": progress_event.trial_number + 1,
                "search_method": method,
                "budget_exhausted": False,
            }
            metrics = dict(job.metrics or {})
            metrics["progress"] = progress
            job.metrics = metrics
            job.heartbeat_at = utcnow()
            db.commit()

        def record_trial(summary: TrialSummary) -> None:
            child = tracking.start_run(
                parent.experiment_id,
                run_name=f"{family.id}-{summary.number}",
                tags={
                    "platform.algorithm_family": family.id,
                    "platform.search_method": method,
                    "platform.trial_number": summary.number,
                    "platform.trial_state": summary.state,
                    "platform.run_type": "automl_trial",
                },
                parent_run_id=parent.run_id,
            )
            tracking.log_params(child.run_id, summary.params)
            if summary.score is not None:
                tracking.log_metrics(child.run_id, {"search_score": summary.score}, step=0)
            tracking.set_tags(child.run_id, {
                "platform.duration_seconds": summary.duration_seconds,
                "platform.error_code": summary.error_code or "",
            })
            tracking.end_run(child.run_id, "FINISHED" if summary.state == "complete" else "FAILED")

        result = dependencies.family_search(
            family=family,
            task=task,
            features=features.to_numpy(),
            target=np.asarray(target),
            evaluation=evaluation,
            config=SearchConfig(
                method=method,
                max_trials=max_trials,
                timeout_seconds=remaining_seconds / remaining_families,
            ),
            catalog_index=catalog_index,
            progress_callback=record_progress,
            trial_callback=record_trial,
            monotonic=dependencies.monotonic,
            fixed_params=(params.get("algorithm_params") or {}).get(family.id),
        )
        family_results.append(result)
        if dependencies.cancellation_requested and dependencies.cancellation_requested(job.id):
            raise AutoMLCancelled("AutoML cancellation requested")
        if result.status == "completed":
            all_results.append({
                "name": result.display_name,
                "algorithm_id": result.algorithm_id,
                "score": result.best_score,
                "auc": result.auc,
                "f1": result.f1,
                "params": result.best_params,
                "training_time_seconds": result.training_time_seconds,
                "status": "completed",
            })
        metrics = dict(job.metrics or {})
        metrics["algorithm_results"] = [_family_summary(item) for item in family_results]
        metrics["all_results"] = all_results
        job.metrics = metrics
        job.heartbeat_at = utcnow()
        db.commit()

    winner = choose_family_winner(family_results)
    budget_exhausted = dependencies.monotonic() >= deadline
    all_results.sort(
        key=lambda item: automl_metric_order_key(
            auc=item.get("auc"),
            f1=item.get("f1"),
            accuracy=item.get("score"),
            duration=item.get("training_time_seconds"),
            catalog_index=next(index for index, family in enumerate(families) if family.id == item["algorithm_id"]),
        ),
    )
    persisted = _persist_family_models(
        job=job,
        db=db,
        artifact_service=artifact_service,
        dataset=dataset,
        features=features,
        target=target,
        target_column=target_column,
        target_classes=target_classes,
        evaluation=evaluation,
        search_method=method,
        family_results=family_results,
    )
    model_artifact = persisted.get(winner.algorithm_id)
    if model_artifact is None:
        raise AllCandidatesFailed("AUTOML_MODEL_PERSIST_FAILED")
    feature_schema = [
        {"name": str(name), "dtype": str(features[name].dtype)}
        for name in features.columns
    ]
    target_schema = {
        "name": str(target_column),
        "dtype": str(target.dtype),
        "task": task,
        "classes": target_classes,
    }
    input_contract = {
        "task_type": task,
        "target_columns": [str(target_column)],
        "input_columns": [item["name"] for item in feature_schema],
        "feature_schema": feature_schema,
        "target_schema": target_schema,
        "cross_validation_enabled": bool(evaluation.get("cross_validation_enabled", True)),
        "cross_validation_folds": evaluation.get("cross_validation_folds"),
        "random_seed": 42,
        "missing_policy": {
            "features": "drop_rows_before_training",
            "target": "reject_missing",
        },
    }
    preprocessing = {
        "version": "automl-v1",
        "feature_columns": [item["name"] for item in feature_schema],
        "steps": ["drop_rows_before_training"],
        "fold_local": False,
    }
    winner_importance = _native_feature_importance(winner.best_estimator, len(feature_schema))
    feature_importance = {
        str(name): float(winner_importance[index])
        for index, name in enumerate(features.columns)
    } if winner_importance else {}
    feature_importance_report = {
        "source": "model_native" if winner_importance else "unavailable",
        "by_feature": feature_importance,
        "per_target": {str(target_column): feature_importance},
        "unavailable_targets": [] if winner_importance else [str(target_column)],
    }
    # ---- 终选层集成（params.ensemble，方案一）：部署模型可为加权投票体 ----
    # 集成候选与单模型冠军同协议评估、同键比较；评估成功即持久化（未采纳
    # 也可在结果列表单独注册），采纳才替换任务冠军（model_artifact）。
    ensemble_config = params.get("ensemble") if isinstance(params.get("ensemble"), dict) else {}
    ensemble_info: dict | None = None
    ensemble_artifact: ModelLibrary | None = None
    ensemble_importance: dict = {}
    ensemble_importance_report: dict = {}
    if ensemble_config.get("enabled"):
        ensemble_model, ensemble_info, ens_members, ens_weights = _build_ensemble_candidate(
            winner=winner,
            family_results=family_results,
            task=task,
            features=features,
            target=target,
            evaluation=evaluation,
            ensemble_config=ensemble_config,
        )
        if ensemble_model is not None:
            ens_vector = _ensemble_feature_importance(
                ens_members, ens_weights, len(feature_schema),
            )
            ensemble_importance = {
                str(name): float(ens_vector[index])
                for index, name in enumerate(features.columns)
            } if ens_vector else {}
            ensemble_importance_report = {
                "source": "model_native_ensemble" if ens_vector else "unavailable",
                "by_feature": ensemble_importance,
                "per_target": {str(target_column): ensemble_importance},
                "unavailable_targets": [] if ens_vector else [str(target_column)],
            }
            ens_metrics = ensemble_info.get("metrics") or {}
            with tempfile.TemporaryDirectory() as temporary:
                ens_path = Path(temporary) / f"{job.id}-ensemble.joblib"
                joblib.dump({
                    "model": ensemble_model,
                    "feature_schema": feature_schema,
                    "target_schema": target_schema,
                    "input_contract": input_contract,
                    "preprocessing": preprocessing,
                    "feature_importance": ensemble_importance,
                    "feature_importance_report": ensemble_importance_report,
                    "ensemble": ensemble_info,
                }, ens_path)
                # 元数据与单族工件同形（best_score/best_params 等），注册表按
                # 同一套 automl 来源规则校验与登记。
                ensemble_artifact = artifact_service.create_from_file(
                    job.project_id,
                    ens_path,
                    f"{job.name}-ensemble.joblib",
                    "model",
                    metadata={
                        "source": "automl",
                        "kind": "ensemble",
                        "training_job_id": str(job.id),
                        "dataset_artifact_id": str(dataset.id),
                        "best_algorithm": "ensemble",
                        "best_score": ens_metrics.get("accuracy"),
                        "best_params": {"members": ensemble_info.get("members"), "voting": "soft"},
                        "evaluation": evaluation,
                        "ensemble": ensemble_info,
                        "input_contract": input_contract,
                        "preprocessing": preprocessing,
                        "feature_importance_report": ensemble_importance_report,
                    },
                )
            if ensemble_info.get("adopted"):
                # 冠军换成集成体：任务级特征重要性随之切换（集成无可用重要性
                # 时如实标注 unavailable，不沿用单模型冠军的重要性冒充）。
                feature_importance = ensemble_importance
                feature_importance_report = ensemble_importance_report
    # 结果行无论采纳与否都要写：未采纳时用户需要看到集成指标与未采纳原因
    # （91f51c69 实测：只显示 metrics.ensemble 而结果列表无行，用户以为功能没跑）。
    ensemble_metrics = (ensemble_info or {}).get("metrics") or {}
    if ensemble_artifact is not None:
        persisted["ensemble"] = ensemble_artifact
    if ensemble_info is not None and (ensemble_info.get("members") or ensemble_info.get("reason")):
        all_results.append({
            "name": "集成加权投票",
            "algorithm_id": "ensemble",
            "score": ensemble_metrics.get("accuracy"),
            "auc": ensemble_metrics.get("auc"),
            "f1": ensemble_metrics.get("f1"),
            # 注册表/闭环换模按 metrics 取分（单族摘要指标在顶层，集成行显式给出）
            "metrics": {
                key: ensemble_metrics.get(key)
                for key in ("auc", "f1", "accuracy", "recall_minority")
                if ensemble_metrics.get(key) is not None
            },
            "params": {
                "members": ensemble_info.get("members"),
                "voting": ensemble_info.get("voting") or "soft",
                "adopted": bool(ensemble_info.get("adopted")),
                **({"reason": ensemble_info.get("reason")} if ensemble_info.get("reason") else {}),
            },
            "training_time_seconds": 0.0,
            "status": "completed" if ensemble_artifact is not None else "failed",
            "adopted": bool(ensemble_info.get("adopted")),
        })
    result_rows = []
    for item in all_results:
        source = persisted.get(str(item["algorithm_id"]))
        result_rows.append({**item, "model_artifact_id": str(source.id) if source else None})
    all_results = result_rows
    family_summaries = []
    for item in family_results:
        source = persisted.get(item.algorithm_id)
        summary = _family_summary(item)
        summary["model_artifact_id"] = str(source.id) if source else None
        family_summaries.append(summary)
    job.status = "completed"
    job.metrics = {
        "best_score": winner.best_score,
        "best_candidate": winner.algorithm_id,
        "evaluation": evaluation,
        "search": {"method": method, "max_trials": max_trials, "time_budget": time_budget, "budget_exhausted": budget_exhausted},
        "progress": {"completed": completed_trials, "total": planned_trials, "percent": round((completed_trials / planned_trials) * 100, 2) if planned_trials else 100, "current_algorithm": winner.algorithm_id, "current_trial": None, "search_method": method, "budget_exhausted": budget_exhausted},
        "algorithm_results": family_summaries,
        "best_model": {"algorithm_id": winner.algorithm_id, "name": winner.display_name, "score": winner.best_score, "auc": winner.auc, "f1": winner.f1, "recall_minority": winner.recall_minority, "params": winner.best_params, "model_artifact_id": str(model_artifact.id)},
        "all_results": all_results,
        "feature_importance": feature_importance,
        "feature_importance_report": feature_importance_report,
        "input_contract": input_contract,
        "preprocessing": preprocessing,
        "feature_schema": feature_schema,
        "target_schema": target_schema,
    }
    # 集成留痕与冠军替换（采纳时部署工件指向集成体，指标不低于单模型冠军）。
    champion_algorithm_id = winner.algorithm_id
    if ensemble_info is not None:
        job.metrics["ensemble"] = ensemble_info
    if ensemble_info is not None and ensemble_info.get("adopted") and ensemble_artifact is not None:
        champion_algorithm_id = "ensemble"
        # 部署工件必须真正切换到集成体：model_artifact 供下方 model_path/
        # model_artifact_id/best_model 使用（测试抓到：只改标签时部署的仍是
        # 单模型文件，集成名不副实）。
        model_artifact = ensemble_artifact
        ensemble_metrics = ensemble_info.get("metrics") or {}
        job.metrics["best_candidate"] = "ensemble"
        if ensemble_metrics.get("accuracy") is not None:
            job.metrics["best_score"] = ensemble_metrics.get("accuracy")
        job.metrics["best_model"] = {
            "algorithm_id": "ensemble",
            "name": "集成加权投票",
            "score": ensemble_metrics.get("accuracy"),
            "auc": ensemble_metrics.get("auc"),
            "f1": ensemble_metrics.get("f1"),
            "recall_minority": ensemble_metrics.get("recall_minority"),
            "params": {"members": ensemble_info.get("members"), "voting": "soft"},
            "model_artifact_id": str(model_artifact.id),
        }
        job.metrics["progress"]["current_algorithm"] = "ensemble"
    job.feature_schema = feature_schema
    job.target_schema = target_schema
    job.preprocessing = preprocessing
    job.automl_contract = {**(job.automl_contract or {}), **input_contract}
    job.model_path = artifact_service.storage_reference(model_artifact)
    job.model_artifact_id = model_artifact.id
    job.model_library_id = None
    job.finished_at = utcnow()
    job.heartbeat_at = utcnow()
    tracking.log_metrics(parent.run_id, {"best_score": winner.best_score}, step=0)
    tracking.set_tags(parent.run_id, {
        "platform.best_candidate": champion_algorithm_id,
        "platform.search_method": method,
        "platform.model_artifact_id": str(model_artifact.id),
    })
    tracking.end_run(parent.run_id, "FINISHED")
    db.commit()
    return AutoMLExecutionResult(str(job.id), "completed", champion_algorithm_id)


def _execute_multioutput_job(
    *,
    job,
    db,
    artifact_service,
    dataset,
    frame: pd.DataFrame,
    params: dict,
    task: str,
    parent,
    tracking,
    dependencies: AutoMLDependencies,
) -> AutoMLExecutionResult:
    """Train and persist one explicit multi-output candidate bundle."""
    from app.services.automl_search import AutoMLContract, auc_tier, iterative_stratified_splits, validate_target_columns

    target_columns = list(params.get("target_columns") or ([params.get("target_column")] if params.get("target_column") else []))
    contract = AutoMLContract(
        task_type=task,
        target_columns=target_columns,
        input_columns=params.get("input_columns"),
        cross_validation_folds=int(params.get("cross_validation_folds") or 5),
    )
    validate_target_columns(frame, task, target_columns)
    feature_columns = resolve_automl_feature_columns(
        frame,
        target_columns[0],
        params.get("input_columns"),
        target_columns=target_columns,
        excluded_columns=params.get("excluded_columns"),
    )
    prepared = frame.dropna(subset=target_columns)
    features = prepared.loc[:, feature_columns]
    targets = prepared.loc[:, target_columns]
    if features.empty or len(features) < 10:
        raise ValueError("AutoML requires numeric features and at least ten rows")

    strength_estimators = {"light": 40, "medium": 80, "high": 160, "ultra": 320}
    search_strength = str(params.get("search_strength", "medium")).lower()
    if search_strength not in strength_estimators:
        raise ValueError("AUTOML_SEARCH_CONFIG_INVALID")
    deadline = dependencies.monotonic() + float(params.get("time_budget", 3600))
    requested_trials = int(params.get("max_trials") or SEARCH_STRENGTH_TRIALS[search_strength])
    method = str(params.get("search_method") or "strength")
    base_estimators = strength_estimators[search_strength]
    requested_family_ids = list(params.get("algorithm_ids") or ["random_forest"])
    families = resolve_algorithm_families(requested_family_ids)
    trial_specs = (
        _build_trial_specs(
            families,
            method=method,
            max_trials=requested_trials,
            search_strength=search_strength,
        )
        if method in {"strength", "grid"}
        else []
    )
    splits = (
        iterative_stratified_splits(targets, n_splits=contract.cross_validation_folds, random_seed=contract.random_seed)
        if task == "multioutput_classification"
        else list(KFold(contract.cross_validation_folds, shuffle=True, random_state=contract.random_seed).split(features))
    )

    def check_control():
        if dependencies.cancellation_requested:
            cancelled = dependencies.cancellation_requested(job.id)
        else:
            with dependencies.session_factory() as control_db:
                cancelled = control_db.query(TrainingJob.status).filter(
                    TrainingJob.id == job.id,
                ).scalar() == "cancel_requested"
        if cancelled:
            raise AutoMLCancelled("AutoML cancellation requested")
        if dependencies.monotonic() >= deadline:
            raise TimeoutError("AutoML time budget exceeded")
        job.heartbeat_at = utcnow()
        db.commit()

    trials = []
    runnable_specs = []
    for family, family_params in trial_specs:
        try:
            family.build(task, family_params)
            runnable_specs.append((family, family_params))
        except AlgorithmUnavailable as error:
            trials.append({
                "number": len(trials),
                "algorithm_id": family.id,
                "params": family_params,
                "score": None,
                "status": "unavailable",
                "error_code": error.code,
            })
    budget_exhausted = False
    completed_candidates: list[dict[str, object]] = []
    job.metrics = {"search": {"method": method, "max_trials": requested_trials, "completed_trials": 0, "trials": [], "budget_exhausted": False}}
    db.commit()

    def evaluate_candidate(base):
        predictions = np.zeros(
            (len(features), len(target_columns)),
            dtype=object if task == "multioutput_classification" else float,
        )
        target_scores = {column: [] for column in target_columns}
        for train_index, test_index in splits:
            check_control()
            fold_model = clone(base)
            fold_model.fit(features.iloc[train_index], targets.iloc[train_index])
            predictions[test_index] = fold_model.predict(features.iloc[test_index])
            if task == "multioutput_classification":
                for target_index, target_column in enumerate(target_columns):
                    fitted = fold_model.estimators_[target_index]
                    continuous_score = None
                    for score_method in ("predict_proba", "decision_function"):
                        try:
                            continuous_score = getattr(fitted, score_method)(features.iloc[test_index])
                            break
                        except (AttributeError, TypeError, ValueError):
                            continue
                    target_scores[target_column].append((
                        np.asarray(test_index),
                        continuous_score,
                        getattr(fitted, "classes_", None),
                    ))
        per_target = {}
        for target_index, target_column in enumerate(target_columns):
            actual = targets[target_column].to_numpy()
            predicted = predictions[:, target_index]
            per_target[target_column] = (
                _aggregate_fold_classification_metrics(actual, predicted, target_scores[target_column])
                if task == "multioutput_classification"
                else {
                    "r2": float(r2_score(actual, predicted)),
                    "rmse": float(np.sqrt(mean_squared_error(actual, predicted))),
                    "mae": float(mean_absolute_error(actual, predicted)),
                }
            )
        aggregate = _aggregate_multioutput_metrics(task, per_target)
        score = (
            float(aggregate["auc"] if aggregate.get("auc") is not None else aggregate["macro_f1"])
            if task == "multioutput_classification"
            else float(aggregate["r2"])
        )
        return score, predictions, per_target, aggregate

    if method in {"random", "bayesian", "evolutionary", "multi_fidelity"}:
        base_trials, extra_trials = divmod(requested_trials, len(families))
        for family_index, family in enumerate(families):
            family_trial_count = base_trials + (1 if family_index < extra_trials else 0)
            if family_trial_count < 1:
                continue
            remaining_seconds = max(0.001, deadline - dependencies.monotonic())
            persisted_trial_rows: list[dict] = []

            def on_trial(summary: TrialSummary, *, current_family=family):
                row = {
                    "number": len(trials),
                    "family_trial_number": summary.number,
                    "algorithm_id": current_family.id,
                    "params": summary.params,
                    "score": summary.score,
                    "status": summary.state,
                    "training_time_seconds": summary.duration_seconds,
                    "error_code": summary.error_code,
                    "intermediate_scores": summary.intermediate_scores,
                }
                trials.append(row)
                persisted_trial_rows.append(row)
                job.metrics = {
                    "search": {
                        "method": method,
                        "max_trials": requested_trials,
                        "completed_trials": sum(item["status"] == "complete" for item in trials),
                        "trials": trials,
                        "budget_exhausted": False,
                    },
                }
                job.heartbeat_at = utcnow()
                db.commit()

            try:
                family_result = dependencies.family_search(
                    family=family,
                    task=task,
                    features=features.to_numpy(),
                    target=targets.to_numpy(),
                    evaluation={"cross_validation_enabled": True, "cross_validation_folds": contract.cross_validation_folds},
                    config=SearchConfig(method=method, max_trials=family_trial_count, timeout_seconds=remaining_seconds),
                    catalog_index=family_index,
                    trial_callback=on_trial,
                    estimator_builder=lambda current_family, _task, trial_params: _build_multioutput_estimator(
                        task,
                        current_family,
                        _apply_search_strength(current_family, dict(trial_params), search_strength, preserve_existing=True),
                        class_weight=bool(params.get("class_weight", True)),
                    ),
                    estimator_evaluator=lambda estimator, **_kwargs: evaluate_candidate(estimator)[0],
                    monotonic=dependencies.monotonic,
                    fixed_params=(params.get("algorithm_params") or {}).get(family.id),
                )
            except (AutoMLCancelled, TimeoutError):
                raise
            except Exception as error:
                trials.append({
                    "number": len(trials),
                    "algorithm_id": family.id,
                    "params": {},
                    "score": None,
                    "status": "failed",
                    "training_time_seconds": 0.0,
                    "error_code": "AUTOML_CANDIDATE_FAILED",
                    "error_type": type(error).__name__,
                    "error_message": str(error),
                })
                continue
            budget_exhausted = budget_exhausted or family_result.budget_exhausted
            if family_result.status != "completed" or family_result.best_estimator is None:
                if not persisted_trial_rows:
                    trials.append({
                        "number": len(trials),
                        "algorithm_id": family.id,
                        "params": {},
                        "score": None,
                        "status": family_result.status,
                        "training_time_seconds": family_result.training_time_seconds,
                        "error_code": family_result.error_code,
                        "error_message": family_result.error_message,
                    })
                continue
            actual_params = _apply_search_strength(
                family, dict(family_result.best_params), search_strength, preserve_existing=True,
            )
            score, predictions, per_target, aggregate = evaluate_candidate(family_result.best_estimator)
            completed_trial = {
                "number": len(trials),
                "algorithm_id": family.id,
                "params": actual_params,
                "score": score,
                "status": "completed",
                "per_target": per_target,
                "aggregate": aggregate,
                "training_time_seconds": family_result.training_time_seconds,
            }
            completed_candidates.append({
                "trial": completed_trial,
                "family": family,
                "params": actual_params,
                "predictions": predictions,
                "per_target": per_target,
                "aggregate": aggregate,
            })
            if dependencies.monotonic() >= deadline:
                budget_exhausted = True
                break
    for trial_index, (family, family_params) in enumerate(runnable_specs):
        try:
            check_control()
        except TimeoutError:
            budget_exhausted = True
            break
        trial_started = time.perf_counter()
        try:
            base = _build_multioutput_estimator(
                task,
                family,
                family_params,
                class_weight=bool(params.get("class_weight", True)),
            )
            predictions = np.zeros((len(features), len(target_columns)), dtype=object if task == "multioutput_classification" else float)
            target_scores = {column: [] for column in target_columns}
            for train_index, test_index in splits:
                try:
                    check_control()
                except TimeoutError:
                    budget_exhausted = True
                    break
                fold_model = clone(base)
                fold_model.fit(features.iloc[train_index], targets.iloc[train_index])
                predictions[test_index] = fold_model.predict(features.iloc[test_index])
                if task == "multioutput_classification":
                    for target_index, target_column in enumerate(target_columns):
                        fitted = fold_model.estimators_[target_index]
                        score = None
                        for score_method in ("predict_proba", "decision_function"):
                            try:
                                score = getattr(fitted, score_method)(features.iloc[test_index])
                                break
                            except (AttributeError, TypeError, ValueError):
                                continue
                        target_scores[target_column].append((
                            np.asarray(test_index),
                            score,
                            getattr(fitted, "classes_", None),
                        ))
        except (AutoMLCancelled, TimeoutError):
            raise
        except Exception as error:
            # A broken estimator must only consume its own trial. Keep the
            # failure visible in the persisted search record and continue with
            # the next family/parameter combination.
            training_time_seconds = time.perf_counter() - trial_started
            trials.append({
                "number": len(trials),
                "algorithm_id": family.id,
                "params": family_params,
                "score": None,
                "status": "failed",
                "training_time_seconds": training_time_seconds,
                "error_code": "AUTOML_CANDIDATE_FAILED",
                "error_type": type(error).__name__,
                "error_message": str(error),
            })
            job.metrics = {
                "search": {
                    "method": method,
                    "max_trials": requested_trials,
                    "completed_trials": sum(item["status"] == "completed" for item in trials),
                    "failed_trials": sum(item["status"] == "failed" for item in trials),
                    "trials": trials,
                    "budget_exhausted": False,
                },
            }
            job.heartbeat_at = utcnow()
            db.commit()
            continue
        if budget_exhausted:
            break
        per_target = {}
        for target_index, target_column in enumerate(target_columns):
            actual = targets[target_column].to_numpy()
            predicted = predictions[:, target_index]
            per_target[target_column] = (
                _aggregate_fold_classification_metrics(actual, predicted, target_scores[target_column])
                if task == "multioutput_classification"
                else {
                    "r2": float(r2_score(actual, predicted)),
                    "rmse": float(np.sqrt(mean_squared_error(actual, predicted))),
                    "mae": float(mean_absolute_error(actual, predicted)),
                }
            )
        aggregate = _aggregate_multioutput_metrics(task, per_target)
        score = (
            float(aggregate["auc"] if aggregate.get("auc") is not None else aggregate["macro_f1"])
            if task == "multioutput_classification"
            else float(aggregate["r2"])
        )
        training_time_seconds = time.perf_counter() - trial_started
        trial = {
            "number": len(trials),
            "algorithm_id": family.id,
            "params": family_params,
            "score": score,
            "status": "completed",
            "per_target": per_target,
            "aggregate": aggregate,
            "training_time_seconds": training_time_seconds,
        }
        trials.append(trial)
        completed_candidates.append({
            "trial": trial,
            "family": family,
            "params": family_params,
            "predictions": predictions.copy(),
            "per_target": per_target,
            "aggregate": aggregate,
        })
        completed_trials = sum(item["status"] == "completed" for item in trials)
        job.metrics = {"search": {"method": method, "max_trials": requested_trials, "completed_trials": completed_trials, "trials": trials, "budget_exhausted": False}}
        job.heartbeat_at = utcnow()
        db.commit()
    if not completed_candidates:
        if budget_exhausted:
            raise TimeoutError("AutoML time budget exceeded")
        raise AllCandidatesFailed("No multi-output trials completed")
    ranked_trials = _rank_multioutput_trials(
        [candidate["trial"] for candidate in completed_candidates],
        task,
    )
    best_trial = ranked_trials[0]
    best_candidate = next(
        candidate for candidate in completed_candidates if candidate["trial"] is best_trial
    )
    best_family = best_candidate["family"]
    best_params = best_candidate["params"]
    predictions = best_candidate["predictions"]
    per_target = best_candidate["per_target"]
    aggregate = best_candidate["aggregate"]
    estimator = _build_multioutput_estimator(
        task,
        best_family,
        best_params,
        class_weight=bool(params.get("class_weight", True)),
    )
    if not budget_exhausted:
        check_control()
    estimator.fit(features, targets)
    budget_exhausted = budget_exhausted or dependencies.monotonic() >= deadline
    prediction_payload = {}
    for index, target_column in enumerate(target_columns):
        predicted = predictions[:, index]
        prediction_payload[target_column] = predicted.tolist()
    winner_family_id = best_family.id
    algorithm_id = winner_family_id if params.get("algorithm_ids") else f"multioutput_{winner_family_id}"
    input_contract = {
        "task_type": task,
        "target_columns": target_columns,
        "input_columns": feature_columns,
        "cross_validation_folds": contract.cross_validation_folds,
        "random_seed": contract.random_seed,
    }
    preprocessing = {"feature_columns": feature_columns, "steps": ["median_imputation", "standard_scaling"], "fold_local": True}
    feature_schema = [{"name": str(name), "dtype": str(features[name].dtype)} for name in features.columns]
    target_schema = [
        {
            "name": name,
            "dtype": str(targets[name].dtype),
            "task": task,
            "classes": sorted(targets[name].dropna().unique().tolist(), key=str)
            if task == "multioutput_classification" else [],
        }
        for name in target_columns
    ]
    per_target_importance: dict[str, dict[str, float]] = {}
    importance_vectors: list[np.ndarray] = []
    for target_index, target_column in enumerate(target_columns):
        vector = _native_feature_importance(estimator.estimators_[target_index], len(feature_columns))
        if vector:
            values = np.asarray(vector, dtype=float)
            importance_vectors.append(values)
            per_target_importance[target_column] = {
                name: float(values[index]) for index, name in enumerate(feature_columns)
            }
        else:
            per_target_importance[target_column] = {}
    if importance_vectors:
        aggregate_importance = np.mean(np.vstack(importance_vectors), axis=0)
        aggregate_importance = aggregate_importance / aggregate_importance.sum()
        feature_importance = {
            name: float(aggregate_importance[index]) for index, name in enumerate(feature_columns)
        }
        feature_importance_source = "model_native"
    else:
        feature_importance = {}
        feature_importance_source = "unavailable"
    feature_importance_report = {
        "source": feature_importance_source,
        "by_feature": feature_importance,
        "per_target": per_target_importance,
        "unavailable_targets": [name for name, values in per_target_importance.items() if not values],
    }
    persisted_candidates = {}
    seen_candidate_bases: set[str] = set()
    for candidate in completed_candidates:
        family_id = candidate["family"].id
        base_candidate_id = family_id if params.get("algorithm_ids") else f"multioutput_{family_id}"
        if candidate is best_candidate:
            candidate_id = algorithm_id
        elif base_candidate_id in seen_candidate_bases or base_candidate_id == algorithm_id:
            candidate_id = f"{base_candidate_id}#trial-{candidate['trial']['number']}"
        else:
            candidate_id = base_candidate_id
        candidate["candidate_id"] = candidate_id
        seen_candidate_bases.add(base_candidate_id)
    for candidate in completed_candidates:
        candidate_family = candidate["family"]
        candidate_params = candidate["params"]
        family_id = candidate_family.id
        candidate_id = candidate["candidate_id"]
        candidate_model = _build_multioutput_estimator(
            task,
            candidate_family,
            candidate_params,
            class_weight=bool(params.get("class_weight", True)),
        )
        if candidate_id == winner_family_id:
            candidate_model = estimator
        else:
            candidate_model.fit(features, targets)
        candidate_target_importance: dict[str, dict[str, float]] = {}
        candidate_vectors: list[np.ndarray] = []
        for target_index, target_column in enumerate(target_columns):
            vector = _native_feature_importance(candidate_model.estimators_[target_index], len(feature_columns))
            if vector:
                values = np.asarray(vector, dtype=float)
                candidate_vectors.append(values)
                candidate_target_importance[target_column] = {name: float(values[index]) for index, name in enumerate(feature_columns)}
            else:
                candidate_target_importance[target_column] = {}
        if candidate_vectors:
            candidate_aggregate = np.mean(np.vstack(candidate_vectors), axis=0)
            candidate_aggregate = candidate_aggregate / candidate_aggregate.sum()
            candidate_feature_importance = {name: float(candidate_aggregate[index]) for index, name in enumerate(feature_columns)}
            candidate_importance_source = "model_native"
        else:
            candidate_feature_importance = {}
            candidate_importance_source = "unavailable"
        candidate_feature_importance_report = {
            "source": candidate_importance_source,
            "by_feature": candidate_feature_importance,
            "per_target": candidate_target_importance,
            "unavailable_targets": [name for name, values in candidate_target_importance.items() if not values],
        }
        with tempfile.TemporaryDirectory() as temporary:
            model_path = Path(temporary) / f"{job.id}-{candidate_id}-multioutput.joblib"
            joblib.dump({
                "model": candidate_model,
                "feature_schema": feature_schema,
                "target_schema": target_schema,
                "input_contract": input_contract,
                "preprocessing": preprocessing,
                "feature_importance": candidate_feature_importance,
                "feature_importance_report": candidate_feature_importance_report,
            }, model_path)
            model_artifact = artifact_service.create_from_file(
                job.project_id,
                model_path,
                f"{job.name}-{candidate_id}.joblib",
                "model",
                metadata={
                    "source": "automl",
                    "training_job_id": str(job.id),
                    "dataset_artifact_id": str(dataset.id),
                    "best_algorithm": family_id,
                    "best_candidate": candidate_id,
                    "candidate_id": candidate_id,
                    "input_contract": input_contract,
                },
            )
        persisted_candidates[candidate_id] = model_artifact
        candidate["trial"]["model_artifact_id"] = str(model_artifact.id)
    model_artifact = persisted_candidates[best_candidate["candidate_id"]]

    candidate_result_rows = [
        {
            "algorithm_id": candidate["candidate_id"],
            "name": candidate["candidate_id"],
            "status": "completed",
            "model_artifact_id": candidate["trial"]["model_artifact_id"],
            "per_target": candidate["per_target"],
            "aggregate": candidate["aggregate"],
            "params": candidate["params"],
            "training_time_seconds": candidate["trial"]["training_time_seconds"],
        }
        for candidate in completed_candidates
    ]
    completed_trial_numbers = {
        int(candidate["trial"]["number"])
        for candidate in completed_candidates
    }
    existing_result_ids = {str(row["algorithm_id"]) for row in candidate_result_rows}
    for trial in trials:
        if trial.get("status") == "completed" or int(trial.get("number", -1)) in completed_trial_numbers:
            continue
        candidate_result_id = str(trial.get("algorithm_id") or f"trial-{trial.get('number')}")
        if candidate_result_id in existing_result_ids:
            candidate_result_id = f"{candidate_result_id}#trial-{trial.get('number')}"
        existing_result_ids.add(candidate_result_id)
        candidate_result_rows.append({
            "algorithm_id": candidate_result_id,
            "name": candidate_result_id,
            "status": trial.get("status", "failed"),
            "params": trial.get("params", {}),
            "score": trial.get("score"),
            "training_time_seconds": trial.get("training_time_seconds", 0.0),
            "error_code": trial.get("error_code"),
            "error_type": trial.get("error_type"),
            "error_message": trial.get("error_message"),
        })
    job.metrics = {
        "task_type": task,
        "best_candidate": algorithm_id,
        "best_algorithm": algorithm_id,
        "best_model": {"algorithm_id": winner_family_id, "model_artifact_id": str(model_artifact.id), "aggregate": aggregate},
        "algorithm_results": candidate_result_rows,
        "all_results": candidate_result_rows,
        "per_target": per_target,
        "predictions": prediction_payload,
        "aggregate": aggregate,
        "feature_importance": feature_importance,
        "feature_importance_report": feature_importance_report,
        "cv_strategy": "iterative_stratified" if task == "multioutput_classification" else "kfold",
        "input_contract": input_contract,
        "preprocessing": preprocessing,
        "search": {
            "method": params.get("search_method", "default"),
            "strength": params.get("search_strength", "medium"),
            "time_budget": params.get("time_budget", 3600),
            "class_weight": bool(params.get("class_weight", True)),
            "n_estimators": base_estimators,
            "selected_algorithm": best_family.id,
            "selected_params": best_params,
            "selected_n_estimators": best_params.get("n_estimators"),
            "max_trials": requested_trials,
            "completed_trials": sum(item["status"] in {"complete", "completed"} for item in trials),
            "trials": trials,
            "budget_exhausted": budget_exhausted,
        },
        "prediction_source": "cross_validation",
        "auc_tier": auc_tier({name: item.get("auc") for name, item in per_target.items()}),
    }
    job.feature_schema = feature_schema
    job.target_schema = target_schema
    job.preprocessing = preprocessing
    job.automl_contract = {**(job.automl_contract or {}), **input_contract}
    job.model_path = artifact_service.storage_reference(model_artifact)
    job.model_artifact_id = model_artifact.id
    job.model_library_id = None
    job.status = "completed"
    job.finished_at = utcnow()
    job.heartbeat_at = utcnow()
    tracking.set_tags(parent.run_id, {
        "platform.best_candidate": algorithm_id,
        "platform.best_algorithm": algorithm_id,
        "platform.model_artifact_id": str(model_artifact.id),
    })
    tracking.end_run(parent.run_id, "FINISHED")
    db.commit()
    return AutoMLExecutionResult(str(job.id), "completed", algorithm_id)


def _build_anomaly_estimator(family, family_params: dict):
    """无监督候选 = 家族 builder 产出的完整管线（Imputer→Scaler→检测器）。"""
    return family.build("anomaly_detection", family_params)


def _anomaly_training_matrix(matrix: np.ndarray, family_id: str, *, random_seed: int) -> np.ndarray:
    """OC-SVM 训练成本随样本量平方级增长：超上限时按固定种子降采样。"""
    if family_id == "ocsvm" and len(matrix) > ANOMALY_OCSVM_MAX_TRAIN_ROWS:
        rng = np.random.default_rng(random_seed)
        rows = np.sort(rng.choice(len(matrix), size=ANOMALY_OCSVM_MAX_TRAIN_ROWS, replace=False))
        return matrix[rows]
    return matrix


def _trial_produced_result(status: object) -> bool:
    """trial 是否真正产出结果（进度计数口径，§B3）。

    运行期进度与终态 `progress.completed` 必须同一口径：只有真正跑出结果的
    trial 才算「完成」；failed/unavailable 只推进 attempted 计数。否则进度条
    会在终态从 100% 回退到「完成数」（trial 失败时 100% → ~50%）。
    """
    return str(status or "").strip().lower() in {"complete", "completed"}


def _detect_group_identity_columns(
    segments: Sequence[tuple[str | None, pd.DataFrame]],
    candidate_columns: Sequence[str],
    *,
    joint_frame: pd.DataFrame | None = None,
) -> list[str]:
    """识别「分组身份列」——联合段不得携带设备/工位身份（技术方案 §7.1）。

    判定只依赖分段结构（不看列名，确定、可复现）：

    - **R1 等价分组键**：列在每个段内取值恒定、且跨段取值不同 → 它与分组键
      一一对应（段内恒定 ⇒ 分不开段内样本；跨段不同 ⇒ 带身份信息）。工况列
      本身已在特征清洗阶段剔除，这里命中的是「每段一个常数」的身份派生列。
    - **R2 与工况轴交叉的身份轴**：列的每个取值都覆盖 ≥ANOMALY_SEGMENT_MIN_ROWS
      行（是「组」不是「测量」——沿用平台分组护栏的组规模语义），且其取值分组
      跨越 ≥2 个工况段、同时至少有一个段内取到多个取值 → 该列是独立于工况的
      分组轴（典型：用户选了别的工况列，device_id 与工况不正交、设备跨工况
      运行；此时联合段会学成「哪台设备」而非「共有正常形态」）。

    普通高方差数值特征不会命中：段内取值不恒定（R1 不成立）、取值近乎唯一
    （R2 的「每组足够大」不成立）。
    """
    if len(segments) < 2:
        return []
    identity: list[str] = []
    for column in candidate_columns:
        segment_values: list[set] = []
        for _label, segment_frame in segments:
            values = segment_frame[column].dropna()
            segment_values.append(set(pd.unique(values.to_numpy()).tolist()))
        sizes = [len(values) for values in segment_values]
        if all(size <= 1 for size in sizes):
            # R1：段内恒定 → 跨段取值不同即等价分组键
            representatives = [
                next(iter(values)) if values else None for values in segment_values
            ]
            if len({repr(value) for value in representatives}) > 1:
                identity.append(column)
            continue
        # R2：身份轴与工况轴交叉（先判交叉再算组规模，避免对每个候选列全量聚合）
        value_segments: dict[object, set[int]] = {}
        for index, values in enumerate(segment_values):
            for value in values:
                value_segments.setdefault(value, set()).add(index)
        if not any(len(indices) >= 2 for indices in value_segments.values()):
            continue
        counted_frame = joint_frame if joint_frame is not None else pd.concat(
            [segment_frame for _label, segment_frame in segments], ignore_index=True,
        )
        counts: dict[object, int] = {}
        for value, count in counted_frame[column].dropna().value_counts().items():
            counts[value] = counts.get(value, 0) + int(count)
        if len(counts) < 2:
            continue
        if min(counts.values()) < ANOMALY_SEGMENT_MIN_ROWS:
            continue
        identity.append(column)
    return identity


def _execute_anomaly_segment_job(
    *,
    job,
    db,
    artifact_service,
    dataset,
    segment_frame: pd.DataFrame,
    segment_label: str | None,
    feature_columns: list[str],
    removed_columns: dict,
    params: dict,
    task: str,
    contract,
    contamination: float,
    search_strength: str,
    method: str,
    requested_trials: int,
    families: tuple,
    deadline: float,
    check_control,
    parent,
    tracking,
    dependencies: AutoMLDependencies,
    progress_state: dict | None = None,
    dropped_nan_rows: int = 0,
) -> dict:
    """单段（全量或单工况）无监督训练评估（技术方案 §3.1-§3.3）。

    分片编排由外层 `_execute_anomaly_job` 负责（§6.3 工况分片）；本函数
    承接一段 frame 的完整流程：80/20 保留集 → 三类合成基准 → 双族搜索 →
    门禁冠军 → 段产物 payload（artifact 落盘由外层统一执行）。progress_state
    为外层共享进度计数（每 trial 落账递增，快照随 persist 持久化）。
    """
    features = segment_frame.loc[:, feature_columns]

    strength_estimators = {"light": 40, "medium": 80, "high": 160, "ultra": 320}
    # strength/grid 同样按「每算法」口径展开（2026-11-16 用户反馈）：grid 每
    # 族最多 requested_trials 个组合；strength 方法每族只有 1 组强度默认参数，
    # 展开后仍为每组 1 trial（强度档位本身即参数预设，无搜索空间可变）。
    trial_specs = (
        _build_trial_specs(
            families, method=method,
            max_trials=requested_trials * len(families),
            search_strength=search_strength,
        )
        if method in {"strength", "grid"}
        else []
    )

    # 正常数据 80/20 分割：80% 拟合，20% 正常保留集 + 三类合成异常注入基准。
    holdout_size = max(1, int(len(features) * ANOMALY_HOLDOUT_RATIO))
    indices = np.arange(len(features))
    train_index, holdout_index = train_test_split(
        indices, test_size=holdout_size, random_state=contract.random_seed,
    )
    train_matrix = features.iloc[np.sort(train_index)].to_numpy(dtype=float)
    holdout_matrix = features.iloc[np.sort(holdout_index)].to_numpy(dtype=float)
    benchmark = build_synthetic_benchmark(train_matrix, holdout_matrix, random_seed=contract.random_seed)

    def check_control():
        if dependencies.cancellation_requested:
            cancelled = dependencies.cancellation_requested(job.id)
        else:
            with dependencies.session_factory() as control_db:
                cancelled = control_db.query(TrainingJob.status).filter(
                    TrainingJob.id == job.id,
                ).scalar() == "cancel_requested"
        if cancelled:
            raise AutoMLCancelled("AutoML cancellation requested")
        if dependencies.monotonic() >= deadline:
            raise TimeoutError("AutoML time budget exceeded")
        job.heartbeat_at = utcnow()
        db.commit()

    def evaluate_candidate(
        estimator,
        *,
        with_stability: bool,
        train_override: np.ndarray | None = None,
    ) -> dict[str, object]:
        metrics = evaluate_anomaly_candidate(
            estimator,
            train_override if train_override is not None else train_matrix,
            holdout_matrix,
            benchmark,
            contamination=contamination,
            random_seed=contract.random_seed,
            compute_stability=with_stability,
        )
        if with_stability:
            # stability 缺测时门禁只含 auc/fpr；补测后重算完整门禁。
            metrics.update(evaluate_anomaly_gates(metrics, contamination=contamination))
        return metrics

    def persist_metrics_snapshot():
        snapshot: dict[str, object] = {
            "search": {
                "method": method,
                "strength": search_strength,
                # 展示口径 = 每算法预算 × 出场族数（每算法口径，2026-11-16）
                "max_trials": requested_trials * len(families),
                "per_family_trials": requested_trials,
                "completed_trials": sum(item.get("status") == "completed" for item in trials),
                "trials": trials,
                "budget_exhausted": False,
            },
        }
        if progress_state is not None:
            total = int(progress_state.get("total") or 0)
            completed = int(progress_state.get("completed") or 0)
            attempted = int(progress_state.get("attempted") or 0)
            display_completed = min(completed, total) if total else completed
            snapshot["progress"] = {
                "completed": display_completed,
                "attempted": attempted,
                "total": total,
                "percent": round(min(100.0, (completed / total) * 100), 2) if total else 0.0,
                "current_segment": progress_state.get("current_segment"),
                "current_algorithm": progress_state.get("current_algorithm"),
                "current_trial": progress_state.get("current_trial"),
                "search_method": method,
                "budget_exhausted": False,
            }
        job.metrics = snapshot
        job.heartbeat_at = utcnow()
        db.commit()

    def record_trial_progress(algorithm_id: object, *, produced_result: bool) -> None:
        """每条 trial 行落账后递增共享计数（列表/详情页进度实时更新）。

        口径（§B3）：`completed` 只数真正产出结果的 trial（status complete/
        completed），`attempted` 数所有已尝试的 trial（含 failed/unavailable）。
        运行期分子与终态 `progress.completed` 同口径 → 进度单调不回退。
        """
        if progress_state is None:
            return
        progress_state["attempted"] = int(progress_state.get("attempted") or 0) + 1
        if produced_result:
            progress_state["completed"] = int(progress_state.get("completed") or 0) + 1
        progress_state["current_algorithm"] = str(algorithm_id or "") or None
        progress_state["current_trial"] = len(trials)

    trials: list[dict[str, object]] = []
    runnable_specs: list[tuple[object, dict]] = []
    for family, family_params in trial_specs:
        try:
            family.build(task, family_params)
            runnable_specs.append((family, family_params))
        except AlgorithmUnavailable as error:
            trials.append({
                "number": len(trials),
                "algorithm_id": family.id,
                "params": family_params,
                "score": None,
                "status": "unavailable",
                "error_code": error.code,
            })
            record_trial_progress(family.id, produced_result=False)
    completed_candidates: list[dict[str, object]] = []
    budget_exhausted = False
    persist_metrics_snapshot()

    trial_metric_fields = ("synthetic_auc", "perturbation_recall", "normal_fpr")

    def completed_trial_row(family, family_params, metrics, training_time_seconds):
        return {
            "number": len(trials),
            "algorithm_id": family.id,
            "params": family_params,
            "score": float(metrics.get("score") or 0.0),
            "status": "completed",
            "metrics": {field: metrics.get(field) for field in trial_metric_fields}
            | {"stability": metrics.get("stability"), "gates_passed": bool(metrics.get("gates_passed"))},
            "training_time_seconds": training_time_seconds,
        }

    if trial_specs:
        # strength/grid：trial 计划在任务级展开，每个 trial 直接完整评估（含稳定性）。
        for family, family_params in runnable_specs:
            try:
                check_control()
            except TimeoutError:
                budget_exhausted = True
                break
            trial_started = time.perf_counter()
            try:
                estimator = _build_anomaly_estimator(family, family_params)
                metrics = evaluate_candidate(
                    estimator,
                    train_override=_anomaly_training_matrix(train_matrix, family.id, random_seed=contract.random_seed),
                    with_stability=True,
                )
            except (AutoMLCancelled, TimeoutError):
                raise
            except Exception as error:
                trials.append({
                    "number": len(trials),
                    "algorithm_id": family.id,
                    "params": family_params,
                    "score": None,
                    "status": "failed",
                    "training_time_seconds": time.perf_counter() - trial_started,
                    "error_code": "AUTOML_CANDIDATE_FAILED",
                    "error_type": type(error).__name__,
                    "error_message": str(error)[:300],
                })
                record_trial_progress(family.id, produced_result=False)
                persist_metrics_snapshot()
                continue
            trial_row = completed_trial_row(family, family_params, metrics, time.perf_counter() - trial_started)
            trials.append(trial_row)
            record_trial_progress(family.id, produced_result=True)
            completed_candidates.append({
                "trial": trial_row,
                "family": family,
                "params": dict(family_params),
                "metrics": metrics,
            })
            persist_metrics_snapshot()
    else:
        # random/bayesian/evolutionary：Optuna 按族搜索，trial 级不做稳定性校验，
        # 族冠军补测（与技术方案 §3.3 稳定性校验定位一致：冠军资格判定用）。
        # 强度预算 = 每算法口径（2026-11-16 用户反馈：选 3 个算法 + 轻度
        # 10 次应搜 30 次）：每个出场族各自跑满 requested_trials，段内总
        # trial = 强度次数 × 出场族数（监督分支保持「总量分摊」口径不变）。
        for family_index, family in enumerate(families):
            family_trial_count = requested_trials
            if family_trial_count < 1:
                continue
            remaining_seconds = max(0.001, deadline - dependencies.monotonic())
            persisted_trial_rows: list[dict] = []

            def on_trial(summary: TrialSummary, *, current_family=family):
                row = {
                    "number": len(trials),
                    "family_trial_number": summary.number,
                    "algorithm_id": current_family.id,
                    "params": summary.params,
                    "score": summary.score,
                    "status": summary.state,
                    "training_time_seconds": summary.duration_seconds,
                    "error_code": summary.error_code,
                    "intermediate_scores": summary.intermediate_scores,
                }
                trials.append(row)
                persisted_trial_rows.append(row)
                record_trial_progress(current_family.id, produced_result=_trial_produced_result(summary.state))
                persist_metrics_snapshot()

            try:
                family_result = dependencies.family_search(
                    family=family,
                    task=task,
                    features=_anomaly_training_matrix(train_matrix, family.id, random_seed=contract.random_seed),
                    target=None,
                    evaluation={"cross_validation_enabled": False, "cross_validation_folds": None},
                    config=SearchConfig(method=method, max_trials=family_trial_count, timeout_seconds=remaining_seconds),
                    catalog_index=family_index,
                    trial_callback=on_trial,
                    estimator_builder=lambda current_family, _task, trial_params: _build_anomaly_estimator(
                        current_family,
                        _apply_search_strength(current_family, dict(trial_params), search_strength, preserve_existing=True),
                    ),
                    estimator_evaluator=lambda estimator, **_kwargs: evaluate_candidate(
                        clone(estimator), with_stability=False,
                    )["score"],
                    monotonic=dependencies.monotonic,
                    fixed_params=(params.get("algorithm_params") or {}).get(family.id),
                )
            except (AutoMLCancelled, TimeoutError):
                raise
            except Exception as error:
                trials.append({
                    "number": len(trials),
                    "algorithm_id": family.id,
                    "params": {},
                    "score": None,
                    "status": "failed",
                    "training_time_seconds": 0.0,
                    "error_code": "AUTOML_CANDIDATE_FAILED",
                    "error_type": type(error).__name__,
                    "error_message": str(error)[:300],
                })
                record_trial_progress(family.id, produced_result=False)
                continue
            budget_exhausted = budget_exhausted or family_result.budget_exhausted
            if family_result.status != "completed" or family_result.best_estimator is None:
                if not persisted_trial_rows:
                    trials.append({
                        "number": len(trials),
                        "algorithm_id": family.id,
                        "params": {},
                        "score": None,
                        "status": family_result.status,
                        "training_time_seconds": family_result.training_time_seconds,
                        "error_code": family_result.error_code,
                        "error_message": family_result.error_message,
                    })
                    record_trial_progress(
                        family.id, produced_result=_trial_produced_result(family_result.status),
                    )
                continue
            best_params = _apply_search_strength(
                family, dict(family_result.best_params), search_strength, preserve_existing=True,
            )
            metrics = evaluate_candidate(family_result.best_estimator, with_stability=True)
            trial_row = completed_trial_row(
                family, best_params, metrics, family_result.training_time_seconds,
            )
            trials.append(trial_row)
            record_trial_progress(family.id, produced_result=True)
            completed_candidates.append({
                "trial": trial_row,
                "family": family,
                "params": best_params,
                "metrics": metrics,
            })
            persist_metrics_snapshot()
            if dependencies.monotonic() >= deadline:
                budget_exhausted = True
                break

    if not completed_candidates:
        if budget_exhausted:
            raise TimeoutError("AutoML time budget exceeded")
        raise AllCandidatesFailed("No anomaly detection trials completed")

    def anomaly_sort_key(candidate: dict[str, object]) -> tuple:
        metrics = candidate["metrics"]
        return (
            -float(metrics.get("synthetic_auc") or -1.0),
            -float(metrics.get("perturbation_recall") or -1.0),
            -float(metrics.get("stability") or -1.0),
            float(candidate["trial"].get("training_time_seconds") or float("inf")),
        )

    ranked_candidates = sorted(completed_candidates, key=anomaly_sort_key)
    eligible_candidates = [item for item in ranked_candidates if item["metrics"].get("gates_passed")]
    if not eligible_candidates:
        top = ranked_candidates[0]["metrics"]
        raise AllCandidatesFailed(
            "所有候选未通过无监督验收门禁（synthetic_auc≥0.85、normal_fpr≤contamination×1.5、stability≥0.8）；"
            f"最优候选 synthetic_auc={float(top.get('synthetic_auc') or 0.0):.4f}, "
            f"normal_fpr={float(top.get('normal_fpr') or 0.0):.4f}, "
            f"stability={top.get('stability')}"
        )
    best_candidate = eligible_candidates[0]
    best_family = best_candidate["family"]
    best_params = best_candidate["params"]

    # 冠军最终拟合与最终评估严格一致：评估函数幂等重拟合全量训练矩阵。
    if not budget_exhausted:
        check_control()
    best_estimator = _build_anomaly_estimator(best_family, best_params)
    final_metrics = evaluate_candidate(
        best_estimator,
        train_override=_anomaly_training_matrix(train_matrix, best_family.id, random_seed=contract.random_seed),
        with_stability=True,
    )
    budget_exhausted = budget_exhausted or dependencies.monotonic() >= deadline
    algorithm_id = best_family.id if params.get("algorithm_ids") else f"anomaly_{best_family.id}"
    input_contract = {
        "task_type": task,
        "target_columns": [],
        "input_columns": feature_columns,
        "cross_validation_folds": 0,
        "random_seed": contract.random_seed,
        "contamination": contamination,
    }
    preprocessing = {
        "feature_columns": feature_columns,
        "removed_columns": removed_columns,
        "steps": ["median_imputation", "standard_scaling"],
        "holdout_ratio": ANOMALY_HOLDOUT_RATIO,
        "ocsvm_max_train_rows": ANOMALY_OCSVM_MAX_TRAIN_ROWS,
        # 行级清洗留痕（2026-12-01）：剔除含 NaN 的不完整记录数——部署推理
        # 侧同列缺失走 median_imputation，与训练侧「记录剔除」口径的差异
        # 必须可见（避免「训练没见过缺失值、推理默默填充」的误判）。
        "dropped_nan_rows": int(dropped_nan_rows),
    }
    feature_schema = [{"name": str(name), "dtype": str(features[name].dtype)} for name in features.columns]
    evaluation = {
        "synthetic_auc": final_metrics.get("synthetic_auc"),
        "perturbation_recall": final_metrics.get("perturbation_recall"),
        "normal_fpr": final_metrics.get("normal_fpr"),
        "stability": final_metrics.get("stability"),
        "detection_recall_per_class": final_metrics.get("detection_recall_per_class"),
        "acceptance_gates": final_metrics.get("acceptance_gates"),
        "threshold_score": final_metrics.get("threshold_score"),
        "calibrated_threshold": final_metrics.get("calibrated_threshold"),
        "synthetic_class_sizes": final_metrics.get("synthetic_class_sizes"),
        "score_histograms": final_metrics.get("score_histograms"),
    }
    score_stats = {
        "task_type": task,
        "algorithm_id": best_family.id,
        "contamination": contamination,
        "threshold_score": float(final_metrics.get("threshold_score") or 0.0),
        "calibrated_threshold": float(final_metrics.get("calibrated_threshold") or 0.0),
        "calibration": final_metrics.get("calibration"),
        "synthetic_auc": float(final_metrics.get("synthetic_auc") or 0.0),
        "normal_fpr": float(final_metrics.get("normal_fpr") or 0.0),
        "stability": float(final_metrics.get("stability") or 0.0),
        "feature_columns": feature_columns,
        "random_seed": contract.random_seed,
    }
    # 结果行按算法族合并（2026-11-16 用户反馈：模型结果表同算法多 trial 拆成
    # `族#trial-N` 独立行导致显示混乱、详情弹窗「超参数搜索记录」全空）——
    # 对齐监督分支 _family_summary 口径：每族一行（族最佳 trial 的指标/参数，
    # ranked_candidates 已按 anomaly_sort_key 优→劣排序），行内 trials 保留
    # 该族全部 trial 留痕（含 failed/pruned），供详情弹窗渲染搜索记录。
    candidates_by_family: dict[str, list[dict]] = {}
    for candidate in ranked_candidates:
        candidates_by_family.setdefault(str(candidate["family"].id), []).append(candidate)
    trials_by_family: dict[str, list[dict]] = {}
    for trial in trials:
        trials_by_family.setdefault(str(trial.get("algorithm_id") or ""), []).append(trial)

    def anomaly_trial_view(trial_row: dict) -> dict:
        trial_metrics = trial_row.get("metrics") if isinstance(trial_row.get("metrics"), dict) else {}
        return {
            "number": trial_row.get("number"),
            "state": trial_row.get("status"),
            "score": trial_row.get("score"),
            "synthetic_auc": trial_metrics.get("synthetic_auc"),
            "perturbation_recall": trial_metrics.get("perturbation_recall"),
            "normal_fpr": trial_metrics.get("normal_fpr"),
            "stability": trial_metrics.get("stability"),
            "gates_passed": trial_metrics.get("gates_passed"),
            "params": trial_row.get("params"),
            "duration_seconds": trial_row.get("training_time_seconds"),
            "error_code": trial_row.get("error_code"),
        }

    candidate_result_rows = []
    for family in families:
        family_candidates = candidates_by_family.get(family.id) or []
        family_trials = trials_by_family.get(family.id) or []
        if not family_candidates and not family_trials:
            # 族不可用（AlgorithmUnavailable）或无 trial 记录：不出行
            continue
        best = family_candidates[0] if family_candidates else None
        best_trial_metrics = (best["trial"].get("metrics") or {}) if best else {}
        candidate_result_rows.append({
            "algorithm_id": family.id,
            "name": family.display_name,
            "status": "completed" if best else "failed",
            "params": dict(best["params"]) if best else dict(family_trials[0].get("params") or {}),
            "best_params": dict(best["params"]) if best else None,
            "score": best["trial"].get("score") if best else None,
            "best_score": best["trial"].get("score") if best else None,
            "metrics": dict(best_trial_metrics) if best else None,
            "synthetic_auc": best_trial_metrics.get("synthetic_auc"),
            "perturbation_recall": best_trial_metrics.get("perturbation_recall"),
            "normal_fpr": best_trial_metrics.get("normal_fpr"),
            "stability": best_trial_metrics.get("stability"),
            "gates_passed": bool(best_trial_metrics.get("gates_passed")) if best else None,
            "completed_trials": sum(_trial_produced_result(item.get("status")) for item in family_trials),
            "pruned_trials": sum(item.get("status") == "pruned" for item in family_trials),
            "failed_trials": sum(item.get("status") == "failed" for item in family_trials),
            "training_time_seconds": round(
                sum(float(item.get("training_time_seconds") or 0.0) for item in family_trials), 6,
            ),
            "error_code": None if best else (family_trials[0].get("error_code") if family_trials else "AUTOML_CANDIDATE_FAILED"),
            "error_message": None if best else (family_trials[0].get("error_message") if family_trials else None),
            "trials": [anomaly_trial_view(item) for item in family_trials],
        })

    model_artifact = None
    stats_artifact = None
    with tempfile.TemporaryDirectory() as temporary:
        model_path = Path(temporary) / f"{job.id}-anomaly_model.joblib"
        joblib.dump({
            "model": best_estimator,
            "feature_schema": feature_schema,
            "target_schema": [],
            "input_contract": input_contract,
            "preprocessing": preprocessing,
            "score_stats": score_stats,
            "threshold_policy": {
                "threshold_score": score_stats["threshold_score"],
                "calibrated_threshold": score_stats["calibrated_threshold"],
                "contamination": contamination,
                "persisted": True,
            },
        }, model_path)
        model_artifact = artifact_service.create_from_file(
            job.project_id,
            model_path,
            f"{job.name}-{algorithm_id}.joblib",
            "model",
            metadata={
                "source": "automl",
                "training_job_id": str(job.id),
                "dataset_artifact_id": str(dataset.id),
                "best_algorithm": best_family.id,
                "best_candidate": algorithm_id,
                "candidate_id": algorithm_id,
                "input_contract": input_contract,
                "paradigm": "unsupervised",
            },
        )
        stats_path = Path(temporary) / f"{job.id}-score_stats.json"
        stats_path.write_text(json.dumps(score_stats, ensure_ascii=False, indent=2), encoding="utf-8")
        stats_artifact = artifact_service.create_from_file(
            job.project_id,
            stats_path,
            f"{job.name}-score_stats.json",
            "report",
            metadata={
                "source": "automl",
                "training_job_id": str(job.id),
                "kind": "anomaly_score_stats",
                "best_candidate": algorithm_id,
            },
        )

    job.metrics = {
        "task_type": task,
        "paradigm": "unsupervised",
        "best_candidate": algorithm_id,
        "best_algorithm": best_family.id,
        "best_model": {
            "algorithm_id": best_family.id,
            "model_artifact_id": str(model_artifact.id),
            "aggregate": {
                "synthetic_auc": evaluation["synthetic_auc"],
                "normal_fpr": evaluation["normal_fpr"],
                "stability": evaluation["stability"],
            },
        },
        "score_artifact_id": str(stats_artifact.id),
        "algorithm_results": candidate_result_rows,
        "all_results": candidate_result_rows,
        "aggregate": {
            "synthetic_auc": evaluation["synthetic_auc"],
            "normal_fpr": evaluation["normal_fpr"],
            "stability": evaluation["stability"],
        },
        "evaluation": evaluation,
        "cv_strategy": "synthetic_benchmark",
        "input_contract": input_contract,
        "preprocessing": preprocessing,
        "search": {
            "method": method,
            "strength": search_strength,
            "time_budget": params.get("time_budget", 3600),
            "n_estimators": strength_estimators[search_strength],
            "selected_algorithm": best_family.id,
            "selected_params": best_params,
            "max_trials": requested_trials * len(families),
            "per_family_trials": requested_trials,
            "completed_trials": sum(item.get("status") in {"complete", "completed"} for item in trials),
            "trials": trials,
            "budget_exhausted": budget_exhausted,
        },
        "prediction_source": "synthetic_benchmark",
    }
    return {
        "algorithm_id": algorithm_id,
        "segment_rows": int(len(segment_frame)),
        "best_family": best_family,
        "best_params": best_params,
        "best_estimator": best_estimator,
        "feature_schema": feature_schema,
        "input_contract": input_contract,
        "preprocessing": preprocessing,
        "evaluation": evaluation,
        "score_stats": score_stats,
        "candidate_result_rows": candidate_result_rows,
        "trials": trials,
        "budget_exhausted": budget_exhausted,
        "model_artifact": model_artifact,
        "stats_artifact": stats_artifact,
    }


def _execute_anomaly_job(
    *,
    job,
    db,
    artifact_service,
    dataset,
    frame: pd.DataFrame,
    params: dict,
    task: str,
    parent,
    tracking,
    dependencies: AutoMLDependencies,
) -> AutoMLExecutionResult:
    """无监督异常检测编排（技术方案 §3.1-§3.3 + §6.3 工况分片）。

    无 condition_column：单段全量（M1 行为）。带 condition_column（§6.3 分
    片建模）：按工况值切分，每段独立完整流程与独立 artifact，冠军取最差
    段（synthetic_auc 最低——任一工况不可用即整体不可用）；段护栏
    ≥ANOMALY_SEGMENT_MIN_ROWS 行（§6.6E 统一 200），不足段并入默认段并留痕。
    """
    from app.services.automl_search import AutoMLContract, validate_target_columns

    contamination = normalize_anomaly_contamination(params.get("contamination"))
    # 镜像互斥在引擎侧同样强制：params 携带目标列（绕过 API 直发任务）时
    # 合同构造即拒绝（技术方案 §2.1「合同镜像强制」）。
    params_targets = list(params.get("target_columns") or ([params.get("target_column")] if params.get("target_column") else []))
    contract = AutoMLContract(
        task_type=task,
        target_columns=params_targets,
        input_columns=params.get("input_columns"),
        cross_validation_folds=0,
        contamination=contamination,
    )
    validate_target_columns(frame, task, params_targets)
    feature_columns = resolve_automl_feature_columns(
        frame, None, params.get("input_columns"),
        excluded_columns=params.get("excluded_columns"),
    )
    removed_columns: dict[str, str] = {}

    condition_column = str(params.get("condition_column") or "").strip() or None
    if condition_column and condition_column not in frame.columns:
        condition_column = None  # 分组列缺失时静默降级单段（与回流自愈同语义）
    fleet_mode = str(params.get("fleet_mode") or "").strip()

    # 机群共享模式必须带分组列（§B18 / §7.1）：没有 condition_column 时
    # 「联合段」无从谈起，引擎若静默退化成普通单段训练，调用方拿到的是一台
    # 「看起来成功」的机群基线——机群共享模型根本没建。故此处明确失败。
    if fleet_mode == "shared" and not condition_column:
        raise ValueError("AUTOML_ANOMALY_FLEET_SHARED_REQUIRES_CONDITION_COLUMN")

    # 工况分片列不进特征（§7.1「设备 ID 列必须从特征剔除」，第七轮 [高]）：
    # condition_column 只作分组键——fleet_shared 联合段跨设备合并时该列若
    # 留在特征里会成为全局模型的可判别特征（检测器学「哪台设备」而非
    # 「共有正常形态」），违反方案 §7.1 前提。
    #
    # **剔除必须早于数据质量清洗**（B16/B17，2026-11-15 第十一轮）：
    # ① 若晚于清洗——工况列本身是 CONSTANT / 全 NaN 时会先被清洗摘走，
    #    removed_columns 记成 constant / all_nan 而非 condition_column
    #    （留痕失真：读的人看不出这列是被「当工况列」剔除的）；
    # ② 若晚于清洗——「至少一个可用数值特征」护栏会把工况列算作可用特征，
    #    护栏放行后再剔除，可能剩 0 列特征却不报错（下游才炸）。
    if condition_column and condition_column in feature_columns:
        feature_columns.remove(condition_column)
        removed_columns[str(condition_column)] = "condition_column"

    # 无监督特征专项清洗（方案 §3.4 S2）：全 NaN 列与常数列毒害距离模型，直接剔除。
    # 标识符类列（ID/序号）同剔：唯一值≈全行且量级巨大（如 2.1e18 的主键序号）
    # ——进入合成异常构造会在 numpy uniform 内部整数换算时溢出，报「high - low
    # range exceeds valid bounds」（任务 c3cbd2fc 实测）；对无监督模型也是纯噪声。
    usable_columns: list[str] = []
    for column in feature_columns:
        values = frame[column]
        if not values.notna().any():
            removed_columns[str(column)] = "all_nan"
        elif values.nunique(dropna=True) <= 1:
            removed_columns[str(column)] = "constant"
        else:
            notna = values.dropna()
            if (
                values.nunique(dropna=True) / max(1, len(notna)) > 0.98
                and float(notna.abs().max()) > 1e12
            ):
                removed_columns[str(column)] = "identifier_like"
                continue
            usable_columns.append(column)
    feature_columns = usable_columns
    if not feature_columns:
        raise ValueError("AutoML anomaly detection requires at least one usable numeric feature column")
    features = frame.loc[:, feature_columns].dropna()
    # 行级 NaN 剔除（2026-12-01，任务 c3cbd2fc 二段根因）：含部分 NaN 的列
    # （如单轴工位的「二轴实际扭矩」55.6% NaN）会被上面列级清洗当可用特征
    # 放行，但 NaN 会在合成基准统计（min/max/quantile）传播成 NaN 区间，
    # uniform(nan, nan) 报「high - low range exceeds valid bounds」；下游
    # iforest/ocsvm 的 fit 同样不接受 NaN。处置=剔除不完整记录并留痕（不
    # 填充——中位数填充会为缺失行批量造值，违反「不造数据」口径）。
    dropped_nan_rows = int(len(frame) - len(features))
    if len(features) < ANOMALY_MIN_ROWS:
        raise ValueError(
            f"AutoML anomaly detection requires at least {ANOMALY_MIN_ROWS} rows, got {len(features)}"
            + (f" ({dropped_nan_rows} rows dropped for missing values)" if dropped_nan_rows else "")
        )

    strength_estimators = {"light": 40, "medium": 80, "high": 160, "ultra": 320}
    search_strength = str(params.get("search_strength", "medium")).lower()
    if search_strength not in strength_estimators:
        raise ValueError("AUTOML_SEARCH_CONFIG_INVALID")
    method = str(params.get("search_method") or "strength")
    if method == "multi_fidelity":
        # Hyperband 资源 rung 是 int 语义，与 OC-SVM（nu 为 float）不匹配（方案 §4.5）。
        raise ValueError("AUTOML_ANOMALY_METHOD_UNSUPPORTED")
    deadline = dependencies.monotonic() + float(params.get("time_budget", 3600))
    requested_trials = int(params.get("max_trials") or SEARCH_STRENGTH_TRIALS[search_strength])
    families = resolve_algorithm_families(list(params.get("algorithm_ids") or []), task=task)

    # AE 出场策略（2026-11-16 用户产品决策）：用户显式选择的算法必须在所选
    # 强度下全部出场（界面「轻度（每算法 10 次）」按选择的算法数计费，选 3 个
    # 算法就该搜 3×N 次）——不再按强度静默剔除 AE；AE 单 trial 成本高（万行
    # ×20 特征 ≈ 12s）的风险由 time_budget 截止线兜底。
    # 交互提示（同决策）：界面在轻度/中度强度下对 AE 给出耗时提示（AutoMLPage）。

    def check_control():
        if dependencies.cancellation_requested:
            cancelled = dependencies.cancellation_requested(job.id)
        else:
            with dependencies.session_factory() as control_db:
                cancelled = control_db.query(TrainingJob.status).filter(
                    TrainingJob.id == job.id,
                ).scalar() == "cancel_requested"
        if cancelled:
            raise AutoMLCancelled("AutoML cancellation requested")
        if dependencies.monotonic() >= deadline:
            raise TimeoutError("AutoML time budget exceeded")
        job.heartbeat_at = utcnow()
        db.commit()

    # 分段切分（§6.3 分片，护栏 §6.6E 统一 ≥200）：按工况值 groupby，段
    # ≥ANOMALY_SEGMENT_MIN_ROWS 行；不足段行并入默认段（label=None）并留痕。
    # 单段模式（无工况列）= 全量一段。
    segments: list[tuple[str | None, pd.DataFrame]] = []
    merged_note: dict | None = None
    if condition_column:
        condition_values = frame.loc[features.index, condition_column]
        large_masks: list[tuple[str, pd.Series]] = []
        small_frames: list[pd.DataFrame] = []
        for value, group in features.groupby(condition_values):
            label = f"{condition_column}={value}"
            if len(group) >= ANOMALY_SEGMENT_MIN_ROWS:
                large_masks.append((label, group.index))
            else:
                small_frames.append(group)
        for label, index in large_masks:
            segments.append((label, features.loc[index]))
        if small_frames:
            default_frame = pd.concat(small_frames)
            if len(default_frame) >= ANOMALY_MIN_ROWS:
                segments.append((None, default_frame))
                merged_note = {
                    "merged_small_segments": len(small_frames),
                    "rows": int(len(default_frame)),
                }
            elif segments:
                merged_note = {"merged_small_segments": len(small_frames), "rows": int(len(default_frame)), "dropped": True}
    else:
        segments.append((None, features))

    # 机群共享模式：分组列必须真的能切出段（否则联合段无从谈起）——与缺列
    # 同样明确失败，不静默退化成普通单段训练（§B18）。
    if fleet_mode == "shared" and not segments:
        raise ValueError("AUTOML_ANOMALY_FLEET_SHARED_REQUIRES_CONDITION_COLUMN")

    # fleet 共享段意图提前判定（联合段预算进 progress.total 估算）。
    fleet_shared = (
        str(params.get("fleet_mode") or "") == "shared"
        and bool(condition_column)
        and bool(segments)
    )

    def _anomaly_planned_trials(max_trials_value: int) -> int:
        """段级 trial 总数估算（progress.total 口径）：每算法预算口径——
        strength/grid 按 spec 展开数（unavailable 族也会落 trial 行），
        optuna 系 = 强度次数 × 出场族数。"""
        if method in {"strength", "grid"}:
            specs = _build_trial_specs(
                families, method=method,
                max_trials=max_trials_value * len(families),
                search_strength=search_strength,
            )
            return len(specs)
        return max_trials_value * len(families)

    progress_total = _anomaly_planned_trials(requested_trials) * len(segments)
    if fleet_shared:
        progress_total += _anomaly_planned_trials(max(1, requested_trials // 2))
    progress_state: dict = {
        # completed = 已产出结果的 trial 数（与终态 progress.completed 同口径，
        # §B3）；attempted = 已尝试的 trial 数（含 failed/unavailable）。
        "completed": 0,
        "attempted": 0,
        "total": progress_total,
        "current_segment": None,
        "current_algorithm": None,
        "current_trial": None,
    }

    def _anomaly_progress_view() -> dict:
        total = int(progress_state["total"] or 0)
        completed = int(progress_state["completed"] or 0)
        attempted = int(progress_state.get("attempted") or 0)
        # 显示口径 clamp：估算偏差时 optuna 实跑可超预算（如 55/45），
        # 进度条视角封顶 total；真实完成数保留在 search.completed_trials。
        display_completed = min(completed, total) if total else completed
        return {
            "completed": display_completed,
            "attempted": attempted,
            "total": total,
            "percent": round(min(100.0, (completed / total) * 100), 2) if total else 0.0,
            "current_segment": progress_state["current_segment"],
            "current_algorithm": progress_state["current_algorithm"],
            "current_trial": progress_state["current_trial"],
            "search_method": method,
            "budget_exhausted": False,
        }

    def _persist_anomaly_progress_snapshot() -> None:
        job.metrics = {
            "task_type": task,
            "paradigm": "unsupervised",
            "search": {
                "method": method,
                "strength": search_strength,
                # 展示口径 = 每算法预算 × 出场族数（每算法口径，2026-11-16）
                "max_trials": requested_trials * len(families),
                "per_family_trials": requested_trials,
                "completed_trials": 0,
                "trials": [],
                "budget_exhausted": False,
            },
            "progress": _anomaly_progress_view(),
        }
        job.heartbeat_at = utcnow()
        db.commit()

    segment_payloads: list[dict] = []
    budget_exhausted = False
    total_trials: list[dict] = []
    for segment_label, segment_frame in segments:
        progress_state["current_segment"] = segment_label
        progress_state["current_algorithm"] = None
        progress_state["current_trial"] = None
        _persist_anomaly_progress_snapshot()
        payload = _execute_anomaly_segment_job(
            job=job,
            db=db,
            artifact_service=artifact_service,
            dataset=dataset,
            segment_frame=segment_frame,
            segment_label=segment_label,
            feature_columns=feature_columns,
            removed_columns=removed_columns,
            params=params,
            task=task,
            contract=contract,
            contamination=contamination,
            search_strength=search_strength,
            method=method,
            requested_trials=requested_trials,
            families=families,
            deadline=deadline,
            check_control=check_control,
            parent=parent,
            tracking=tracking,
            dependencies=dependencies,
            progress_state=progress_state,
            dropped_nan_rows=dropped_nan_rows,
        )
        segment_payloads.append({"segment": segment_label, **payload})
        total_trials.extend(payload["trials"])
        budget_exhausted = budget_exhausted or payload["budget_exhausted"]

    # 全局共享段（技术方案 §7.1「全局共享检测器+设备级标定」，三期 M8/B 架构）：
    # fleet_mode="shared" 时在段循环后追加「联合段」——合并全部工位数据训练
    # 一个全局模型（condition_value=None 通配兜底），与各工位独立模型并存。
    # 挂载语义（§7.5 原文「B 主+A 兜底」）：各工位 fpr 超 1.5×contamination
    # 标 unfit（该工位 bundle 不挂载，其请求路由到全局通配兜底）；fit 工位
    # 挂独立模型。训练成本：联合段=全数据一次训练（时间约 ×2，文档注明）。
    fleet_global_note: dict | None = None
    if fleet_shared:
        # B20（§6.3 护栏语义）：联合段语料 = 该工况列下的**全量**数据。
        # 段行数护栏（ANOMALY_SEGMENT_MIN_ROWS）的作用是「不训练很多个独立
        # 模型」，不是把数据排除在共享模型之外——否则小段工位的正常数据在
        # 全局兜底模型里直接消失（全局基线覆盖的设备少于现实）。
        merged_frame = features.reset_index(drop=True)
        # B2（§7.1「设备 ID 列必须从特征中剔除」）：全局模型学的是「同型设备
        # 共有的正常联合分布」，不是「哪台设备」。condition_column 之外的设备/
        # 工位身份列（用户选了别的工况列时它仍在 input_columns 里）必须从联合段
        # 特征中剔除——只在联合段生效，各工位段保持原样（那里身份列恒定、无害）。
        group_identity_columns = _detect_group_identity_columns(
            segments, feature_columns, joint_frame=merged_frame,
        )
        global_feature_columns = [
            column for column in feature_columns if column not in set(group_identity_columns)
        ]
        # 联合段用自己的 removed_columns 副本：避免污染各工位段已落盘的
        # 预处理留痕（段级 feature set 保持与改动前逐字一致）。
        global_removed_columns = {
            **removed_columns,
            **{str(column): "group_identity" for column in group_identity_columns},
        }
        if not global_feature_columns:
            # 联合段特征被身份列清空 → 无可用数值特征：跳过联合段并留痕，
            # 不让整个任务失败（各工位独立模型仍可用，仅失去通配兜底）。
            fleet_global_note = {
                "skipped": True,
                "reason": "no_usable_numeric_feature_column",
                "removed_columns": {
                    str(column): "group_identity" for column in group_identity_columns
                },
            }
        elif len(merged_frame) >= ANOMALY_MIN_ROWS:
            progress_state["current_segment"] = f"{condition_column}=__FLEET_GLOBAL__"
            progress_state["current_algorithm"] = None
            progress_state["current_trial"] = None
            _persist_anomaly_progress_snapshot()
            global_payload = _execute_anomaly_segment_job(
                job=job,
                db=db,
                artifact_service=artifact_service,
                dataset=dataset,
                segment_frame=merged_frame,
                segment_label=f"{condition_column}=__FLEET_GLOBAL__",
                feature_columns=global_feature_columns,
                removed_columns=global_removed_columns,
                params=params,
                task=task,
                contract=contract,
                contamination=contamination,
                search_strength=search_strength,
                method=method,
                requested_trials=max(1, requested_trials // 2),
                families=families,
                deadline=deadline,
                check_control=check_control,
                parent=parent,
                tracking=tracking,
                dependencies=dependencies,
                progress_state=progress_state,
                dropped_nan_rows=dropped_nan_rows,
            )
            global_payload["segment"] = f"{condition_column}=__FLEET_GLOBAL__"
            global_payload["fleet_global"] = True
            segment_payloads.append({"segment": f"{condition_column}=__FLEET_GLOBAL__", **global_payload})
            total_trials.extend(global_payload["trials"])
            fleet_global_note = {
                "skipped": False,
                "rows": int(len(merged_frame)),
                "feature_columns": list(global_feature_columns),
                "removed_columns": {
                    str(column): "group_identity" for column in group_identity_columns
                },
            }
        else:
            fleet_global_note = {
                "skipped": True,
                "reason": "insufficient_rows",
                "rows": int(len(merged_frame)),
            }

    # 汇总冠军 = 最差段（synthetic_auc 最低——任一工况不可用即整体不可用，
    # §6.3 分片口径；单段时即该段自身）。全局段（__FLEET_GLOBAL__）是通配
    # 兜底，不参与冠军竞争。
    fleet_global_payload = next(
        (item for item in segment_payloads if item.get("fleet_global")), None,
    )
    champion_candidates = [
        item for item in segment_payloads if not item.get("fleet_global")
    ] or segment_payloads
    champion_payload = min(
        champion_candidates,
        key=lambda item: float(item["evaluation"]["synthetic_auc"] or 0.0),
    )

    best = champion_payload
    algorithm_id = best["algorithm_id"]
    evaluation = best["evaluation"]
    input_contract = best["input_contract"]
    preprocessing = best["preprocessing"]
    feature_schema = best["feature_schema"]
    candidate_result_rows = best["candidate_result_rows"]
    trials = total_trials
    model_artifact = best["model_artifact"]
    stats_artifact = best["stats_artifact"]

    condition_rows = [
        {
            "segment": item["segment"],
            "synthetic_auc": item["evaluation"]["synthetic_auc"],
            "normal_fpr": item["evaluation"]["normal_fpr"],
            "stability": item["evaluation"]["stability"],
            "rows": item["segment_rows"],
        }
        for item in segment_payloads
    ]

    # 算法结果按「算法 × 工况段」展开（2026-11-16 用户反馈：分片任务里每个
    # 算法在每个工况各有一个最优模型，应逐段呈现——如 2 段 × 3 族 = 6 行，
    # 而不是只显示冠军段的 3 行族对比）。单段任务（无工况列）保持每族一行、
    # 不带 segment 字段，与既有展示/测试兼容。注册挂载链路不变：段级冠军
    # 仍走 condition_bundles（每工况一条），本展开只是展示层语义。
    if len(segment_payloads) > 1:
        expanded_result_rows: list[dict] = []
        for item in segment_payloads:
            for row in item["candidate_result_rows"]:
                expanded_result_rows.append({
                    **row,
                    "segment": item["segment"],
                    "condition_value": (
                        None if item["segment"].endswith("__FLEET_GLOBAL__")
                        else item["segment"].split("=", 1)[1]
                    ),
                    "fleet_global": bool(item.get("fleet_global")),
                    "segment_champion": item is champion_payload,
                })
    else:
        expanded_result_rows = candidate_result_rows

    job.metrics = {
        "task_type": task,
        "paradigm": "unsupervised",
        "best_candidate": algorithm_id,
        "best_algorithm": best["best_family"].id,
        "best_model": {
            "algorithm_id": best["best_family"].id,
            "model_artifact_id": str(model_artifact.id),
            "aggregate": {
                "synthetic_auc": evaluation["synthetic_auc"],
                "normal_fpr": evaluation["normal_fpr"],
                "stability": evaluation["stability"],
            },
        },
        "score_artifact_id": str(stats_artifact.id),
        "algorithm_results": expanded_result_rows,
        "all_results": expanded_result_rows,
        "aggregate": {
            "synthetic_auc": evaluation["synthetic_auc"],
            "normal_fpr": evaluation["normal_fpr"],
            "stability": evaluation["stability"],
        },
        "evaluation": evaluation,
        "cv_strategy": "synthetic_benchmark",
        "input_contract": input_contract,
        "preprocessing": preprocessing,
        "condition_column": condition_column,
        "condition_segments": condition_rows,
        # 分片 bundle 清单（M7 注册挂载的数据基础）：每工况独立 artifact，
        # 换模时为每段注册版本并以 condition_value 标注 target
        "condition_bundles": [
            {
                # 全局段（__FLEET_GLOBAL__ 后缀）→ condition_value=None（通配
                # 兜底，路由未命中工位由它接管）；普通段 → 工况值
                "condition_value": (
                    None if item["segment"].endswith("__FLEET_GLOBAL__")
                    else item["segment"].split("=", 1)[1]
                ),
                "model_artifact_id": str(item["model_artifact"].id),
                "stats_artifact_id": str(item["stats_artifact"].id),
                "synthetic_auc": item["evaluation"]["synthetic_auc"],
                "rows": item["segment_rows"],
                # 段级 unfit 标记（§7.5 护栏）：fpr 超 1.5×contamination 的
                # 工位段挂载时跳过（由全局通配兜底），并留痕供独立建模决策
                "unfit": bool(
                    (item.get("evaluation") or {}).get("normal_fpr", 0.0)
                    > contamination * ANOMALY_ACCEPTANCE_FPR_TOLERANCE
                ),
                "fleet_global": bool(item.get("fleet_global")),
                # 段级特征/剔除留痕（§7.1 B2）：联合段剔除的分组身份列在这里
                # 可见（removed_columns 理由 = group_identity），各工位段不受影响
                "feature_columns": list((item.get("input_contract") or {}).get("input_columns") or []),
                "removed_columns": dict((item.get("preprocessing") or {}).get("removed_columns") or {}),
            }
            for item in segment_payloads if item["segment"]
        ],
        **({"condition_merged_note": merged_note} if merged_note else {}),
        **({"fleet_global_note": fleet_global_note} if fleet_global_note else {}),
        "search": {
            "method": method,
            "strength": search_strength,
            "time_budget": params.get("time_budget", 3600),
            "n_estimators": strength_estimators[search_strength],
            "selected_algorithm": best["best_family"].id,
            "selected_params": best["best_params"],
            "max_trials": requested_trials * len(families),
            "per_family_trials": requested_trials,
            "completed_trials": sum(_trial_produced_result(item.get("status")) for item in trials),
            "trials": trials,
            "budget_exhausted": budget_exhausted,
        },
        "prediction_source": "synthetic_benchmark",
        # 终态进度（与有监督同形状，镜像 1163 行）：total 为段级预算估算口径，
        # completed 显示口径封顶 total（真实数在 search.completed_trials）。
        # 计数口径与运行期分子一致（§B3）：只数真正产出结果的 trial → 进度条
        # 运行期→终态单调不回退，终态值 == 运行期分子。
        "progress": {
            "completed": min(
                sum(_trial_produced_result(item.get("status")) for item in trials),
                int(progress_state["total"] or 0),
            ) or sum(_trial_produced_result(item.get("status")) for item in trials),
            "attempted": int(progress_state.get("attempted") or 0),
            "total": int(progress_state["total"] or 0) or sum(
                _trial_produced_result(item.get("status")) for item in trials
            ),
            "percent": 100.0,
            "current_segment": best["segment"],
            "current_algorithm": algorithm_id,
            "current_trial": None,
            "search_method": method,
            "budget_exhausted": budget_exhausted,
        },
    }
    job.feature_schema = feature_schema
    job.target_schema = []
    job.preprocessing = preprocessing
    job.automl_contract = {**(job.automl_contract or {}), **input_contract}
    job.model_path = artifact_service.storage_reference(model_artifact)
    job.model_artifact_id = model_artifact.id
    job.model_library_id = None
    job.status = "completed"
    job.finished_at = utcnow()
    job.heartbeat_at = utcnow()
    tracking.set_tags(parent.run_id, {
        "platform.best_candidate": algorithm_id,
        "platform.best_algorithm": best["best_family"].id,
        "platform.model_artifact_id": str(model_artifact.id),
        "platform.paradigm": "unsupervised",
    })
    tracking.end_run(parent.run_id, "FINISHED")
    db.commit()
    return AutoMLExecutionResult(str(job.id), "completed", algorithm_id)


def execute_automl_job(
    job_id,
    *,
    candidates: Sequence[AutoMLCandidate] | None = None,
    dependencies: AutoMLDependencies | None = None,
) -> AutoMLExecutionResult:
    dependencies = dependencies or AutoMLDependencies()
    job_uuid = uuid.UUID(str(job_id))
    with dependencies.session_factory() as claim_db:
        if not claim_training_job(
            claim_db,
            job_uuid,
            task_id=dependencies.task_id,
            worker_id=dependencies.worker_id,
        ):
            return AutoMLExecutionResult(str(job_uuid), "skipped")

    tracking = None
    parent = None
    db = dependencies.session_factory()
    try:
        job = db.query(TrainingJob).filter(TrainingJob.id == job_uuid).one()
        experiment = db.query(Experiment).filter(Experiment.id == job.experiment_id).one()
        tracking = dependencies.tracking_factory()
        parent = tracking.start_run(
            experiment.mlflow_experiment_id,
            run_name=job.name,
            tags={
                "platform.project_id": str(job.project_id),
                "platform.job_id": str(job.id),
                "platform.run_type": "automl",
            },
        )
        job.mlflow_run_id = parent.run_id
        db.commit()

        artifact_service = dependencies.artifact_service_factory(db)
        dataset = artifact_service.resolve(
            job.dataset_artifact_id,
            job.project_id,
            expected_type="dataset",
        )
        with artifact_service.materialize(
            dataset.id,
            job.project_id,
            expected_type="dataset",
        ) as dataset_path:
            frame = read_automl_dataset(dataset_path)
        params = dict(job.params or {})
        # S2a 划分接线（B2-G1）：显式传 dataset_split_id 时按 development 行过滤；
        # 盲测段永不进训练（发布终验/不回退由 S2b 消费）。缺省 = 现状路径零变化
        # （20% 随机分层 seed 42 红线）。
        dataset_split_id = params.get("dataset_split_id")
        if dataset_split_id:
            from app.services.dataset_splitting import (
                filter_frame_by_roles,
                load_role_indices,
            )

            split_roles = load_role_indices(db, dataset_split_id)
            frame = filter_frame_by_roles(frame, split_roles, "development")
        # E15 标签质量门（补齐路线第二批）：最近一致性轮 κ 低于阈值 → 停止训练
        # 并提示疑似标签量（三批复审 U28：门函数此前存在但从未接入训练链路）。
        # 无一致性轮的项目不拦（向后安全）。
        from app.services.consistency import label_quality_gate

        label_gate = label_quality_gate(db, project_id=job.project_id)
        if label_gate.get("stopped"):
            job.status = "failed"
            job.error_message = (
                f"LABEL_QUALITY_GATE_STOPPED: 最近一致性轮 κ={label_gate.get('kappa_average')}"
                f" 低于阈值 {label_gate.get('kappa_threshold')}"
                f"，待仲裁 {label_gate.get('pending_arbitrations', 0)} 条"
                "（round " + str(label_gate.get("round_id")) + "）"
            )
            db.commit()
            return {"stopped_by": "label_quality_gate", **label_gate}
        target_column = params.get("target_column")
        task = normalize_task_type(params.get("task", "classification"))
        target_columns = list(params.get("target_columns") or [target_column])
        if task == "anomaly_detection":
            return _execute_anomaly_job(
                job=job,
                db=db,
                artifact_service=artifact_service,
                dataset=dataset,
                frame=frame,
                params=params,
                task=task,
                parent=parent,
                tracking=tracking,
                dependencies=dependencies,
            )
        if task.startswith("multioutput_"):
            return _execute_multioutput_job(
                job=job,
                db=db,
                artifact_service=artifact_service,
                dataset=dataset,
                frame=frame,
                params=params,
                task=task,
                parent=parent,
                tracking=tracking,
                dependencies=dependencies,
            )
        requested_input_columns = params.get("input_columns")
        feature_columns = resolve_automl_feature_columns(
            frame,
            target_column,
            requested_input_columns,
            excluded_columns=params.get("excluded_columns"),
        )
        prepared = frame.dropna(subset=[target_column, *feature_columns])
        features = prepared.loc[:, feature_columns]
        target = prepared[target_column]
        target_classes = None
        if task == "classification":
            encoder = LabelEncoder()
            target = encoder.fit_transform(target.astype(str))
            target_classes = encoder.classes_.tolist()
        if features.empty or len(features) < 10:
            raise ValueError("AutoML requires numeric features and at least ten rows")

        evaluation = normalize_evaluation_config(
            params.get("cross_validation_enabled", True),
            params.get("cross_validation_folds", 5),
        )
        params.setdefault("task_snapshot", {"task": task, "target_columns": target_columns, "random_seed": 42, "cv_strategy": "stratified" if task == "classification" else "kfold"})
        if params.get("search_contract") == "optuna_v1":
            return _execute_optuna_job(
                job=job,
                db=db,
                tracking=tracking,
                parent=parent,
                artifact_service=artifact_service,
                dataset=dataset,
                features=features,
                target=target,
                target_column=target_column,
                target_classes=target_classes,
                task=task,
                params=params,
                evaluation=evaluation,
                dependencies=dependencies,
            )

        configured_candidates = (
            tuple(candidates)
            if candidates is not None
            else resolve_candidates(task, params.get("candidate_ids"))
        )
        if not configured_candidates:
            raise ValueError("AutoML requires at least one candidate")
        scoring = "accuracy" if task == "classification" else "r2"
        scorer = get_scorer(scoring)
        cv = None
        if evaluation["cross_validation_enabled"]:
            cv = (
                StratifiedKFold(
                    n_splits=int(evaluation["cross_validation_folds"]),
                    shuffle=True,
                    random_state=42,
                )
                if task == "classification"
                else KFold(
                    n_splits=int(evaluation["cross_validation_folds"]),
                    shuffle=True,
                    random_state=42,
                )
            )
        successes = []
        candidate_results: list[dict] = []
        candidate_metrics: dict[str, tuple[float | None, float | None]] = {}
        total_candidates = len(configured_candidates)
        job.metrics = {
            "evaluation": evaluation,
            "progress": {"completed": 0, "total": total_candidates, "percent": 0},
            "all_results": [],
        }
        job.heartbeat_at = utcnow()
        db.commit()
        for index, candidate in enumerate(configured_candidates):
            if dependencies.cancellation_requested and dependencies.cancellation_requested(job.id):
                raise AutoMLCancelled("AutoML cancellation requested")
            with dependencies.session_factory() as control_db:
                if control_db.query(TrainingJob.status).filter(
                    TrainingJob.id == job.id,
                ).scalar() == "cancel_requested":
                    raise AutoMLCancelled("AutoML cancellation requested")
            child = tracking.start_run(
                experiment.mlflow_experiment_id,
                run_name=candidate.name,
                tags={"platform.candidate": candidate.name},
                parent_run_id=parent.run_id,
            )
            started = time.perf_counter()
            try:
                estimator = candidate.factory()
                tracking.log_params(child.run_id, {**candidate.params, **evaluation})
                if cv is not None:
                    scores = cross_val_score(
                        estimator,
                        features,
                        target,
                        cv=cv,
                        scoring=scoring,
                        error_score="raise",
                    )
                    score = float(scores.mean())
                else:
                    train_features, test_features, train_target, test_target = train_test_split(
                        features,
                        target,
                        test_size=0.2,
                        random_state=42,
                        stratify=target if task == "classification" else None,
                    )
                    estimator.fit(train_features, train_target)
                    score = float(scorer(estimator, test_features, test_target))
                if not math.isfinite(score):
                    raise ValueError("Candidate score is not finite")
                auc = f1 = recall_minority = None
                if task == "classification":
                    try:
                        auc, f1, recall_minority = classification_metrics(
                            estimator,
                            # Keep the DataFrame schema: custom estimators and
                            # feature-name-aware sklearn pipelines may require
                            # column labels during metric evaluation.
                            features=features,
                            target=np.asarray(target),
                            evaluation=evaluation,
                        )
                    except (TypeError, ValueError, RuntimeError):
                        auc, f1, recall_minority = None, None, None
                    candidate_metrics[candidate.name] = (auc, f1, recall_minority)
                duration = time.perf_counter() - started
                tracking.log_metrics(child.run_id, {
                    "cv_score" if cv is not None else "holdout_score": score,
                }, step=0)
                tracking.set_tags(child.run_id, {"platform.duration_seconds": duration})
                tracking.end_run(child.run_id, "FINISHED")
                successes.append((score, index, candidate, child.run_id))
                candidate_results.append({
                    "name": candidate.name,
                    "score": score,
                    "auc": auc,
                    "f1": f1,
                    "recall_minority": recall_minority,
                    "training_time_seconds": duration,
                    "status": "completed",
                })
            except Exception as error:
                duration = time.perf_counter() - started
                tracking.set_tags(child.run_id, {
                    "platform.duration_seconds": duration,
                    "platform.error_type": type(error).__name__,
                    "platform.error_message": str(error),
                })
                tracking.end_run(child.run_id, "FAILED")
                candidate_results.append({
                    "name": candidate.name,
                    "score": None,
                    "training_time_seconds": duration,
                    "status": "failed",
                    "error_code": type(error).__name__,
                    "error_message": str(error),
                })
            completed_candidates = index + 1
            job.metrics = {
                "evaluation": evaluation,
                "progress": {
                    "completed": completed_candidates,
                    "total": total_candidates,
                    "percent": round((completed_candidates / total_candidates) * 100, 2),
                },
                "all_results": candidate_results,
            }
            job.heartbeat_at = utcnow()
            db.commit()

        if dependencies.cancellation_requested and dependencies.cancellation_requested(job.id):
            raise AutoMLCancelled("AutoML cancellation requested")
        if not successes:
            raise AllCandidatesFailed("All AutoML candidates failed")
        best_score, _index, best_candidate, best_child_run_id = max(
            successes,
            key=lambda item: automl_metric_sort_key(
                auc=candidate_metrics.get(item[2].name, (None, None))[0],
                f1=candidate_metrics.get(item[2].name, (None, None))[1],
                accuracy=item[0],
                duration=next(
                    result["training_time_seconds"]
                    for result in candidate_results
                    if result.get("name") == item[2].name
                ),
                catalog_index=item[1],
            ),
        )
        if dependencies.cancellation_requested and dependencies.cancellation_requested(job.id):
            raise AutoMLCancelled("AutoML cancellation requested")
        winner = best_candidate.factory()
        winner.fit(features, target)
        if dependencies.cancellation_requested and dependencies.cancellation_requested(job.id):
            raise AutoMLCancelled("AutoML cancellation requested")
        winner_auc, winner_f1, winner_recall_minority = candidate_metrics.get(
            best_candidate.name, (None, None, None),
        )
        with tempfile.TemporaryDirectory() as temporary:
            model_path = Path(temporary) / f"{job.id}.joblib"
            joblib.dump({
                "model": winner,
                "feature_schema": [
                    {"name": str(name), "dtype": str(features[name].dtype)}
                    for name in features.columns
                ],
                "target_schema": {
                    "name": target_column,
                    "dtype": str(target.dtype),
                    "task": task,
                    "classes": target_classes,
                },
            }, model_path)
            model_artifact = artifact_service.create_from_file(
                job.project_id,
                model_path,
                f"{job.name}.joblib",
                "model",
                metadata={
                    "source": "automl",
                    "training_job_id": str(job.id),
                    "dataset_artifact_id": str(dataset.id),
                    "mlflow_run_id": parent.run_id,
                    "best_candidate": best_candidate.name,
                    "best_score": best_score,
                    "evaluation": evaluation,
                },
            )

        job.status = "completed"
        final_results = [
            result for result in candidate_results if result.get("status") == "completed"
        ]
        final_results.sort(
            key=lambda item: automl_metric_order_key(
                auc=item.get("auc"),
                f1=item.get("f1"),
                accuracy=item.get("score"),
                duration=item.get("training_time_seconds"),
                catalog_index=next(index for index, candidate in enumerate(configured_candidates) if candidate.name == item["name"]),
            ),
        )
        job.metrics = {
            "best_score": best_score,
            "best_candidate": best_candidate.name,
            "evaluation": evaluation,
            "progress": {"completed": total_candidates, "total": total_candidates, "percent": 100},
            "best_model": {
                "name": best_candidate.name,
                "score": best_score,
                "auc": winner_auc,
                "f1": winner_f1,
                "recall_minority": winner_recall_minority,
            },
            "all_results": final_results,
        }
        job.model_path = artifact_service.storage_reference(model_artifact)
        job.model_artifact_id = model_artifact.id
        job.model_library_id = None
        job.finished_at = utcnow()
        job.heartbeat_at = utcnow()
        tracking.log_metrics(parent.run_id, {"best_score": best_score}, step=0)
        tracking.set_tags(parent.run_id, {
            "platform.best_child_run_id": best_child_run_id,
            "platform.best_candidate": best_candidate.name,
            "platform.model_artifact_id": str(model_artifact.id),
        })
        tracking.end_run(parent.run_id, "FINISHED")
        db.commit()
        return AutoMLExecutionResult(str(job_uuid), "completed", best_candidate.name)
    except Exception as error:
        db.rollback()
        if tracking is not None and parent is not None:
            try:
                tracking.end_run(parent.run_id, "FAILED")
            except Exception:
                logger.warning("mlflow end_run(FAILED) failed for %s, run left dangling", parent.run_id, exc_info=True)
        error_code = (
            "AUTOML_CANCELLED"
            if isinstance(error, AutoMLCancelled)
            else
            "AUTOML_TIME_BUDGET_EXCEEDED"
            if isinstance(error, TimeoutError)
            else
            "AUTOML_ALL_CANDIDATES_FAILED"
            if isinstance(error, AllCandidatesFailed)
            else "AUTOML_ALL_ALGORITHMS_FAILED"
            if isinstance(error, AllFamilySearchesFailed)
            else "AUTOML_FAILED"
        )
        with dependencies.session_factory() as failed_db:
            failed = failed_db.query(TrainingJob).filter(TrainingJob.id == job_uuid).first()
            if failed is not None:
                failed.status = "cancelled" if isinstance(error, AutoMLCancelled) else "failed"
                failed.error_code = error_code
                failed.error_message = str(error)
                failed.error_details = {
                    "exception_type": type(error).__name__,
                    "message": str(error),
                    "budget_exhausted": isinstance(error, TimeoutError),
                }
                metrics = dict(failed.metrics or {})
                progress = dict(metrics.get("progress") or {})
                progress["budget_exhausted"] = isinstance(error, TimeoutError)
                metrics["progress"] = progress
                search = dict(metrics.get("search") or {})
                search["budget_exhausted"] = isinstance(error, TimeoutError)
                metrics["search"] = search
                failed.metrics = metrics
                failed.finished_at = utcnow()
                failed_db.commit()
        return AutoMLExecutionResult(
            str(job_uuid),
            "cancelled" if isinstance(error, AutoMLCancelled) else "failed",
            error_code=error_code,
        )
    finally:
        db.close()
