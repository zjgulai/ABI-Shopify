"""Dual-mode control-plane repository (PostgreSQL 16 RLS WAL & offline in-memory preview)."""

from __future__ import annotations

import copy
import json
import threading
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any, Protocol

from pydantic import ValidationError

from schemas.contracts import (
    ChangeProposal,
    DenominatorAuditRecord,
    FieldExceptionRule,
    GateCode,
)

from .context import RequestTenantStoreContext, _ensure_pack_registry_path
from .db import canonical_state_hash, connect_pg, tenant_store_transaction
from .seed_data import (
    build_all_brand_proposals,
    build_all_brand_stores,
    build_brand_proposals,
    build_brand_stores,
    build_cockpit_overview,
    build_store_denominator,
    enrich_proposal_plain_fields,
    get_store_meta,
    store_badge_for_status,
)

_ensure_pack_registry_path()

from packages.operators.pack_registry import get_default_pack_registry  # noqa: E402

DELAY_REVERIFY_HOURS = 48
CM3_FLOOR_PCT = 28.0
ALLOWED_L3_ACTIONS = frozenset({"ORDER_RISK_TAG", "LINK_HYGIENE"})
FORBIDDEN_HIGH_RISK_L3_ACTIONS = frozenset(
    {
        "DELETE_PRODUCT",
        "PUBLISH_PRODUCT",
        "CREATE_REFUND",
        "MODIFY_PAYMENT_GATEWAY",
        "PUBLISH_THEME",
        "UPDATE_LEDGER",
    }
)
ROLLBACK_ELIGIBLE_STATUSES = frozenset({"READBACK_PASSED", "VERIFIED"})
VALID_REJECT_MODES = frozenset({"REJECT", "RETURN_FOR_REWRITE"})
VALID_STORE_STATUSES = frozenset({"PROVISIONING", "ACTIVE", "PAUSED", "READ_ONLY", "DECOMMISSIONED"})
_INFINITE_EXPIRY_TOKENS = frozenset({"infinity", "+infinity", "-infinity", "inf", "+inf", "-inf", "never", "none", "null"})


class ControlPlaneError(Exception):
    """Base domain error mapped to HTTP responses by the FastAPI layer."""

    status_code: int = 500


class NotFoundError(ControlPlaneError):
    status_code = 404


class ConflictError(ControlPlaneError):
    status_code = 409


class ContractRejectedError(ControlPlaneError):
    status_code = 422


class ControlPlaneRepository(Protocol):
    """Storage abstraction for multi-tenant/store control-plane operations (DIP)."""

    def list_stores(self, ctx: RequestTenantStoreContext) -> list[dict[str, Any]]: ...

    def get_store(self, ctx: RequestTenantStoreContext) -> dict[str, Any]: ...

    def update_store_status(
        self,
        ctx: RequestTenantStoreContext,
        new_status: str,
    ) -> dict[str, Any]: ...

    def list_field_exceptions(self, ctx: RequestTenantStoreContext) -> list[dict[str, Any]]: ...

    def create_field_exception(
        self,
        ctx: RequestTenantStoreContext,
        payload: dict[str, Any],
    ) -> dict[str, Any]: ...

    def record_denominator_audit(
        self,
        ctx: RequestTenantStoreContext,
        record: DenominatorAuditRecord | dict[str, Any],
    ) -> dict[str, Any]: ...

    def get_cockpit_overview(self, ctx: RequestTenantStoreContext) -> dict[str, Any]: ...

    def list_proposals(
        self,
        ctx: RequestTenantStoreContext,
        *,
        status: str | None = None,
        autonomy_level: str | None = None,
    ) -> list[dict[str, Any]]: ...

    def get_proposal(self, ctx: RequestTenantStoreContext, proposal_id: str) -> dict[str, Any]: ...

    def create_proposal(
        self,
        ctx: RequestTenantStoreContext,
        proposal_data: dict[str, Any],
    ) -> dict[str, Any]: ...

    def cancel_pending_proposal(
        self,
        ctx: RequestTenantStoreContext,
        proposal_id: str,
        *,
        reason: str = "",
    ) -> dict[str, Any] | None: ...

    def approve_proposal(
        self,
        ctx: RequestTenantStoreContext,
        proposal_id: str,
        *,
        idempotency_key: str,
        actor_id: str = "ops_lead",
        comment: str = "",
    ) -> dict[str, Any]: ...

    def reject_proposal(
        self,
        ctx: RequestTenantStoreContext,
        proposal_id: str,
        *,
        mode: str,
        comment: str,
        actor_id: str = "ops_lead",
    ) -> dict[str, Any]: ...

    def list_ledger(
        self,
        ctx: RequestTenantStoreContext,
        *,
        proposal_id: str | None = None,
        verify_status: str | None = None,
    ) -> list[dict[str, Any]]: ...

    def rollback_mutation(
        self,
        ctx: RequestTenantStoreContext,
        mutation_id: str,
        *,
        idempotency_key: str,
        actor_id: str = "ops_lead",
        reason: str = "",
    ) -> dict[str, Any]: ...

    def set_store_allowed_l3_actions(
        self,
        ctx: RequestTenantStoreContext,
        actions: tuple[str, ...] | list[str] | frozenset[str],
    ) -> tuple[str, ...]: ...

    def get_store_allowed_l3_actions(
        self,
        ctx: RequestTenantStoreContext,
    ) -> frozenset[str]: ...

    def l3_auto_execute(
        self,
        ctx: RequestTenantStoreContext,
        *,
        idempotency_key: str,
        action_type: str,
        proposal_id: str | None = None,
        entity_gid: str = "gid://shopify/Order/98421",
        title: str | None = None,
        dry_run_diff: dict[str, Any] | None = None,
        gate_results: list[dict[str, Any]] | None = None,
        evidences: list[dict[str, Any]] | None = None,
        before_snapshot: dict[str, Any] | None = None,
        after_snapshot: dict[str, Any] | None = None,
        cm3_impact: dict[str, Any] | None = None,
        actor_id: str = "routine_l3_guard",
    ) -> dict[str, Any]: ...


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    return value


def _reverse_diff(dry_run_diff: dict[str, Any]) -> dict[str, Any]:
    reversed_patch: dict[str, Any] = {}
    for field, change in dry_run_diff.items():
        if isinstance(change, dict) and "before" in change and "after" in change:
            reversed_patch[field] = {
                "before": copy.deepcopy(change["after"]),
                "after": copy.deepcopy(change["before"]),
            }
        else:
            reversed_patch[field] = {"reverted_from": copy.deepcopy(change)}
    return reversed_patch


def _validate_approve_preconditions(proposal: dict[str, Any]) -> ChangeProposal:
    """Enforce (1) 4 gates all green (409) and (2) ChangeProposal contract (422)."""
    raw_gates = proposal.get("gate_results_json") or []
    expected_codes = {code.value for code in GateCode}
    seen_codes = [g.get("gate_code") for g in raw_gates if isinstance(g, dict)]
    if len(seen_codes) != len(expected_codes) or set(seen_codes) != expected_codes:
        raise ConflictError(
            f"Proposal {proposal['proposal_id']} must provide exactly 4 unique governance gates before approval"
        )
    failed = [
        str(g.get("gate_code"))
        for g in raw_gates
        if isinstance(g, dict) and not g.get("passed", False)
    ]
    if failed:
        raise ConflictError(
            f"Proposal {proposal['proposal_id']} blocked by failed gate(s): {', '.join(failed)}"
        )

    try:
        return ChangeProposal(
            proposal_id=proposal["proposal_id"],
            tenant_id=proposal["tenant_id"],
            store_id=proposal["store_id"],
            entity_gid=proposal["entity_gid"],
            autonomy_level=proposal["autonomy_level"],
            dry_run_diff=proposal["dry_run_diff_json"],
            gate_results=raw_gates,
            evidences=proposal["evidences_json"],
        )
    except ValidationError as exc:
        raise ContractRejectedError(str(exc)) from exc


def _resolve_store_cm3_floor_pct(ctx: RequestTenantStoreContext) -> float:
    resolved = get_default_pack_registry().resolve_by_tenant_store(ctx.tenant_id, ctx.store_id)
    if resolved is not None:
        return float(resolved[0].cm3_floor_pct)
    return CM3_FLOOR_PCT


def _validate_l3_auto_execute_payload(
    ctx: RequestTenantStoreContext,
    *,
    idempotency_key: str,
    action_type: str,
    proposal_id: str | None,
    entity_gid: str,
    title: str | None,
    dry_run_diff: dict[str, Any] | None,
    gate_results: list[dict[str, Any]] | None,
    evidences: list[dict[str, Any]] | None,
    before_snapshot: dict[str, Any] | None,
    after_snapshot: dict[str, Any] | None,
    cm3_impact: dict[str, Any] | None,
    actor_id: str,
    allowed_l3_actions: frozenset[str] | None = None,
) -> tuple[str, str, str, dict[str, Any]]:
    """Fail-closed L3 guardrail validation before any ledger write."""
    key = idempotency_key.strip() if isinstance(idempotency_key, str) else ""
    if not key:
        raise ContractRejectedError("idempotency_key must not be blank")
    actor = actor_id.strip() if isinstance(actor_id, str) and actor_id.strip() else "routine_l3_guard"
    normalized_action = action_type.strip().upper() if isinstance(action_type, str) else ""
    effective_allowed = (
        ALLOWED_L3_ACTIONS
        if allowed_l3_actions is None
        else (frozenset(allowed_l3_actions) & ALLOWED_L3_ACTIONS)
    )
    if normalized_action in FORBIDDEN_HIGH_RISK_L3_ACTIONS or normalized_action not in effective_allowed:
        raise ContractRejectedError(
            f"L3 action '{normalized_action}' is prohibited; allowed actions: {sorted(effective_allowed)}"
        )

    cm3_floor_pct = _resolve_store_cm3_floor_pct(ctx)
    cm3_obj = copy.deepcopy(cm3_impact) if cm3_impact is not None else {}
    if not isinstance(cm3_obj, dict):
        raise ContractRejectedError("cm3_impact must be a JSON object")
    if "after_cm3_pct" in cm3_obj and cm3_obj["after_cm3_pct"] is not None:
        try:
            after_cm3_pct = float(cm3_obj["after_cm3_pct"])
        except (TypeError, ValueError) as exc:
            raise ContractRejectedError("cm3_impact.after_cm3_pct must be numeric") from exc
        if after_cm3_pct < cm3_floor_pct:
            raise ContractRejectedError(
                f"CM3 floor violated (CM3_FLOOR_BREACH): after_cm3_pct={after_cm3_pct:.2f}% < {cm3_floor_pct:.1f}%"
            )
    elif "cm3_after" in cm3_obj and cm3_obj["cm3_after"] is not None:
        try:
            raw_cm3_after = float(cm3_obj["cm3_after"])
        except (TypeError, ValueError) as exc:
            raise ContractRejectedError("cm3_impact.cm3_after must be numeric") from exc
        pct_val = raw_cm3_after * 100.0 if 0.0 <= raw_cm3_after <= 1.0 else raw_cm3_after
        if pct_val < cm3_floor_pct:
            raise ContractRejectedError(
                f"CM3 floor violated (CM3_FLOOR_BREACH): cm3_after={pct_val:.2f}% < {cm3_floor_pct:.1f}%"
            )

    if gate_results is None:
        resolved_gates = [
            {
                "gate_code": code.value,
                "passed": True,
                "detail": f"L3 {normalized_action} deterministic guardrail passed",
            }
            for code in GateCode
        ]
    else:
        if not isinstance(gate_results, list):
            raise ConflictError("L3 gate_results must be a list containing all 4 unique passed gates")
        expected_codes = {code.value for code in GateCode}
        seen_codes = [g.get("gate_code") for g in gate_results if isinstance(g, dict)]
        if len(seen_codes) != len(expected_codes) or set(seen_codes) != expected_codes:
            raise ConflictError(
                "L3 auto-execute requires exactly 4 unique governance gates covering all GateCode members"
            )
        failed = [
            str(g.get("gate_code"))
            for g in gate_results
            if isinstance(g, dict) and g.get("passed") is not True
        ]
        if failed:
            raise ConflictError(
                f"L3 auto-execute blocked by failed gate(s): {', '.join(failed)}"
            )
        resolved_gates = copy.deepcopy(gate_results)

    if evidences is None:
        resolved_evidences = [
            {
                "evidence_id": f"ev-r-l3-{normalized_action.lower()}",
                "grade": "R",
                "source": f"l3_guardrail/{normalized_action.lower()}",
                "summary": f"Deterministic rule check passed for {normalized_action}",
            }
        ]
    else:
        if not isinstance(evidences, list) or not evidences:
            raise ContractRejectedError("L3 auto-execute requires non-empty R or E grade evidence")
        has_strong = any(
            isinstance(item, dict) and str(item.get("grade", "")).upper() in ("R", "E")
            for item in evidences
        )
        if not has_strong:
            raise ContractRejectedError(
                "Pure M-grade evidence cannot trigger L3 autonomous execution; R or E evidence is required"
            )
        resolved_evidences = copy.deepcopy(evidences)

    default_diff = (
        {"risk_tag": {"before": "NONE", "after": "HIGH_RISK_HOLD"}}
        if normalized_action == "ORDER_RISK_TAG"
        else {"link_status": {"before": "BROKEN_302", "after": "CANONICAL_200"}}
    )
    resolved_diff = copy.deepcopy(dry_run_diff) if dry_run_diff is not None else default_diff
    resolved_before = (
        copy.deepcopy(before_snapshot)
        if before_snapshot is not None
        else {"action_type": normalized_action, "state": "BEFORE"}
    )
    resolved_after = (
        copy.deepcopy(after_snapshot)
        if after_snapshot is not None
        else {"action_type": normalized_action, "state": "AFTER", "applied": True}
    )
    if not isinstance(resolved_before, dict) or not isinstance(resolved_after, dict):
        raise ContractRejectedError("before_snapshot and after_snapshot must be JSON objects")

    resolved_title = (
        title.strip()
        if isinstance(title, str) and title.strip()
        else (
            "L3 自动打标：高风险订单挂起标记"
            if normalized_action == "ORDER_RISK_TAG"
            else "L3 自动巡检：死链/跳转卫生修复"
        )
    )
    resolved_proposal_id = (
        proposal_id.strip()
        if isinstance(proposal_id, str) and proposal_id.strip()
        else f"PROP-L3-{normalized_action[:6]}-{uuid.uuid4().hex[:6].upper()}"
    )

    try:
        ChangeProposal(
            proposal_id=resolved_proposal_id,
            tenant_id=ctx.tenant_id,
            store_id=ctx.store_id,
            entity_gid=entity_gid.strip(),
            autonomy_level="L3",
            dry_run_diff=resolved_diff,
            gate_results=resolved_gates,
            evidences=resolved_evidences,
        )
    except ValidationError as exc:
        raise ContractRejectedError(str(exc)) from exc

    now_iso = _utc_now().isoformat()
    proposal_doc = enrich_proposal_plain_fields(
        {
            "tenant_id": ctx.tenant_id,
            "store_id": ctx.store_id,
            "proposal_id": resolved_proposal_id,
            "entity_gid": entity_gid.strip(),
            "title": resolved_title,
            "autonomy_level": "L3",
            "status": "WAITING_APPROVAL",
            "dry_run_diff_json": resolved_diff,
            "gate_results_json": resolved_gates,
            "evidences_json": resolved_evidences,
            "exception_rule_ref": None,
            "cm3_impact_json": cm3_obj,
            "affected_sku_count": 1,
            "waitpoint_timeout_label": "48h",
            "before_snapshot_json": resolved_before,
            "after_snapshot_json": resolved_after,
            "created_at": now_iso,
            "updated_at": now_iso,
        }
    )
    return key, actor, normalized_action, proposal_doc


def _validate_reject_inputs(mode: str, comment: str) -> tuple[str, str]:
    normalized_mode = mode.strip().upper()
    normalized_comment = comment.strip()
    if normalized_mode not in VALID_REJECT_MODES:
        raise ContractRejectedError(
            f"mode must be one of {sorted(VALID_REJECT_MODES)}, got {mode!r}"
        )
    if normalized_mode == "RETURN_FOR_REWRITE" and not normalized_comment:
        raise ContractRejectedError("RETURN_FOR_REWRITE requires a non-blank comment")
    return normalized_mode, normalized_comment


def _simulate_write_and_verify_readback(
    after_snapshot: dict[str, Any],
    expected_after_hash: str,
) -> dict[str, Any]:
    """Simulate external write + immediate readback and verify SHA-256 digest match."""
    readback_snapshot = copy.deepcopy(after_snapshot)
    actual_hash = canonical_state_hash(readback_snapshot)
    if actual_hash != expected_after_hash:
        raise ConflictError(
            f"Readback state hash mismatch: expected {expected_after_hash}, got {actual_hash}"
        )
    return readback_snapshot


_PLAIN_FIELD_KEYS = (
    "plain_title",
    "plain_gain_label",
    "plain_remaining_label",
    "plain_check_lights",
    "plain_before_items",
    "plain_after_items",
    "e2e_replay_summary",
)


def _prepare_new_proposal(
    ctx: RequestTenantStoreContext,
    proposal_data: dict[str, Any],
) -> dict[str, Any]:
    """Validate and normalize a new proposal payload scoped to ctx."""
    raw = copy.deepcopy(proposal_data)
    raw_tenant = raw.get("tenant_id", ctx.tenant_id)
    raw_store = raw.get("store_id", ctx.store_id)
    if raw_tenant != ctx.tenant_id or raw_store != ctx.store_id:
        raise ContractRejectedError(
            "Isolation context mismatch between request context and proposal_data"
        )

    proposal_id = str(raw.get("proposal_id") or f"PROP-{_utc_now().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}").strip()
    entity_gid = str(raw.get("entity_gid") or "").strip()
    title = str(raw.get("title") or "").strip()
    autonomy_level = str(raw.get("autonomy_level") or "L2").strip().upper()
    if not proposal_id or not entity_gid or not title:
        raise ContractRejectedError("proposal_id, entity_gid, and title must be non-blank")

    dry_run_diff = raw.get("dry_run_diff_json")
    gate_results = raw.get("gate_results_json")
    evidences = raw.get("evidences_json")
    if not isinstance(dry_run_diff, dict) or not dry_run_diff:
        raise ContractRejectedError("dry_run_diff_json must be a non-empty dict")
    if not isinstance(gate_results, list):
        raise ContractRejectedError("gate_results_json must be a list")
    if not isinstance(evidences, list):
        raise ContractRejectedError("evidences_json must be a list")

    now_iso = _utc_now().isoformat()
    normalized: dict[str, Any] = {
        "tenant_id": ctx.tenant_id,
        "store_id": ctx.store_id,
        "proposal_id": proposal_id,
        "entity_gid": entity_gid,
        "title": title,
        "autonomy_level": autonomy_level,
        "status": "WAITING_APPROVAL",
        "dry_run_diff_json": dry_run_diff,
        "gate_results_json": gate_results,
        "evidences_json": evidences,
        "exception_rule_ref": raw.get("exception_rule_ref"),
        "cm3_impact_json": raw.get("cm3_impact_json") if isinstance(raw.get("cm3_impact_json"), dict) else {},
        "affected_sku_count": int(raw.get("affected_sku_count", 1)),
        "waitpoint_timeout_label": str(raw.get("waitpoint_timeout_label") or "24h").strip() or "24h",
        "before_snapshot_json": raw.get("before_snapshot_json") if isinstance(raw.get("before_snapshot_json"), dict) else {},
        "after_snapshot_json": raw.get("after_snapshot_json") if isinstance(raw.get("after_snapshot_json"), dict) else {},
        "created_at": str(raw.get("created_at") or now_iso),
        "updated_at": str(raw.get("updated_at") or now_iso),
    }
    if normalized["affected_sku_count"] < 0:
        raise ContractRejectedError("affected_sku_count must be >= 0")

    try:
        ChangeProposal(
            proposal_id=normalized["proposal_id"],
            tenant_id=normalized["tenant_id"],
            store_id=normalized["store_id"],
            entity_gid=normalized["entity_gid"],
            autonomy_level=normalized["autonomy_level"],
            dry_run_diff=normalized["dry_run_diff_json"],
            gate_results=normalized["gate_results_json"],
            evidences=normalized["evidences_json"],
        )
    except ValidationError as exc:
        raise ContractRejectedError(str(exc)) from exc

    for key in _PLAIN_FIELD_KEYS:
        if key in raw and raw[key] is not None:
            normalized[key] = raw[key]

    return enrich_proposal_plain_fields(normalized)


def _validate_store_status(new_status: str) -> str:
    cleaned = new_status.strip().upper() if isinstance(new_status, str) else ""
    if cleaned not in VALID_STORE_STATUSES:
        raise ContractRejectedError(
            f"store_status must be one of {sorted(VALID_STORE_STATUSES)}, got {new_status!r}"
        )
    return cleaned


def _format_store_record(row: dict[str, Any]) -> dict[str, Any]:
    store_id = str(row["store_id"])
    tenant_id = str(row["tenant_id"])
    store_status = str(row["store_status"])
    meta = get_store_meta(tenant_id, store_id) or {}
    currency_code = str(row.get("currency_code") or meta.get("currency_code") or "USD").strip().upper()
    currency_symbol = str(
        meta.get("currency_symbol")
        or {"USD": "$", "EUR": "€", "GBP": "£", "CAD": "CA$"}.get(currency_code, currency_code)
    )
    display_name = str(meta.get("display_name") or row.get("display_name") or store_id)
    return {
        "store_id": store_id,
        "slug": str(meta.get("slug") or store_id),
        "tenant_id": tenant_id,
        "brand_id": str(row["brand_id"]),
        "myshopify_domain": str(row["myshopify_domain"]),
        "display_name": display_name,
        "market_code": str(meta.get("market_code") or "GLOBAL"),
        "market_label": str(meta.get("market_label") or "默认"),
        "currency_code": currency_code,
        "currency_symbol": currency_symbol,
        "market_pill": str(meta.get("market_pill") or f"{currency_code} ({currency_symbol})"),
        "store_status": store_status,
        "badge": store_badge_for_status(store_id, store_status),
        "timezone": str(row.get("timezone") or meta.get("timezone") or "UTC"),
        "is_benchmark_store": bool(row.get("is_benchmark_store", False)),
        "product_count": int(meta.get("product_count", 0)),
        "tax_regime": str(meta.get("tax_regime") or "STANDARD"),
        "locales": list(meta.get("locales") or ["en-US"]),
        "compliance_tags": list(meta.get("compliance_tags") or []),
        "summary_note": str(meta.get("summary_note") or ""),
        "primary_route": str(meta.get("primary_route") or "/cockpit"),
        "created_at": _iso(row.get("created_at")),
        "updated_at": _iso(row.get("updated_at")),
    }


def _validate_field_exception_payload(
    ctx: RequestTenantStoreContext,
    payload: dict[str, Any],
) -> FieldExceptionRule:
    if not isinstance(payload, dict):
        raise ContractRejectedError("Field exception payload must be a JSON object")
    raw_tenant = payload.get("tenant_id", ctx.tenant_id)
    raw_store = payload.get("store_id", ctx.store_id)
    if raw_tenant != ctx.tenant_id or raw_store != ctx.store_id:
        raise ContractRejectedError(
            "Isolation context mismatch between request context and field exception payload"
        )
    raw_expiry = payload.get("expires_at")
    if raw_expiry is None:
        raise ContractRejectedError("expires_at is required and must be a finite future UTC timestamp")
    if isinstance(raw_expiry, str):
        stripped_exp = raw_expiry.strip()
        if not stripped_exp or stripped_exp.casefold() in _INFINITE_EXPIRY_TOKENS:
            raise ContractRejectedError("expires_at cannot be blank or infinite")
    target_field = payload.get("target_field")
    if isinstance(target_field, str) and (
        not target_field.strip()
        or target_field.strip() == "*"
        or target_field.strip().casefold() == "all"
    ):
        raise ContractRejectedError("target_field cannot be blank, wildcard '*', or 'all'")

    candidate = {
        "tenant_id": ctx.tenant_id,
        "store_id": ctx.store_id,
        "entity_selector": payload.get("entity_selector"),
        "rule_code": payload.get("rule_code"),
        "target_field": payload.get("target_field"),
        "reason_code": payload.get("reason_code"),
        "approved_by": payload.get("approved_by", "ops_lead"),
        "expires_at": raw_expiry,
    }
    try:
        return FieldExceptionRule.model_validate(candidate)
    except ValidationError as exc:
        raise ContractRejectedError(str(exc)) from exc


def _validate_denominator_record(
    ctx: RequestTenantStoreContext,
    record: DenominatorAuditRecord | dict[str, Any],
) -> DenominatorAuditRecord:
    try:
        validated = (
            record
            if isinstance(record, DenominatorAuditRecord)
            else DenominatorAuditRecord.model_validate(record)
        )
    except ValidationError as exc:
        raise ContractRejectedError(str(exc)) from exc
    if validated.tenant_id != ctx.tenant_id or validated.store_id != ctx.store_id:
        raise ContractRejectedError(
            "Isolation context mismatch between request context and denominator audit record"
        )
    return validated


def _pgcode(exc: Exception) -> str | None:
    return getattr(exc, "pgcode", None) or getattr(exc, "sqlstate", None)


class InMemoryControlPlaneRepository:
    """Deterministic offline preview repository mirroring PG16 RLS & WAL invariants."""

    def __init__(self, *, seed_momcozy: bool = True, seed_all_brands: bool | None = None) -> None:
        self._lock = threading.RLock()
        self._proposals: dict[tuple[str, str, str], dict[str, Any]] = {}
        self._ledger: list[dict[str, Any]] = []
        self._ledger_by_id: dict[str, dict[str, Any]] = {}
        self._idempotency_index: dict[str, str] = {}
        self._waitpoints: list[dict[str, Any]] = []
        self._review_notes: list[dict[str, Any]] = []
        self._denominators: dict[tuple[str, str], dict[str, Any]] = {}
        self._stores: dict[tuple[str, str], dict[str, Any]] = {}
        self._field_exceptions: list[dict[str, Any]] = []
        self._denominator_history: list[dict[str, Any]] = []
        self._allowed_l3_by_store: dict[tuple[str, str], frozenset[str]] = {}

        should_seed = seed_momcozy if seed_all_brands is None else seed_all_brands
        if should_seed:
            self._seed_all_brands()

    def _seed_momcozy_benchmark(self) -> None:
        """Backward-compatible alias delegating to multi-brand PackRegistry seeding."""
        self._seed_all_brands()

    def _seed_all_brands(self) -> None:
        now = _utc_now()
        now_iso = now.isoformat()
        expires = now + timedelta(hours=24)

        for store in build_all_brand_stores():
            store_row = {
                "store_id": store["store_id"],
                "tenant_id": store["tenant_id"],
                "brand_id": store["brand_id"],
                "myshopify_domain": store["myshopify_domain"],
                "display_name": store["display_name"],
                "store_status": store["store_status"],
                "timezone": store["timezone"],
                "currency_code": store["currency_code"],
                "is_benchmark_store": store["is_benchmark_store"],
                "created_at": now_iso,
                "updated_at": now_iso,
            }
            self._stores[(store["tenant_id"], store["store_id"])] = store_row
            denom = build_store_denominator(store["tenant_id"], store["store_id"]).model_dump()
            self._denominators[(store["tenant_id"], store["store_id"])] = denom
            self._denominator_history.append(
                {
                    "audit_id": str(uuid.uuid4()),
                    **copy.deepcopy(denom),
                    "created_at": now_iso,
                }
            )

        for proposal in build_all_brand_proposals():
            key = (proposal["tenant_id"], proposal["store_id"], proposal["proposal_id"])
            self._proposals[key] = copy.deepcopy(proposal)
            self._waitpoints.append(
                {
                    "waitpoint_id": str(uuid.uuid4()),
                    "tenant_id": proposal["tenant_id"],
                    "store_id": proposal["store_id"],
                    "proposal_id": proposal["proposal_id"],
                    "mutation_id": None,
                    "waitpoint_type": "APPROVAL",
                    "status": "WAITING",
                    "expires_at": expires.isoformat(),
                    "resolved_by": None,
                    "resumed_at": None,
                    "created_at": now_iso,
                    "updated_at": now_iso,
                }
            )

        for brand_pack in get_default_pack_registry().list_brand_packs():
            for exc in brand_pack.default_exceptions:
                self._field_exceptions.append(
                    {
                        "exception_id": str(uuid.uuid4()),
                        "rule_ref": exc.rule_ref,
                        "tenant_id": brand_pack.tenant_id,
                        "store_id": exc.store_id,
                        "entity_selector_json": copy.deepcopy(exc.entity_selector),
                        "rule_code": exc.rule_code,
                        "target_field": exc.target_field,
                        "reason_code": exc.reason_code,
                        "approved_by": exc.approved_by,
                        "created_at": now_iso,
                        "expires_at": (now + timedelta(days=180)).isoformat(),
                        "revoked_at": None,
                    }
                )

    def set_store_allowed_l3_actions(
        self,
        ctx: RequestTenantStoreContext,
        actions: tuple[str, ...] | list[str] | frozenset[str],
    ) -> tuple[str, ...]:
        cleaned = frozenset(
            str(a).strip().upper()
            for a in actions
            if str(a).strip().upper() in ALLOWED_L3_ACTIONS
        )
        with self._lock:
            self._allowed_l3_by_store[(ctx.tenant_id, ctx.store_id)] = cleaned
        return tuple(sorted(cleaned))

    def get_store_allowed_l3_actions(self, ctx: RequestTenantStoreContext) -> frozenset[str]:
        with self._lock:
            return self._allowed_l3_by_store.get((ctx.tenant_id, ctx.store_id), ALLOWED_L3_ACTIONS)

    def list_stores(self, ctx: RequestTenantStoreContext) -> list[dict[str, Any]]:
        with self._lock:
            brand_pack = get_default_pack_registry().get_brand_by_tenant(ctx.tenant_id)
            order = [s.store_id for s in brand_pack.stores] if brand_pack is not None else []
            items = [
                _format_store_record(row)
                for (t_id, _s_id), row in self._stores.items()
                if t_id == ctx.tenant_id
            ]
            items.sort(
                key=lambda item: (
                    order.index(item["store_id"]) if item["store_id"] in order else len(order),
                    item["store_id"],
                )
            )
            return items

    def get_store(self, ctx: RequestTenantStoreContext) -> dict[str, Any]:
        with self._lock:
            row = self._stores.get((ctx.tenant_id, ctx.store_id))
            if row is None:
                raise NotFoundError(f"Store '{ctx.store_id}' not found in active tenant context")
            return _format_store_record(row)

    def update_store_status(
        self,
        ctx: RequestTenantStoreContext,
        new_status: str,
    ) -> dict[str, Any]:
        validated_status = _validate_store_status(new_status)
        with self._lock:
            row = self._stores.get((ctx.tenant_id, ctx.store_id))
            if row is None:
                raise NotFoundError(f"Store '{ctx.store_id}' not found in active tenant context")
            row["store_status"] = validated_status
            row["updated_at"] = _utc_now().isoformat()
            return _format_store_record(row)

    def list_field_exceptions(self, ctx: RequestTenantStoreContext) -> list[dict[str, Any]]:
        with self._lock:
            rows = [
                copy.deepcopy(row)
                for row in reversed(self._field_exceptions)
                if row["tenant_id"] == ctx.tenant_id and row["store_id"] == ctx.store_id
            ]
            return rows

    def create_field_exception(
        self,
        ctx: RequestTenantStoreContext,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        rule = _validate_field_exception_payload(ctx, payload)
        now_iso = _utc_now().isoformat()
        row = {
            "exception_id": str(uuid.uuid4()),
            "tenant_id": rule.tenant_id,
            "store_id": rule.store_id,
            "entity_selector_json": copy.deepcopy(rule.entity_selector),
            "rule_code": rule.rule_code,
            "target_field": rule.target_field,
            "reason_code": rule.reason_code,
            "approved_by": rule.approved_by,
            "created_at": now_iso,
            "expires_at": rule.expires_at.astimezone(timezone.utc).isoformat(),
            "revoked_at": None,
        }
        with self._lock:
            self._field_exceptions.append(row)
            return copy.deepcopy(row)

    def record_denominator_audit(
        self,
        ctx: RequestTenantStoreContext,
        record: DenominatorAuditRecord | dict[str, Any],
    ) -> dict[str, Any]:
        validated = _validate_denominator_record(ctx, record)
        now_iso = _utc_now().isoformat()
        dumped = validated.model_dump()
        row = {
            "audit_id": str(uuid.uuid4()),
            **dumped,
            "created_at": now_iso,
        }
        with self._lock:
            self._denominators[(ctx.tenant_id, ctx.store_id)] = copy.deepcopy(dumped)
            self._denominator_history.append(row)
            return copy.deepcopy(row)

    def add_proposal(self, proposal: dict[str, Any]) -> None:
        """Register an additional test/preview proposal scoped to its tenant_id & store_id."""
        with self._lock:
            row = copy.deepcopy(proposal)
            key = (row["tenant_id"], row["store_id"], row["proposal_id"])
            self._proposals[key] = row

    def get_waitpoints(self, ctx: RequestTenantStoreContext, proposal_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            return [
                copy.deepcopy(wp)
                for wp in self._waitpoints
                if wp["tenant_id"] == ctx.tenant_id
                and wp["store_id"] == ctx.store_id
                and (proposal_id is None or wp["proposal_id"] == proposal_id)
            ]

    def get_cockpit_overview(self, ctx: RequestTenantStoreContext) -> dict[str, Any]:
        with self._lock:
            proposals = self.list_proposals(ctx)
            denom = self._denominators.get((ctx.tenant_id, ctx.store_id))
            overview = build_cockpit_overview(
                tenant_id=ctx.tenant_id,
                store_id=ctx.store_id,
                brand_id=ctx.brand_id,
                myshopify_domain=ctx.myshopify_domain,
                proposals=proposals,
                denominator_record=copy.deepcopy(denom) if denom else None,
            )
            store_row = self._stores.get((ctx.tenant_id, ctx.store_id))
            if store_row is not None:
                status = str(store_row["store_status"])
                overview["context"]["store_status"] = status
                overview["context"]["badge"] = store_badge_for_status(ctx.store_id, status)
            return overview

    def create_proposal(
        self,
        ctx: RequestTenantStoreContext,
        proposal_data: dict[str, Any],
    ) -> dict[str, Any]:
        """Insert a new WAITING_APPROVAL proposal and its APPROVAL waitpoint."""
        proposal = _prepare_new_proposal(ctx, proposal_data)
        key = (ctx.tenant_id, ctx.store_id, proposal["proposal_id"])
        now = _utc_now()
        expires = now + timedelta(hours=24)

        with self._lock:
            if key in self._proposals:
                raise ConflictError(
                    f"Proposal '{proposal['proposal_id']}' already exists in active store context"
                )
            self._proposals[key] = copy.deepcopy(proposal)
            waitpoint = {
                "waitpoint_id": str(uuid.uuid4()),
                "tenant_id": ctx.tenant_id,
                "store_id": ctx.store_id,
                "proposal_id": proposal["proposal_id"],
                "mutation_id": None,
                "waitpoint_type": "APPROVAL",
                "status": "WAITING",
                "expires_at": expires.isoformat(),
                "resolved_by": None,
                "resumed_at": None,
                "created_at": now.isoformat(),
                "updated_at": now.isoformat(),
            }
            self._waitpoints.append(waitpoint)
            result = copy.deepcopy(proposal)
            result["waitpoints"] = [copy.deepcopy(waitpoint)]
            return result

    def cancel_pending_proposal(
        self,
        ctx: RequestTenantStoreContext,
        proposal_id: str,
        *,
        reason: str = "",
    ) -> dict[str, Any] | None:
        """Remove an unapproved WAITING_APPROVAL proposal (used when reverting a recipe merge)."""
        with self._lock:
            key = (ctx.tenant_id, ctx.store_id, proposal_id)
            proposal = self._proposals.get(key)
            if proposal is None:
                return None
            if proposal["status"] != "WAITING_APPROVAL":
                raise ConflictError(
                    f"Proposal '{proposal_id}' is already '{proposal['status']}' and cannot be cancelled via revert"
                )
            has_ledger = any(
                row["tenant_id"] == ctx.tenant_id
                and row["store_id"] == ctx.store_id
                and row.get("proposal_id") == proposal_id
                for row in self._ledger
            )
            if has_ledger:
                raise ConflictError(
                    f"Proposal '{proposal_id}' already has ledger entries; use rollback instead"
                )
            removed = copy.deepcopy(self._proposals.pop(key))
            self._waitpoints = [
                wp
                for wp in self._waitpoints
                if not (
                    wp["tenant_id"] == ctx.tenant_id
                    and wp["store_id"] == ctx.store_id
                    and wp["proposal_id"] == proposal_id
                    and wp["waitpoint_type"] == "APPROVAL"
                    and wp["status"] == "WAITING"
                )
            ]
            removed["cancel_reason"] = reason
            return removed

    def list_proposals(
        self,
        ctx: RequestTenantStoreContext,
        *,
        status: str | None = None,
        autonomy_level: str | None = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            results = [
                enrich_proposal_plain_fields(p)
                for p in self._proposals.values()
                if p["tenant_id"] == ctx.tenant_id
                and p["store_id"] == ctx.store_id
                and (status is None or p["status"] == status)
                and (autonomy_level is None or p["autonomy_level"] == autonomy_level)
            ]
            results.sort(key=lambda item: item["proposal_id"])
            return results

    def get_proposal(self, ctx: RequestTenantStoreContext, proposal_id: str) -> dict[str, Any]:
        with self._lock:
            proposal = self._proposals.get((ctx.tenant_id, ctx.store_id, proposal_id))
            if proposal is None:
                raise NotFoundError(f"Proposal '{proposal_id}' not found in active store context")
            notes = [
                copy.deepcopy(n)
                for n in self._review_notes
                if n["tenant_id"] == ctx.tenant_id
                and n["store_id"] == ctx.store_id
                and n["proposal_id"] == proposal_id
            ]
            waitpoints = [
                copy.deepcopy(wp)
                for wp in self._waitpoints
                if wp["tenant_id"] == ctx.tenant_id
                and wp["store_id"] == ctx.store_id
                and wp["proposal_id"] == proposal_id
            ]
            result = enrich_proposal_plain_fields(proposal)
            result["review_notes"] = notes
            result["waitpoints"] = waitpoints
            return result

    def _insert_ledger_row(self, row: dict[str, Any]) -> dict[str, Any]:
        key = row["idempotency_key"]
        if key in self._idempotency_index:
            raise ConflictError(f"Idempotency key '{key}' already exists")
        stored = copy.deepcopy(row)
        self._ledger.append(stored)
        self._ledger_by_id[stored["mutation_id"]] = stored
        self._idempotency_index[key] = stored["mutation_id"]
        return copy.deepcopy(stored)

    def approve_proposal(
        self,
        ctx: RequestTenantStoreContext,
        proposal_id: str,
        *,
        idempotency_key: str,
        actor_id: str = "ops_lead",
        comment: str = "",
    ) -> dict[str, Any]:
        key = idempotency_key.strip()
        actor = actor_id.strip() or "ops_lead"
        if not key:
            raise ContractRejectedError("idempotency_key must not be blank")

        with self._lock:
            proposal = self._proposals.get((ctx.tenant_id, ctx.store_id, proposal_id))
            if proposal is None:
                raise NotFoundError(f"Proposal '{proposal_id}' not found in active store context")

            _validate_approve_preconditions(proposal)

            existing_id = self._idempotency_index.get(key)
            if existing_id is not None:
                existing = self._ledger_by_id[existing_id]
                if (
                    existing["tenant_id"] == ctx.tenant_id
                    and existing["store_id"] == ctx.store_id
                    and existing.get("proposal_id") == proposal_id
                    and existing["verify_status"] == "READBACK_PASSED"
                ):
                    pre_row = (
                        copy.deepcopy(self._ledger_by_id[existing["parent_mutation_id"]])
                        if existing.get("parent_mutation_id") in self._ledger_by_id
                        else None
                    )
                    reverify_wps = [
                        copy.deepcopy(wp)
                        for wp in self._waitpoints
                        if wp["tenant_id"] == ctx.tenant_id
                        and wp["store_id"] == ctx.store_id
                        and wp["proposal_id"] == proposal_id
                        and wp["waitpoint_type"] == "DELAY_REVERIFY"
                    ]
                    return {
                        "idempotent_replay": True,
                        "proposal": copy.deepcopy(proposal),
                        "pre_commit_mutation": pre_row,
                        "mutation": copy.deepcopy(existing),
                        "delay_reverify_waitpoint": reverify_wps[-1] if reverify_wps else None,
                    }
                raise ConflictError(f"idempotency_key '{key}' is already bound to another mutation/proposal")

            if proposal["status"] != "WAITING_APPROVAL":
                raise ConflictError(
                    f"Proposal '{proposal_id}' cannot be approved from status '{proposal['status']}'"
                )

            before_snapshot = copy.deepcopy(proposal["before_snapshot_json"])
            after_snapshot = copy.deepcopy(proposal["after_snapshot_json"])
            before_hash = canonical_state_hash(before_snapshot)
            after_hash = canonical_state_hash(after_snapshot)
            now = _utc_now()
            now_iso = now.isoformat()

            pre_commit_id = str(uuid.uuid4())
            pre_commit_row = self._insert_ledger_row(
                {
                    "mutation_id": pre_commit_id,
                    "parent_mutation_id": None,
                    "tenant_id": ctx.tenant_id,
                    "store_id": ctx.store_id,
                    "proposal_id": proposal_id,
                    "actor_type": "HUMAN",
                    "actor_id": actor,
                    "autonomy_level": proposal["autonomy_level"],
                    "idempotency_key": f"{key}:pre_commit",
                    "entity_gid": proposal["entity_gid"],
                    "before_snapshot_json": before_snapshot,
                    "after_snapshot_json": before_snapshot,
                    "before_state_hash": before_hash,
                    "after_state_hash": before_hash,
                    "diff_patch_json": copy.deepcopy(proposal["dry_run_diff_json"]),
                    "e2e_evidence_ref": None,
                    "verify_status": "PRE_COMMIT",
                    "created_at": now_iso,
                }
            )

            readback_snapshot = _simulate_write_and_verify_readback(after_snapshot, after_hash)
            readback_id = str(uuid.uuid4())
            readback_row = self._insert_ledger_row(
                {
                    "mutation_id": readback_id,
                    "parent_mutation_id": pre_commit_id,
                    "tenant_id": ctx.tenant_id,
                    "store_id": ctx.store_id,
                    "proposal_id": proposal_id,
                    "actor_type": "HUMAN",
                    "actor_id": actor,
                    "autonomy_level": proposal["autonomy_level"],
                    "idempotency_key": key,
                    "entity_gid": proposal["entity_gid"],
                    "before_snapshot_json": before_snapshot,
                    "after_snapshot_json": readback_snapshot,
                    "before_state_hash": before_hash,
                    "after_state_hash": after_hash,
                    "diff_patch_json": copy.deepcopy(proposal["dry_run_diff_json"]),
                    "e2e_evidence_ref": f"readback://{ctx.store_id}/{proposal_id}/{after_hash[:12]}",
                    "verify_status": "READBACK_PASSED",
                    "created_at": now_iso,
                }
            )

            for wp in self._waitpoints:
                if (
                    wp["tenant_id"] == ctx.tenant_id
                    and wp["store_id"] == ctx.store_id
                    and wp["proposal_id"] == proposal_id
                    and wp["waitpoint_type"] == "APPROVAL"
                    and wp["status"] == "WAITING"
                ):
                    wp["status"] = "RESUMED"
                    wp["mutation_id"] = readback_id
                    wp["resolved_by"] = actor
                    wp["resumed_at"] = now_iso
                    wp["updated_at"] = now_iso

            reverify_wp = {
                "waitpoint_id": str(uuid.uuid4()),
                "tenant_id": ctx.tenant_id,
                "store_id": ctx.store_id,
                "proposal_id": proposal_id,
                "mutation_id": readback_id,
                "waitpoint_type": "DELAY_REVERIFY",
                "status": "WAITING",
                "expires_at": (now + timedelta(hours=DELAY_REVERIFY_HOURS)).isoformat(),
                "resolved_by": None,
                "resumed_at": None,
                "created_at": now_iso,
                "updated_at": now_iso,
            }
            self._waitpoints.append(reverify_wp)

            self._review_notes.append(
                {
                    "note_id": str(uuid.uuid4()),
                    "tenant_id": ctx.tenant_id,
                    "store_id": ctx.store_id,
                    "proposal_id": proposal_id,
                    "action": "APPROVE",
                    "actor_id": actor,
                    "comment": comment.strip(),
                    "created_at": now_iso,
                }
            )

            proposal["status"] = "APPROVED_COMMITTED"
            proposal["committed_mutation_id"] = readback_id
            proposal["pre_commit_mutation_id"] = pre_commit_id
            proposal["updated_at"] = now_iso
            return {
                "idempotent_replay": False,
                "proposal": copy.deepcopy(proposal),
                "pre_commit_mutation": pre_commit_row,
                "mutation": readback_row,
                "delay_reverify_waitpoint": copy.deepcopy(reverify_wp),
            }

    def reject_proposal(
        self,
        ctx: RequestTenantStoreContext,
        proposal_id: str,
        *,
        mode: str,
        comment: str,
        actor_id: str = "ops_lead",
    ) -> dict[str, Any]:
        normalized_mode, normalized_comment = _validate_reject_inputs(mode, comment)
        actor = actor_id.strip() or "ops_lead"

        with self._lock:
            proposal = self._proposals.get((ctx.tenant_id, ctx.store_id, proposal_id))
            if proposal is None:
                raise NotFoundError(f"Proposal '{proposal_id}' not found in active store context")
            if proposal["status"] != "WAITING_APPROVAL":
                raise ConflictError(
                    f"Proposal '{proposal_id}' cannot be rejected from status '{proposal['status']}'"
                )

            now_iso = _utc_now().isoformat()
            new_status = "REJECTED" if normalized_mode == "REJECT" else "RETURNED_FOR_REWRITE"
            proposal["status"] = new_status
            proposal["updated_at"] = now_iso

            note = {
                "note_id": str(uuid.uuid4()),
                "tenant_id": ctx.tenant_id,
                "store_id": ctx.store_id,
                "proposal_id": proposal_id,
                "action": normalized_mode,
                "actor_id": actor,
                "comment": normalized_comment,
                "created_at": now_iso,
            }
            self._review_notes.append(note)

            for wp in self._waitpoints:
                if (
                    wp["tenant_id"] == ctx.tenant_id
                    and wp["store_id"] == ctx.store_id
                    and wp["proposal_id"] == proposal_id
                    and wp["waitpoint_type"] == "APPROVAL"
                    and wp["status"] == "WAITING"
                ):
                    wp["status"] = "REJECTED"
                    wp["resolved_by"] = actor
                    wp["resumed_at"] = now_iso
                    wp["updated_at"] = now_iso

            return {
                "proposal": copy.deepcopy(proposal),
                "review_note": copy.deepcopy(note),
            }

    def list_ledger(
        self,
        ctx: RequestTenantStoreContext,
        *,
        proposal_id: str | None = None,
        verify_status: str | None = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            rows = [
                copy.deepcopy(row)
                for row in reversed(self._ledger)
                if row["tenant_id"] == ctx.tenant_id
                and row["store_id"] == ctx.store_id
                and (proposal_id is None or row.get("proposal_id") == proposal_id)
                and (verify_status is None or row["verify_status"] == verify_status)
            ]
            return rows

    def rollback_mutation(
        self,
        ctx: RequestTenantStoreContext,
        mutation_id: str,
        *,
        idempotency_key: str,
        actor_id: str = "ops_lead",
        reason: str = "",
    ) -> dict[str, Any]:
        key = idempotency_key.strip()
        actor = actor_id.strip() or "ops_lead"
        if not key:
            raise ContractRejectedError("idempotency_key must not be blank")

        with self._lock:
            target = self._ledger_by_id.get(mutation_id)
            if (
                target is None
                or target["tenant_id"] != ctx.tenant_id
                or target["store_id"] != ctx.store_id
            ):
                raise NotFoundError(f"Mutation '{mutation_id}' not found in active store context")

            existing_id = self._idempotency_index.get(key)
            if existing_id is not None:
                existing = self._ledger_by_id[existing_id]
                if (
                    existing["tenant_id"] == ctx.tenant_id
                    and existing["store_id"] == ctx.store_id
                    and existing.get("parent_mutation_id") == mutation_id
                    and existing["verify_status"] == "ROLLED_BACK"
                ):
                    return {
                        "idempotent_replay": True,
                        "target_mutation": copy.deepcopy(target),
                        "rollback_mutation": copy.deepcopy(existing),
                        "hash_verified": existing["after_state_hash"] == target["before_state_hash"],
                    }
                raise ConflictError(f"idempotency_key '{key}' is already bound to another mutation")

            if target["verify_status"] not in ROLLBACK_ELIGIBLE_STATUSES:
                raise ConflictError(
                    f"Mutation '{mutation_id}' with status '{target['verify_status']}' cannot be rolled back"
                )

            already_rolled_back = any(
                row["tenant_id"] == ctx.tenant_id
                and row["store_id"] == ctx.store_id
                and row.get("parent_mutation_id") == mutation_id
                and row["verify_status"] == "ROLLED_BACK"
                for row in self._ledger
            )
            if already_rolled_back:
                raise ConflictError(f"Mutation '{mutation_id}' has already been rolled back")

            rb_before = copy.deepcopy(target["after_snapshot_json"])
            rb_after = copy.deepcopy(target["before_snapshot_json"])
            rb_before_hash = canonical_state_hash(rb_before)
            rb_after_hash = canonical_state_hash(rb_after)
            expected_before_hash = target.get("before_state_hash") or canonical_state_hash(
                target["before_snapshot_json"]
            )
            if rb_after_hash != expected_before_hash:
                raise ConflictError(
                    f"Rollback hash mismatch: expected {expected_before_hash}, got {rb_after_hash}"
                )

            now_iso = _utc_now().isoformat()
            rollback_row = self._insert_ledger_row(
                {
                    "mutation_id": str(uuid.uuid4()),
                    "parent_mutation_id": mutation_id,
                    "tenant_id": ctx.tenant_id,
                    "store_id": ctx.store_id,
                    "proposal_id": target.get("proposal_id"),
                    "actor_type": "HUMAN",
                    "actor_id": actor,
                    "autonomy_level": target["autonomy_level"],
                    "idempotency_key": key,
                    "entity_gid": target["entity_gid"],
                    "before_snapshot_json": rb_before,
                    "after_snapshot_json": rb_after,
                    "before_state_hash": rb_before_hash,
                    "after_state_hash": rb_after_hash,
                    "diff_patch_json": _reverse_diff(target["diff_patch_json"]),
                    "e2e_evidence_ref": (
                        f"rollback://{ctx.store_id}/{mutation_id}/{rb_after_hash[:12]}"
                        if not reason.strip()
                        else f"rollback://{ctx.store_id}/{mutation_id}/{rb_after_hash[:12]}#{reason.strip()[:64]}"
                    ),
                    "verify_status": "ROLLED_BACK",
                    "created_at": now_iso,
                }
            )

            proposal_id = target.get("proposal_id")
            if proposal_id:
                proposal = self._proposals.get((ctx.tenant_id, ctx.store_id, proposal_id))
                if proposal is not None:
                    proposal["status"] = "ROLLED_BACK"
                    proposal["updated_at"] = now_iso

            return {
                "idempotent_replay": False,
                "target_mutation": copy.deepcopy(target),
                "rollback_mutation": rollback_row,
                "hash_verified": True,
            }

    def l3_auto_execute(
        self,
        ctx: RequestTenantStoreContext,
        *,
        idempotency_key: str,
        action_type: str,
        proposal_id: str | None = None,
        entity_gid: str = "gid://shopify/Order/98421",
        title: str | None = None,
        dry_run_diff: dict[str, Any] | None = None,
        gate_results: list[dict[str, Any]] | None = None,
        evidences: list[dict[str, Any]] | None = None,
        before_snapshot: dict[str, Any] | None = None,
        after_snapshot: dict[str, Any] | None = None,
        cm3_impact: dict[str, Any] | None = None,
        actor_id: str = "routine_l3_guard",
    ) -> dict[str, Any]:
        key, actor, normalized_action, proposal_doc = _validate_l3_auto_execute_payload(
            ctx,
            idempotency_key=idempotency_key,
            action_type=action_type,
            proposal_id=proposal_id,
            entity_gid=entity_gid,
            title=title,
            dry_run_diff=dry_run_diff,
            gate_results=gate_results,
            evidences=evidences,
            before_snapshot=before_snapshot,
            after_snapshot=after_snapshot,
            cm3_impact=cm3_impact,
            actor_id=actor_id,
            allowed_l3_actions=self.get_store_allowed_l3_actions(ctx),
        )

        with self._lock:
            existing_id = self._idempotency_index.get(key)
            if existing_id is not None:
                existing = self._ledger_by_id[existing_id]
                if (
                    existing["tenant_id"] == ctx.tenant_id
                    and existing["store_id"] == ctx.store_id
                    and existing["actor_type"] == "ROUTINE"
                    and existing["verify_status"] == "READBACK_PASSED"
                ):
                    pid = str(existing.get("proposal_id") or "")
                    existing_prop = self._proposals.get((ctx.tenant_id, ctx.store_id, pid))
                    pre_row = (
                        copy.deepcopy(self._ledger_by_id[existing["parent_mutation_id"]])
                        if existing.get("parent_mutation_id") in self._ledger_by_id
                        else None
                    )
                    reverify_wps = [
                        copy.deepcopy(wp)
                        for wp in self._waitpoints
                        if wp["tenant_id"] == ctx.tenant_id
                        and wp["store_id"] == ctx.store_id
                        and wp["proposal_id"] == pid
                        and wp["waitpoint_type"] == "DELAY_REVERIFY"
                    ]
                    return {
                        "idempotent_replay": True,
                        "action_type": normalized_action,
                        "proposal": copy.deepcopy(existing_prop) if existing_prop else None,
                        "pre_commit_mutation": pre_row,
                        "mutation": copy.deepcopy(existing),
                        "delay_reverify_waitpoint": reverify_wps[-1] if reverify_wps else None,
                    }
                raise ConflictError(f"idempotency_key '{key}' is already bound to another mutation")

            pid = proposal_doc["proposal_id"]
            prop_key = (ctx.tenant_id, ctx.store_id, pid)
            if prop_key in self._proposals:
                raise ConflictError(f"Proposal '{pid}' already exists in active store context")

            now = _utc_now()
            now_iso = now.isoformat()
            self._proposals[prop_key] = copy.deepcopy(proposal_doc)

            before_snapshot_doc = copy.deepcopy(proposal_doc["before_snapshot_json"])
            after_snapshot_doc = copy.deepcopy(proposal_doc["after_snapshot_json"])
            before_hash = canonical_state_hash(before_snapshot_doc)
            after_hash = canonical_state_hash(after_snapshot_doc)

            pre_commit_id = str(uuid.uuid4())
            pre_commit_row = self._insert_ledger_row(
                {
                    "mutation_id": pre_commit_id,
                    "parent_mutation_id": None,
                    "tenant_id": ctx.tenant_id,
                    "store_id": ctx.store_id,
                    "proposal_id": pid,
                    "actor_type": "ROUTINE",
                    "actor_id": actor,
                    "autonomy_level": "L3",
                    "idempotency_key": f"{key}:pre_commit",
                    "entity_gid": proposal_doc["entity_gid"],
                    "before_snapshot_json": before_snapshot_doc,
                    "after_snapshot_json": before_snapshot_doc,
                    "before_state_hash": before_hash,
                    "after_state_hash": before_hash,
                    "diff_patch_json": copy.deepcopy(proposal_doc["dry_run_diff_json"]),
                    "e2e_evidence_ref": None,
                    "verify_status": "PRE_COMMIT",
                    "created_at": now_iso,
                }
            )

            readback_snapshot = _simulate_write_and_verify_readback(after_snapshot_doc, after_hash)
            readback_id = str(uuid.uuid4())
            readback_row = self._insert_ledger_row(
                {
                    "mutation_id": readback_id,
                    "parent_mutation_id": pre_commit_id,
                    "tenant_id": ctx.tenant_id,
                    "store_id": ctx.store_id,
                    "proposal_id": pid,
                    "actor_type": "ROUTINE",
                    "actor_id": actor,
                    "autonomy_level": "L3",
                    "idempotency_key": key,
                    "entity_gid": proposal_doc["entity_gid"],
                    "before_snapshot_json": before_snapshot_doc,
                    "after_snapshot_json": readback_snapshot,
                    "before_state_hash": before_hash,
                    "after_state_hash": after_hash,
                    "diff_patch_json": copy.deepcopy(proposal_doc["dry_run_diff_json"]),
                    "e2e_evidence_ref": f"readback://l3/{ctx.store_id}/{pid}/{after_hash[:12]}",
                    "verify_status": "READBACK_PASSED",
                    "created_at": now_iso,
                }
            )

            reverify_wp = {
                "waitpoint_id": str(uuid.uuid4()),
                "tenant_id": ctx.tenant_id,
                "store_id": ctx.store_id,
                "proposal_id": pid,
                "mutation_id": readback_id,
                "waitpoint_type": "DELAY_REVERIFY",
                "status": "WAITING",
                "expires_at": (now + timedelta(hours=DELAY_REVERIFY_HOURS)).isoformat(),
                "resolved_by": None,
                "resumed_at": None,
                "created_at": now_iso,
                "updated_at": now_iso,
            }
            self._waitpoints.append(reverify_wp)

            self._review_notes.append(
                {
                    "note_id": str(uuid.uuid4()),
                    "tenant_id": ctx.tenant_id,
                    "store_id": ctx.store_id,
                    "proposal_id": pid,
                    "action": "APPROVE",
                    "actor_id": actor,
                    "comment": f"L3 auto-execute approved by guardrail ({normalized_action})",
                    "created_at": now_iso,
                }
            )

            self._proposals[prop_key]["status"] = "APPROVED_COMMITTED"
            self._proposals[prop_key]["committed_mutation_id"] = readback_id
            self._proposals[prop_key]["pre_commit_mutation_id"] = pre_commit_id
            self._proposals[prop_key]["updated_at"] = now_iso
            return {
                "idempotent_replay": False,
                "action_type": normalized_action,
                "proposal": copy.deepcopy(self._proposals[prop_key]),
                "pre_commit_mutation": pre_commit_row,
                "mutation": readback_row,
                "delay_reverify_waitpoint": copy.deepcopy(reverify_wp),
            }


_PROPOSAL_COLUMNS = (
    "tenant_id",
    "store_id",
    "proposal_id",
    "entity_gid",
    "title",
    "autonomy_level",
    "status",
    "dry_run_diff_json",
    "gate_results_json",
    "evidences_json",
    "exception_rule_ref",
    "cm3_impact_json",
    "affected_sku_count",
    "waitpoint_timeout_label",
    "before_snapshot_json",
    "after_snapshot_json",
    "created_at",
    "updated_at",
)

_LEDGER_COLUMNS = (
    "mutation_id",
    "parent_mutation_id",
    "tenant_id",
    "store_id",
    "proposal_id",
    "actor_type",
    "actor_id",
    "autonomy_level",
    "idempotency_key",
    "entity_gid",
    "before_snapshot_json",
    "after_snapshot_json",
    "before_state_hash",
    "after_state_hash",
    "diff_patch_json",
    "e2e_evidence_ref",
    "verify_status",
    "created_at",
)

_WAITPOINT_COLUMNS = (
    "waitpoint_id",
    "tenant_id",
    "store_id",
    "proposal_id",
    "mutation_id",
    "waitpoint_type",
    "status",
    "expires_at",
    "resolved_by",
    "resumed_at",
    "created_at",
    "updated_at",
)

_NOTE_COLUMNS = (
    "note_id",
    "tenant_id",
    "store_id",
    "proposal_id",
    "action",
    "actor_id",
    "comment",
    "created_at",
)

_STORE_COLUMNS = (
    "store_id",
    "tenant_id",
    "brand_id",
    "myshopify_domain",
    "display_name",
    "store_status",
    "timezone",
    "currency_code",
    "is_benchmark_store",
    "created_at",
    "updated_at",
)

_EXCEPTION_COLUMNS = (
    "exception_id",
    "tenant_id",
    "store_id",
    "entity_selector_json",
    "rule_code",
    "target_field",
    "reason_code",
    "approved_by",
    "created_at",
    "expires_at",
    "revoked_at",
)

_DENOMINATOR_COLUMNS = (
    "audit_id",
    "tenant_id",
    "store_id",
    "audit_scope",
    "baseline_count",
    "scope_excluded_count",
    "true_remediated_count",
    "newly_introduced_count",
    "current_open_count",
    "is_balanced",
    "created_at",
)


def _row_to_dict(columns: tuple[str, ...], row: tuple[Any, ...]) -> dict[str, Any]:
    return {col: _iso(val) for col, val in zip(columns, row, strict=True)}


class PostgresControlPlaneRepository:
    """PostgreSQL 16 repository enforcing fail-closed dual-key RLS and append-only WAL."""

    def __init__(
        self,
        database_url: str,
        *,
        connection_factory: Callable[[], Any] | None = None,
    ) -> None:
        self._database_url = database_url
        self._connection_factory = connection_factory or (lambda: connect_pg(self._database_url))
        self._plain_meta_lock = threading.RLock()
        self._plain_meta: dict[tuple[str, str, str], dict[str, Any]] = {}
        self._allowed_l3_by_store: dict[tuple[str, str], frozenset[str]] = {}

    def set_store_allowed_l3_actions(
        self,
        ctx: RequestTenantStoreContext,
        actions: tuple[str, ...] | list[str] | frozenset[str],
    ) -> tuple[str, ...]:
        cleaned = frozenset(
            str(a).strip().upper()
            for a in actions
            if str(a).strip().upper() in ALLOWED_L3_ACTIONS
        )
        with self._plain_meta_lock:
            self._allowed_l3_by_store[(ctx.tenant_id, ctx.store_id)] = cleaned
        return tuple(sorted(cleaned))

    def get_store_allowed_l3_actions(self, ctx: RequestTenantStoreContext) -> frozenset[str]:
        with self._plain_meta_lock:
            return self._allowed_l3_by_store.get((ctx.tenant_id, ctx.store_id), ALLOWED_L3_ACTIONS)

    def _enrich_pg_proposal(self, row_dict: dict[str, Any]) -> dict[str, Any]:
        key = (
            str(row_dict.get("tenant_id") or ""),
            str(row_dict.get("store_id") or ""),
            str(row_dict.get("proposal_id") or ""),
        )
        with self._plain_meta_lock:
            override = self._plain_meta.get(key)
        if override:
            merged = {**copy.deepcopy(row_dict), **copy.deepcopy(override)}
        else:
            merged = row_dict
        return enrich_proposal_plain_fields(merged)

    def _open_conn(self) -> Any:
        return self._connection_factory()

    def _seed_brand_stores_on_conn(
        self,
        conn: Any,
        brand_pack: Any,
        *,
        include_regional_stores: bool,
    ) -> list[dict[str, Any]]:
        """Seed tenant, brand, and stores for one BrandPack in isolated per-store RLS txns."""
        all_stores = build_brand_stores(brand_pack)
        stores_to_seed = (
            all_stores
            if include_regional_stores
            else [s for s in all_stores if s["store_id"] == brand_pack.default_store_id] or all_stores[:1]
        )
        tenant_slug = brand_pack.tenant_id.removeprefix("tnt_").lower()
        brand_code = brand_pack.brand_id.replace("-", "_").lower()
        for idx, store in enumerate(stores_to_seed):
            store_ctx = RequestTenantStoreContext(
                tenant_id=store["tenant_id"],
                store_id=store["store_id"],
                brand_id=store["brand_id"],
                myshopify_domain=store["myshopify_domain"],
            )
            with tenant_store_transaction(conn, store_ctx) as cur:
                if idx == 0:
                    cur.execute(
                        """
                        INSERT INTO tenants (tenant_id, tenant_slug, display_name, status)
                        VALUES (%s, %s, %s, 'ACTIVE')
                        ON CONFLICT (tenant_id) DO NOTHING
                        """,
                        (brand_pack.tenant_id, tenant_slug, f"{brand_pack.brand_name} Global"),
                    )
                    cur.execute(
                        """
                        INSERT INTO brands (brand_id, tenant_id, brand_code, display_name, is_flagship, status)
                        VALUES (%s, %s, %s, %s, TRUE, 'ACTIVE')
                        ON CONFLICT (brand_id) DO NOTHING
                        """,
                        (store["brand_id"], brand_pack.tenant_id, brand_code, brand_pack.brand_name),
                    )
                cur.execute(
                    """
                    INSERT INTO stores (
                        store_id, tenant_id, brand_id, myshopify_domain, display_name,
                        encrypted_credentials_blob, dek_key_id, store_status,
                        timezone, currency_code, is_benchmark_store
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (store_id) DO NOTHING
                    """,
                    (
                        store["store_id"],
                        store["tenant_id"],
                        store["brand_id"],
                        store["myshopify_domain"],
                        store["display_name"],
                        store["credentials_blob"],
                        store["dek_key_id"],
                        store["store_status"],
                        store["timezone"],
                        store["currency_code"],
                        store["is_benchmark_store"],
                    ),
                )
        return stores_to_seed

    def _seed_store_artifacts_on_conn(
        self,
        conn: Any,
        brand_pack: Any,
        store: dict[str, Any],
    ) -> None:
        """Seed proposals, approval waitpoints, denominator audit, and exceptions for one store under RLS."""
        store_ctx = RequestTenantStoreContext(
            tenant_id=store["tenant_id"],
            store_id=store["store_id"],
            brand_id=store["brand_id"],
            myshopify_domain=store["myshopify_domain"],
        )
        proposals = [
            p
            for p in build_brand_proposals(brand_pack)
            if p["store_id"] == store["store_id"]
        ]
        denom = build_store_denominator(store["tenant_id"], store["store_id"])
        store_exceptions = [
            exc for exc in brand_pack.default_exceptions if exc.store_id == store["store_id"]
        ]
        with tenant_store_transaction(conn, store_ctx) as cur:
            for p in proposals:
                cur.execute(
                    """
                    INSERT INTO proposals (
                        tenant_id, store_id, proposal_id, entity_gid, title,
                        autonomy_level, status, dry_run_diff_json, gate_results_json,
                        evidences_json, exception_rule_ref, cm3_impact_json,
                        affected_sku_count, waitpoint_timeout_label,
                        before_snapshot_json, after_snapshot_json
                    )
                    VALUES (
                        %s, %s, %s, %s, %s,
                        %s, %s, %s::jsonb, %s::jsonb,
                        %s::jsonb, %s, %s::jsonb,
                        %s, %s,
                        %s::jsonb, %s::jsonb
                    )
                    ON CONFLICT (tenant_id, store_id, proposal_id) DO NOTHING
                    """,
                    (
                        p["tenant_id"],
                        p["store_id"],
                        p["proposal_id"],
                        p["entity_gid"],
                        p["title"],
                        p["autonomy_level"],
                        p["status"],
                        json.dumps(p["dry_run_diff_json"], ensure_ascii=False),
                        json.dumps(p["gate_results_json"], ensure_ascii=False),
                        json.dumps(p["evidences_json"], ensure_ascii=False),
                        p["exception_rule_ref"],
                        json.dumps(p["cm3_impact_json"], ensure_ascii=False),
                        p["affected_sku_count"],
                        p["waitpoint_timeout_label"],
                        json.dumps(p["before_snapshot_json"], ensure_ascii=False),
                        json.dumps(p["after_snapshot_json"], ensure_ascii=False),
                    ),
                )
                cur.execute(
                    """
                    INSERT INTO waitpoints (
                        tenant_id, store_id, proposal_id, waitpoint_type, status, expires_at
                    )
                    SELECT %s, %s, %s, 'APPROVAL', 'WAITING', now() + interval '24 hours'
                    WHERE NOT EXISTS (
                        SELECT 1 FROM waitpoints
                        WHERE tenant_id = %s AND store_id = %s
                          AND proposal_id = %s AND waitpoint_type = 'APPROVAL'
                    )
                    """,
                    (
                        p["tenant_id"],
                        p["store_id"],
                        p["proposal_id"],
                        p["tenant_id"],
                        p["store_id"],
                        p["proposal_id"],
                    ),
                )
            cur.execute(
                """
                INSERT INTO audit_denominator_ledger (
                    tenant_id, store_id, audit_scope,
                    baseline_count, scope_excluded_count, true_remediated_count,
                    newly_introduced_count, current_open_count
                )
                SELECT %s, %s, %s, %s, %s, %s, %s, %s
                WHERE NOT EXISTS (
                    SELECT 1 FROM audit_denominator_ledger
                    WHERE tenant_id = %s AND store_id = %s AND audit_scope = %s
                )
                """,
                (
                    denom.tenant_id,
                    denom.store_id,
                    denom.audit_scope,
                    denom.baseline_count,
                    denom.scope_excluded_count,
                    denom.true_remediated_count,
                    denom.newly_introduced_count,
                    denom.current_open_count,
                    denom.tenant_id,
                    denom.store_id,
                    denom.audit_scope,
                ),
            )
            for exc in store_exceptions:
                cur.execute(
                    """
                    INSERT INTO policy_field_exceptions (
                        tenant_id, store_id, entity_selector_json, rule_code,
                        target_field, reason_code, approved_by, expires_at
                    )
                    SELECT %s, %s, %s::jsonb, %s, %s, %s, %s, now() + interval '180 days'
                    WHERE NOT EXISTS (
                        SELECT 1 FROM policy_field_exceptions
                        WHERE tenant_id = %s AND store_id = %s
                          AND rule_code = %s AND target_field = %s
                          AND reason_code = %s
                    )
                    """,
                    (
                        brand_pack.tenant_id,
                        store["store_id"],
                        json.dumps(exc.entity_selector, ensure_ascii=False),
                        exc.rule_code,
                        exc.target_field,
                        exc.reason_code,
                        exc.approved_by,
                        brand_pack.tenant_id,
                        store["store_id"],
                        exc.rule_code,
                        exc.target_field,
                        exc.reason_code,
                    ),
                )

    def seed_all_stores(self) -> None:
        """Idempotently seed all stores across every registered BrandPack in isolated RLS txns."""
        conn = self._open_conn()
        try:
            for brand_pack in get_default_pack_registry().list_brand_packs():
                self._seed_brand_stores_on_conn(conn, brand_pack, include_regional_stores=True)
        finally:
            conn.close()

    def seed_multistore_family(self) -> None:
        """Seed all registered brand stores and benchmark artifacts under isolated RLS txns."""
        self.seed_benchmark_store(include_regional_stores=True)

    def seed_benchmark(self, *, include_regional_stores: bool = True) -> None:
        """Idempotently seed all registered BrandPacks (e.g., 4+2 stores) in independent RLS txns."""
        self.seed_benchmark_store(include_regional_stores=include_regional_stores)

    def seed_benchmark_store(self, *, include_regional_stores: bool = False) -> None:
        """Idempotently seed benchmark stores across registered BrandPacks under dual-key RLS."""
        conn = self._open_conn()
        try:
            for brand_pack in get_default_pack_registry().list_brand_packs():
                include_regional = (
                    include_regional_stores
                    if brand_pack.vertical_id == "maternal-baby"
                    else True
                )
                seeded_stores = self._seed_brand_stores_on_conn(
                    conn,
                    brand_pack,
                    include_regional_stores=include_regional,
                )
                for store in seeded_stores:
                    self._seed_store_artifacts_on_conn(conn, brand_pack, store)
        finally:
            conn.close()

    def list_stores(self, ctx: RequestTenantStoreContext) -> list[dict[str, Any]]:
        """Query stores visible for ctx.tenant_id, executing every read under dual-key RLS."""
        brand_pack = get_default_pack_registry().get_brand_by_tenant(ctx.tenant_id)
        store_ids = (
            [s.store_id for s in brand_pack.stores]
            if brand_pack is not None
            else [ctx.store_id]
        )
        results: list[dict[str, Any]] = []
        conn = self._open_conn()
        try:
            for sid in store_ids:
                scoped_ctx = RequestTenantStoreContext(
                    tenant_id=ctx.tenant_id,
                    store_id=sid,
                )
                with tenant_store_transaction(conn, scoped_ctx) as cur:
                    cur.execute(f"SELECT {', '.join(_STORE_COLUMNS)} FROM stores WHERE store_id = %s", (sid,))
                    row = cur.fetchone()
                    if row is not None:
                        results.append(_format_store_record(_row_to_dict(_STORE_COLUMNS, row)))
            return results
        finally:
            conn.close()

    def get_store(self, ctx: RequestTenantStoreContext) -> dict[str, Any]:
        conn = self._open_conn()
        try:
            with tenant_store_transaction(conn, ctx) as cur:
                cur.execute(
                    f"SELECT {', '.join(_STORE_COLUMNS)} FROM stores WHERE store_id = %s",
                    (ctx.store_id,),
                )
                row = cur.fetchone()
                if row is None:
                    raise NotFoundError(f"Store '{ctx.store_id}' not found in active tenant context")
                return _format_store_record(_row_to_dict(_STORE_COLUMNS, row))
        finally:
            conn.close()

    def update_store_status(
        self,
        ctx: RequestTenantStoreContext,
        new_status: str,
    ) -> dict[str, Any]:
        validated_status = _validate_store_status(new_status)
        conn = self._open_conn()
        try:
            with tenant_store_transaction(conn, ctx) as cur:
                cur.execute(
                    f"""
                    UPDATE stores
                    SET store_status = %s
                    WHERE store_id = %s
                    RETURNING {', '.join(_STORE_COLUMNS)}
                    """,
                    (validated_status, ctx.store_id),
                )
                row = cur.fetchone()
                if row is None:
                    raise NotFoundError(f"Store '{ctx.store_id}' not found in active tenant context")
                return _format_store_record(_row_to_dict(_STORE_COLUMNS, row))
        finally:
            conn.close()

    def list_field_exceptions(self, ctx: RequestTenantStoreContext) -> list[dict[str, Any]]:
        conn = self._open_conn()
        try:
            with tenant_store_transaction(conn, ctx) as cur:
                cur.execute(
                    f"""
                    SELECT {', '.join(_EXCEPTION_COLUMNS)}
                    FROM policy_field_exceptions
                    ORDER BY created_at DESC, exception_id DESC
                    """
                )
                return [_row_to_dict(_EXCEPTION_COLUMNS, r) for r in cur.fetchall()]
        finally:
            conn.close()

    def create_field_exception(
        self,
        ctx: RequestTenantStoreContext,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        rule = _validate_field_exception_payload(ctx, payload)
        conn = self._open_conn()
        try:
            with tenant_store_transaction(conn, ctx) as cur:
                try:
                    cur.execute(
                        f"""
                        INSERT INTO policy_field_exceptions (
                            tenant_id, store_id, entity_selector_json, rule_code,
                            target_field, reason_code, approved_by, expires_at
                        )
                        VALUES (%s, %s, %s::jsonb, %s, %s, %s, %s, %s)
                        RETURNING {', '.join(_EXCEPTION_COLUMNS)}
                        """,
                        (
                            rule.tenant_id,
                            rule.store_id,
                            json.dumps(rule.entity_selector, ensure_ascii=False),
                            rule.rule_code,
                            rule.target_field,
                            rule.reason_code,
                            rule.approved_by,
                            rule.expires_at.astimezone(timezone.utc),
                        ),
                    )
                except Exception as exc:
                    if _pgcode(exc) in ("23514", "22007", "22P02"):
                        raise ContractRejectedError(str(exc)) from exc
                    raise
                return _row_to_dict(_EXCEPTION_COLUMNS, cur.fetchone())
        finally:
            conn.close()

    def record_denominator_audit(
        self,
        ctx: RequestTenantStoreContext,
        record: DenominatorAuditRecord | dict[str, Any],
    ) -> dict[str, Any]:
        validated = _validate_denominator_record(ctx, record)
        conn = self._open_conn()
        try:
            with tenant_store_transaction(conn, ctx) as cur:
                try:
                    cur.execute(
                        f"""
                        INSERT INTO audit_denominator_ledger (
                            tenant_id, store_id, audit_scope,
                            baseline_count, scope_excluded_count, true_remediated_count,
                            newly_introduced_count, current_open_count, created_at
                        )
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, clock_timestamp())
                        RETURNING {', '.join(_DENOMINATOR_COLUMNS)}
                        """,
                        (
                            validated.tenant_id,
                            validated.store_id,
                            validated.audit_scope,
                            validated.baseline_count,
                            validated.scope_excluded_count,
                            validated.true_remediated_count,
                            validated.newly_introduced_count,
                            validated.current_open_count,
                        ),
                    )
                except Exception as exc:
                    if _pgcode(exc) == "23514":
                        raise ContractRejectedError(str(exc)) from exc
                    raise
                return _row_to_dict(_DENOMINATOR_COLUMNS, cur.fetchone())
        finally:
            conn.close()

    def get_cockpit_overview(self, ctx: RequestTenantStoreContext) -> dict[str, Any]:
        conn = self._open_conn()
        try:
            with tenant_store_transaction(conn, ctx) as cur:
                cur.execute(
                    f"SELECT {', '.join(_PROPOSAL_COLUMNS)} FROM proposals ORDER BY proposal_id ASC"
                )
                proposals = [_row_to_dict(_PROPOSAL_COLUMNS, r) for r in cur.fetchall()]
                cur.execute(
                    """
                    SELECT tenant_id, store_id, audit_scope,
                           baseline_count, scope_excluded_count, true_remediated_count,
                           newly_introduced_count, current_open_count, is_balanced
                    FROM audit_denominator_ledger
                    ORDER BY created_at DESC, audit_id DESC
                    LIMIT 1
                    """
                )
                denom_row = cur.fetchone()
                denom_dict = (
                    {
                        "tenant_id": denom_row[0],
                        "store_id": denom_row[1],
                        "audit_scope": denom_row[2],
                        "baseline_count": denom_row[3],
                        "scope_excluded_count": denom_row[4],
                        "true_remediated_count": denom_row[5],
                        "newly_introduced_count": denom_row[6],
                        "current_open_count": denom_row[7],
                        "is_balanced": bool(denom_row[8]),
                    }
                    if denom_row is not None
                    else None
                )
                cur.execute(
                    "SELECT store_status FROM stores WHERE store_id = %s",
                    (ctx.store_id,),
                )
                store_status_row = cur.fetchone()
        finally:
            conn.close()

        overview = build_cockpit_overview(
            tenant_id=ctx.tenant_id,
            store_id=ctx.store_id,
            brand_id=ctx.brand_id,
            myshopify_domain=ctx.myshopify_domain,
            proposals=proposals,
            denominator_record=denom_dict,
        )
        if store_status_row is not None:
            status = str(store_status_row[0])
            overview["context"]["store_status"] = status
            overview["context"]["badge"] = store_badge_for_status(ctx.store_id, status)
        return overview

    def create_proposal(
        self,
        ctx: RequestTenantStoreContext,
        proposal_data: dict[str, Any],
    ) -> dict[str, Any]:
        """Insert a new WAITING_APPROVAL proposal and its APPROVAL waitpoint under RLS."""
        proposal = _prepare_new_proposal(ctx, proposal_data)
        conn = self._open_conn()
        try:
            with tenant_store_transaction(conn, ctx) as cur:
                try:
                    cur.execute(
                        f"""
                        INSERT INTO proposals (
                            tenant_id, store_id, proposal_id, entity_gid, title,
                            autonomy_level, status, dry_run_diff_json, gate_results_json,
                            evidences_json, exception_rule_ref, cm3_impact_json,
                            affected_sku_count, waitpoint_timeout_label,
                            before_snapshot_json, after_snapshot_json
                        )
                        VALUES (
                            %s, %s, %s, %s, %s,
                            %s, %s, %s::jsonb, %s::jsonb,
                            %s::jsonb, %s, %s::jsonb,
                            %s, %s,
                            %s::jsonb, %s::jsonb
                        )
                        RETURNING {', '.join(_PROPOSAL_COLUMNS)}
                        """,
                        (
                            ctx.tenant_id,
                            ctx.store_id,
                            proposal["proposal_id"],
                            proposal["entity_gid"],
                            proposal["title"],
                            proposal["autonomy_level"],
                            "WAITING_APPROVAL",
                            json.dumps(proposal["dry_run_diff_json"], ensure_ascii=False),
                            json.dumps(proposal["gate_results_json"], ensure_ascii=False),
                            json.dumps(proposal["evidences_json"], ensure_ascii=False),
                            proposal["exception_rule_ref"],
                            json.dumps(proposal["cm3_impact_json"], ensure_ascii=False),
                            proposal["affected_sku_count"],
                            proposal["waitpoint_timeout_label"],
                            json.dumps(proposal["before_snapshot_json"], ensure_ascii=False),
                            json.dumps(proposal["after_snapshot_json"], ensure_ascii=False),
                        ),
                    )
                except Exception as exc:
                    if _pgcode(exc) == "23505":
                        raise ConflictError(
                            f"Proposal '{proposal['proposal_id']}' already exists in active store context"
                        ) from exc
                    raise
                created_row = _row_to_dict(_PROPOSAL_COLUMNS, cur.fetchone())
                cur.execute(
                    f"""
                    INSERT INTO waitpoints (
                        tenant_id, store_id, proposal_id, waitpoint_type, status, expires_at
                    )
                    VALUES (%s, %s, %s, 'APPROVAL', 'WAITING', now() + interval '24 hours')
                    RETURNING {', '.join(_WAITPOINT_COLUMNS)}
                    """,
                    (ctx.tenant_id, ctx.store_id, proposal["proposal_id"]),
                )
                waitpoint_row = _row_to_dict(_WAITPOINT_COLUMNS, cur.fetchone())
        finally:
            conn.close()

        meta_key = (ctx.tenant_id, ctx.store_id, proposal["proposal_id"])
        plain_override = {k: copy.deepcopy(proposal[k]) for k in _PLAIN_FIELD_KEYS if k in proposal}
        with self._plain_meta_lock:
            self._plain_meta[meta_key] = plain_override
        enriched = self._enrich_pg_proposal(created_row)
        enriched["waitpoints"] = [waitpoint_row]
        return enriched

    def cancel_pending_proposal(
        self,
        ctx: RequestTenantStoreContext,
        proposal_id: str,
        *,
        reason: str = "",
    ) -> dict[str, Any] | None:
        """Delete an unapproved WAITING_APPROVAL proposal with no ledger/note refs under RLS."""
        conn = self._open_conn()
        try:
            with tenant_store_transaction(conn, ctx) as cur:
                cur.execute(
                    f"SELECT {', '.join(_PROPOSAL_COLUMNS)} FROM proposals WHERE proposal_id = %s FOR UPDATE",
                    (proposal_id,),
                )
                row = cur.fetchone()
                if row is None:
                    return None
                proposal = _row_to_dict(_PROPOSAL_COLUMNS, row)
                if proposal["status"] != "WAITING_APPROVAL":
                    raise ConflictError(
                        f"Proposal '{proposal_id}' is already '{proposal['status']}' and cannot be cancelled via revert"
                    )
                cur.execute(
                    "SELECT 1 FROM ledger_mutations WHERE proposal_id = %s LIMIT 1",
                    (proposal_id,),
                )
                if cur.fetchone() is not None:
                    raise ConflictError(
                        f"Proposal '{proposal_id}' already has ledger entries; use rollback instead"
                    )
                cur.execute(
                    "SELECT 1 FROM proposal_review_notes WHERE proposal_id = %s LIMIT 1",
                    (proposal_id,),
                )
                has_notes = cur.fetchone() is not None
                if has_notes:
                    cur.execute(
                        "UPDATE waitpoints SET status = 'CANCELLED' WHERE proposal_id = %s AND waitpoint_type = 'APPROVAL' AND status = 'WAITING'",
                        (proposal_id,),
                    )
                    cur.execute(
                        "UPDATE proposals SET status = 'REJECTED' WHERE proposal_id = %s",
                        (proposal_id,),
                    )
                else:
                    cur.execute(
                        "DELETE FROM waitpoints WHERE proposal_id = %s AND waitpoint_type = 'APPROVAL' AND status = 'WAITING'",
                        (proposal_id,),
                    )
                    cur.execute(
                        "DELETE FROM proposals WHERE proposal_id = %s",
                        (proposal_id,),
                    )
        finally:
            conn.close()

        meta_key = (ctx.tenant_id, ctx.store_id, proposal_id)
        with self._plain_meta_lock:
            self._plain_meta.pop(meta_key, None)
        proposal["cancel_reason"] = reason
        return proposal

    def list_proposals(
        self,
        ctx: RequestTenantStoreContext,
        *,
        status: str | None = None,
        autonomy_level: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if status is not None:
            clauses.append("status = %s")
            params.append(status)
        if autonomy_level is not None:
            clauses.append("autonomy_level = %s")
            params.append(autonomy_level)
        where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""

        conn = self._open_conn()
        try:
            with tenant_store_transaction(conn, ctx) as cur:
                cur.execute(
                    f"SELECT {', '.join(_PROPOSAL_COLUMNS)} FROM proposals{where_sql} ORDER BY proposal_id ASC",
                    tuple(params),
                )
                proposals = [self._enrich_pg_proposal(_row_to_dict(_PROPOSAL_COLUMNS, r)) for r in cur.fetchall()]
                if proposals:
                    cur.execute(
                        """
                        SELECT DISTINCT ON (proposal_id) proposal_id, mutation_id, parent_mutation_id
                        FROM ledger_mutations
                        WHERE proposal_id IS NOT NULL
                          AND verify_status IN ('READBACK_PASSED', 'VERIFIED')
                        ORDER BY proposal_id, created_at DESC
                        """
                    )
                    committed_by_pid: dict[str, tuple[str, str | None]] = {
                        str(r[0]): (str(r[1]), str(r[2]) if r[2] is not None else None)
                        for r in cur.fetchall()
                    }
                    for prop in proposals:
                        mut_pair = committed_by_pid.get(str(prop.get("proposal_id") or ""))
                        if mut_pair is not None:
                            prop["committed_mutation_id"] = mut_pair[0]
                            if mut_pair[1] is not None:
                                prop["pre_commit_mutation_id"] = mut_pair[1]
                return proposals
        finally:
            conn.close()

    def get_proposal(self, ctx: RequestTenantStoreContext, proposal_id: str) -> dict[str, Any]:
        conn = self._open_conn()
        try:
            with tenant_store_transaction(conn, ctx) as cur:
                cur.execute(
                    f"SELECT {', '.join(_PROPOSAL_COLUMNS)} FROM proposals WHERE proposal_id = %s",
                    (proposal_id,),
                )
                row = cur.fetchone()
                if row is None:
                    raise NotFoundError(f"Proposal '{proposal_id}' not found in active store context")
                proposal = self._enrich_pg_proposal(_row_to_dict(_PROPOSAL_COLUMNS, row))
                cur.execute(
                    """
                    SELECT mutation_id, parent_mutation_id
                    FROM ledger_mutations
                    WHERE proposal_id = %s
                      AND verify_status IN ('READBACK_PASSED', 'VERIFIED')
                    ORDER BY created_at DESC
                    LIMIT 1
                    """,
                    (proposal_id,),
                )
                mut_row = cur.fetchone()
                if mut_row is not None:
                    proposal["committed_mutation_id"] = str(mut_row[0])
                    if mut_row[1] is not None:
                        proposal["pre_commit_mutation_id"] = str(mut_row[1])
                cur.execute(
                    f"SELECT {', '.join(_NOTE_COLUMNS)} FROM proposal_review_notes WHERE proposal_id = %s ORDER BY created_at ASC",
                    (proposal_id,),
                )
                proposal["review_notes"] = [_row_to_dict(_NOTE_COLUMNS, r) for r in cur.fetchall()]
                cur.execute(
                    f"SELECT {', '.join(_WAITPOINT_COLUMNS)} FROM waitpoints WHERE proposal_id = %s ORDER BY created_at ASC",
                    (proposal_id,),
                )
                proposal["waitpoints"] = [_row_to_dict(_WAITPOINT_COLUMNS, r) for r in cur.fetchall()]
                return proposal
        finally:
            conn.close()

    def approve_proposal(
        self,
        ctx: RequestTenantStoreContext,
        proposal_id: str,
        *,
        idempotency_key: str,
        actor_id: str = "ops_lead",
        comment: str = "",
    ) -> dict[str, Any]:
        key = idempotency_key.strip()
        actor = actor_id.strip() or "ops_lead"
        if not key:
            raise ContractRejectedError("idempotency_key must not be blank")

        conn = self._open_conn()
        try:
            with tenant_store_transaction(conn, ctx) as cur:
                cur.execute(
                    f"SELECT {', '.join(_PROPOSAL_COLUMNS)} FROM proposals WHERE proposal_id = %s FOR UPDATE",
                    (proposal_id,),
                )
                row = cur.fetchone()
                if row is None:
                    raise NotFoundError(f"Proposal '{proposal_id}' not found in active store context")
                proposal = _row_to_dict(_PROPOSAL_COLUMNS, row)

                _validate_approve_preconditions(proposal)

                cur.execute(
                    f"SELECT {', '.join(_LEDGER_COLUMNS)} FROM ledger_mutations WHERE idempotency_key = %s",
                    (key,),
                )
                existing_row = cur.fetchone()
                if existing_row is not None:
                    existing = _row_to_dict(_LEDGER_COLUMNS, existing_row)
                    if (
                        existing.get("proposal_id") == proposal_id
                        and existing["verify_status"] == "READBACK_PASSED"
                    ):
                        pre_dict = None
                        if existing.get("parent_mutation_id"):
                            cur.execute(
                                f"SELECT {', '.join(_LEDGER_COLUMNS)} FROM ledger_mutations WHERE mutation_id = %s",
                                (existing["parent_mutation_id"],),
                            )
                            pre_row = cur.fetchone()
                            if pre_row is not None:
                                pre_dict = _row_to_dict(_LEDGER_COLUMNS, pre_row)
                        cur.execute(
                            f"""
                            SELECT {', '.join(_WAITPOINT_COLUMNS)} FROM waitpoints
                            WHERE proposal_id = %s AND waitpoint_type = 'DELAY_REVERIFY'
                            ORDER BY created_at DESC LIMIT 1
                            """,
                            (proposal_id,),
                        )
                        reverify_row = cur.fetchone()
                        proposal["committed_mutation_id"] = str(existing["mutation_id"])
                        if pre_dict is not None:
                            proposal["pre_commit_mutation_id"] = str(pre_dict["mutation_id"])
                        return {
                            "idempotent_replay": True,
                            "proposal": proposal,
                            "pre_commit_mutation": pre_dict,
                            "mutation": existing,
                            "delay_reverify_waitpoint": (
                                _row_to_dict(_WAITPOINT_COLUMNS, reverify_row)
                                if reverify_row is not None
                                else None
                            ),
                        }
                    raise ConflictError(
                        f"idempotency_key '{key}' is already bound to another mutation/proposal"
                    )

                if proposal["status"] != "WAITING_APPROVAL":
                    raise ConflictError(
                        f"Proposal '{proposal_id}' cannot be approved from status '{proposal['status']}'"
                    )

                before_snapshot = proposal["before_snapshot_json"]
                after_snapshot = proposal["after_snapshot_json"]
                before_hash = canonical_state_hash(before_snapshot)
                after_hash = canonical_state_hash(after_snapshot)
                diff_json = json.dumps(proposal["dry_run_diff_json"], ensure_ascii=False)
                before_json = json.dumps(before_snapshot, ensure_ascii=False)

                try:
                    cur.execute(
                        f"""
                        INSERT INTO ledger_mutations (
                            tenant_id, store_id, proposal_id, actor_type, actor_id,
                            autonomy_level, idempotency_key, entity_gid,
                            before_snapshot_json, after_snapshot_json,
                            before_state_hash, after_state_hash,
                            diff_patch_json, verify_status
                        )
                        VALUES (
                            %s, %s, %s, 'HUMAN', %s,
                            %s, %s, %s,
                            %s::jsonb, %s::jsonb,
                            %s, %s,
                            %s::jsonb, 'PRE_COMMIT'
                        )
                        RETURNING {', '.join(_LEDGER_COLUMNS)}
                        """,
                        (
                            ctx.tenant_id,
                            ctx.store_id,
                            proposal_id,
                            actor,
                            proposal["autonomy_level"],
                            f"{key}:pre_commit",
                            proposal["entity_gid"],
                            before_json,
                            before_json,
                            before_hash,
                            before_hash,
                            diff_json,
                        ),
                    )
                    pre_commit_dict = _row_to_dict(_LEDGER_COLUMNS, cur.fetchone())

                    readback_snapshot = _simulate_write_and_verify_readback(after_snapshot, after_hash)
                    readback_json = json.dumps(readback_snapshot, ensure_ascii=False)
                    evidence_ref = f"readback://{ctx.store_id}/{proposal_id}/{after_hash[:12]}"

                    cur.execute(
                        f"""
                        INSERT INTO ledger_mutations (
                            parent_mutation_id, tenant_id, store_id, proposal_id, actor_type, actor_id,
                            autonomy_level, idempotency_key, entity_gid,
                            before_snapshot_json, after_snapshot_json,
                            before_state_hash, after_state_hash,
                            diff_patch_json, e2e_evidence_ref, verify_status
                        )
                        VALUES (
                            %s, %s, %s, %s, 'HUMAN', %s,
                            %s, %s, %s,
                            %s::jsonb, %s::jsonb,
                            %s, %s,
                            %s::jsonb, %s, 'READBACK_PASSED'
                        )
                        RETURNING {', '.join(_LEDGER_COLUMNS)}
                        """,
                        (
                            pre_commit_dict["mutation_id"],
                            ctx.tenant_id,
                            ctx.store_id,
                            proposal_id,
                            actor,
                            proposal["autonomy_level"],
                            key,
                            proposal["entity_gid"],
                            before_json,
                            readback_json,
                            before_hash,
                            after_hash,
                            diff_json,
                            evidence_ref,
                        ),
                    )
                    readback_dict = _row_to_dict(_LEDGER_COLUMNS, cur.fetchone())
                except Exception as exc:
                    if _pgcode(exc) == "23505":
                        raise ConflictError(
                            f"idempotency_key '{key}' conflicts with an existing mutation"
                        ) from exc
                    raise

                cur.execute(
                    """
                    UPDATE waitpoints
                    SET status = 'RESUMED', mutation_id = %s, resolved_by = %s, resumed_at = now()
                    WHERE proposal_id = %s AND waitpoint_type = 'APPROVAL' AND status = 'WAITING'
                    """,
                    (readback_dict["mutation_id"], actor, proposal_id),
                )

                cur.execute(
                    f"""
                    INSERT INTO waitpoints (
                        tenant_id, store_id, proposal_id, mutation_id,
                        waitpoint_type, status, expires_at
                    )
                    VALUES (%s, %s, %s, %s, 'DELAY_REVERIFY', 'WAITING', now() + interval '{DELAY_REVERIFY_HOURS} hours')
                    RETURNING {', '.join(_WAITPOINT_COLUMNS)}
                    """,
                    (ctx.tenant_id, ctx.store_id, proposal_id, readback_dict["mutation_id"]),
                )
                reverify_dict = _row_to_dict(_WAITPOINT_COLUMNS, cur.fetchone())

                cur.execute(
                    """
                    INSERT INTO proposal_review_notes (
                        tenant_id, store_id, proposal_id, action, actor_id, comment
                    )
                    VALUES (%s, %s, %s, 'APPROVE', %s, %s)
                    """,
                    (ctx.tenant_id, ctx.store_id, proposal_id, actor, comment.strip()),
                )

                cur.execute(
                    f"""
                    UPDATE proposals
                    SET status = 'APPROVED_COMMITTED'
                    WHERE proposal_id = %s
                    RETURNING {', '.join(_PROPOSAL_COLUMNS)}
                    """,
                    (proposal_id,),
                )
                updated_proposal = self._enrich_pg_proposal(_row_to_dict(_PROPOSAL_COLUMNS, cur.fetchone()))
                updated_proposal["committed_mutation_id"] = str(readback_dict["mutation_id"])
                updated_proposal["pre_commit_mutation_id"] = str(pre_commit_dict["mutation_id"])

                return {
                    "idempotent_replay": False,
                    "proposal": updated_proposal,
                    "pre_commit_mutation": pre_commit_dict,
                    "mutation": readback_dict,
                    "delay_reverify_waitpoint": reverify_dict,
                }
        finally:
            conn.close()

    def reject_proposal(
        self,
        ctx: RequestTenantStoreContext,
        proposal_id: str,
        *,
        mode: str,
        comment: str,
        actor_id: str = "ops_lead",
    ) -> dict[str, Any]:
        normalized_mode, normalized_comment = _validate_reject_inputs(mode, comment)
        actor = actor_id.strip() or "ops_lead"
        new_status = "REJECTED" if normalized_mode == "REJECT" else "RETURNED_FOR_REWRITE"

        conn = self._open_conn()
        try:
            with tenant_store_transaction(conn, ctx) as cur:
                cur.execute(
                    f"SELECT {', '.join(_PROPOSAL_COLUMNS)} FROM proposals WHERE proposal_id = %s FOR UPDATE",
                    (proposal_id,),
                )
                row = cur.fetchone()
                if row is None:
                    raise NotFoundError(f"Proposal '{proposal_id}' not found in active store context")
                proposal = _row_to_dict(_PROPOSAL_COLUMNS, row)
                if proposal["status"] != "WAITING_APPROVAL":
                    raise ConflictError(
                        f"Proposal '{proposal_id}' cannot be rejected from status '{proposal['status']}'"
                    )

                cur.execute(
                    f"""
                    INSERT INTO proposal_review_notes (
                        tenant_id, store_id, proposal_id, action, actor_id, comment
                    )
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING {', '.join(_NOTE_COLUMNS)}
                    """,
                    (
                        ctx.tenant_id,
                        ctx.store_id,
                        proposal_id,
                        normalized_mode,
                        actor,
                        normalized_comment,
                    ),
                )
                note = _row_to_dict(_NOTE_COLUMNS, cur.fetchone())

                cur.execute(
                    f"""
                    UPDATE proposals
                    SET status = %s
                    WHERE proposal_id = %s
                    RETURNING {', '.join(_PROPOSAL_COLUMNS)}
                    """,
                    (new_status, proposal_id),
                )
                updated_proposal = self._enrich_pg_proposal(_row_to_dict(_PROPOSAL_COLUMNS, cur.fetchone()))

                cur.execute(
                    """
                    UPDATE waitpoints
                    SET status = 'REJECTED', resolved_by = %s, resumed_at = now()
                    WHERE proposal_id = %s AND waitpoint_type = 'APPROVAL' AND status = 'WAITING'
                    """,
                    (actor, proposal_id),
                )

                return {
                    "proposal": updated_proposal,
                    "review_note": note,
                }
        finally:
            conn.close()

    def list_ledger(
        self,
        ctx: RequestTenantStoreContext,
        *,
        proposal_id: str | None = None,
        verify_status: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if proposal_id is not None:
            clauses.append("proposal_id = %s")
            params.append(proposal_id)
        if verify_status is not None:
            clauses.append("verify_status = %s")
            params.append(verify_status)
        where_sql = f" WHERE {' AND '.join(clauses)}" if clauses else ""

        conn = self._open_conn()
        try:
            with tenant_store_transaction(conn, ctx) as cur:
                cur.execute(
                    f"SELECT {', '.join(_LEDGER_COLUMNS)} FROM ledger_mutations{where_sql} ORDER BY created_at DESC",
                    tuple(params),
                )
                return [_row_to_dict(_LEDGER_COLUMNS, r) for r in cur.fetchall()]
        finally:
            conn.close()

    def rollback_mutation(
        self,
        ctx: RequestTenantStoreContext,
        mutation_id: str,
        *,
        idempotency_key: str,
        actor_id: str = "ops_lead",
        reason: str = "",
    ) -> dict[str, Any]:
        key = idempotency_key.strip()
        actor = actor_id.strip() or "ops_lead"
        if not key:
            raise ContractRejectedError("idempotency_key must not be blank")

        conn = self._open_conn()
        try:
            with tenant_store_transaction(conn, ctx) as cur:
                try:
                    cur.execute(
                        f"SELECT {', '.join(_LEDGER_COLUMNS)} FROM ledger_mutations WHERE mutation_id = %s",
                        (mutation_id,),
                    )
                except Exception as exc:
                    if _pgcode(exc) == "22P02":
                        raise NotFoundError(
                            f"Mutation '{mutation_id}' not found in active store context"
                        ) from exc
                    raise
                row = cur.fetchone()
                if row is None:
                    raise NotFoundError(f"Mutation '{mutation_id}' not found in active store context")
                target = _row_to_dict(_LEDGER_COLUMNS, row)

                cur.execute(
                    f"SELECT {', '.join(_LEDGER_COLUMNS)} FROM ledger_mutations WHERE idempotency_key = %s",
                    (key,),
                )
                existing_row = cur.fetchone()
                if existing_row is not None:
                    existing = _row_to_dict(_LEDGER_COLUMNS, existing_row)
                    if (
                        existing.get("parent_mutation_id") == mutation_id
                        and existing["verify_status"] == "ROLLED_BACK"
                    ):
                        return {
                            "idempotent_replay": True,
                            "target_mutation": target,
                            "rollback_mutation": existing,
                            "hash_verified": existing["after_state_hash"] == target["before_state_hash"],
                        }
                    raise ConflictError(
                        f"idempotency_key '{key}' is already bound to another mutation"
                    )

                if target["verify_status"] not in ROLLBACK_ELIGIBLE_STATUSES:
                    raise ConflictError(
                        f"Mutation '{mutation_id}' with status '{target['verify_status']}' cannot be rolled back"
                    )

                cur.execute(
                    """
                    SELECT 1 FROM ledger_mutations
                    WHERE parent_mutation_id = %s AND verify_status = 'ROLLED_BACK'
                    LIMIT 1
                    """,
                    (mutation_id,),
                )
                if cur.fetchone() is not None:
                    raise ConflictError(f"Mutation '{mutation_id}' has already been rolled back")

                rb_before = target["after_snapshot_json"]
                rb_after = target["before_snapshot_json"]
                rb_before_hash = canonical_state_hash(rb_before)
                rb_after_hash = canonical_state_hash(rb_after)
                expected_before_hash = target.get("before_state_hash") or canonical_state_hash(
                    target["before_snapshot_json"]
                )
                if rb_after_hash != expected_before_hash:
                    raise ConflictError(
                        f"Rollback hash mismatch: expected {expected_before_hash}, got {rb_after_hash}"
                    )

                evidence_ref = f"rollback://{ctx.store_id}/{mutation_id}/{rb_after_hash[:12]}"
                if reason.strip():
                    evidence_ref = f"{evidence_ref}#{reason.strip()[:64]}"

                try:
                    cur.execute(
                        f"""
                        INSERT INTO ledger_mutations (
                            parent_mutation_id, tenant_id, store_id, proposal_id, actor_type, actor_id,
                            autonomy_level, idempotency_key, entity_gid,
                            before_snapshot_json, after_snapshot_json,
                            before_state_hash, after_state_hash,
                            diff_patch_json, e2e_evidence_ref, verify_status
                        )
                        VALUES (
                            %s, %s, %s, %s, 'HUMAN', %s,
                            %s, %s, %s,
                            %s::jsonb, %s::jsonb,
                            %s, %s,
                            %s::jsonb, %s, 'ROLLED_BACK'
                        )
                        RETURNING {', '.join(_LEDGER_COLUMNS)}
                        """,
                        (
                            mutation_id,
                            ctx.tenant_id,
                            ctx.store_id,
                            target.get("proposal_id"),
                            actor,
                            target["autonomy_level"],
                            key,
                            target["entity_gid"],
                            json.dumps(rb_before, ensure_ascii=False),
                            json.dumps(rb_after, ensure_ascii=False),
                            rb_before_hash,
                            rb_after_hash,
                            json.dumps(_reverse_diff(target["diff_patch_json"]), ensure_ascii=False),
                            evidence_ref,
                        ),
                    )
                except Exception as exc:
                    if _pgcode(exc) == "23505":
                        raise ConflictError(
                            f"idempotency_key '{key}' conflicts with an existing mutation"
                        ) from exc
                    raise
                rollback_dict = _row_to_dict(_LEDGER_COLUMNS, cur.fetchone())

                if target.get("proposal_id"):
                    cur.execute(
                        """
                        UPDATE proposals
                        SET status = 'ROLLED_BACK'
                        WHERE proposal_id = %s
                        """,
                        (target["proposal_id"],),
                    )

                return {
                    "idempotent_replay": False,
                    "target_mutation": target,
                    "rollback_mutation": rollback_dict,
                    "hash_verified": True,
                }
        finally:
            conn.close()

    def l3_auto_execute(
        self,
        ctx: RequestTenantStoreContext,
        *,
        idempotency_key: str,
        action_type: str,
        proposal_id: str | None = None,
        entity_gid: str = "gid://shopify/Order/98421",
        title: str | None = None,
        dry_run_diff: dict[str, Any] | None = None,
        gate_results: list[dict[str, Any]] | None = None,
        evidences: list[dict[str, Any]] | None = None,
        before_snapshot: dict[str, Any] | None = None,
        after_snapshot: dict[str, Any] | None = None,
        cm3_impact: dict[str, Any] | None = None,
        actor_id: str = "routine_l3_guard",
    ) -> dict[str, Any]:
        key, actor, normalized_action, proposal_doc = _validate_l3_auto_execute_payload(
            ctx,
            idempotency_key=idempotency_key,
            action_type=action_type,
            proposal_id=proposal_id,
            entity_gid=entity_gid,
            title=title,
            dry_run_diff=dry_run_diff,
            gate_results=gate_results,
            evidences=evidences,
            before_snapshot=before_snapshot,
            after_snapshot=after_snapshot,
            cm3_impact=cm3_impact,
            actor_id=actor_id,
            allowed_l3_actions=self.get_store_allowed_l3_actions(ctx),
        )
        pid = proposal_doc["proposal_id"]

        conn = self._open_conn()
        try:
            with tenant_store_transaction(conn, ctx) as cur:
                cur.execute(
                    f"SELECT {', '.join(_LEDGER_COLUMNS)} FROM ledger_mutations WHERE idempotency_key = %s",
                    (key,),
                )
                existing_row = cur.fetchone()
                if existing_row is not None:
                    existing = _row_to_dict(_LEDGER_COLUMNS, existing_row)
                    if (
                        existing["actor_type"] == "ROUTINE"
                        and existing["verify_status"] == "READBACK_PASSED"
                    ):
                        existing_pid = str(existing.get("proposal_id") or "")
                        cur.execute(
                            f"SELECT {', '.join(_PROPOSAL_COLUMNS)} FROM proposals WHERE proposal_id = %s",
                            (existing_pid,),
                        )
                        prop_row = cur.fetchone()
                        pre_dict = None
                        if existing.get("parent_mutation_id"):
                            cur.execute(
                                f"SELECT {', '.join(_LEDGER_COLUMNS)} FROM ledger_mutations WHERE mutation_id = %s",
                                (existing["parent_mutation_id"],),
                            )
                            pre_row = cur.fetchone()
                            if pre_row is not None:
                                pre_dict = _row_to_dict(_LEDGER_COLUMNS, pre_row)
                        cur.execute(
                            f"""
                            SELECT {', '.join(_WAITPOINT_COLUMNS)} FROM waitpoints
                            WHERE proposal_id = %s AND waitpoint_type = 'DELAY_REVERIFY'
                            ORDER BY created_at DESC LIMIT 1
                            """,
                            (existing_pid,),
                        )
                        reverify_row = cur.fetchone()
                        replayed_prop = (
                            self._enrich_pg_proposal(_row_to_dict(_PROPOSAL_COLUMNS, prop_row))
                            if prop_row is not None
                            else None
                        )
                        if replayed_prop is not None:
                            replayed_prop["committed_mutation_id"] = str(existing["mutation_id"])
                            if pre_dict is not None:
                                replayed_prop["pre_commit_mutation_id"] = str(pre_dict["mutation_id"])
                        return {
                            "idempotent_replay": True,
                            "action_type": normalized_action,
                            "proposal": replayed_prop,
                            "pre_commit_mutation": pre_dict,
                            "mutation": existing,
                            "delay_reverify_waitpoint": (
                                _row_to_dict(_WAITPOINT_COLUMNS, reverify_row)
                                if reverify_row is not None
                                else None
                            ),
                        }
                    raise ConflictError(
                        f"idempotency_key '{key}' is already bound to another mutation"
                    )

                before_snapshot_doc = proposal_doc["before_snapshot_json"]
                after_snapshot_doc = proposal_doc["after_snapshot_json"]
                before_hash = canonical_state_hash(before_snapshot_doc)
                after_hash = canonical_state_hash(after_snapshot_doc)
                diff_json = json.dumps(proposal_doc["dry_run_diff_json"], ensure_ascii=False)
                before_json = json.dumps(before_snapshot_doc, ensure_ascii=False)

                try:
                    cur.execute(
                        f"""
                        INSERT INTO proposals (
                            tenant_id, store_id, proposal_id, entity_gid, title,
                            autonomy_level, status, dry_run_diff_json, gate_results_json,
                            evidences_json, exception_rule_ref, cm3_impact_json,
                            affected_sku_count, waitpoint_timeout_label,
                            before_snapshot_json, after_snapshot_json
                        )
                        VALUES (
                            %s, %s, %s, %s, %s,
                            'L3', 'WAITING_APPROVAL', %s::jsonb, %s::jsonb,
                            %s::jsonb, NULL, %s::jsonb,
                            %s, %s,
                            %s::jsonb, %s::jsonb
                        )
                        RETURNING {', '.join(_PROPOSAL_COLUMNS)}
                        """,
                        (
                            ctx.tenant_id,
                            ctx.store_id,
                            pid,
                            proposal_doc["entity_gid"],
                            proposal_doc["title"],
                            diff_json,
                            json.dumps(proposal_doc["gate_results_json"], ensure_ascii=False),
                            json.dumps(proposal_doc["evidences_json"], ensure_ascii=False),
                            json.dumps(proposal_doc["cm3_impact_json"], ensure_ascii=False),
                            proposal_doc["affected_sku_count"],
                            proposal_doc["waitpoint_timeout_label"],
                            before_json,
                            json.dumps(after_snapshot_doc, ensure_ascii=False),
                        ),
                    )
                    cur.fetchone()

                    cur.execute(
                        f"""
                        INSERT INTO ledger_mutations (
                            tenant_id, store_id, proposal_id, actor_type, actor_id,
                            autonomy_level, idempotency_key, entity_gid,
                            before_snapshot_json, after_snapshot_json,
                            before_state_hash, after_state_hash,
                            diff_patch_json, verify_status
                        )
                        VALUES (
                            %s, %s, %s, 'ROUTINE', %s,
                            'L3', %s, %s,
                            %s::jsonb, %s::jsonb,
                            %s, %s,
                            %s::jsonb, 'PRE_COMMIT'
                        )
                        RETURNING {', '.join(_LEDGER_COLUMNS)}
                        """,
                        (
                            ctx.tenant_id,
                            ctx.store_id,
                            pid,
                            actor,
                            f"{key}:pre_commit",
                            proposal_doc["entity_gid"],
                            before_json,
                            before_json,
                            before_hash,
                            before_hash,
                            diff_json,
                        ),
                    )
                    pre_commit_dict = _row_to_dict(_LEDGER_COLUMNS, cur.fetchone())

                    readback_snapshot = _simulate_write_and_verify_readback(after_snapshot_doc, after_hash)
                    readback_json = json.dumps(readback_snapshot, ensure_ascii=False)
                    evidence_ref = f"readback://l3/{ctx.store_id}/{pid}/{after_hash[:12]}"

                    cur.execute(
                        f"""
                        INSERT INTO ledger_mutations (
                            parent_mutation_id, tenant_id, store_id, proposal_id, actor_type, actor_id,
                            autonomy_level, idempotency_key, entity_gid,
                            before_snapshot_json, after_snapshot_json,
                            before_state_hash, after_state_hash,
                            diff_patch_json, e2e_evidence_ref, verify_status
                        )
                        VALUES (
                            %s, %s, %s, %s, 'ROUTINE', %s,
                            'L3', %s, %s,
                            %s::jsonb, %s::jsonb,
                            %s, %s,
                            %s::jsonb, %s, 'READBACK_PASSED'
                        )
                        RETURNING {', '.join(_LEDGER_COLUMNS)}
                        """,
                        (
                            pre_commit_dict["mutation_id"],
                            ctx.tenant_id,
                            ctx.store_id,
                            pid,
                            actor,
                            key,
                            proposal_doc["entity_gid"],
                            before_json,
                            readback_json,
                            before_hash,
                            after_hash,
                            diff_json,
                            evidence_ref,
                        ),
                    )
                    readback_dict = _row_to_dict(_LEDGER_COLUMNS, cur.fetchone())
                except Exception as exc:
                    if _pgcode(exc) == "23505":
                        raise ConflictError(
                            f"Proposal '{pid}' or idempotency_key '{key}' conflicts with an existing record"
                        ) from exc
                    raise

                cur.execute(
                    f"""
                    INSERT INTO waitpoints (
                        tenant_id, store_id, proposal_id, mutation_id,
                        waitpoint_type, status, expires_at
                    )
                    VALUES (%s, %s, %s, %s, 'DELAY_REVERIFY', 'WAITING', now() + interval '{DELAY_REVERIFY_HOURS} hours')
                    RETURNING {', '.join(_WAITPOINT_COLUMNS)}
                    """,
                    (ctx.tenant_id, ctx.store_id, pid, readback_dict["mutation_id"]),
                )
                reverify_dict = _row_to_dict(_WAITPOINT_COLUMNS, cur.fetchone())

                cur.execute(
                    """
                    INSERT INTO proposal_review_notes (
                        tenant_id, store_id, proposal_id, action, actor_id, comment
                    )
                    VALUES (%s, %s, %s, 'APPROVE', %s, %s)
                    """,
                    (
                        ctx.tenant_id,
                        ctx.store_id,
                        pid,
                        actor,
                        f"L3 auto-execute approved by guardrail ({normalized_action})",
                    ),
                )

                cur.execute(
                    f"""
                    UPDATE proposals
                    SET status = 'APPROVED_COMMITTED'
                    WHERE proposal_id = %s
                    RETURNING {', '.join(_PROPOSAL_COLUMNS)}
                    """,
                    (pid,),
                )
                updated_proposal = self._enrich_pg_proposal(_row_to_dict(_PROPOSAL_COLUMNS, cur.fetchone()))
                updated_proposal["committed_mutation_id"] = str(readback_dict["mutation_id"])
                updated_proposal["pre_commit_mutation_id"] = str(pre_commit_dict["mutation_id"])

                return {
                    "idempotent_replay": False,
                    "action_type": normalized_action,
                    "proposal": updated_proposal,
                    "pre_commit_mutation": pre_commit_dict,
                    "mutation": readback_dict,
                    "delay_reverify_waitpoint": reverify_dict,
                }
        finally:
            conn.close()


def create_repository(database_url: str | None = None) -> ControlPlaneRepository:
    """Create PG16 repository when database_url is configured, else offline preview store."""
    if database_url and database_url.strip():
        return PostgresControlPlaneRepository(database_url.strip())
    return InMemoryControlPlaneRepository()
