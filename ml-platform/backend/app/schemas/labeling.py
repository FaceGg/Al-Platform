import re
import uuid
import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class LabelColumnCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    machine_key: str = Field(min_length=1, max_length=128)
    display_name: str = Field(min_length=1, max_length=256)
    value_type: Literal["int", "float", "string"]
    required: bool = True
    enum_values: list[int | float | str] = Field(default_factory=list)
    # 枚举值显示映射（键=枚举值的字符串形式）：仅标注员门户显示层使用，方便
    # 标注员识别；标签数据保存/训练用的仍是枚举值本身，映射不参与训练
    enum_mappings: dict[str, str] = Field(default_factory=dict)
    min_value: int | float | None = None
    max_value: int | float | None = None
    max_length: int | None = Field(default=None, ge=1, le=65536)
    instruction: str | None = Field(default=None, max_length=4000)

    @field_validator("machine_key")
    @classmethod
    def validate_key(cls, value: str) -> str:
        # Unicode identifier: letters/digits (incl. CJK), underscore, hyphen.
        # Label columns are named by the user in the wizard and reused as
        # dataset column names on return acceptance, so CJK keys are valid.
        if not re.fullmatch(r"[\w][\w-]*", value):
            raise ValueError("machine_key must be an identifier")
        return value

    @model_validator(mode="after")
    def validate_constraints(self):
        if self.value_type != "string" and self.max_length is not None:
            raise ValueError("max_length only applies to strings")
        if self.value_type == "string" and (self.min_value is not None or self.max_value is not None):
            raise ValueError("range constraints only apply to numeric labels")
        if self.value_type == "string" and any(not isinstance(value, str) for value in self.enum_values):
            raise ValueError("string enum values must be strings")
        if self.value_type == "int":
            numeric_constraints = [*self.enum_values, self.min_value, self.max_value]
            if any(value is not None and (isinstance(value, bool) or not isinstance(value, int)) for value in numeric_constraints):
                raise ValueError("integer constraints must contain exact integers")
        if self.value_type == "float":
            numeric_constraints = [*self.enum_values, self.min_value, self.max_value]
            if any(
                value is not None and (
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(float(value))
                )
                for value in numeric_constraints
            ):
                raise ValueError("float constraints must contain finite numbers")
        if self.min_value is not None and self.max_value is not None and self.min_value > self.max_value:
            raise ValueError("min_value must not exceed max_value")
        # 枚举值显示映射：仅限枚举列，键必须落在枚举值内，映射文本非空且限长
        if self.enum_mappings:
            if not self.enum_values:
                raise ValueError("enum mappings require enum values")
            enum_keys = {str(value) for value in self.enum_values}
            for key, mapped in self.enum_mappings.items():
                if key not in enum_keys:
                    raise ValueError("enum mapping key must be one of enum values")
                if not isinstance(mapped, str) or not mapped.strip() or len(mapped) > 64:
                    raise ValueError("enum mapping must be a non-empty string of at most 64 characters")
        return self


class LabelSchemaCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: uuid.UUID
    name: str = Field(min_length=1, max_length=128)
    purpose: Literal["annotation", "training", "inference"] = "annotation"
    columns: list[LabelColumnCreate] = Field(min_length=1, max_length=64)

    @field_validator("columns")
    @classmethod
    def unique_columns(cls, value):
        keys = [item.machine_key for item in value]
        if len(keys) != len(set(keys)):
            raise ValueError("label column keys must be unique")
        # 标签名称（display_name）是验收生成数据版本的物理列名，必须唯一；
        # 重复会让两列在落库时冲突（fail-closed 在 schema 保存端拦截）。
        names = [item.display_name.strip() for item in value]
        if len(names) != len(set(names)):
            raise ValueError("label column display names must be unique")
        return value


class LabelRevisionWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    values: dict[str, int | float | str | None]
    base_revision: int = Field(ge=0)


class SavedAnnotationStrategyCreate(BaseModel):
    """向导中「保存策略」提交的自动标注策略草稿（camelCase 字段与前端一致）。"""

    model_config = ConfigDict(extra="forbid")
    project_id: uuid.UUID
    name: str = Field(min_length=1, max_length=200)
    payload: dict[str, object]

    @field_validator("payload")
    @classmethod
    def validate_payload(cls, value: dict[str, object]) -> dict[str, object]:
        if value.get("strategy") not in {"cluster", "rule", "cluster_rule"}:
            raise ValueError("payload.strategy must be cluster, rule or cluster_rule")
        return value
