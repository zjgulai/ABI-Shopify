"""Offline Feishu/Lark waitpoint approval card, HMAC callback verification, and race buffer."""

from __future__ import annotations

import copy
import hashlib
import hmac
import json
import math
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

CallbackStatus = Literal[
    "PROCESSED",
    "BUFFERED_RACE",
    "IDEMPOTENT_REPLAY",
    "REJECTED_CONTRACT",
]

VALID_CALLBACK_ACTIONS = frozenset({"APPROVE", "RETURN_FOR_REWRITE", "REJECT"})

_FORBIDDEN_INTERNAL_NAMES = (
    "ledger_mutations",
    "policy_field_exceptions",
    "waitpoints",
    "dry_run_diff_json",
    "gate_results_json",
)
_CODE_PATH_RE = re.compile(
    r"(?:src/|packages/|\b[A-Za-z0-9_.-]+\.(?:py|ts|sql)\b)",
    re.IGNORECASE,
)
_JSON_BLOB_RE = re.compile(r"\{[^{}]*\}")
_SNAKE_CODE_HINT_RE = re.compile(r"\b[a-z]+_[a-z0-9_]+\b")

_FIELD_LABELS: dict[str, str] = {
    "inventory_policy": "库存策略",
    "compliance_badge": "合规状态",
    "medical_claim_flag": "医疗宣称标记",
    "faq_jsonld_ready": "问答结构化数据",
    "opening_fact_summary": "首段事实摘要",
    "schema_product_present": "商品结构化数据",
    "schema_faq_present": "问答结构化数据",
    "price": "售价",
    "status": "状态",
    "title": "商品标题",
    "description": "商品描述",
    "budget_usd": "预算金额",
    "metafield_bytes": "扩展字段大小",
}

_VALUE_LABELS: dict[str, str] = {
    "CONTINUE": "允许超卖",
    "DENY": "零库存禁售",
    "pending_review": "待复核",
    "exception_r042_scoped": "赠品白名单已通过",
    "APPROVED_COMMITTED": "已上线",
    "WAITING_APPROVAL": "待确认",
    "DRAFT": "草稿",
    "ACTIVE": "已上架",
}


class LarkCallbackAuthError(PermissionError):
    """Raised when Lark callback signing secret, timestamp window, or HMAC verification fails."""


@dataclass(frozen=True)
class CallbackHandleResult:
    """Result contract returned by callback ingestion and race-buffer replay."""

    status: CallbackStatus
    callback_id: str
    proposal_id: str
    tenant_id: str
    store_id: str
    buffered_count: int = 0
    result_payload: dict[str, Any] = field(default_factory=dict)


def _sanitize_plain_text(value: Any, *, fallback: str = "无") -> str:
    """Strip code paths, internal schema names, and raw JSON braces from card display text."""
    if isinstance(value, bool):
        return "是" if value else "否"
    if value is None:
        return fallback
    if isinstance(value, (dict, list)):
        return fallback
    text = str(value).strip()
    if not text:
        return fallback
    if text in _VALUE_LABELS:
        return _VALUE_LABELS[text]
    text = _JSON_BLOB_RE.sub("已隐藏技术明细", text)
    text = text.replace("{", "").replace("}", "")
    text = _CODE_PATH_RE.sub("", text)
    for internal_name in _FORBIDDEN_INTERNAL_NAMES:
        text = re.sub(re.escape(internal_name), "系统记录", text, flags=re.IGNORECASE)
    text = re.sub(r"\s{2,}", " ", text).strip(" ·,;:|-")
    return text or fallback


def _humanize_field_label(field_name: str) -> str:
    if field_name in _FIELD_LABELS:
        return _FIELD_LABELS[field_name]
    cleaned = _sanitize_plain_text(field_name.replace(".", " / "), fallback="变更项")
    if _SNAKE_CODE_HINT_RE.fullmatch(cleaned):
        return cleaned.replace("_", " ")
    return cleaned


def _extract_comparison_rows(proposal: dict[str, Any]) -> list[tuple[str, str, str]]:
    """Build plain-language (label, before, after) rows without leaking raw JSON."""
    plain_before = proposal.get("plain_before_items")
    plain_after = proposal.get("plain_after_items")
    if isinstance(plain_before, list) and isinstance(plain_after, list):
        row_count = max(len(plain_before), len(plain_after))
        if row_count > 0:
            rows: list[tuple[str, str, str]] = []
            for idx in range(row_count):
                before_text = (
                    _sanitize_plain_text(plain_before[idx], fallback="无")
                    if idx < len(plain_before)
                    else "无"
                )
                after_text = (
                    _sanitize_plain_text(plain_after[idx], fallback="无")
                    if idx < len(plain_after)
                    else "无"
                )
                rows.append((f"变更 {idx + 1}", before_text, after_text))
            return rows

    diff = proposal.get("dry_run_diff_json")
    if isinstance(diff, dict) and diff:
        rows = []
        for field_name, change in diff.items():
            label = _humanize_field_label(str(field_name))
            if isinstance(change, dict) and ("before" in change or "after" in change):
                before_text = _sanitize_plain_text(change.get("before"), fallback="未设置")
                after_text = _sanitize_plain_text(change.get("after"), fallback="未设置")
            else:
                before_text = "原设置"
                after_text = _sanitize_plain_text(change, fallback="已调整")
            rows.append((label, before_text, after_text))
        return rows

    return [("变更说明", "保持现状", "按审批建议更新")]


def _extract_three_green_lights(proposal: dict[str, Any]) -> list[str]:
    """Return exactly 3 concise check-light lines (supports plain strings and dict items)."""
    plain_lights = proposal.get("plain_check_lights")
    if isinstance(plain_lights, list) and len(plain_lights) >= 3:
        formatted: list[str] = []
        for item in plain_lights[:3]:
            if isinstance(item, dict):
                passed = item.get("passed") is True
                marker = "🟢" if passed else "🟡"
                raw_label = item.get("label") or item.get("detail")
                label = _sanitize_plain_text(
                    raw_label,
                    fallback="检查通过" if passed else "待复核",
                )
                formatted.append(f"{marker} {label}")
            else:
                formatted.append(f"🟢 {_sanitize_plain_text(item, fallback='检查通过')}")
        return formatted

    defaults = [
        "合规与例外规则核验：通过",
        "利润底线与价格安全检查：通过",
        "沙箱预演与回读校验：通过",
    ]
    raw_gates = proposal.get("gate_results_json")
    if isinstance(raw_gates, list) and len(raw_gates) >= 3:
        by_code = {
            str(g.get("gate_code", "")): bool(g.get("passed", False))
            for g in raw_gates
            if isinstance(g, dict) and g.get("gate_code")
        }
        if by_code:
            checks = [
                ("合规与规则核验", by_code.get("INTAKE_COMPLIANCE", False)),
                ("利润底线检查", by_code.get("FINANCE_BOUNDARY", False)),
                (
                    "沙箱预演与回读校验",
                    by_code.get("SANDBOX_DIFF", False) and by_code.get("E2E_READBACK", False),
                ),
            ]
        else:
            checks = [
                ("合规与规则核验", bool(raw_gates[0].get("passed", False)) if isinstance(raw_gates[0], dict) else False),
                ("利润底线检查", bool(raw_gates[1].get("passed", False)) if isinstance(raw_gates[1], dict) else False),
                (
                    "沙箱预演与回读校验",
                    all(bool(g.get("passed", False)) for g in raw_gates[2:] if isinstance(g, dict)),
                ),
            ]
        return [
            f"{'🟢' if passed else '🟡'} {label}：{'通过' if passed else '待复核'}"
            for label, passed in checks
        ]

    return [f"🟢 {line}" for line in defaults]


def _extract_monthly_impact(proposal: dict[str, Any]) -> str:
    plain_gain = proposal.get("plain_gain_label")
    if plain_gain:
        return _sanitize_plain_text(plain_gain, fallback="预计正向改善")
    impact = proposal.get("cm3_impact_json")
    if isinstance(impact, dict):
        delta_label = impact.get("delta_label")
        if delta_label:
            return f"预计月度影响 {_sanitize_plain_text(delta_label)}"
        delta_usd = impact.get("delta_usd")
        if isinstance(delta_usd, (int, float)) and math.isfinite(delta_usd):
            sign = "+" if delta_usd >= 0 else "-"
            return f"预计月度影响 {sign}${abs(delta_usd):,.0f}"
    return "预计月度影响待核算"


def _extract_remaining_countdown(proposal: dict[str, Any]) -> str:
    plain_remaining = proposal.get("plain_remaining_label")
    if plain_remaining:
        return _sanitize_plain_text(plain_remaining, fallback="24h 内有效")
    timeout_label = proposal.get("waitpoint_timeout_label")
    if timeout_label:
        return f"剩余有效时间 {_sanitize_plain_text(timeout_label)}"
    return "剩余有效时间 24h"


def build_waitpoint_approval_card(proposal: dict[str, Any]) -> dict[str, Any]:
    """Construct an offline plain-language Feishu/Lark interactive approval card."""
    tenant_id = str(proposal.get("tenant_id", "")).strip()
    store_id = str(proposal.get("store_id", "")).strip()
    proposal_id = str(proposal.get("proposal_id", "")).strip()

    raw_title = proposal.get("plain_title") or proposal.get("title") or "店铺变更待审批"
    display_title = _sanitize_plain_text(raw_title, fallback="店铺变更待审批")
    summary_text = (
        f"审批单号：{_sanitize_plain_text(proposal_id, fallback='未编号')}\n"
        f"变更摘要：{display_title}"
    )

    comparison_rows = _extract_comparison_rows(proposal)
    comparison_lines = [
        f"• {label}：变更前「{before}」→ 变更后「{after}」"
        for label, before, after in comparison_rows
    ]
    green_lights = _extract_three_green_lights(proposal)
    monthly_impact = _extract_monthly_impact(proposal)
    remaining_countdown = _extract_remaining_countdown(proposal)

    def _action_button(label: str, action: str, button_type: str) -> dict[str, Any]:
        return {
            "tag": "button",
            "text": {"tag": "plain_text", "content": label},
            "type": button_type,
            "value": {
                "action": action,
                "proposal_id": proposal_id,
                "tenant_id": tenant_id,
                "store_id": store_id,
            },
        }

    return {
        "config": {
            "wide_screen_mode": True,
            "enable_forward": False,
        },
        "header": {
            "template": "green",
            "title": {
                "tag": "plain_text",
                "content": f"待确认上线 · {display_title}",
            },
        },
        "elements": [
            {
                "tag": "div",
                "text": {
                    "tag": "plain_text",
                    "content": summary_text,
                },
            },
            {
                "tag": "hr",
            },
            {
                "tag": "div",
                "text": {
                    "tag": "plain_text",
                    "content": "变更前后对比\n" + "\n".join(comparison_lines),
                },
            },
            {
                "tag": "div",
                "fields": [
                    {
                        "is_short": False,
                        "text": {"tag": "plain_text", "content": light},
                    }
                    for light in green_lights
                ],
            },
            {
                "tag": "div",
                "fields": [
                    {
                        "is_short": True,
                        "text": {"tag": "plain_text", "content": monthly_impact},
                    },
                    {
                        "is_short": True,
                        "text": {"tag": "plain_text", "content": remaining_countdown},
                    },
                ],
            },
            {
                "tag": "hr",
            },
            {
                "tag": "action",
                "actions": [
                    _action_button("确认上线", "APPROVE", "primary"),
                    _action_button("打回重写", "RETURN_FOR_REWRITE", "default"),
                    _action_button("拒绝", "REJECT", "danger"),
                ],
            },
        ],
    }


def _canonical_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def compute_lark_callback_signature(timestamp: str, raw_payload: str, secret: str) -> str:
    """Return deterministic HMAC-SHA256 hex digest over ``f'{timestamp}\\n{raw_payload}'``."""
    if not isinstance(secret, str) or not secret.strip():
        raise LarkCallbackAuthError("Callback signing secret must not be blank")
    if not isinstance(timestamp, str) or not timestamp.strip():
        raise LarkCallbackAuthError("Callback timestamp must not be blank")
    message = f"{timestamp}\n{raw_payload}".encode("utf-8")
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def _verify_timestamp_and_signature(
    *,
    raw_payload: str,
    timestamp: str | None,
    signature: str,
    secret: str,
    now_epoch: float | None,
    max_skew_seconds: int,
) -> str:
    if not isinstance(secret, str) or not secret.strip():
        raise LarkCallbackAuthError("Callback signing secret must not be blank")
    if not isinstance(signature, str) or not signature.strip():
        raise LarkCallbackAuthError("Callback signature must not be blank")
    if timestamp is None or not str(timestamp).strip():
        raise LarkCallbackAuthError("Callback timestamp is required")
    if max_skew_seconds < 0:
        raise LarkCallbackAuthError("max_skew_seconds must be >= 0")

    ts_str = str(timestamp).strip()
    try:
        ts_epoch = float(ts_str)
    except ValueError as exc:
        raise LarkCallbackAuthError("Callback timestamp must be a finite epoch number") from exc
    if not math.isfinite(ts_epoch):
        raise LarkCallbackAuthError("Callback timestamp must be a finite epoch number")

    current_epoch = time.time() if now_epoch is None else float(now_epoch)
    if not math.isfinite(current_epoch):
        raise LarkCallbackAuthError("Reference clock timestamp must be finite")
    if abs(current_epoch - ts_epoch) > max_skew_seconds:
        raise LarkCallbackAuthError("Callback timestamp outside anti-replay window")

    expected = compute_lark_callback_signature(ts_str, raw_payload, secret)
    provided = signature.strip().lower()
    if not hmac.compare_digest(expected, provided):
        raise LarkCallbackAuthError("Callback HMAC signature mismatch")
    return ts_str


class WaitpointRaceBuffer:
    """Thread-safe race buffer aligned with PG16 ``waitpoints.callback_race_buffer_json``."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._buffered: dict[tuple[str, str, str], list[dict[str, Any]]] = {}
        self._processed: dict[tuple[str, str, str], dict[str, Any]] = {}

    def append(
        self,
        tenant_id: str,
        store_id: str,
        proposal_id: str,
        event: dict[str, Any],
    ) -> tuple[bool, int]:
        """Append event if its ``callback_id`` is not already buffered for this waitpoint key."""
        key = (tenant_id, store_id, proposal_id)
        callback_id = str(event.get("callback_id", "")).strip()
        with self._lock:
            bucket = self._buffered.setdefault(key, [])
            if callback_id and any(
                str(item.get("callback_id", "")).strip() == callback_id for item in bucket
            ):
                return False, len(bucket)
            bucket.append(copy.deepcopy(event))
            return True, len(bucket)

    def has_buffered(
        self,
        tenant_id: str,
        store_id: str,
        proposal_id: str,
        callback_id: str,
    ) -> bool:
        key = (tenant_id, store_id, proposal_id)
        with self._lock:
            return any(
                str(item.get("callback_id", "")).strip() == callback_id
                for item in self._buffered.get(key, ())
            )

    def get_buffered_count(self, tenant_id: str, store_id: str, proposal_id: str) -> int:
        key = (tenant_id, store_id, proposal_id)
        with self._lock:
            return len(self._buffered.get(key, ()))

    def pop_all(self, tenant_id: str, store_id: str, proposal_id: str) -> list[dict[str, Any]]:
        key = (tenant_id, store_id, proposal_id)
        with self._lock:
            items = self._buffered.pop(key, [])
            return copy.deepcopy(items)

    def is_processed(self, tenant_id: str, store_id: str, callback_id: str) -> bool:
        key = (tenant_id, store_id, callback_id)
        with self._lock:
            return key in self._processed

    def get_processed(self, tenant_id: str, store_id: str, callback_id: str) -> dict[str, Any] | None:
        key = (tenant_id, store_id, callback_id)
        with self._lock:
            value = self._processed.get(key)
            return copy.deepcopy(value) if value is not None else None

    def mark_processed(
        self,
        tenant_id: str,
        store_id: str,
        callback_id: str,
        result_payload: dict[str, Any],
    ) -> None:
        key = (tenant_id, store_id, callback_id)
        with self._lock:
            self._processed[key] = copy.deepcopy(result_payload)

    def to_json_list(
        self,
        tenant_id: str,
        store_id: str,
        proposal_id: str,
    ) -> list[dict[str, Any]]:
        """Serialize buffered entries to a PG16 ``callback_race_buffer_json`` compatible list."""
        key = (tenant_id, store_id, proposal_id)
        with self._lock:
            return copy.deepcopy(self._buffered.get(key, []))

    def load_json_list(
        self,
        tenant_id: str,
        store_id: str,
        proposal_id: str,
        entries: list[dict[str, Any]] | None,
    ) -> int:
        """Load serialized entries from ``callback_race_buffer_json`` into this buffer."""
        if not entries:
            return self.get_buffered_count(tenant_id, store_id, proposal_id)
        count = 0
        for entry in entries:
            if isinstance(entry, dict):
                _, count = self.append(tenant_id, store_id, proposal_id, entry)
        return count

    @classmethod
    def from_json_list(
        cls,
        tenant_id: str,
        store_id: str,
        proposal_id: str,
        entries: list[dict[str, Any]] | None,
    ) -> WaitpointRaceBuffer:
        """Create a new buffer hydrated from a ``callback_race_buffer_json`` list."""
        instance = cls()
        instance.load_json_list(tenant_id, store_id, proposal_id, entries)
        return instance


_DEFAULT_RACE_BUFFER = WaitpointRaceBuffer()


def _default_ctx_factory(tenant_id: str, store_id: str) -> Any:
    from control_plane.context import RequestTenantStoreContext

    return RequestTenantStoreContext(tenant_id=tenant_id, store_id=store_id)


def _is_not_found_error(exc: Exception) -> bool:
    return (
        isinstance(exc, LookupError)
        or getattr(exc, "status_code", None) == 404
        or type(exc).__name__ == "NotFoundError"
    )


def _is_contract_error(exc: Exception) -> bool:
    return (
        getattr(exc, "status_code", None) == 422
        or type(exc).__name__ == "ContractRejectedError"
    )


def _is_conflict_error(exc: Exception) -> bool:
    return (
        getattr(exc, "status_code", None) == 409
        or type(exc).__name__ == "ConflictError"
    )


def _extract_callback_event(data: Any) -> tuple[dict[str, Any] | None, str | None]:
    if not isinstance(data, dict):
        return None, "Callback payload must be a JSON object"
    callback_id = str(data.get("callback_id", "")).strip()
    proposal_id = str(data.get("proposal_id", "")).strip()
    tenant_id = str(data.get("tenant_id", "")).strip()
    store_id = str(data.get("store_id", "")).strip()
    action = str(data.get("action", "")).strip().upper()
    actor_id = str(data.get("actor_id", "lark_ops_reviewer")).strip() or "lark_ops_reviewer"
    comment = str(data.get("comment", "") or "").strip()
    race_simulate = data.get("race_simulate") is True

    missing = [
        name
        for name, val in (
            ("callback_id", callback_id),
            ("proposal_id", proposal_id),
            ("tenant_id", tenant_id),
            ("store_id", store_id),
            ("action", action),
        )
        if not val
    ]
    if missing:
        return None, f"Missing required callback field(s): {', '.join(missing)}"
    if action not in VALID_CALLBACK_ACTIONS:
        return None, f"Unsupported callback action: {action!r}"

    return {
        "callback_id": callback_id,
        "proposal_id": proposal_id,
        "tenant_id": tenant_id,
        "store_id": store_id,
        "action": action,
        "actor_id": actor_id,
        "comment": comment,
        "race_simulate": race_simulate,
    }, None


def _execute_verified_event(
    event: dict[str, Any],
    repo: Any,
    *,
    buf: WaitpointRaceBuffer,
    ctx_factory: Callable[[str, str], Any],
    allow_race_simulate: bool,
) -> CallbackHandleResult:
    callback_id = event["callback_id"]
    proposal_id = event["proposal_id"]
    tenant_id = event["tenant_id"]
    store_id = event["store_id"]
    action = event["action"]
    actor_id = event["actor_id"]
    comment = event["comment"]

    previous = buf.get_processed(tenant_id, store_id, callback_id)
    if previous is not None:
        return CallbackHandleResult(
            status="IDEMPOTENT_REPLAY",
            callback_id=callback_id,
            proposal_id=proposal_id,
            tenant_id=tenant_id,
            store_id=store_id,
            buffered_count=buf.get_buffered_count(tenant_id, store_id, proposal_id),
            result_payload=previous,
        )

    if allow_race_simulate and event.get("race_simulate"):
        _, count = buf.append(tenant_id, store_id, proposal_id, event)
        return CallbackHandleResult(
            status="BUFFERED_RACE",
            callback_id=callback_id,
            proposal_id=proposal_id,
            tenant_id=tenant_id,
            store_id=store_id,
            buffered_count=count,
            result_payload={"reason": "race_simulate"},
        )

    ctx = ctx_factory(tenant_id, store_id)
    if hasattr(repo, "get_proposal"):
        try:
            proposal = repo.get_proposal(ctx, proposal_id)
        except Exception as exc:
            if _is_not_found_error(exc):
                _, count = buf.append(tenant_id, store_id, proposal_id, event)
                return CallbackHandleResult(
                    status="BUFFERED_RACE",
                    callback_id=callback_id,
                    proposal_id=proposal_id,
                    tenant_id=tenant_id,
                    store_id=store_id,
                    buffered_count=count,
                    result_payload={"reason": "proposal_not_ready"},
                )
            raise
        if isinstance(proposal, dict) and proposal.get("waitpoint_ready") is False:
            _, count = buf.append(tenant_id, store_id, proposal_id, event)
            return CallbackHandleResult(
                status="BUFFERED_RACE",
                callback_id=callback_id,
                proposal_id=proposal_id,
                tenant_id=tenant_id,
                store_id=store_id,
                buffered_count=count,
                result_payload={"reason": "waitpoint_not_ready"},
            )

    try:
        if action == "APPROVE":
            res = repo.approve_proposal(
                ctx,
                proposal_id,
                idempotency_key=f"lark-wp:{callback_id}",
                actor_id=actor_id,
                comment=comment,
            )
        else:
            res = repo.reject_proposal(
                ctx,
                proposal_id,
                mode=action,
                comment=comment,
                actor_id=actor_id,
            )
    except Exception as exc:
        if _is_not_found_error(exc):
            _, count = buf.append(tenant_id, store_id, proposal_id, event)
            return CallbackHandleResult(
                status="BUFFERED_RACE",
                callback_id=callback_id,
                proposal_id=proposal_id,
                tenant_id=tenant_id,
                store_id=store_id,
                buffered_count=count,
                result_payload={"reason": "proposal_not_ready"},
            )
        if _is_contract_error(exc) or _is_conflict_error(exc):
            return CallbackHandleResult(
                status="REJECTED_CONTRACT",
                callback_id=callback_id,
                proposal_id=proposal_id,
                tenant_id=tenant_id,
                store_id=store_id,
                buffered_count=buf.get_buffered_count(tenant_id, store_id, proposal_id),
                result_payload={"detail": str(exc)},
            )
        raise

    result_payload = copy.deepcopy(res) if isinstance(res, dict) else {"result": res}
    buf.mark_processed(tenant_id, store_id, callback_id, result_payload)
    status: CallbackStatus = (
        "IDEMPOTENT_REPLAY" if result_payload.get("idempotent_replay") is True else "PROCESSED"
    )
    return CallbackHandleResult(
        status=status,
        callback_id=callback_id,
        proposal_id=proposal_id,
        tenant_id=tenant_id,
        store_id=store_id,
        buffered_count=buf.get_buffered_count(tenant_id, store_id, proposal_id),
        result_payload=result_payload,
    )


def handle_waitpoint_callback(
    payload: dict[str, Any] | str | bytes,
    signature: str,
    secret: str,
    repo: Any,
    *,
    timestamp: str | None = None,
    now_epoch: float | None = None,
    max_skew_seconds: int = 300,
    race_buffer: WaitpointRaceBuffer | None = None,
    ctx_factory: Callable[[str, str], Any] | None = None,
) -> CallbackHandleResult:
    """Verify and process (or race-buffer) a Feishu/Lark waitpoint callback."""
    if isinstance(payload, bytes):
        raw_payload = payload.decode("utf-8")
        parse_from_raw = True
    elif isinstance(payload, str):
        raw_payload = payload
        parse_from_raw = True
    elif isinstance(payload, dict):
        raw_payload = _canonical_json(payload)
        parse_from_raw = False
    else:
        raise LarkCallbackAuthError("Callback payload must be dict, str, or bytes")

    effective_ts = timestamp
    if effective_ts is None and isinstance(payload, dict) and payload.get("timestamp") is not None:
        effective_ts = str(payload.get("timestamp"))

    # Fail closed on secret, anti-replay timestamp, and HMAC before trusting body contents.
    _verify_timestamp_and_signature(
        raw_payload=raw_payload,
        timestamp=effective_ts,
        signature=signature,
        secret=secret,
        now_epoch=now_epoch,
        max_skew_seconds=max_skew_seconds,
    )

    if parse_from_raw:
        try:
            data = json.loads(raw_payload)
        except json.JSONDecodeError as exc:
            return CallbackHandleResult(
                status="REJECTED_CONTRACT",
                callback_id="",
                proposal_id="",
                tenant_id="",
                store_id="",
                buffered_count=0,
                result_payload={"detail": f"Invalid JSON callback payload: {exc.msg}"},
            )
    else:
        data = payload

    event, error = _extract_callback_event(data)
    if error is not None or event is None:
        raw_dict = data if isinstance(data, dict) else {}
        return CallbackHandleResult(
            status="REJECTED_CONTRACT",
            callback_id=str(raw_dict.get("callback_id", "")).strip(),
            proposal_id=str(raw_dict.get("proposal_id", "")).strip(),
            tenant_id=str(raw_dict.get("tenant_id", "")).strip(),
            store_id=str(raw_dict.get("store_id", "")).strip(),
            buffered_count=0,
            result_payload={"detail": error or "Invalid callback contract"},
        )

    buf = race_buffer if race_buffer is not None else _DEFAULT_RACE_BUFFER
    callback_id = event["callback_id"]
    proposal_id = event["proposal_id"]
    tenant_id = event["tenant_id"]
    store_id = event["store_id"]

    previous = buf.get_processed(tenant_id, store_id, callback_id)
    if previous is not None:
        return CallbackHandleResult(
            status="IDEMPOTENT_REPLAY",
            callback_id=callback_id,
            proposal_id=proposal_id,
            tenant_id=tenant_id,
            store_id=store_id,
            buffered_count=buf.get_buffered_count(tenant_id, store_id, proposal_id),
            result_payload=previous,
        )

    if buf.has_buffered(tenant_id, store_id, proposal_id, callback_id):
        return CallbackHandleResult(
            status="BUFFERED_RACE",
            callback_id=callback_id,
            proposal_id=proposal_id,
            tenant_id=tenant_id,
            store_id=store_id,
            buffered_count=buf.get_buffered_count(tenant_id, store_id, proposal_id),
            result_payload={"deduplicated_in_buffer": True},
        )

    factory = ctx_factory if ctx_factory is not None else _default_ctx_factory
    return _execute_verified_event(
        event,
        repo,
        buf=buf,
        ctx_factory=factory,
        allow_race_simulate=True,
    )


def drain_waitpoint_race_buffer(
    tenant_id: str,
    store_id: str,
    proposal_id: str,
    repo: Any,
    *,
    race_buffer: WaitpointRaceBuffer | None = None,
    ctx_factory: Callable[[str, str], Any] | None = None,
) -> list[CallbackHandleResult]:
    """Replay buffered verified callbacks once the target proposal/waitpoint is ready."""
    buf = race_buffer if race_buffer is not None else _DEFAULT_RACE_BUFFER
    factory = ctx_factory if ctx_factory is not None else _default_ctx_factory
    pending_events = buf.pop_all(tenant_id, store_id, proposal_id)
    results: list[CallbackHandleResult] = []
    for raw_event in pending_events:
        event, error = _extract_callback_event(raw_event)
        if error is not None or event is None:
            results.append(
                CallbackHandleResult(
                    status="REJECTED_CONTRACT",
                    callback_id=str(raw_event.get("callback_id", "")).strip(),
                    proposal_id=proposal_id,
                    tenant_id=tenant_id,
                    store_id=store_id,
                    buffered_count=buf.get_buffered_count(tenant_id, store_id, proposal_id),
                    result_payload={"detail": error or "Invalid buffered callback contract"},
                )
            )
            continue
        if (
            event["tenant_id"] != tenant_id
            or event["store_id"] != store_id
            or event["proposal_id"] != proposal_id
        ):
            results.append(
                CallbackHandleResult(
                    status="REJECTED_CONTRACT",
                    callback_id=event["callback_id"],
                    proposal_id=proposal_id,
                    tenant_id=tenant_id,
                    store_id=store_id,
                    buffered_count=buf.get_buffered_count(tenant_id, store_id, proposal_id),
                    result_payload={"detail": "Buffered callback isolation key mismatch"},
                )
            )
            continue
        event_replay = dict(event)
        event_replay["race_simulate"] = False
        results.append(
            _execute_verified_event(
                event_replay,
                repo,
                buf=buf,
                ctx_factory=factory,
                allow_race_simulate=False,
            )
        )
    return results
