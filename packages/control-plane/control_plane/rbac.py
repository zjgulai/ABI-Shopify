"""Four-role RBAC middleware, Separation of Duties (SoD) guard, and isolated audit trail."""

from __future__ import annotations

import copy
import json
import os
import re
import threading
import uuid
from collections.abc import Awaitable, Callable, MutableMapping
from contextvars import ContextVar, Token
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any

from fastapi import HTTPException

from .context import RequestTenantStoreContext, get_tenant_store_context

Scope = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[MutableMapping[str, Any]]]
Send = Callable[[MutableMapping[str, Any]], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]


class OperatorRole(str, Enum):
    VIEWER = "VIEWER"
    OPERATOR = "OPERATOR"
    APPROVER = "APPROVER"
    ADMIN = "ADMIN"


ROLE_LEVELS: dict[OperatorRole, int] = {
    OperatorRole.VIEWER: 1, OperatorRole.OPERATOR: 2,
    OperatorRole.APPROVER: 3, OperatorRole.ADMIN: 4,
}
RBAC_EXEMPT_PATHS: frozenset[str] = frozenset({"/healthz", "/api/v2/webhooks/shopify"})
_READ_ONLY_METHODS: frozenset[str] = frozenset({"GET", "HEAD", "OPTIONS"})
_VIEWER_POST_PATHS: frozenset[str] = frozenset({
    "/api/v2/onboarding/recommend",
    "/api/v2/launchpad/csv-diagnose",
    "/api/v2/cro/ab-evaluate",
    "/api/v2/cro/aeo-entity",
})
_ADMIN_EXACT_PATHS: frozenset[str] = frozenset({
    "/api/v2/governance/exceptions", "/api/v2/onboarding/apply",
    "/api/v2/proposals/l3-auto-execute", "/api/v2/launchpad/mode",
    "/api/v2/launchpad/complete", "/api/v2/governance/sync-sources",
})
_ADMIN_PATTERNS: tuple[re.Pattern[str], ...] = (re.compile(r"^/api/v2/routines/[^/]+/toggle$"),)
_APPROVER_EXACT_PATHS: frozenset[str] = frozenset({
    "/api/v2/routines/reverify/tick", "/api/v2/intelligence/reverify-learn",
})
_APPROVER_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^/api/v2/proposals/[^/]+/approve$"),
    re.compile(r"^/api/v2/proposals/[^/]+/reject$"),
    re.compile(r"^/api/v2/ledger/[^/]+/rollback$"),
)
_MAX_AUDIT_PER_STORE = 1000
_STRICT_MISSING_DETAIL = "未识别到有效的操作员身份，请先选择或切换操作员账号后再试"
_INVALID_ROLE_DETAIL = "当前操作员身份无效，请重新切换有效身份后再试"
_SOD_SELF_APPROVAL_DETAIL = "不能审批自己提交的申请，请切换审批主管账号复核"


def _insufficient_role_detail(required: OperatorRole) -> str:
    if required == OperatorRole.OPERATOR:
        return "当前身份为只读视角，请切换运营专员后再提交修改申请"
    if required == OperatorRole.APPROVER:
        return "当前身份无权执行上线或撤回，仅审批主管可执行"
    if required == OperatorRole.ADMIN:
        return "当前身份无权修改该项系统配置，仅站点管理员可执行"
    return "当前身份无权执行该操作，请切换具备相应权限的账号"


@dataclass(frozen=True)
class OperatorIdentity:
    operator_id: str | None = None
    role: OperatorRole | None = None
    explicit_role: bool = False


_OPERATOR_IDENTITY: ContextVar[OperatorIdentity | None] = ContextVar("abi_operator_identity", default=None)


def get_operator_identity() -> OperatorIdentity | None:
    return _OPERATOR_IDENTITY.get()


def set_operator_identity(identity: OperatorIdentity | None) -> Token[OperatorIdentity | None]:
    return _OPERATOR_IDENTITY.set(identity)


def reset_operator_identity(token: Token[OperatorIdentity | None]) -> None:
    _OPERATOR_IDENTITY.reset(token)


def parse_operator_role(raw: str | None) -> OperatorRole | None:
    cleaned = (raw or "").strip().upper()
    return OperatorRole(cleaned) if cleaned in OperatorRole._value2member_map_ else None


def resolve_required_role(method: str, path: str) -> OperatorRole | None:
    norm_path = path.rstrip("/") or "/"
    if norm_path in RBAC_EXEMPT_PATHS:
        return None
    norm_method = (method or "GET").strip().upper()
    if norm_method in _READ_ONLY_METHODS or (norm_method == "POST" and norm_path in _VIEWER_POST_PATHS):
        return OperatorRole.VIEWER
    if norm_path in _ADMIN_EXACT_PATHS or any(p.match(norm_path) for p in _ADMIN_PATTERNS):
        return OperatorRole.ADMIN
    if norm_path in _APPROVER_EXACT_PATHS or any(p.match(norm_path) for p in _APPROVER_PATTERNS):
        return OperatorRole.APPROVER
    return OperatorRole.OPERATOR


def resolve_audit_actor_id(default_actor_id: str) -> str:
    """Format audit actor attribution while preserving Wave 1-11 legacy strings."""
    identity = get_operator_identity()
    if identity is None:
        return default_actor_id
    op_id, role = (identity.operator_id or "").strip(), identity.role
    if op_id and role is not None:
        return f"{op_id}:{role.value}"
    if role is not None:
        return f"{default_actor_id}:{role.value}"
    return op_id or default_actor_id


class SodForbiddenError(HTTPException):
    """Raised when an operator attempts to approve their own proposal."""

    error_code: str = "SOD_SELF_APPROVAL_FORBIDDEN"

    def __init__(self, detail: str) -> None:
        super().__init__(status_code=403, detail=detail)


def _clean_opt_str(value: Any) -> str | None:
    return value.strip() or None if isinstance(value, str) else None


def _extract_creator_from_proposal(proposal: dict[str, Any]) -> str | None:
    if direct := _clean_opt_str(proposal.get("created_by")):
        return direct
    cm3 = proposal.get("cm3_impact_json")
    if isinstance(cm3, dict) and (from_cm3 := _clean_opt_str(cm3.get("_created_by"))):
        return from_cm3
    snap = proposal.get("after_snapshot_json")
    return (_clean_opt_str(snap.get("created_by")) or _clean_opt_str(snap.get("actor_id"))) if isinstance(snap, dict) else None


class RbacGuard:
    """Stores proposal creator provenance, enforces SoD, and logs store-isolated RBAC audits."""

    def __init__(self, max_audit_per_store: int = _MAX_AUDIT_PER_STORE) -> None:
        self._lock = threading.RLock()
        self._max_audit_per_store = max(1, int(max_audit_per_store))
        self._provenance: dict[tuple[str, str, str], dict[str, str | None]] = {}
        self._audit: dict[tuple[str, str], list[dict[str, Any]]] = {}

    def record_proposal_creator(
        self, ctx: RequestTenantStoreContext, proposal_id: str,
        *, created_by: str | None, created_role: str | None = None,
    ) -> None:
        if proposal_id and created_by:
            with self._lock:
                self._provenance[(ctx.tenant_id, ctx.store_id, proposal_id)] = {
                    "created_by": created_by, "created_role": created_role,
                }

    def get_proposal_creator(self, ctx: RequestTenantStoreContext, proposal_id: str) -> str | None:
        with self._lock:
            rec = self._provenance.get((ctx.tenant_id, ctx.store_id, proposal_id))
            return rec.get("created_by") if rec else None

    def record_audit(
        self, ctx: RequestTenantStoreContext | None, *, action: str, decision: str,
        method: str, path: str, required_role: str | None = None,
        operator_id: str | None = None, operator_role: str | None = None,
        actor_id: str | None = None, proposal_id: str | None = None, detail: str = "",
    ) -> dict[str, Any] | None:
        if ctx is None:
            return None
        ident = get_operator_identity()
        eff_op = operator_id if operator_id is not None else (ident.operator_id if ident else None)
        eff_role = operator_role if operator_role is not None else (ident.role.value if ident and ident.role else None)
        entry: dict[str, Any] = {
            "audit_id": f"RBAC-{uuid.uuid4().hex[:10].upper()}",
            "tenant_id": ctx.tenant_id, "store_id": ctx.store_id, "brand_id": ctx.brand_id,
            "action": action, "decision": decision, "method": method, "path": path,
            "required_role": required_role, "operator_id": eff_op, "operator_role": eff_role,
            "actor_id": actor_id, "proposal_id": proposal_id, "detail": detail,
            "recorded_at": datetime.now(timezone.utc).isoformat(),
        }
        with self._lock:
            bucket = self._audit.setdefault((ctx.tenant_id, ctx.store_id), [])
            bucket.append(copy.deepcopy(entry))
            if len(bucket) > self._max_audit_per_store:
                del bucket[: len(bucket) - self._max_audit_per_store]
        return entry

    def list_audit(self, ctx: RequestTenantStoreContext) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._audit.get((ctx.tenant_id, ctx.store_id), []))

    def enforce_sod_on_approve(
        self, ctx: RequestTenantStoreContext, repo: Any, proposal_id: str,
    ) -> dict[str, Any]:
        proposal = repo.get_proposal(ctx, proposal_id)
        created_by = _extract_creator_from_proposal(proposal) or self.get_proposal_creator(ctx, proposal_id)
        ident = get_operator_identity()
        approver_id = _clean_opt_str(ident.operator_id) if ident else None
        allow_self = os.getenv("ALLOW_SOD_SELF_APPROVAL", "").strip().lower() in {"1", "true", "yes"}
        if approver_id and created_by and approver_id == created_by and not allow_self:
            msg = _SOD_SELF_APPROVAL_DETAIL
            self.record_audit(
                ctx, action="APPROVE_PROPOSAL", decision="DENIED_SOD_SELF_APPROVAL",
                method="POST", path=f"/api/v2/proposals/{proposal_id}/approve",
                required_role=OperatorRole.APPROVER.value, operator_id=approver_id,
                operator_role=ident.role.value if ident and ident.role else None,
                proposal_id=proposal_id, detail=msg,
            )
            raise SodForbiddenError(msg)
        return proposal


class RbacRepositoryProxy:
    """Transparent repository proxy persisting creator provenance without DDL changes."""

    def __init__(self, inner_repo: Any, rbac_guard: RbacGuard) -> None:
        object.__setattr__(self, "_inner", inner_repo)
        object.__setattr__(self, "_guard", rbac_guard)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    def _attach_created_by(self, ctx: RequestTenantStoreContext, proposal: dict[str, Any]) -> dict[str, Any]:
        pid = str(proposal.get("proposal_id") or "")
        proposal["created_by"] = _extract_creator_from_proposal(proposal) or self._guard.get_proposal_creator(ctx, pid)
        return proposal

    def create_proposal(self, ctx: RequestTenantStoreContext, proposal_data: dict[str, Any]) -> dict[str, Any]:
        payload = dict(proposal_data)
        ident = get_operator_identity()
        creator = (_clean_opt_str(ident.operator_id) if ident else None) or _clean_opt_str(payload.get("created_by"))
        if not creator and isinstance(payload.get("after_snapshot_json"), dict):
            snap = payload["after_snapshot_json"]
            creator = _clean_opt_str(snap.get("actor_id")) or _clean_opt_str(snap.get("created_by"))
        creator_role = ident.role.value if ident and ident.role else None
        cm3 = dict(payload["cm3_impact_json"]) if isinstance(payload.get("cm3_impact_json"), dict) else {}
        if creator:
            cm3["_created_by"] = creator
        if creator_role:
            cm3["_created_role"] = creator_role
        payload["cm3_impact_json"] = cm3
        created = self._inner.create_proposal(ctx, payload)
        self._guard.record_proposal_creator(
            ctx, str(created.get("proposal_id") or ""), created_by=creator, created_role=creator_role,
        )
        return self._attach_created_by(ctx, created)

    def get_proposal(self, ctx: RequestTenantStoreContext, proposal_id: str) -> dict[str, Any]:
        return self._attach_created_by(ctx, self._inner.get_proposal(ctx, proposal_id))

    def list_proposals(
        self, ctx: RequestTenantStoreContext, *, status: str | None = None, autonomy_level: str | None = None,
    ) -> list[dict[str, Any]]:
        items = self._inner.list_proposals(ctx, status=status, autonomy_level=autonomy_level)
        return [self._attach_created_by(ctx, item) for item in items]


async def _send_rbac_error(send: Send, status_code: int, detail: str) -> None:
    body = json.dumps({"detail": detail, "error_code": "RBAC_FORBIDDEN"}, ensure_ascii=False).encode("utf-8")
    await send({
        "type": "http.response.start", "status": status_code,
        "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode("ascii"))],
    })
    await send({"type": "http.response.body", "body": body})


class RbacOperatorMiddleware:
    """Inner ASGI middleware enforcing 4-role RBAC with strict and legacy compatibility modes."""

    def __init__(
        self, app: ASGIApp, *, guard: RbacGuard | None = None, enforce_strict_rbac: bool | None = None,
    ) -> None:
        self.app, self._guard, self._explicit_strict = app, guard or RbacGuard(), enforce_strict_rbac

    def _is_strict_mode(self) -> bool:
        return bool(self._explicit_strict) if self._explicit_strict is not None else (
            os.getenv("ENFORCE_STRICT_RBAC", "").strip().lower() in {"1", "true", "yes", "on"}
        )

    async def _deny(
        self, send: Send, ctx: RequestTenantStoreContext | None, decision: str, method: str,
        path: str, required: OperatorRole, op_id: str | None, op_role: str | None, detail: str,
    ) -> None:
        self._guard.record_audit(
            ctx, action="RBAC_CHECK", decision=decision, method=method, path=path,
            required_role=required.value, operator_id=op_id, operator_role=op_role, detail=detail,
        )
        await _send_rbac_error(send, 403, detail)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return
        path, method = str(scope.get("path") or ""), str(scope.get("method") or "GET").upper()
        required = resolve_required_role(method, path)
        if required is None:
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1").strip() for k, v in (scope.get("headers") or ())}
        raw_role, op_id = headers.get("x-operator-role", ""), headers.get("x-operator-id", "") or None
        strict_mode, ctx = self._is_strict_mode(), get_tenant_store_context()
        if raw_role:
            parsed = parse_operator_role(raw_role)
            if parsed is None:
                await self._deny(send, ctx, "DENIED_INVALID_ROLE", method, path, required, op_id, raw_role, _INVALID_ROLE_DETAIL)
                return
            if strict_mode and required != OperatorRole.VIEWER and not op_id:
                await self._deny(send, ctx, "DENIED_STRICT_MISSING_OPERATOR_ID", method, path, required, None, parsed.value, _STRICT_MISSING_DETAIL)
                return
            if ROLE_LEVELS[parsed] < ROLE_LEVELS[required]:
                msg = _insufficient_role_detail(required)
                await self._deny(send, ctx, "DENIED_INSUFFICIENT_ROLE", method, path, required, op_id, parsed.value, msg)
                return
            identity = OperatorIdentity(operator_id=op_id, role=parsed, explicit_role=True)
        elif strict_mode:
            if required == OperatorRole.VIEWER:
                identity = OperatorIdentity(operator_id=op_id, role=OperatorRole.VIEWER, explicit_role=False)
            else:
                await self._deny(send, ctx, "DENIED_STRICT_MISSING_HEADERS", method, path, required, op_id, None, _STRICT_MISSING_DETAIL)
                return
        else:
            identity = OperatorIdentity(operator_id=op_id, role=None, explicit_role=False)
        token = set_operator_identity(identity)
        try:
            await self.app(scope, receive, send)
        finally:
            reset_operator_identity(token)


__all__ = [
    "OperatorIdentity", "OperatorRole", "RBAC_EXEMPT_PATHS", "ROLE_LEVELS",
    "RbacGuard", "RbacOperatorMiddleware", "RbacRepositoryProxy", "SodForbiddenError",
    "get_operator_identity", "parse_operator_role", "reset_operator_identity",
    "resolve_audit_actor_id", "resolve_required_role", "set_operator_identity",
]
