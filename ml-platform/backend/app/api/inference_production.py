"""Deployment-scoped API-key inference endpoint."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from threading import Lock
from time import monotonic, perf_counter
from uuid import UUID, uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal, get_db
from app.models.model_registry import (
    DeploymentRevision,
    InferenceApiKey,
    InferenceDeployment,
    ModelVersion,
)
from app.schemas.model_registry import ProductionPredictRequest, ProductionPredictResponse
from app.services.inference_api_keys import (
    USAGE_TOUCH_INTERVAL_SECONDS,
    InferenceApiKeyError,
    InferenceApiKeyService,
)
from app.services.inference_deployment import (
    InferenceDeploymentError,
    InferenceDeploymentService,
    anomaly_predict_enrichment,
    anomaly_threshold_for_version,
)
from app.services.inference_observability import InferenceObservability
from app.services.inference_rate_limit import RateLimitBackendUnavailable, RedisTokenBucket
from app.services.inference_results import (
    InferenceResultRecorder,
    emit_persist_failed_event,
    resolve_context_rows,
)
from app.services.inference_rollout import InferenceRolloutError, WeightedTargetRouter
from app.services.inference_runtime_client import InferenceRuntimeClient


MAX_PREDICTION_BODY_BYTES = 1024 * 1024
logger = logging.getLogger(__name__)
_TELEMETRY_EXECUTOR = ThreadPoolExecutor(
    max_workers=2,
    thread_name_prefix="inference-telemetry",
)
_API_KEY_TOUCH_LOCK = Lock()
_API_KEY_TOUCH_TIMES: dict[str, float] = {}


def _claim_api_key_touch(api_key_id) -> bool:
    """Throttle best-effort usage metadata writes per backend process."""
    key = str(api_key_id)
    now = monotonic()
    with _API_KEY_TOUCH_LOCK:
        previous = _API_KEY_TOUCH_TIMES.get(key)
        if previous is not None and now - previous < USAGE_TOUCH_INTERVAL_SECONDS:
            return False
        _API_KEY_TOUCH_TIMES[key] = now
        if len(_API_KEY_TOUCH_TIMES) > 4096:
            cutoff = now - USAGE_TOUCH_INTERVAL_SECONDS
            for item_key, item_time in tuple(_API_KEY_TOUCH_TIMES.items()):
                if item_time < cutoff:
                    _API_KEY_TOUCH_TIMES.pop(item_key, None)
        return True


class PredictionBodyLimitRoute(APIRoute):
    """Reject oversized requests before FastAPI attempts JSON parsing."""

    def get_route_handler(self):
        handler = super().get_route_handler()

        async def limited(request):
            raw_length = request.headers.get("content-length")
            try:
                if raw_length is not None and int(raw_length) > MAX_PREDICTION_BODY_BYTES:
                    return _error(413, "INFERENCE_LIMIT_EXCEEDED")
            except ValueError:
                return _error(413, "INFERENCE_LIMIT_EXCEEDED")

            chunks = []
            received = 0
            async for chunk in request.stream():
                received += len(chunk)
                if received > MAX_PREDICTION_BODY_BYTES:
                    return _error(413, "INFERENCE_LIMIT_EXCEEDED")
                chunks.append(chunk)
            request._body = b"".join(chunks)
            return await handler(request)

        return limited


def _error(status: int, code: str, *, headers=None):
    return JSONResponse(
        status_code=status,
        content={"detail": {"code": code, "message": code}},
        headers=headers,
    )


def _runtime_error(error) -> str:
    code = getattr(error, "code", "INFERENCE_RUNTIME_UNAVAILABLE")
    allowed = {
        "DEPLOYMENT_NOT_READY", "MODEL_VERSION_NOT_FOUND",
        "STABLE_REVISION_NOT_FOUND", "TARGET_WEIGHTS_INVALID",
        # 无监督标定阈值不可得（AE 无可用判定源）——保留具名错误码，
        # 否则被折叠成 INFERENCE_RUNTIME_UNAVAILABLE，现场无从定位
        # score_stats 断链（2026-11-13 审计 P0-2）。
        "ANOMALY_THRESHOLD_UNAVAILABLE",
    }
    return code if isinstance(code, str) and (code.startswith("INFERENCE_") or code in allowed) else "INFERENCE_RUNTIME_UNAVAILABLE"


def _runtime_status(code: str) -> int:
    if code == "INFERENCE_SCHEMA_MISMATCH":
        return 422
    if code == "INFERENCE_LIMIT_EXCEEDED":
        return 413
    if code == "DEPLOYMENT_NOT_READY":
        return 409
    return 503


@lru_cache(maxsize=1)
def _default_deployment_service():
    """Build one thread-safe runtime client per backend process.

    The inference endpoint is synchronous, so constructing a deployment service
    for every request also rebuilt its HTTP connection pool and Redis-adjacent
    runtime state.  Caching this immutable service keeps connection reuse real
    while each request still receives its own SQLAlchemy session.
    """
    secret = settings.resolved_inference_internal_secret
    if not settings.inference_runtime_url or secret is None:
        return None
    return InferenceDeploymentService(
        InferenceRuntimeClient(
            settings.inference_runtime_url,
            secret.get_secret_value(),
            load_timeout_seconds=settings.inference_load_timeout_seconds,
            predict_timeout_seconds=settings.inference_predict_timeout_seconds,
        ),
        SessionLocal,
    )


@lru_cache(maxsize=1)
def _default_rate_limiter():
    """Build one thread-safe Redis client/pool per backend process."""
    url = settings.redis_events_url
    if url is None:
        return None
    try:
        from redis import Redis
        return RedisTokenBucket(Redis.from_url(url.get_secret_value(), decode_responses=True))
    except Exception:
        return None


def _persist_observation(
    request_id,
    deployment_id,
    revision_id,
    model_version_id,
    api_key_id,
    batch_size,
    duration_ms,
    status,
    error_code=None,
):
    """Persist telemetry after response so DB aggregation cannot inflate p95."""
    try:
        with SessionLocal() as db:
            InferenceObservability().record_request(
                db,
                request_id,
                deployment_id,
                revision_id,
                model_version_id,
                api_key_id,
                batch_size,
                duration_ms,
                status,
                error_code,
                aggregate=True,
            )
            db.commit()

            # Do not hold the API-key row lock while the minute bucket is locked.
            # High-volume telemetry otherwise deadlocks on the two tables.
            if _claim_api_key_touch(api_key_id):
                now = datetime.now(timezone.utc).replace(tzinfo=None)
                cutoff = now - timedelta(seconds=USAGE_TOUCH_INTERVAL_SECONDS)
                db.query(InferenceApiKey).filter(
                    InferenceApiKey.id == api_key_id,
                    or_(
                        InferenceApiKey.last_used_at.is_(None),
                        InferenceApiKey.last_used_at < cutoff,
                    ),
                ).update(
                    {InferenceApiKey.last_used_at: now},
                    synchronize_session=False,
                )
                db.commit()
    except Exception:
        logger.exception("inference telemetry persistence failed")


def _schedule_observation(
    background_tasks: BackgroundTasks,
    *,
    request_id,
    deployment_id,
    revision_id,
    model_version_id,
    api_key_id,
    batch_size,
    duration_ms,
    status,
    error_code=None,
):
    background_tasks.add_task(
        _TELEMETRY_EXECUTOR.submit,
        _persist_observation,
        request_id,
        deployment_id,
        revision_id,
        model_version_id,
        api_key_id,
        batch_size,
        duration_ms,
        status,
        error_code,
    )


def _persist_result(
    *,
    request_id,
    project_id,
    deployment_id,
    revision_id,
    model_version_id,
    condition_values,
    context_rows,
    result,
    records,
    threshold=None,
):
    """推理结果明细异步落库（B1-16/D2）：失败只告警不反噬推理响应。"""
    try:
        InferenceResultRecorder().record_prediction(
            request_id=request_id,
            project_id=project_id,
            deployment_id=deployment_id,
            revision_id=revision_id,
            model_version_id=model_version_id,
            condition_values=condition_values,
            context_rows=context_rows,
            result=result,
            records=records,
            threshold=threshold,
        )
    except Exception:
        logger.exception("inference result persistence failed")
        try:
            with SessionLocal() as event_db:
                emit_persist_failed_event(
                    event_db,
                    project_id=project_id,
                    deployment_id=deployment_id,
                    error_code="INFERENCE_RESULT_PERSIST_FAILED",
                )
                event_db.commit()
        except Exception:
            logger.exception("inference result persist alert path failed")


_MARKET_COUNTER_LOCK = Lock()
# deployment_id -> [total, success, failed, last_error]（窗口增量）
_MARKET_COUNTERS: dict = {}
_MARKET_COUNTER_FLUSH_INTERVAL = 5.0
_MARKET_COUNTER_THREAD_STARTED = False


def _count_market_call(deployment_id, *, ok: bool, error_code: str | None = None) -> None:
    """v1 直连/平台 predict 调用计入 API 市场条目统计（2026-12-11 用户裁定：
    外部调用统一收口 API 市场——与编排 invoke 同一口径；市场条目由部署运行态
    自动同步生成，source_kind=model）。此前 v1 直连不计数（「调了几万次市场
    显示 1」的根源）。

    计数只做进程内内存累加（锁内纯内存操作，响应路径零 DB 开销），由后台
    线程每 5s 把窗口增量以增量式 UPDATE 回刷 DB——多进程部署下各自聚合、
    增量互不冲突。回刷失败把增量放回内存等下一轮（尽力而为语义，不丢计数；
    last_error 为窗口内最后一条调用的结果）。崩溃丢失最近一个回刷窗口。

    演化：12-11 批次为同步 SELECT+UPDATE+commit 挂响应路径（r21 门禁二轮
    warm-inference p95 三轮全超 300ms 门）；832fecb5 改每请求一次后台 DB 写
    （三轮 p50 仍 +45%——写负载经共享连接池与推理主路径争抢，core-read 三轮
    一致证明非整机噪声）；本版聚合后 DB 写从每请求一次降到每窗口一次。"""
    _ensure_market_counter_thread()
    with _MARKET_COUNTER_LOCK:
        entry = _MARKET_COUNTERS.get(deployment_id)
        if entry is None:
            entry = [0, 0, 0, None]
            _MARKET_COUNTERS[deployment_id] = entry
        entry[0] += 1
        if ok:
            entry[1] += 1
            entry[3] = None
        else:
            entry[2] += 1
            entry[3] = (error_code or "")[:2000]


def _flush_market_counters() -> int:
    """把内存聚合增量回刷 DB；返回本次回刷的部署条目数。市场条目不存在的
    部署按原语义丢弃计数（与同步版「查不到行不计数」一致）。供后台线程周期
    调用与测试显式触发。"""
    global _MARKET_COUNTERS
    with _MARKET_COUNTER_LOCK:
        if not _MARKET_COUNTERS:
            return 0
        pending = _MARKET_COUNTERS
        _MARKET_COUNTERS = {}
    flushed = 0
    try:
        from app.models.api_model import PlatformAPI

        with SessionLocal() as db:
            for deployment_id, (total, success, failed, last_error) in pending.items():
                catalog_row = db.query(PlatformAPI).filter(
                    PlatformAPI.source_kind == "model",
                    PlatformAPI.source_id == deployment_id,
                ).first()
                if catalog_row is None:
                    continue
                catalog_row.total_calls = (catalog_row.total_calls or 0) + total
                catalog_row.success_calls = (catalog_row.success_calls or 0) + success
                catalog_row.failed_calls = (catalog_row.failed_calls or 0) + failed
                catalog_row.last_error = last_error
                flushed += 1
            db.commit()
    except Exception:
        logger.exception("market catalog counter flush failed")
        # 回刷失败：增量放回内存等下一轮，避免计数丢失
        with _MARKET_COUNTER_LOCK:
            for deployment_id, entry in pending.items():
                existing = _MARKET_COUNTERS.get(deployment_id)
                if existing is None:
                    _MARKET_COUNTERS[deployment_id] = entry
                else:
                    existing[0] += entry[0]
                    existing[1] += entry[1]
                    existing[2] += entry[2]
                    existing[3] = entry[3]
    return flushed


def _market_counter_flush_loop() -> None:
    while True:
        time.sleep(_MARKET_COUNTER_FLUSH_INTERVAL)
        try:
            _flush_market_counters()
        except Exception:
            logger.exception("market catalog counter flush loop failed")


def _ensure_market_counter_thread() -> None:
    global _MARKET_COUNTER_THREAD_STARTED
    with _MARKET_COUNTER_LOCK:
        if _MARKET_COUNTER_THREAD_STARTED:
            return
        _MARKET_COUNTER_THREAD_STARTED = True
    threading.Thread(
        target=_market_counter_flush_loop,
        name="market-catalog-counter-flush",
        daemon=True,
    ).start()


def _schedule_result_persist(
    background_tasks: BackgroundTasks,
    *,
    request_id,
    project_id,
    deployment_id,
    revision_id,
    model_version_id,
    condition_values,
    context_rows,
    result,
    records,
    threshold=None,
):
    background_tasks.add_task(
        _TELEMETRY_EXECUTOR.submit,
        _persist_result,
        request_id=request_id,
        project_id=project_id,
        deployment_id=deployment_id,
        revision_id=revision_id,
        model_version_id=model_version_id,
        condition_values=condition_values,
        context_rows=context_rows,
        result=result,
        records=records,
        threshold=threshold,
    )


def schedule_result_persist(
    background_tasks: BackgroundTasks,
    *,
    request_id,
    project_id,
    deployment_id,
    revision_id,
    model_version_id,
    condition_values,
    context_rows,
    result,
    records,
    threshold=None,
):
    """推理结果明细异步落库的公共入口（2026-12-11 在线测试接入）：平台端点
    （模型库「在线测试」/编排 invoke）带追溯 context 时与 v1 生产端点共用
    同一落库执行体与告警路径，避免第二套实现漂移。"""
    _schedule_result_persist(
        background_tasks,
        request_id=request_id,
        project_id=project_id,
        deployment_id=deployment_id,
        revision_id=revision_id,
        model_version_id=model_version_id,
        condition_values=condition_values,
        context_rows=context_rows,
        result=result,
        records=records,
        threshold=threshold,
    )


def build_inference_production_router(
    *,
    api_key_service=None,
    rate_limiter=None,
    observability=None,
    deployment_service=None,
):
    router = APIRouter(tags=["inference_production"], route_class=PredictionBodyLimitRoute)

    def dependencies():
        return (
            api_key_service or InferenceApiKeyService(),
            rate_limiter if rate_limiter is not None else _default_rate_limiter(),
            observability or InferenceObservability(
                log_retention_days=settings.inference_log_retention_days,
            ),
            deployment_service or _default_deployment_service(),
        )

    @router.post(
        "/api/v1/inference/{deployment_id}/predict",
        response_model=ProductionPredictResponse,
    )
    def predict(
        deployment_id: UUID,
        data: ProductionPredictRequest,
        request: Request,
        background_tasks: BackgroundTasks,
        x_inference_api_key: str | None = Header(default=None, alias="X-Inference-Api-Key"),
        x_request_id: str | None = Header(default=None, alias="X-Request-ID"),
        db: Session = Depends(get_db),
    ):
        key_service, limiter, observation, deployment_service_value = dependencies()
        try:
            api_key = key_service.verify(
                db, x_inference_api_key, deployment_id=deployment_id,
                scope="inference.predict", touch_last_used=False,
            )
        except InferenceApiKeyError as error:
            code = error.code if error.code in {
                "INFERENCE_API_KEY_INVALID", "INFERENCE_API_KEY_EXPIRED",
                "INFERENCE_API_KEY_REVOKED", "INFERENCE_API_KEY_OUT_OF_SCOPE",
            } else "INFERENCE_API_KEY_INVALID"
            return _error(401, code)
        deployment = db.query(InferenceDeployment).filter(
            InferenceDeployment.id == deployment_id,
        ).first()
        if deployment is None:
            return _error(404, "INFERENCE_DEPLOYMENT_NOT_FOUND")
        request_id = getattr(request.state, "request_id", None)
        if request_id is None:
            try:
                request_id = UUID(x_request_id) if x_request_id else uuid4()
            except (TypeError, ValueError, AttributeError):
                request_id = uuid4()
        request_id = str(request_id)
        if len(data.records) > 100:
            return _error(413, "INFERENCE_LIMIT_EXCEEDED")
        # 请求级上下文（B1-16/D3）：契约校验 + 保留键换算（查库同步做），
        # 落库异步做。校验失败 422 拒绝——契约违例必须显式暴露，不静默丢弃。
        try:
            context_rows = resolve_context_rows(db, data.context, record_count=len(data.records))
        except ValueError as error:
            if str(error) == "INFERENCE_CONTEXT_INVALID":
                return _error(422, "INFERENCE_CONTEXT_INVALID")
            raise
        if limiter is None:
            return _error(503, "RATE_LIMIT_BACKEND_UNAVAILABLE")
        try:
            decision = limiter.consume(
                f"inference:{deployment_id}:{api_key.id}",
                capacity=settings.inference_rate_limit_capacity,
                refill_per_second=settings.inference_rate_limit_refill_per_second,
            )
        except RateLimitBackendUnavailable:
            return _error(503, "RATE_LIMIT_BACKEND_UNAVAILABLE")
        if not decision.allowed:
            try:
                if isinstance(observation, InferenceObservability):
                    _schedule_observation(
                        background_tasks,
                        request_id=request_id,
                        deployment_id=deployment.id,
                        revision_id=None,
                        model_version_id=None,
                        api_key_id=api_key.id,
                        batch_size=len(data.records),
                        duration_ms=0,
                        status="limited",
                        error_code="INFERENCE_RATE_LIMITED",
                    )
                else:
                    observation.record_request(
                        db, request_id, deployment.id, None, None, api_key.id,
                        len(data.records), 0, "limited", "INFERENCE_RATE_LIMITED",
                        aggregate=False,
                    )
            except Exception:
                db.rollback()
            return _error(429, "INFERENCE_RATE_LIMITED", headers={"Retry-After": str(decision.retry_after_seconds)})
        if deployment_service_value is None:
            return _error(503, "INFERENCE_RUNTIME_UNAVAILABLE")
        started = perf_counter()
        revision_id = model_version_id = None
        try:
            if deployment.desired_state != "running" or deployment.observed_state != "running":
                raise InferenceDeploymentError("DEPLOYMENT_NOT_READY")
            condition_column = str(getattr(deployment, "condition_column", None) or "").strip()
            if condition_column:
                # 工况分片路由（技术方案 §6.3，二期 M7）：与灰度互斥——声明
                # condition_column 的部署按记录工况值分组路由（各组独立 enrich，
                # 每分片阈值独立），观测记录按主分片（deployment 主版本）口径。
                result = deployment_service_value.predict_condition_sharded(
                    db, deployment, condition_column, data.records,
                )
                stable = db.query(DeploymentRevision).filter(
                    DeploymentRevision.deployment_id == deployment.id,
                    DeploymentRevision.status == "stable",
                ).order_by(DeploymentRevision.revision_number.desc()).first()
                revision_id = stable.id if stable is not None else None
                model_version_id = deployment.model_version_id
                duration_ms = max(0, int((perf_counter() - started) * 1000))
                if isinstance(observation, InferenceObservability):
                    _schedule_observation(
                        background_tasks,
                        request_id=request_id,
                        deployment_id=deployment.id,
                        revision_id=revision_id,
                        model_version_id=model_version_id,
                        api_key_id=api_key.id,
                        batch_size=len(data.records),
                        duration_ms=duration_ms,
                        status="success",
                    )
                else:
                    observation.record_request(
                        db, request_id, deployment.id, revision_id, model_version_id,
                        api_key.id, len(data.records), duration_ms, "success",
                        aggregate=False,
                    )
                _schedule_result_persist(
                    background_tasks,
                    request_id=request_id,
                    project_id=deployment.project_id,
                    deployment_id=deployment.id,
                    revision_id=revision_id,
                    model_version_id=model_version_id,
                    condition_values=result.get("condition_values"),
                    context_rows=context_rows,
                    result=result,
                    records=data.records,
                )
                background_tasks.add_task(
                    _count_market_call, deployment.id, ok=True,
                )
                return {
                    "request_id": request_id,
                    "deployment_id": str(deployment.id),
                    "revision_id": str(revision_id) if revision_id is not None else None,
                    "model_version_id": str(model_version_id),
                    "predictions": result.get("predictions"),
                    "probabilities": result.get("probabilities"),
                    "anomaly_score": result.get("anomaly_score"),
                    "is_anomaly": result.get("is_anomaly"),
                    "top_contributors": result.get("top_contributors"),
                    # 工况分片回显（§6.3 排障用）：逐记录实际服务的工况值
                    "condition_values": result.get("condition_values"),
                    "duration_ms": duration_ms,
                }
            routed = WeightedTargetRouter().select_active(deployment, request_id)
            revision_id, model_version_id = routed.revision_id, routed.model_version_id
            version = db.query(ModelVersion).filter(ModelVersion.id == model_version_id).first()
            if version is None:
                raise InferenceDeploymentError("MODEL_VERSION_NOT_FOUND")
            result = deployment_service_value.runtime.predict(
                f"{revision_id}:{model_version_id}", data.records,
            )
            # 无监督三要素（技术方案 §3.5）：anomaly 部署补 anomaly_score/
            # is_anomaly/top_contributors（与平台端点共用同一映射函数）；
            # 非 anomaly 部署原样返回。
            threshold_score = anomaly_threshold_for_version(db, version)
            result = anomaly_predict_enrichment(
                deployment_service_value.runtime,
                f"{revision_id}:{model_version_id}",
                data.records,
                result,
                feature_schema=version.feature_schema,
                output_schema=version.output_schema,
                conversion_metadata=version.conversion_metadata,
                # §6.6A 判定统一：生产端点此前未传标定阈值 → 恒走 label 端口
                # 回退（AE 的 label 是占位全 1 → 部署后静默全判「正常」）。
                threshold_score=threshold_score,
            )
            duration_ms = max(0, int((perf_counter() - started) * 1000))
            if isinstance(observation, InferenceObservability):
                _schedule_observation(
                    background_tasks,
                    request_id=request_id,
                    deployment_id=deployment.id,
                    revision_id=revision_id,
                    model_version_id=model_version_id,
                    api_key_id=api_key.id,
                    batch_size=len(data.records),
                    duration_ms=duration_ms,
                    status="success",
                )
            else:
                observation.record_request(
                    db, request_id, deployment.id, revision_id, model_version_id, api_key.id,
                    len(data.records), duration_ms, "success", aggregate=False,
                )
            _schedule_result_persist(
                background_tasks,
                request_id=request_id,
                project_id=deployment.project_id,
                deployment_id=deployment.id,
                revision_id=revision_id,
                model_version_id=model_version_id,
                condition_values=None,
                context_rows=context_rows,
                result=result,
                records=data.records,
                threshold=threshold_score,
            )
            background_tasks.add_task(
                _count_market_call, deployment.id, ok=True,
            )
            return {
                "request_id": request_id,
                "deployment_id": str(deployment.id),
                "revision_id": str(revision_id),
                "model_version_id": str(model_version_id),
                "version_number": int(version.version_number),
                "predictions": result.get("predictions"),
                "probabilities": result.get("probabilities"),
                "anomaly_score": result.get("anomaly_score"),
                "is_anomaly": result.get("is_anomaly"),
                "top_contributors": result.get("top_contributors"),
                "duration_ms": result.get("duration_ms", duration_ms),
            }
        except InferenceDeploymentError as error:
            code = _runtime_error(error)
        except InferenceRolloutError as error:
            code = error.code
        except Exception as error:
            code = _runtime_error(error)
        duration_ms = max(0, int((perf_counter() - started) * 1000))
        try:
            if isinstance(observation, InferenceObservability):
                _schedule_observation(
                    background_tasks,
                    request_id=request_id,
                    deployment_id=deployment.id,
                    revision_id=revision_id,
                    model_version_id=model_version_id,
                    api_key_id=api_key.id,
                    batch_size=len(data.records),
                    duration_ms=duration_ms,
                    status="error",
                    error_code=code,
                )
            else:
                observation.record_request(
                    db, request_id, deployment.id, revision_id, model_version_id, api_key.id,
                    len(data.records), duration_ms, "error", code, aggregate=False,
                )
        except Exception:
            db.rollback()
        background_tasks.add_task(
            _count_market_call, deployment.id, ok=False, error_code=code,
        )
        return _error(_runtime_status(code), code)

    return router


router = build_inference_production_router()
