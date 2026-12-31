"""Project-authorized experiment and tracked Run API."""

import uuid
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from mlflow.exceptions import MlflowException
from sqlalchemy import or_
from mlflow.tracking import MlflowClient
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.auth import get_current_user
from app.database import get_db
from app.models.experiment import Experiment
from app.models.project import Project
from app.models.training import TrainingJob
from app.models.user import User
from app.schemas.experiment import (
    ExperimentCreate,
    ExperimentList,
    ExperimentResponse,
    RunCompareRequest,
    RunComparison,
    RunList,
)
from app.services.experiment_tracking import (
    MlflowExperimentTracking,
    TrackingNotFound,
    TrackingUnavailable,
    resolve_tracking_configuration,
)
from app.api.project_security import audit_service, require_project_access, resolve_project_access
from app.services.project_access import ProjectAccessService
from app.services.audit import AuditIntent


router = APIRouter(prefix="/api/experiments", tags=["experiments"])
EXPERIMENT_BLOCKING_TRAINING_STATUSES = (
    "pending", "queued", "running", "cancel_requested",
)
# 与 experiment_tracking.search_runs 的单次返回上限一致：列表一次批量查全可见
# 实验的运行记录；达到上限说明可能被截断，退回逐实验统计（与运行记录弹窗同口径）。
RUN_COUNT_PAGE_LIMIT = 1000
PROJECT_WRITE_ACTIONS = {
    "POST /api/experiments": "experiment.create",
    "DELETE /api/experiments/{experiment_id}": "experiment.delete",
}


def get_experiment_tracking(request: Request):
    try:
        return resolve_experiment_tracking(request)
    except TrackingUnavailable as error:
        raise HTTPException(503, _error(
            "TRACKING_UNAVAILABLE",
            str(error),
        )) from error


def resolve_experiment_tracking(request: Request):
    configured = getattr(request.app.state, "experiment_tracking", None)
    if configured is not None:
        return configured
    app_settings = getattr(request.app.state, "settings", None)
    if app_settings is None:
        from app.config import settings as app_settings
    tracking_uri, artifact_root = resolve_tracking_configuration(app_settings)
    try:
        configured = MlflowExperimentTracking(
            client=MlflowClient(tracking_uri=tracking_uri),
            artifact_root=artifact_root,
        )
    except MlflowException as error:
        # 追踪客户端初始化失败（如本地文件后端不可用）与未配置同等对待：列表降级为
        # 运行记录数未知，详情给结构化 503，而不是未处理的 500
        raise TrackingUnavailable("Experiment tracking is unavailable") from error
    request.app.state.experiment_tracking = configured
    return configured


@router.post("", response_model=ExperimentResponse, status_code=201)
def create_experiment(
    data: ExperimentCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    access = resolve_project_access(db, data.project_id, current_user.id)

    experiment = Experiment(
        id=uuid.uuid4(),
        project_id=data.project_id,
        created_by=current_user.id,
        name=data.name,
        description=data.description,
        mlflow_experiment_id="pending",
    )
    try:
        with audit_service(db).project_action(
            db, request=request, actor=current_user, access=access,
            permission="resource.create",
            intent=AuditIntent(
                project_id=data.project_id, action="experiment.create",
                resource_type="experiment", resource_id=str(experiment.id),
                changes={"name": data.name, "description": data.description},
            ),
            allowed_changes={"name", "description"},
        ):
            duplicate = db.query(Experiment).filter(
                Experiment.project_id == data.project_id,
                Experiment.name == data.name,
            ).first()
            if duplicate is not None:
                raise HTTPException(409, _error(
                    "EXPERIMENT_NAME_CONFLICT",
                    "Experiment name already exists in project",
                ))
            tracking = get_experiment_tracking(request)
            namespace = f"project/{data.project_id}/{experiment.id}"
            try:
                experiment.mlflow_experiment_id = tracking.ensure_experiment(namespace)
            except (TrackingUnavailable, TrackingNotFound) as error:
                raise _tracking_error(error) from error
            db.add(experiment)
        db.refresh(experiment)
    except IntegrityError as error:
        raise HTTPException(409, _error(
            "EXPERIMENT_PERSISTENCE_FAILED",
            "Experiment tracking state exists but platform persistence failed",
        )) from error
    except SQLAlchemyError as error:
        raise HTTPException(500, _error(
            "EXPERIMENT_PERSISTENCE_FAILED",
            "Experiment tracking state exists but platform persistence failed",
        )) from error
    return experiment


@router.get("", response_model=ExperimentList)
def list_experiments(
    request: Request,
    project_id: uuid.UUID | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if project_id is not None:
        project_ids = [require_project_access(db, project_id, current_user.id, "project.read").project.id]
    else:
        project_ids = [project.id for project in ProjectAccessService().accessible_project_query(db, current_user.id).all()]
    items = db.query(Experiment).filter(
        Experiment.project_id.in_(project_ids),
    ).order_by(Experiment.created_at.desc(), Experiment.id).all()
    run_counts = _list_run_counts(request, items)
    return {
        "items": [
            _experiment_payload(experiment, run_count=run_counts[experiment.mlflow_experiment_id])
            for experiment in items
        ],
        "total": len(items),
    }


@router.delete("/{experiment_id}", status_code=204)
def delete_experiment(
    experiment_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    experiment = _visible_experiment(db, experiment_id, current_user.id)
    if experiment is None:
        raise HTTPException(404, _error("EXPERIMENT_NOT_FOUND", "Experiment not found"))
    access = resolve_project_access(db, experiment.project_id, current_user.id)
    with audit_service(db).project_action(
        db, request=request, actor=current_user, access=access,
        permission="resource.delete",
        intent=AuditIntent(
            project_id=experiment.project_id,
            action="experiment.delete",
            resource_type="experiment",
            resource_id=str(experiment.id),
        ),
        allowed_changes=set(),
    ):
        active_job = db.query(TrainingJob.id).filter(
            TrainingJob.experiment_id == experiment.id,
            or_(
                TrainingJob.status.is_(None),
                TrainingJob.status.in_(EXPERIMENT_BLOCKING_TRAINING_STATUSES),
            ),
        ).first()
        if active_job is not None:
            raise HTTPException(409, _error(
                "EXPERIMENT_HAS_ACTIVE_TRAINING_JOB",
                "Experiment has an active training job",
            ))
        db.delete(experiment)
    return Response(status_code=204)


@router.get("/{experiment_id}", response_model=ExperimentResponse)
def get_experiment(
    experiment_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    experiment = _visible_experiment(db, experiment_id, current_user.id)
    if experiment is None:
        raise HTTPException(404, _error("EXPERIMENT_NOT_FOUND", "Experiment not found"))
    tracking = get_experiment_tracking(request)
    try:
        run_count = len(tracking.search_runs([experiment.mlflow_experiment_id]))
    except (TrackingUnavailable, TrackingNotFound) as error:
        raise _tracking_error(error) from error
    return _experiment_payload(experiment, run_count=run_count)


@router.get("/{experiment_id}/runs", response_model=RunList)
def list_experiment_runs(
    experiment_id: uuid.UUID,
    request: Request,
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    experiment = _visible_experiment(db, experiment_id, current_user.id)
    if experiment is None:
        raise HTTPException(404, _error("EXPERIMENT_NOT_FOUND", "Experiment not found"))
    tracking = get_experiment_tracking(request)
    try:
        runs = tracking.search_runs([experiment.mlflow_experiment_id])
    except (TrackingUnavailable, TrackingNotFound) as error:
        raise _tracking_error(error) from error
    return {
        "items": [_run_payload(run) for run in runs[offset:offset + limit]],
        "total": len(runs),
        "offset": offset,
        "limit": limit,
    }


@router.post("/{experiment_id}/compare", response_model=RunComparison)
def compare_experiment_runs(
    experiment_id: uuid.UUID,
    data: RunCompareRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    experiment = _visible_experiment(db, experiment_id, current_user.id)
    if experiment is None:
        raise HTTPException(404, _error("EXPERIMENT_NOT_FOUND", "Experiment not found"))
    tracking = get_experiment_tracking(request)
    try:
        runs = tracking.compare_runs(data.run_ids)
    except (TrackingUnavailable, TrackingNotFound, KeyError) as error:
        if isinstance(error, TrackingUnavailable):
            raise _tracking_error(error) from error
        raise HTTPException(404, _error("RUN_NOT_FOUND", "Run not found")) from error
    if len(runs) != len(data.run_ids) or any(
        run.experiment_id != experiment.mlflow_experiment_id for run in runs
    ):
        raise HTTPException(404, _error("RUN_NOT_FOUND", "Run not found"))

    param_names = sorted({key for run in runs for key in run.params})
    metric_names = sorted({key for run in runs for key in run.metrics})
    rows = []
    for run in runs:
        try:
            histories = {
                name: [
                    {
                        "key": metric.key,
                        "value": metric.value,
                        "timestamp": metric.timestamp,
                        "step": metric.step,
                    }
                    for metric in tracking.get_metric_history(run.run_id, name)
                ]
                for name in metric_names
            }
        except (TrackingUnavailable, TrackingNotFound) as error:
            raise _tracking_error(error) from error
        rows.append({
            **_run_payload(run),
            "params": {name: run.params.get(name) for name in param_names},
            "metrics": {name: run.metrics.get(name) for name in metric_names},
            "metric_history": histories,
            "missing": {
                "params": [name for name in param_names if name not in run.params],
                "metrics": [name for name in metric_names if name not in run.metrics],
            },
        })
    return {
        "run_ids": list(data.run_ids),
        "param_names": param_names,
        "metric_names": metric_names,
        "runs": rows,
    }


def _list_run_counts(request: Request, experiments: list[Experiment]) -> dict[str, int | None]:
    """实验列表的运行记录数：追踪服务不可用不让列表失败，逐项以 null 表示未知。"""
    if not experiments:
        return {}
    try:
        tracking = resolve_experiment_tracking(request)
    except TrackingUnavailable:
        return dict.fromkeys(item.mlflow_experiment_id for item in experiments)
    tracking_ids = [item.mlflow_experiment_id for item in experiments]
    try:
        runs = tracking.search_runs(tracking_ids)
    except TrackingNotFound:
        # 追踪侧已缺失的实验只影响自身：退回逐个统计，缺失者记 0
        return _run_counts_per_experiment(tracking, tracking_ids)
    except TrackingUnavailable:
        return dict.fromkeys(tracking_ids)
    if len(runs) < RUN_COUNT_PAGE_LIMIT:
        counted = Counter(run.experiment_id for run in runs)
        return {tracking_id: counted.get(tracking_id, 0) for tracking_id in tracking_ids}
    return _run_counts_per_experiment(tracking, tracking_ids)


def _run_counts_per_experiment(tracking, tracking_ids: list[str]) -> dict[str, int | None]:
    counts: dict[str, int | None] = {}
    for tracking_id in tracking_ids:
        try:
            counts[tracking_id] = len(tracking.search_runs([tracking_id]))
        except TrackingNotFound:
            counts[tracking_id] = 0
        except TrackingUnavailable:
            counts[tracking_id] = None
    return counts


def _visible_experiment(db: Session, experiment_id, user_id):
    experiment = db.query(Experiment).filter(Experiment.id == experiment_id).first()
    if experiment is None:
        return None
    if resolve_project_access(db, experiment.project_id, user_id) is None:
        return None
    return experiment


def _experiment_payload(experiment: Experiment, *, run_count: int | None = 0) -> dict:
    return {
        "id": experiment.id,
        "project_id": experiment.project_id,
        "created_by": experiment.created_by,
        "project_name": experiment.project.name if experiment.project else None,
        "created_by_name": experiment.created_by_user.username if experiment.created_by_user else None,
        "name": experiment.name,
        "description": experiment.description or "",
        "mlflow_experiment_id": experiment.mlflow_experiment_id,
        "created_at": experiment.created_at,
        "updated_at": experiment.updated_at,
        "run_count": run_count,
        "automl_used": experiment.automl_used,
        "automl_job_id": experiment.automl_job_id,
    }


def _run_payload(run) -> dict:
    return {
        "run_id": run.run_id,
        "experiment_id": run.experiment_id,
        "run_name": run.run_name,
        "status": run.status,
        "start_time": run.start_time,
        "end_time": run.end_time,
        "artifact_uri": run.artifact_uri,
        "params": dict(run.params),
        "metrics": dict(run.metrics),
        "tags": dict(run.tags),
        "parent_run_id": run.parent_run_id,
    }


def _tracking_error(error: Exception) -> HTTPException:
    if isinstance(error, TrackingNotFound):
        return HTTPException(404, _error("TRACKING_NOT_FOUND", "Tracking resource not found"))
    return HTTPException(503, _error("TRACKING_UNAVAILABLE", "Experiment tracking is unavailable"))


def _error(code: str, message: str) -> dict[str, str]:
    return {"code": code, "message": message}
