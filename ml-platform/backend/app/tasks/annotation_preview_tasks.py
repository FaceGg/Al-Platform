"""Durable preview execution for generic annotation tasks."""

import uuid
import hashlib
import json
import logging
import re
import threading
import time
import traceback
from dataclasses import asdict
from types import SimpleNamespace

import pandas as pd
from sqlalchemy import and_, or_

from app.database import SessionLocal

logger = logging.getLogger(__name__)

# 聚类失败的中文错误映射（预览失败信息向用户透出，向导直接显示）
_CLUSTER_ERROR_MESSAGES = {
    "FEATURE_IMPORTANCE_UNAVAILABLE": (
        "该模型不支持特征重要性聚类：无监督模型没有特征重要性。"
        "请改用「原始数据列」聚类（默认），或选择监督模型。"
    ),
    "CLUSTER_FEATURE_MISSING": "所选模型特征空间与数据不匹配：特征重放后仍缺少模型所需生成列。",
    "CLUSTER_INPUT_INVALID": "源数据数值列存在缺失或非法值（如无限大、无限小），缺失已按列中位数补齐；若仍失败请更换数据版本。",
    "CLUSTER_TOO_FEW_ROWS": "弃用不合规样本后可用样本不足 3 条，请更换数据版本或检查数据质量。",
    "CLUSTER_DEGENERATE_FEATURE_SPACE": "加权特征空间退化（所有行向量相同），无法聚类。请更换数据版本。",
    "CLUSTER_INPUT_EMPTY": "源数据没有可参与聚类的数值行，请更换数据版本。",
}
from app.models.data_version import DatasetSample, DatasetSchemaColumn, DatasetSchemaColumn
from app.models.labeling import AnnotationStrategyArtifact
from app.models.platform_models import AnnotationTaskPreview, AnnotationTaskPreviewSample, GenericAnnotationTask
from app.services.annotation_strategies import (
    StrategyConfigError,
    _artifact_model_package,
    _replay_feature_frame,
    apply_preview_annotation_strategy,
    build_streaming_cluster_artifact_from_package,
)
from app.services.annotation_task_state import (
    current_annotation_task_snapshot,
    mark_preview_completed,
    record_annotation_preview_progress,
)
from app.services.annotation_scope import iter_scope_batches, scope_count
from app.services.weighted_clustering import (
    InputContract,
    _persist_cluster_model_bundle,
    assign_clusters_from_artifact,
    build_weighted_clusters_streaming,
    cluster_artifact_from_payload,
)
from app.services.operation_lifecycle import claim_operation, heartbeat_operation, complete_operation, fail_operation
from app.tasks.annotation_execution_tasks import enqueue_annotation_execution
from app.tasks.celery_app import celery_app
from app.config import settings


_PREVIEW_BATCH_SIZE = 500


def _chunks(values, size=_PREVIEW_BATCH_SIZE):
    for start in range(0, len(values), size):
        yield values[start:start + size]


def _dataset_sample_batches(db, dataset_version_id, sample_ids):
    for sample_id_batch in _chunks(sample_ids):
        if not sample_id_batch:
            continue
        yield db.query(DatasetSample).filter(
            DatasetSample.dataset_version_id == dataset_version_id,
            DatasetSample.sample_id.in_(sample_id_batch),
        ).order_by(
            DatasetSample.row_index.asc(),
            DatasetSample.id.asc(),
        ).limit(len(sample_id_batch)).all()


def _source_rows_for_sample_ids(db, dataset_version_id, sample_ids):
    """Materialize one bounded source slice in frozen scope order.

    values 兼容两种存储形态：列名字典（新）与按 schema 列序数组（旧上传路径，
    dict(数组) 会 TypeError）——统一归一成「列名→值」字典后返回，下游聚类/
    推理/策略按列名字典消费。"""
    schema_names = [
        column.name for column in db.query(DatasetSchemaColumn)
        .filter_by(dataset_version_id=dataset_version_id)
        .order_by(DatasetSchemaColumn.position)
        # 平台宽表 200 列上限，1000 为远超上限的防御性 LIMIT（有界查询守卫要求）
        .limit(1000)
        .all()
    ]
    source_rows = [
        row
        for batch in _dataset_sample_batches(db, dataset_version_id, sample_ids)
        for row in batch
    ]
    rows_by_id = {str(row.sample_id): row for row in source_rows}
    rows = {}
    for sample_id in sample_ids:
        row = rows_by_id.get(str(sample_id))
        values = row.values if row is not None else None
        if isinstance(values, dict):
            rows[str(sample_id)] = dict(values)
        elif isinstance(values, list):
            rows[str(sample_id)] = dict(zip(schema_names, values))
        else:
            rows[str(sample_id)] = dict(values or {})
    return source_rows, rows_by_id, rows


def _numeric_source_columns(db, dataset_version_id) -> list[str]:
    """源数据版本里可参与聚类的数值列（按 schema 顺序；字符串/时间/ID 列除外）。"""
    numeric = {"int", "float", "int32", "float32", "int64", "float64"}
    columns = (
        db.query(DatasetSchemaColumn)
        .filter_by(dataset_version_id=dataset_version_id)
        .order_by(DatasetSchemaColumn.position)
        # 平台宽表 200 列上限，1000 为远超上限的防御性 LIMIT（有界查询守卫要求）
        .limit(1000)
        .all()
    )
    return [
        column.name for column in columns
        if str(column.dtype).strip().lower() in numeric
        # 标识列（ID/主键/序号等）取值几乎行行不同，参与距离聚类会吞掉全部信号
        and not _IDENTIFIER_COLUMN_PATTERN.search(column.name)
    ]


# 标识类列名模式：ID 前缀、主键、序号、编号、时间戳类（数值列剔除用）
_IDENTIFIER_COLUMN_PATTERN = re.compile(r"^ID[\s(（-]|主键|序号|编号|单号|时间戳")


def _cluster_batch_frame(db, dataset_version_id, schema_names: list[str], sample_id_batch: list[str]) -> pd.DataFrame:
    """取一页源数据并归一成「列名→值」帧。values 兼容两种存储形态：
    列名字典（新）与按 schema 列序数组（旧上传路径）——数组形态直接
    from_dict 会把数组当列值导致 AttributeError/CLUSTERING_FAILED。"""
    _, _, source_values = _source_rows_for_sample_ids(db, dataset_version_id, sample_id_batch)
    rows: dict[str, dict] = {}
    for sample_id, values in source_values.items():
        if isinstance(values, dict):
            rows[sample_id] = values
        elif isinstance(values, list):
            rows[sample_id] = dict(zip(schema_names, values))
        else:
            rows[sample_id] = dict(values or {})
    return pd.DataFrame.from_dict(rows, orient="index")


def _existing_cluster_discovery_artifact(db, task_id, task_revision, config_hash):
    """Reuse frozen centers on a retry instead of fitting or searching again."""
    strategy_artifact = db.query(AnnotationStrategyArtifact).filter_by(
        task_id=task_id,
        task_revision=task_revision,
        config_hash=config_hash,
    ).one_or_none()
    if strategy_artifact is None:
        return None
    payload = dict(strategy_artifact.artifact or {})
    if payload.get("configuration_complete") is not False:
        return None
    cluster_payload = payload.get("cluster_artifact")
    if not isinstance(cluster_payload, dict):
        raise StrategyConfigError("cluster discovery artifact is invalid", "CLUSTER_ARTIFACT_INVALID")
    try:
        return cluster_artifact_from_payload(cluster_payload), cluster_payload
    except ValueError as error:
        raise StrategyConfigError("cluster discovery artifact is invalid", "CLUSTER_ARTIFACT_INVALID") from error


def _preview_sample_batches(db, preview_id):
    marker = None
    while True:
        query = db.query(AnnotationTaskPreviewSample).filter_by(preview_id=preview_id)
        if marker is not None:
            query = query.filter(or_(
                AnnotationTaskPreviewSample.sample_id > marker.sample_id,
                and_(
                    AnnotationTaskPreviewSample.sample_id == marker.sample_id,
                    AnnotationTaskPreviewSample.id > marker.id,
                ),
            ))
        rows = query.order_by(
            AnnotationTaskPreviewSample.sample_id.asc(),
            AnnotationTaskPreviewSample.id.asc(),
        ).limit(_PREVIEW_BATCH_SIZE).all()
        if not rows:
            return
        yield rows
        marker = rows[-1]


def enqueue_annotation_preview(task_id, preview_id, owner_id):
    """Dispatch through the same durable worker in local and Celery runtimes."""
    args = (str(task_id), str(preview_id), str(owner_id))
    if settings.task_backend == "celery":
        return execute_annotation_preview.delay(*args)
    threading.Thread(target=execute_annotation_preview.run, args=args, daemon=True).start()
    return SimpleNamespace(id=str(preview_id))


@celery_app.task(bind=True, name="ml_platform.execute_annotation_preview")
def execute_annotation_preview(self, task_id: str, preview_id: str, owner_id: str):
    task_uuid = uuid.UUID(task_id)
    preview_uuid = uuid.UUID(preview_id)
    owner_uuid = uuid.UUID(owner_id)
    session_factory = SessionLocal
    session_resource = session_factory()
    context_exit = None
    # 心跳线程停止信号：函数顶部初始化（finally 引用；not_found/PREVIEW_STALE
    # 等早退路径也在 finally 之前经过此处）
    heartbeat_stop = threading.Event()
    if not hasattr(session_resource, "query") and hasattr(session_resource, "__enter__"):
        db = session_resource.__enter__()
        context_exit = session_resource.__exit__
    else:
        db = session_resource
    # Tests inject a shared Session through a lambda; do not close that caller-owned
    # session. The production sessionmaker is always closed in the finally block.
    close_db = hasattr(session_factory, "kw")
    try:
        task = db.query(GenericAnnotationTask).filter_by(id=task_uuid, owner_id=owner_uuid).one_or_none()
        preview = db.query(AnnotationTaskPreview).filter_by(id=preview_uuid, task_id=task_uuid).one_or_none()
        if task is None or preview is None:
            return {"status": "not_found", "preview_id": preview_id}
        if preview.task_revision != task.task_revision:
            return {"status": "invalid_request", "preview_id": preview_id, "error": "PREVIEW_STALE"}
        operation_id = preview.operation_id
        worker_id = f"annotation-preview:{getattr(getattr(self, 'request', None), 'id', None) or preview_id}"
        try:
            if operation_id is None:
                raise ValueError("OPERATION_NOT_FOUND")
            if not claim_operation(db, operation_id, worker_id, 300):
                return {"status": "not_claimed", "preview_id": preview_id, "operation_id": str(operation_id) if operation_id else None}
            # 独立心跳线程（2026-12-07 UMAP 实证）：拟合段（UMAP/KMeans 数分钟
            # 纯计算）没有逐批回调，on_batch 心跳断档 → 300s 租约过期 → 恢复
            # 节拍反复重派（attempt 涨到 5 仍完不成，每次从头重拟合）。改用
            # 后台线程每 60s 心跳（独立 DB 会话，勿跨线程共用主会话）。

            def _heartbeat_loop() -> None:
                while not heartbeat_stop.wait(60):
                    hb_db = SessionLocal()
                    try:
                        heartbeat_operation(hb_db, operation_id, worker_id, 300)
                        hb_db.commit()
                    except Exception:
                        logger.warning("preview heartbeat failed", exc_info=True)
                    finally:
                        hb_db.close()

            heartbeat_thread = threading.Thread(target=_heartbeat_loop, daemon=True)
            heartbeat_thread.start()
            snapshot = current_annotation_task_snapshot(db, task)
            record_annotation_preview_progress(
                db,
                task_uuid,
                preview_uuid,
                owner_uuid,
                status="running",
                # 重跑同一预览行（durable operation 复位重派）时进度单调：
                # 已有更高进度不能回写 10 触发 PREVIEW_PROGRESS_REGRESSION
                # （2026-12-04 实测 UMAP 重试即炸此坑）
                progress=max(10, int(preview.progress or 0)),
                summary={
                    "sample_scope_count": scope_count(
                        db,
                        task,
                        task_revision=preview.task_revision,
                        snapshot=snapshot,
                    ),
                    "visible_columns": snapshot.get("visible_columns", []),
                },
            )
            sample_scope_count = scope_count(
                db,
                task,
                task_revision=preview.task_revision,
                snapshot=snapshot,
            )

            # 真实进度回写（2026-12-04 用户反馈「恒 10% 直接完成」）：此前只有
            # 开跑 10% 与完成 100% 两次写入。按已完成批次计数线性映射真实进度，
            # ≥2s 节流防写风暴，失败不影响预览主流程。
            _PROGRESS_MIN_INTERVAL = 2.0
            progress_state = {"value": max(10, int(preview.progress or 0)), "last_write": time.monotonic()}

            def record_stream_progress(target: int, *, force: bool = False) -> None:
                try:
                    now = time.monotonic()
                    if not force and now - progress_state["last_write"] < _PROGRESS_MIN_INTERVAL:
                        return
                    clamped = max(progress_state["value"], min(98, int(target)))
                    if clamped == progress_state["value"]:
                        return
                    record_annotation_preview_progress(
                        db,
                        task_uuid,
                        preview_uuid,
                        owner_uuid,
                        status="running",
                        progress=clamped,
                    )
                    progress_state["value"] = clamped
                    progress_state["last_write"] = now
                except Exception:
                    # 进度写入失败（含 PREVIEW_PROGRESS_REGRESSION 竞态）不致命
                    logger.warning("preview progress write failed", exc_info=True)

            def progress_on_batches(base: int, span: int):
                """批次计数→线性进度闭包。返回 on_batch 回调；计数按 on_batch
                总触发次数归一（流式聚类读取遍+加权遍各触发一次≈2×批数）。"""
                total_ticks = max(1, 2 * -(-sample_scope_count // _PREVIEW_BATCH_SIZE))
                ticks = {"count": 0}

                def on_batch() -> None:
                    heartbeat_operation(db, operation_id, worker_id, 300)
                    ticks["count"] += 1
                    record_stream_progress(base + int(span * min(1.0, ticks["count"] / total_ticks)))

                def on_phase(phase: str) -> None:
                    # 阶段切换立即写：拟合段（选 K/聚类/UMAP）无逐批回调，
                    # 不强写会一直停在最后一个节流值（2026-12-04 用户实测卡 10%）
                    if phase == "fitting":
                        record_stream_progress(base + span, force=True)

                return on_batch, on_phase

            def frozen_scope_batches():
                yield from iter_scope_batches(
                    db,
                    task,
                    task_revision=preview.task_revision,
                    snapshot=snapshot,
                    batch_size=_PREVIEW_BATCH_SIZE,
                )

            visible_columns = list(snapshot.get("visible_columns", []))
            summary = {
                "sample_count": sample_scope_count,
                "visible_columns": snapshot.get("visible_columns", []),
                "label_columns": [column.get("machine_key") for column in (snapshot.get("label_schema") or {}).get("columns", [])],
                "source_rows_found": 0,
            }
            strategy_artifact = None
            configuration = snapshot.get("configuration", {})
            if task.mode == "automatic":
                # Every automatic strategy advances source retrieval, model
                # inference, frozen decisions, and preview rows in the same
                # bounded source slices. Cluster discovery adds repeatable
                # read-only passes before this final assignment pass.
                heartbeat_operation(db, operation_id, worker_id, 300)
                model_package = None
                if configuration.get("model_artifact_id") is not None:
                    model_package = _artifact_model_package(
                        db,
                        task.project_id,
                        configuration.get("model_artifact_id"),
                    )

                cluster_discovery = bool(configuration.get("clustering")) and bool(
                    configuration.get("cluster_discovery")
                )
                # 聚类特征来源：raw=原始数据列（默认，直接对源数据数值列等权聚类，
                # 不依赖模型与重要性）；model=模型特征空间（按模型重要性加权，缺
                # S2 生成列时特征重放补齐；无监督模型无特征重要性→明确报错）
                cluster_source = str(configuration.get("cluster_source") or "raw")
                schema_names = [
                    column.name for column in db.query(DatasetSchemaColumn)
                    .filter_by(dataset_version_id=task.dataset_version_id)
                    .order_by(DatasetSchemaColumn.position).all()
                ]
                frozen_cluster_artifact = None
                frozen_cluster_payload = None
                if cluster_discovery and (model_package is not None or cluster_source == "raw"):
                    existing = _existing_cluster_discovery_artifact(
                        db,
                        task.id,
                        preview.task_revision,
                        preview.config_hash,
                    )
                    if existing is not None:
                        frozen_cluster_artifact, frozen_cluster_payload = existing
                    elif cluster_source == "raw":
                        numeric_columns = _numeric_source_columns(db, task.dataset_version_id)
                        if len(numeric_columns) < 2:
                            raise StrategyConfigError(
                                "raw clustering needs at least two numeric source columns",
                                "CLUSTER_INPUT_INVALID",
                            )

                        def cluster_source_batches():
                            for scope_batch in frozen_scope_batches():
                                sample_id_batch = [sample_id for sample_id, _ in scope_batch]
                                yield tuple(sample_id_batch), _cluster_batch_frame(
                                    db, task.dataset_version_id, schema_names, sample_id_batch,
                                )

                        try:
                            # build_weighted_clusters_streaming 返回单个 ClusterArtifact
                            # （与 build_streaming_cluster_artifact_from_package 的
                            # (artifact, payload) 元组不同）——payload 由 asdict 现做
                            discovery_batch_cb, discovery_phase_cb = progress_on_batches(10, 28)
                            cluster_method_value = str(configuration.get("cluster_method") or "weighted_kmeans")
                            frozen_cluster_artifact = build_weighted_clusters_streaming(
                                cluster_source_batches,
                                None,
                                InputContract(feature_columns=tuple(numeric_columns)),
                                seed=int(configuration.get("random_seed", 42)),
                                task_revision=preview.task_revision,
                                total_sample_count=sample_scope_count,
                                on_batch=discovery_batch_cb,
                                on_phase=discovery_phase_cb,
                                cluster_method=cluster_method_value,
                                importance_method_hint="uniform",
                                # 密度路线（UMAP+HDBSCAN）必须持久化拟合束：分配阶段
                                # 按 artifact.model_ref 加载 umap/hdbscan 做批量变换，
                                # 缺 model_ref 会 CLUSTER_MODEL_UNAVAILABLE（2026-12-04
                                # 用户实测 v6+umap_hdbscan 发现成功但分配必炸）
                                model_store=_persist_cluster_model_bundle if cluster_method_value != "weighted_kmeans" else None,
                                cluster_params=configuration.get("cluster_params"),
                            )
                            frozen_cluster_payload = asdict(frozen_cluster_artifact)
                        except StrategyConfigError:
                            raise
                        except (ValueError, TypeError, KeyError, AttributeError) as error:
                            code = str(error).split(":", 1)[0]
                            # 原始错误透出到 worker 日志（通用映射会掩盖真实原因）
                            logger.warning(
                                "preview clustering failed: code=%s", code,
                                exc_info=True,
                            )
                            message = _CLUSTER_ERROR_MESSAGES.get(
                                code, "weighted clustering cannot complete for this task range"
                            ) + f"（原始错误：{str(error)[:160]}）"
                            raise StrategyConfigError(message, code if code.startswith(("CLUSTER_", "FEATURE_IMPORTANCE_")) else "CLUSTERING_FAILED") from error
                    else:
                        # 模型特征空间模式：无监督模型没有特征重要性——直接明确
                        # 告知不能使用特征重要性聚类（用户指定语义，不做等权兜底）
                        cluster_model = model_package.get("model")
                        if cluster_model is not None:
                            steps = getattr(cluster_model, "steps", None)
                            estimator = steps[-1][1] if steps else cluster_model
                            if not (hasattr(estimator, "feature_importances_") or hasattr(estimator, "coef_")):
                                raise StrategyConfigError(
                                    "该模型不支持特征重要性聚类：无监督模型没有特征重要性。"
                                    "请改用「原始数据列」聚类（默认），或选择监督模型。",
                                    "FEATURE_IMPORTANCE_UNAVAILABLE",
                                )

                        def cluster_source_batches():
                            for scope_batch in frozen_scope_batches():
                                sample_id_batch = [sample_id for sample_id, _ in scope_batch]
                                frame = _cluster_batch_frame(db, task.dataset_version_id, schema_names, sample_id_batch)
                                # 聚类在模型特征空间进行：原始数据缺 S2 生成列时按随
                                # 冠军工件的特征脚本同沙箱重放补齐（与策略决策路径
                                # _replay_feature_rows 同口径；重放失败原样返回 frame，
                                # 下游按真实缺列报 CLUSTER_FEATURE_MISSING）
                                yield tuple(sample_id_batch), _replay_feature_frame(model_package, frame)

                        try:
                            model_batch_cb, model_phase_cb = progress_on_batches(10, 28)
                            frozen_cluster_artifact, frozen_cluster_payload = (
                                build_streaming_cluster_artifact_from_package(
                                    model_package,
                                    cluster_source_batches,
                                    seed=int(configuration.get("random_seed", 42)),
                                    task_revision=preview.task_revision,
                                    total_sample_count=sample_scope_count,
                                    on_batch=model_batch_cb,
                                    on_phase=model_phase_cb,
                                    cluster_method=str(configuration.get("cluster_method") or "weighted_kmeans"),
                                    cluster_params=configuration.get("cluster_params"),
                                )
                            )
                        except StrategyConfigError:
                            raise
                        except (ValueError, TypeError, KeyError, AttributeError) as error:
                            code = str(error).split(":", 1)[0]
                            # 原始错误透出到 worker 日志（通用映射会掩盖真实原因）
                            logger.warning(
                                "preview clustering failed: code=%s", code,
                                exc_info=True,
                            )
                            message = _CLUSTER_ERROR_MESSAGES.get(
                                code, "weighted clustering cannot complete for this task range"
                            ) + f"（原始错误：{str(error)[:160]}）"
                            raise StrategyConfigError(message, code if code.startswith(("CLUSTER_", "FEATURE_IMPORTANCE_")) else "CLUSTERING_FAILED") from error

                needs_review_count = 0
                cluster_counts: dict[str, int] = {}
                strategy_payload: dict = {}
                if frozen_cluster_artifact is not None and frozen_cluster_artifact.excluded_sample_ids:
                    # 弃用样本透出给预览摘要：向导提示用户哪些样本不参与聚类
                    excluded_ids = list(frozen_cluster_artifact.excluded_sample_ids)
                    summary["cluster_excluded"] = {
                        "count": len(excluded_ids),
                        "sample_ids": excluded_ids[:200],
                    }
                # 分配阶段真实进度：发现跑完→62 起、未发现→沿用 10 起，逐批推到 98
                assignment_progress_base = 62 if frozen_cluster_artifact is not None else 10
                record_stream_progress(assignment_progress_base, force=True)
                assignment_batches_total = max(1, -(-sample_scope_count // _PREVIEW_BATCH_SIZE))
                assignment_ticks = {"count": 0}
                for scope_batch in frozen_scope_batches():
                    sample_id_batch = [sample_id for sample_id, _ in scope_batch]
                    row_indexes = {sample_id: row_index for sample_id, row_index in scope_batch}
                    source_rows, rows_by_id, rows = _source_rows_for_sample_ids(
                        db,
                        task.dataset_version_id,
                        sample_id_batch,
                    )
                    summary["source_rows_found"] += len(source_rows)
                    assignment_ticks["count"] += 1
                    record_stream_progress(
                        assignment_progress_base
                        + int((98 - assignment_progress_base) * min(1.0, assignment_ticks["count"] / assignment_batches_total))
                    )
                    strategy_kwargs = {"model_package": model_package}
                    if frozen_cluster_artifact is not None:
                        # 弃用样本（±inf/非法值）不参与分配：cluster_id=None →
                        # 策略层按「无簇」处理（兜底值或 needs_review）
                        excluded_ids = set(getattr(frozen_cluster_artifact, "excluded_sample_ids", ()) or ())
                        assign_rows = {
                            sample_id: row
                            for sample_id, row in rows.items()
                            if sample_id not in excluded_ids
                        }
                        # 整批全部弃用（连续坏值块）时 assign_rows 为空：空帧没有
                        # 列，assign 会误报 CLUSTER_FEATURE_MISSING——全部样本都
                        # 在排除名单里，直接按无簇（None）处理进入下一批
                        try:
                            cluster_ids = (
                                assign_clusters_from_artifact(
                                    pd.DataFrame.from_dict(assign_rows, orient="index"),
                                    frozen_cluster_artifact,
                                )
                                if assign_rows
                                else ()
                            )
                        except (ValueError, TypeError, KeyError) as error:
                            code = str(error).split(":", 1)[0]
                            # 原始错误透出（此前只给固定文案，用户无法区分
                            # 模型束缺失/特征缺失/数值不合规等真实原因）
                            logger.warning(
                                "preview cluster assignment failed: code=%s", code,
                                exc_info=True,
                            )
                            raise StrategyConfigError(
                                "frozen cluster artifact cannot assign this preview batch"
                                + f"（原始错误：{str(error)[:160]}）",
                                code if code.startswith("CLUSTER_") else "CLUSTERING_FAILED",
                            ) from error
                        assigned_by_id = dict(zip(assign_rows.keys(), cluster_ids))
                        strategy_kwargs.update({
                            "precomputed_cluster_artifact": frozen_cluster_payload,
                            "precomputed_cluster_ids": {
                                # Density noise (-1) becomes NULL: noise samples
                                # stay outside every selectable cluster and
                                # fall back to needs_review. 弃用样本同样为 NULL。
                                sample_id: (
                                    int(assigned_by_id[sample_id])
                                    if sample_id in assigned_by_id and assigned_by_id[sample_id] >= 0
                                    else None
                                )
                                for sample_id in sample_id_batch
                            },
                        })
                    strategy_result = apply_preview_annotation_strategy(
                        db,
                        task_id=task.id,
                        task_revision=preview.task_revision,
                        config_hash=preview.config_hash,
                        actor_id=owner_uuid,
                        project_id=task.project_id,
                        schema_snapshot=snapshot.get("label_schema") or {},
                        configuration=configuration,
                        rows=rows,
                        row_indexes=row_indexes,
                        scope_sample_count=sample_scope_count,
                        **strategy_kwargs,
                    )
                    strategy_artifact = strategy_result.artifact
                    summary["strategy"] = strategy_artifact.strategy
                    summary["strategy_artifact_id"] = str(strategy_artifact.id)
                    strategy_payload = dict(strategy_artifact.artifact or {})
                    summary["configuration_complete"] = strategy_payload.get("configuration_complete", True)
                    summary["model_version_id"] = strategy_payload.get("model_version_id")
                    needs_review_count += sum(
                        decision.status == "needs_review"
                        for decision in strategy_result.decisions.values()
                    )
                    for decision in strategy_result.decisions.values():
                        if decision.cluster_id is not None:
                            key = str(decision.cluster_id)
                            cluster_counts[key] = cluster_counts.get(key, 0) + 1
                    existing_ids = {
                        item.sample_id
                        for item in db.query(AnnotationTaskPreviewSample).filter(
                            AnnotationTaskPreviewSample.preview_id == preview_uuid,
                            AnnotationTaskPreviewSample.sample_id.in_(sample_id_batch),
                        ).limit(len(sample_id_batch)).all()
                    }
                    for sample_id in sample_id_batch:
                        if sample_id in existing_ids:
                            continue
                        source_row = rows_by_id.get(sample_id)
                        source_values = dict(source_row.values or {}) if source_row is not None else {}
                        values = {column: source_values.get(column) for column in visible_columns} if visible_columns else source_values
                        decision = strategy_result.decisions.get(sample_id)
                        if decision is not None:
                            values["annotation_decision"] = {
                                "status": decision.status,
                                "values": decision.values,
                                "provenance": decision.provenance,
                                "model_output": decision.model_output,
                                "cluster_id": decision.cluster_id,
                                "matched_rule_ids": list(decision.matched_rule_ids),
                            }
                        db.add(AnnotationTaskPreviewSample(
                            preview_id=preview_uuid,
                            sample_id=sample_id,
                            row_index=row_indexes[sample_id],
                            values=values,
                        ))
                    db.flush()
                    heartbeat_operation(db, operation_id, worker_id, 300)
                summary["needs_review_count"] = needs_review_count
                summary["clusters"] = [
                    {
                        "cluster_id": int(cluster_id) if cluster_id.lstrip("-").isdigit() else cluster_id,
                        "sample_count": cluster_counts[cluster_id],
                    }
                    for cluster_id in sorted(cluster_counts, key=lambda value: (not value.lstrip("-").isdigit(), value))
                ]
                cluster_artifact = strategy_payload.get("cluster_artifact") if isinstance(strategy_payload.get("cluster_artifact"), dict) else None
                if cluster_artifact is None and isinstance(frozen_cluster_payload, dict):
                    cluster_artifact = frozen_cluster_payload
                if cluster_artifact is not None:
                    summary["cluster_evaluation"] = {
                        "selected_k": cluster_artifact.get("selected_k"),
                        "k_scores": cluster_artifact.get("k_scores") or {},
                        "evaluation_mode": cluster_artifact.get("evaluation_mode"),
                        "evaluation_sample_count": cluster_artifact.get("evaluation_sample_count"),
                        "total_sample_count": cluster_artifact.get("total_sample_count"),
                        "importance_method": cluster_artifact.get("importance_method"),
                        "scatter_points": cluster_artifact.get("scatter_points") or [],
                        "scatter_axes": cluster_artifact.get("scatter_axes") or {},
                        "cluster_method": cluster_artifact.get("method") or "weighted_kmeans",
                        "noise_count": cluster_artifact.get("noise_count") or 0,
                    }
            else:
                # Manual previews do not need a task-wide in-memory row map.
                # Read one source batch, materialize it, and release it before
                # loading the next batch.
                heartbeat_operation(db, operation_id, worker_id, 300)
                for scope_batch in frozen_scope_batches():
                    sample_id_batch = [sample_id for sample_id, _ in scope_batch]
                    row_indexes = {sample_id: row_index for sample_id, row_index in scope_batch}
                    source_rows, rows_by_id, _ = _source_rows_for_sample_ids(
                        db,
                        task.dataset_version_id,
                        sample_id_batch,
                    )
                    summary["source_rows_found"] += len(source_rows)
                    existing_ids = {
                        item.sample_id
                        for item in db.query(AnnotationTaskPreviewSample).filter(
                            AnnotationTaskPreviewSample.preview_id == preview_uuid,
                            AnnotationTaskPreviewSample.sample_id.in_(sample_id_batch),
                        ).limit(len(sample_id_batch)).all()
                    }
                    for sample_id in sample_id_batch:
                        if sample_id in existing_ids:
                            continue
                        source_row = rows_by_id.get(sample_id)
                        source_values = dict(source_row.values or {}) if source_row is not None else {}
                        values = {column: source_values.get(column) for column in visible_columns} if visible_columns else source_values
                        db.add(AnnotationTaskPreviewSample(
                            preview_id=preview_uuid,
                            sample_id=sample_id,
                            row_index=row_indexes[sample_id],
                            values=values,
                        ))
                    db.flush()
            digest = hashlib.sha256(json.dumps(
                {"preview_id": preview_id, "summary": summary},
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=True,
            ).encode())
            for batch in _preview_sample_batches(db, preview_uuid):
                for item in batch:
                    digest.update(b"\n")
                    digest.update(json.dumps(
                        (str(item.sample_id), item.values or {}),
                        sort_keys=True,
                        separators=(",", ":"),
                        ensure_ascii=True,
                    ).encode())
            checksum = "sha256:" + digest.hexdigest()
            record_annotation_preview_progress(
                db,
                task_uuid,
                preview_uuid,
                owner_uuid,
                status="completed",
                progress=100,
                summary=summary,
                commit=False,
            )
            mark_preview_completed(db, task_uuid, preview_uuid, owner_uuid, commit=False)
            # Automatic tasks that just became preview_ready have a queued
            # execution operation waiting for dispatch; send it once the
            # preview operation itself is completed.
            auto_execution_operation_id = getattr(task, "_auto_execution_operation_id", None)
            complete_operation(db, operation_id, worker_id, preview_uuid, checksum)
            if auto_execution_operation_id is not None:
                enqueue_annotation_execution(task_uuid, preview_uuid, auto_execution_operation_id, owner_uuid)
            return {"status": "completed", "preview_id": preview_id, "operation_id": str(preview.operation_id)}
        except Exception as error:
            db.rollback()
            current = db.query(AnnotationTaskPreview).filter_by(id=preview_uuid, task_id=task_uuid).one_or_none()
            failed_task = db.query(GenericAnnotationTask).filter_by(id=task_uuid, owner_id=owner_uuid).one_or_none()
            lease_owned = True
            if current is not None and failed_task is not None and current.task_revision == failed_task.task_revision:
                try:
                    error_code = error.code if isinstance(error, StrategyConfigError) else "PREVIEW_EXECUTION_FAILED"
                    if operation_id is not None:
                        fail_operation(
                            db,
                            operation_id,
                            error_code,
                            {"message": str(error)[:300]},
                            worker_id=worker_id,
                        )
                except ValueError:
                    lease_owned = False
                if lease_owned or str(error) == "OPERATION_NOT_FOUND":
                    current.status = "failed"
                    current.progress = (
                        int(current.progress or 0)
                        if str(error) == "OPERATION_NOT_FOUND"
                        else max(int(current.progress or 0), 10)
                    )
                    # 内层栈截断落盘：run_suite 回显按标记过滤（FAIL/ERROR/RAN…），
                    # 纯 traceback 行会被滤掉，CI 日志只剩断言行看不到真实崩溃点
                    # （2026-12-28 ubuntu 'float' has no replace 即此症状）。落盘后
                    # 断言消息携带栈，恰好含 FAILED 标记可穿透过滤器。受控失败
                    # （StrategyConfigError 结构化文案 / OPERATION_NOT_FOUND 哨兵）
                    # 栈无诊断价值，details 保持原形状。
                    uncontrolled = not isinstance(error, StrategyConfigError) and str(error) != "OPERATION_NOT_FOUND"
                    details_payload = getattr(error, "details", {}) or {}
                    if uncontrolled:
                        details_payload = {
                            **details_payload,
                            "traceback": traceback.format_exc()[-1200:],
                        }
                    current.error = {
                        "code": error_code,
                        "message": str(error)[:500],
                        "details": details_payload,
                    }
                    if failed_task.status == "previewing":
                        failed_task.status = "failed"
                    db.commit()
            return {"status": "failed", "preview_id": preview_id, "error": current.error if current is not None else None}
    finally:
        heartbeat_stop.set()
        if context_exit is not None:
            context_exit(None, None, None)
        elif close_db:
            db.close()
