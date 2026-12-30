"""确定性算子基类与强隔离上下文契约。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class OperatorContext(BaseModel):
    """算子执行必须携带的最小多租户/多店铺隔离上下文。"""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    brand_id: str | None = None
    dry_run: bool = True

    @field_validator("brand_id")
    @classmethod
    def _validate_brand_id(cls, value: str | None) -> str | None:
        if value is not None and not value:
            raise ValueError("brand_id must not be blank when provided")
        return value


class OperatorDescriptor(BaseModel):
    """算子静态描述信息，用于编排器注册与权限审计。"""

    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)

    operator_id: str = Field(min_length=1)
    domain: str = Field(min_length=1)
    description: str = Field(min_length=1)
    default_autonomy_level: str = "L1"
    read_only: bool = True
    version: str = "2.0.0-alpha.1"


class OperatorResult(BaseModel):
    """算子执行输出契约（始终携带 tenant_id/store_id 以便审计溯源）。"""

    model_config = ConfigDict(frozen=True, extra="forbid")

    operator_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    status: str = Field(min_length=1)
    dry_run: bool = True
    payload: dict[str, Any] = Field(default_factory=dict)


class DeterministicOperator(ABC):
    """所有确定性业务算子的抽象基类。"""

    @abstractmethod
    def describe(self) -> OperatorDescriptor:
        """返回算子静态描述符。"""

    @abstractmethod
    def execute(
        self,
        context: OperatorContext,
        payload: dict[str, Any],
    ) -> OperatorResult:
        """在显式隔离上下文下执行确定性计算或生成预览草案。"""
