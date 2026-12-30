"""确定性算子基类、强隔离上下文与零容忍输入校验契约。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from typing import Any, TypeVar

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

ModelT = TypeVar("ModelT", bound=BaseModel)


class ContractViolationError(ValueError):
    """算子输入或契约违反严格 Schema 时抛出的 fail-closed 异常。"""

    def __init__(
        self,
        message: str,
        *,
        model_name: str | None = None,
        errors: list[dict[str, Any]] | tuple[dict[str, Any], ...] = (),
    ) -> None:
        super().__init__(message)
        self.model_name = model_name
        self.errors = tuple(errors)


def validate_operator_input(model_cls: type[ModelT], raw_data: Any) -> ModelT:
    """严格校验算子输入；缺键、空白字符串、类型错误或多余未知字段一律抛出 ContractViolationError。"""
    if isinstance(raw_data, model_cls):
        return raw_data
    if not isinstance(raw_data, Mapping):
        raise ContractViolationError(
            f"{model_cls.__name__} expects a mapping input, got {type(raw_data).__name__}",
            model_name=model_cls.__name__,
        )
    try:
        return model_cls.model_validate(dict(raw_data))
    except ValidationError as exc:
        formatted = "; ".join(
            f"{'.'.join(str(part) for part in err.get('loc', ())) or '<root>'}: {err.get('msg', 'invalid')}"
            for err in exc.errors()
        )
        raise ContractViolationError(
            f"Contract violation for {model_cls.__name__}: {formatted}",
            model_name=model_cls.__name__,
            errors=[
                {
                    "type": err.get("type", ""),
                    "loc": tuple(str(part) for part in err.get("loc", ())),
                    "msg": err.get("msg", ""),
                }
                for err in exc.errors()
            ],
        ) from exc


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
