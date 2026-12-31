from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ExperimentCreate(BaseModel):
    project_id: UUID
    name: str = Field(min_length=1, max_length=128)
    description: str = Field(default="", max_length=4096)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Experiment name must not be empty")
        return normalized


class ExperimentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    created_by: UUID
    project_name: str | None = None
    created_by_name: str | None = None
    name: str
    description: str
    mlflow_experiment_id: str
    created_at: datetime
    updated_at: datetime
    # 追踪服务的运行记录数：列表与详情按实测返回，追踪服务不可用时为 null（未知）
    run_count: int | None = 0
    automl_used: bool = False
    automl_job_id: UUID | None = None


class ExperimentList(BaseModel):
    items: list[ExperimentResponse]
    total: int


class RunCompareRequest(BaseModel):
    run_ids: list[str] = Field(min_length=2, max_length=10)

    @field_validator("run_ids")
    @classmethod
    def require_unique_runs(cls, values: list[str]) -> list[str]:
        normalized = [value.strip() for value in values]
        if any(not value for value in normalized):
            raise ValueError("Run IDs must not be empty")
        if len(normalized) != len(set(normalized)):
            raise ValueError("Run IDs must be unique")
        return normalized


class RunList(BaseModel):
    items: list[dict[str, Any]]
    total: int
    offset: int
    limit: int


class RunComparison(BaseModel):
    run_ids: list[str]
    param_names: list[str]
    metric_names: list[str]
    runs: list[dict[str, Any]]
