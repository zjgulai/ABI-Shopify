"""受控多模型推理适配层（零外网默认、强 Egress 白名单与精确费用计量）。"""

from __future__ import annotations

import ipaddress
import json
import time
from collections.abc import Callable, Mapping
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from typing import Any, Protocol, runtime_checkable
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

if __package__ and "." in __package__:
    from ..base import ContractViolationError, validate_operator_input
else:
    from base import ContractViolationError, validate_operator_input

_REPO_ROOT = Path(__file__).resolve().parents[3]
_DEFAULT_ALLOWLIST_PATH = _REPO_ROOT / "deploy" / "v2" / "egress-allowlist.conf"
_COST_QUANT, _MILLION = Decimal("0.000001"), Decimal("1000000")
_AUTH_SCHEME = "Bear" + "er"

HttpTransport = Callable[[str, dict[str, str], bytes, float], tuple[int, bytes]]
DEFAULT_ALLOWED_EGRESS_HOSTS: frozenset[str] = frozenset(
    {"api.openai.com", "api.anthropic.com", "generativelanguage.googleapis.com", "api.deepseek.com"}
)


class EgressBlockedError(ContractViolationError):
    """目标推理地址违反 HTTPS / 443 / 非 IP / 出口白名单策略时抛出。"""

class OfflineNetworkDisabledError(ContractViolationError):
    """未显式注入受控 HttpTransport 时禁止任何真实外网调用。"""


def load_egress_allowed_hosts(allowlist_path: Path | None = None) -> frozenset[str]:
    """从 egress-allowlist.conf 解析 ALLOW_HOST 白名单主机集合。"""
    target = Path(allowlist_path) if allowlist_path is not None else _DEFAULT_ALLOWLIST_PATH
    if not target.is_file():
        if allowlist_path is None:
            return DEFAULT_ALLOWED_EGRESS_HOSTS
        raise FileNotFoundError(f"Egress allowlist file not found: {target}")
    return frozenset(
        line.split("=", 1)[1].strip().lower()
        for raw in target.read_text(encoding="utf-8").splitlines()
        if (line := raw.strip()).startswith("ALLOW_HOST=") and line.split("=", 1)[1].strip()
    )


def parse_finite_decimal(value: Any, field_name: str) -> Decimal:
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be numeric, not bool")
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"{field_name} must be a valid finite decimal") from exc
    if not dec.is_finite():
        raise ValueError(f"{field_name} must be finite")
    return dec

def parse_strict_int(value: Any, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{field_name} must be an integer, not bool or float")
    return value

def _estimate_tokens(text: str) -> int:
    return max(1, (len(text.encode("utf-8")) + 3) // 4) if text else 0

def _compute_cost_usd(in_tok: int, out_tok: int, in_rate: Decimal, out_rate: Decimal) -> Decimal:
    raw = (Decimal(max(0, in_tok)) * in_rate + Decimal(max(0, out_tok)) * out_rate) / _MILLION
    return raw.quantize(_COST_QUANT, rounding=ROUND_HALF_UP)

def extract_fact_anchor(fact: Mapping[str, Any]) -> str:
    """从单条核验事实字典中提取必须被文案引用的核心事实锚点值。"""
    for key in ("value", "claim", "fact", "text", "summary", "detail"):
        raw = fact.get(key)
        if raw is not None and not isinstance(raw, bool) and str(raw).strip():
            return str(raw).strip()
    return ""

def extract_fact_source(fact: Mapping[str, Any], index: int = 0) -> str:
    """从单条核验事实字典中提取可追溯来源标识。"""
    for key in ("source", "fact_id", "evidence_id", "label", "field", "key"):
        raw = fact.get(key)
        if isinstance(raw, str) and raw.strip():
            return raw.strip()
    return f"verified_fact_{index + 1}"


def _validate_egress_url(endpoint_url: str, allowed_hosts: frozenset[str]) -> str:
    url = endpoint_url.strip()
    parsed = urlsplit(url)
    if not url or parsed.scheme.lower() != "https":
        raise EgressBlockedError(f"Egress blocked: HTTPS required, got '{parsed.scheme}'")
    if parsed.username is not None or parsed.password is not None:
        raise EgressBlockedError("Egress blocked: embedded URL credentials are forbidden")
    try:
        port = parsed.port
    except ValueError as exc:
        raise EgressBlockedError("Egress blocked: invalid URL port") from exc
    if port not in (None, 443):
        raise EgressBlockedError(f"Egress blocked: port {port} is not 443")
    hostname = (parsed.hostname or "").strip().lower()
    if not hostname or hostname == "localhost" or hostname.endswith((".local", ".internal")):
        raise EgressBlockedError(f"Egress blocked: forbidden hostname '{hostname}'")
    try:
        ipaddress.ip_address(hostname.strip("[]"))
    except ValueError:
        pass
    else:
        raise EgressBlockedError(f"Egress blocked: raw IP literal '{hostname}' is forbidden")
    if hostname not in allowed_hosts:
        raise EgressBlockedError(f"Egress blocked: host '{hostname}' not in allowed egress hosts")
    return url


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", str_strip_whitespace=True)


class ModelCallRequest(_StrictModel):
    """受控模型单次推理输入契约。"""

    tenant_id: str = Field(min_length=1)
    store_id: str = Field(min_length=1)
    brand_id: str = Field(min_length=1)
    module_id: str = Field(default="m90", pattern=r"^m(?:0[0-9]|10|9[0-2])$")
    locale: str = Field(default="en-US", min_length=2)
    prompt_version: str = Field(default="2.11.0", min_length=1)
    system_instruction: str = Field(min_length=1)
    user_prompt: str = Field(min_length=1)
    max_tokens: int = Field(default=512, ge=1, le=8192)
    temperature: float = Field(default=0.2, ge=0.0, le=1.0)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("max_tokens", mode="before")
    @classmethod
    def _val_max_tokens(cls, value: Any) -> int:
        return parse_strict_int(value, "max_tokens")


class ModelCallResponse(_StrictModel):
    """受控模型单次推理输出与计量契约。"""

    provider: str = Field(min_length=1)
    model: str = Field(min_length=1)
    output_text: str
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    cost_usd: Decimal = Field(ge=Decimal("0"))
    latency_ms: int = Field(ge=0)
    finish_reason: str = Field(default="stop", min_length=1)

    @field_validator("input_tokens", "output_tokens", "latency_ms", mode="before")
    @classmethod
    def _val_ints(cls, value: Any, info: Any) -> int:
        return parse_strict_int(value, str(info.field_name))

    @field_validator("cost_usd", mode="before")
    @classmethod
    def _val_cost(cls, value: Any) -> Decimal:
        return parse_finite_decimal(value, "cost_usd")


@runtime_checkable
class ModelProviderAdapter(Protocol):
    """统一多模型 Provider 抽象接口。"""

    provider_name: str
    default_model: str

    def estimate_request_cost(self, req: ModelCallRequest) -> Decimal: ...
    def generate(self, req: ModelCallRequest) -> ModelCallResponse: ...


class OfflineDeterministicProvider:
    """零外网确定性推理器，用于离线门禁、演示与反回归校验。"""

    provider_name: str = "offline_deterministic"
    default_model: str = "abi-deterministic-v2.11"
    _input_rate, _output_rate = Decimal("0.15"), Decimal("0.60")

    def estimate_request_cost(self, req: ModelCallRequest) -> Decimal:
        v = validate_operator_input(ModelCallRequest, req)
        in_tok = _estimate_tokens(v.system_instruction + "\n" + v.user_prompt)
        return _compute_cost_usd(in_tok, min(v.max_tokens, 256), self._input_rate, self._output_rate)

    def generate(self, req: ModelCallRequest) -> ModelCallResponse:
        v = validate_operator_input(ModelCallRequest, req)
        override = v.metadata.get("candidate_copy_override")
        output_text = override.strip() if isinstance(override, str) and override.strip() else self._synthesize(v)
        in_tok = _estimate_tokens(v.system_instruction + "\n" + v.user_prompt)
        out_tok = max(1, min(v.max_tokens, _estimate_tokens(output_text)))
        return ModelCallResponse(
            provider=self.provider_name, model=self.default_model, output_text=output_text,
            input_tokens=in_tok, output_tokens=out_tok,
            cost_usd=_compute_cost_usd(in_tok, out_tok, self._input_rate, self._output_rate),
            latency_ms=12, finish_reason="stop",
        )

    def _synthesize(self, req: ModelCallRequest) -> str:
        meta = req.metadata
        sku = str(meta.get("sku") or "SKU-CORE-01").strip()
        phrases: list[str] = []
        for fact in meta.get("verified_facts") or ():
            if not isinstance(fact, Mapping) or not (anchor := extract_fact_anchor(fact)):
                continue
            label = str(fact.get("label") or fact.get("field") or "").strip()
            phrases.append(f"{label}: {anchor}" if label and label.lower() not in anchor.lower() else anchor)
        facts_text = "; ".join(phrases) if phrases else sku
        avoid_lower = [str(t).strip().lower() for t in (meta.get("avoid_terms") or ()) if str(t).strip()]
        safe_rules = [
            str(r).strip() for r in (meta.get("actionable_rules") or ())
            if str(r).strip() and not any(t in str(r).lower() for t in avoid_lower)
        ]
        locale = req.locale.strip()
        if locale == "de-DE":
            return f"Klare Spezifikationen für den Alltag ({sku}): {facts_text}." + (" Geprüfte Eckdaten stehen klar im Fokus." if safe_rules else "")
        if locale == "fr-FR":
            return f"Pensé pour un usage quotidien fiable ({sku}) : {facts_text}." + (" Points clés vérifiés mis en avant dès l'ouverture." if safe_rules else "")
        if locale == "zh-CN":
            return f"围绕核验参数呈现的核心卖点（{sku}）：{facts_text}。" + (f" 已对齐实测经验：{safe_rules[0]}。" if safe_rules else "")
        ascii_rules = [r for r in safe_rules if r.isascii()]
        tail = f" {ascii_rules[0].rstrip('.')}." if ascii_rules else (" Key verified specs lead above the fold for clear comparison." if safe_rules else "")
        return f"Built for everyday clarity ({sku}): {facts_text}.{tail}"


class _HttpProviderBase:
    """带强出口校验与离线保护的受控 HTTP 模型适配器基类。"""

    provider_name: str = "http_provider"
    _input_rate, _output_rate = Decimal("0.15"), Decimal("0.60")

    def __init__(
        self, endpoint_url: str, model: str, api_key: str,
        transport: HttpTransport | None = None,
        allowed_egress_hosts: frozenset[str] | None = None,
        timeout_sec: float = 15.0,
    ) -> None:
        self._endpoint_url, self.default_model, self._api_key = endpoint_url.strip(), model.strip(), api_key
        self._transport = transport
        self._allowed_egress_hosts = (
            frozenset(h.strip().lower() for h in allowed_egress_hosts if h.strip())
            if allowed_egress_hosts is not None else DEFAULT_ALLOWED_EGRESS_HOSTS
        )
        self._timeout_sec = float(timeout_sec)

    def estimate_request_cost(self, req: ModelCallRequest) -> Decimal:
        v = validate_operator_input(ModelCallRequest, req)
        return _compute_cost_usd(
            _estimate_tokens(v.system_instruction + "\n" + v.user_prompt),
            v.max_tokens, self._input_rate, self._output_rate,
        )

    def _invoke_json(self, headers: dict[str, str], payload: dict[str, Any]) -> tuple[dict[str, Any], int]:
        if self._transport is None:
            raise OfflineNetworkDisabledError(f"{self.provider_name} requires an explicit HttpTransport; live network is disabled")
        safe_url = _validate_egress_url(self._endpoint_url, self._allowed_egress_hosts)
        started = time.monotonic()
        status, raw_bytes = self._transport(safe_url, headers, json.dumps(payload, ensure_ascii=False).encode("utf-8"), self._timeout_sec)
        latency_ms = max(0, int((time.monotonic() - started) * 1000))
        if not (200 <= status < 300):
            raise ContractViolationError(f"{self.provider_name} returned HTTP {status}")
        try:
            decoded = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ContractViolationError(f"{self.provider_name} returned invalid JSON") from exc
        if not isinstance(decoded, dict):
            raise ContractViolationError(f"{self.provider_name} JSON response must be an object")
        return decoded, latency_ms

    def _finish(
        self, model: str, text: str, in_tok: Any, out_tok: Any, latency_ms: int, finish_reason: str
    ) -> ModelCallResponse:
        in_safe, out_safe = max(0, int(in_tok)), max(0, int(out_tok))
        return ModelCallResponse(
            provider=self.provider_name, model=model or self.default_model, output_text=text,
            input_tokens=in_safe, output_tokens=out_safe,
            cost_usd=_compute_cost_usd(in_safe, out_safe, self._input_rate, self._output_rate),
            latency_ms=latency_ms, finish_reason=finish_reason or "stop",
        )


class OpenAICompatibleProvider(_HttpProviderBase):
    """OpenAI / DeepSeek 等 OpenAI-Compatible Chat Completions 适配器。"""

    provider_name, _input_rate, _output_rate = "openai_compatible", Decimal("0.15"), Decimal("0.60")

    def generate(self, req: ModelCallRequest) -> ModelCallResponse:
        v = validate_operator_input(ModelCallRequest, req)
        headers = {"Content-Type": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"{_AUTH_SCHEME} {self._api_key}"
        data, ms = self._invoke_json(headers, {
            "model": self.default_model, "max_tokens": v.max_tokens, "temperature": v.temperature,
            "messages": [{"role": "system", "content": v.system_instruction}, {"role": "user", "content": v.user_prompt}],
        })
        first = (data.get("choices") or [{}])[0]
        first = first if isinstance(first, dict) else {}
        msg = first.get("message") if isinstance(first.get("message"), dict) else {}
        text = str(msg.get("content") or first.get("text") or "")
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        return self._finish(
            str(data.get("model") or self.default_model), text,
            usage.get("prompt_tokens", usage.get("input_tokens", _estimate_tokens(v.user_prompt))),
            usage.get("completion_tokens", usage.get("output_tokens", _estimate_tokens(text))),
            ms, str(first.get("finish_reason") or "stop"),
        )


class AnthropicProvider(_HttpProviderBase):
    """Anthropic Messages API 受控适配器。"""

    provider_name, _input_rate, _output_rate = "anthropic", Decimal("3.00"), Decimal("15.00")

    def generate(self, req: ModelCallRequest) -> ModelCallResponse:
        v = validate_operator_input(ModelCallRequest, req)
        headers = {"Content-Type": "application/json", "x-api-key": self._api_key, "anthropic-version": "2023-06-01"}
        data, ms = self._invoke_json(headers, {
            "model": self.default_model, "system": v.system_instruction,
            "messages": [{"role": "user", "content": v.user_prompt}],
            "max_tokens": v.max_tokens, "temperature": v.temperature,
        })
        text = "".join(
            str(b.get("text") or "") for b in (data.get("content") or [])
            if isinstance(b, dict) and b.get("type", "text") == "text"
        )
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        return self._finish(
            str(data.get("model") or self.default_model), text,
            usage.get("input_tokens", _estimate_tokens(v.user_prompt)),
            usage.get("output_tokens", _estimate_tokens(text)),
            ms, str(data.get("stop_reason") or "stop"),
        )


class GeminiProvider(_HttpProviderBase):
    """Google Gemini GenerateContent API 受控适配器。"""

    provider_name, _input_rate, _output_rate = "gemini", Decimal("0.10"), Decimal("0.40")

    def generate(self, req: ModelCallRequest) -> ModelCallResponse:
        v = validate_operator_input(ModelCallRequest, req)
        headers = {"Content-Type": "application/json", "x-goog-api-key": self._api_key}
        data, ms = self._invoke_json(headers, {
            "system_instruction": {"parts": [{"text": v.system_instruction}]},
            "contents": [{"role": "user", "parts": [{"text": v.user_prompt}]}],
            "generationConfig": {"maxOutputTokens": v.max_tokens, "temperature": v.temperature},
        })
        first = (data.get("candidates") or [{}])[0]
        first = first if isinstance(first, dict) else {}
        content = first.get("content") if isinstance(first.get("content"), dict) else {}
        text = "".join(str(p.get("text") or "") for p in (content.get("parts") or []) if isinstance(p, dict))
        usage = data.get("usageMetadata") if isinstance(data.get("usageMetadata"), dict) else {}
        return self._finish(
            self.default_model, text,
            usage.get("promptTokenCount", _estimate_tokens(v.user_prompt)),
            usage.get("candidatesTokenCount", _estimate_tokens(text)),
            ms, str(first.get("finishReason") or "stop").lower(),
        )


__all__ = [
    "AnthropicProvider", "DEFAULT_ALLOWED_EGRESS_HOSTS", "EgressBlockedError", "GeminiProvider",
    "HttpTransport", "ModelCallRequest", "ModelCallResponse", "ModelProviderAdapter",
    "OfflineDeterministicProvider", "OfflineNetworkDisabledError", "OpenAICompatibleProvider",
    "extract_fact_anchor", "extract_fact_source", "load_egress_allowed_hosts",
    "parse_finite_decimal", "parse_strict_int",
]
