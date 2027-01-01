"""站群审计包双模加载器（live_audit_dir 严格 fail-closed / golden_fixture 离线基准）。"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

if __package__ and "." in __package__:
    from ..base import ContractViolationError
    from ..pack_registry import get_default_pack_registry
else:
    from base import ContractViolationError
    from pack_registry import get_default_pack_registry

from .golden_fixture import (
    build_golden_bundle,
    build_golden_cross_audit,
    build_golden_decision_ledgers,
    build_golden_execution_plan,
    build_golden_forensics,
    build_golden_gaps_360,
    build_golden_geo_competitors,
    build_golden_metric_dictionary,
    build_golden_narrative,
    build_golden_trends,
)
from .models import (
    BrandDiagnosticBundle,
    CollectionSessionHistory,
    CollectionSessionRecord,
    ConfidenceLevel,
    DiagnosticNarrative,
    DiagnosticProblem,
    ExternalForensics,
    ForensicsSummary,
    LossEstimate,
    ScqaSummary,
    TrendsSummary,
)

ENV_AUDIT_DATA_DIR = "LUTE_MOMCOZY_AUDIT_DATA_DIR"  # backward-compat env var
_VALID_CONFIDENCES: set[str] = {"high", "medium", "low"}


def _require_non_blank(name: str, value: str) -> str:
    clean = value.strip() if isinstance(value, str) else ""
    if not clean:
        raise ContractViolationError(f"{name} must be a non-blank string")
    return clean


def _read_json_object(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"Required audit JSON file not found: {path}")
    try:
        raw_text = path.read_text(encoding="utf-8")
        parsed = json.loads(raw_text)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ContractViolationError(f"Corrupt JSON file '{path}': {exc}") from exc
    if not isinstance(parsed, dict):
        raise ContractViolationError(f"Expected JSON object in '{path}', got {type(parsed).__name__}")
    return parsed


def _optional_float(value: Any, *, field_name: str) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ContractViolationError(f"Field '{field_name}' must be a number or null, got {type(value).__name__}")
    return float(value)


def _optional_int(value: Any, *, field_name: str) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ContractViolationError(f"Field '{field_name}' must be an integer or null, got {type(value).__name__}")
    return int(value)


def _parse_sessions(sessions_dir: Path, tenant_id: str, store_id: str) -> CollectionSessionHistory:
    if not sessions_dir.is_dir():
        raise FileNotFoundError(f"Required sessions directory not found: {sessions_dir}")
    files = sorted(path for path in sessions_dir.iterdir() if path.is_file() and path.suffix == ".json")
    if not files:
        raise ContractViolationError(f"Sessions directory contains no JSON files: {sessions_dir}")

    records: list[CollectionSessionRecord] = []
    for session_file in files:
        raw = _read_json_object(session_file)
        session_id = raw.get("sessionId")
        observed_at = raw.get("observedAt")
        if not isinstance(session_id, str) or not session_id.strip():
            raise ContractViolationError(f"Session file '{session_file.name}' missing non-blank sessionId")
        if not isinstance(observed_at, str) or not observed_at.strip():
            raise ContractViolationError(f"Session file '{session_file.name}' missing non-blank observedAt")

        raw_conf = raw.get("confidence", "low")
        if not isinstance(raw_conf, str) or raw_conf not in _VALID_CONFIDENCES:
            raise ContractViolationError(
                f"Session file '{session_file.name}' has invalid confidence: {raw_conf!r}"
            )
        confidence: ConfidenceLevel = raw_conf  # type: ignore[assignment]

        metrics = raw.get("metrics") or {}
        if not isinstance(metrics, dict):
            raise ContractViolationError(f"Session file '{session_file.name}' field 'metrics' must be an object")

        routes = raw.get("routes")
        if routes is not None and not isinstance(routes, list):
            raise ContractViolationError(f"Session file '{session_file.name}' field 'routes' must be a list")

        lcp_present = 1 if metrics.get("lcp") is not None else 0
        route_count = len(routes) if routes is not None else 0

        records.append(
            CollectionSessionRecord(
                session_id=session_id.strip(),
                observed_at=observed_at.strip(),
                methodology_version=str(raw.get("methodologyVersion") or "unknown").strip(),
                confidence=confidence,
                homepage_js_kb=_optional_float(metrics.get("jsKb"), field_name="metrics.jsKb"),
                pdp_js_kb=_optional_float(metrics.get("pdpJsKb"), field_name="metrics.pdpJsKb"),
                max_third_party_failures=_optional_int(
                    metrics.get("thirdPartyFailures"), field_name="metrics.thirdPartyFailures"
                ),
                lcp_observed_samples=lcp_present,
                lcp_total_samples=max(route_count, 1 if lcp_present else 0),
                route_count=route_count,
            )
        )

    return CollectionSessionHistory(
        tenant_id=tenant_id,
        store_id=store_id,
        sessions=tuple(records),
        total_sessions=len(records),
    )


def _overlay_narrative(
    raw_audit: dict[str, Any],
    tenant_id: str,
    store_id: str,
) -> DiagnosticNarrative:
    base = build_golden_narrative(tenant_id, store_id)
    dn = raw_audit.get("diagnosticNarrative")
    if not isinstance(dn, dict):
        raise ContractViolationError("public-cross-audit.json must contain object 'diagnosticNarrative'")

    raw_scqa = dn.get("scqa")
    scqa = base.scqa
    if isinstance(raw_scqa, dict):
        scqa = ScqaSummary(
            s=str(raw_scqa.get("situation") or raw_scqa.get("s") or base.scqa.s),
            c=str(raw_scqa.get("complication") or raw_scqa.get("c") or base.scqa.c),
            q=str(raw_scqa.get("question") or raw_scqa.get("q") or base.scqa.q),
            a=str(raw_scqa.get("answer") or raw_scqa.get("a") or base.scqa.a),
        )

    raw_problems = dn.get("problems")
    problems = base.problems
    if raw_problems is not None:
        if not isinstance(raw_problems, list) or len(raw_problems) != 8:
            raise ContractViolationError("diagnosticNarrative.problems must be a list of exactly 8 problems")
        parsed_problems: list[DiagnosticProblem] = []
        for item in raw_problems:
            if not isinstance(item, dict):
                raise ContractViolationError("Each problem in diagnosticNarrative.problems must be an object")
            p_scqa = item.get("scqa")
            if not isinstance(p_scqa, dict):
                raise ContractViolationError(f"Problem '{item.get('id')}' missing scqa object")
            raw_loss = item.get("lossEstimate")
            loss_obj: LossEstimate | None = None
            if isinstance(raw_loss, dict):
                loss_obj = LossEstimate(
                    value_usd=_optional_float(raw_loss.get("value_usd"), field_name="lossEstimate.value_usd"),
                    value_usd_low=_optional_float(raw_loss.get("value_usd_low"), field_name="lossEstimate.value_usd_low"),
                    value_usd_high=_optional_float(raw_loss.get("value_usd_high"), field_name="lossEstimate.value_usd_high"),
                    scenario=str(raw_loss.get("scenario") or "scenario"),
                    confidence=str(raw_loss.get("confidence") or "low"),
                )
            evidence_list = item.get("evidence")
            actions_list = item.get("immediateActions")
            if not isinstance(evidence_list, list) or not evidence_list:
                raise ContractViolationError(f"Problem '{item.get('id')}' must include non-empty evidence list")
            if not isinstance(actions_list, list) or not actions_list:
                raise ContractViolationError(f"Problem '{item.get('id')}' must include non-empty immediateActions list")
            parsed_problems.append(
                DiagnosticProblem(
                    id=str(item.get("id", "")),
                    layer=str(item.get("layer", "未分层")),
                    title=str(item.get("title", "")),
                    scqa=ScqaSummary(
                        s=str(p_scqa.get("s", "")),
                        c=str(p_scqa.get("c", "")),
                        q=str(p_scqa.get("q", "")),
                        a=str(p_scqa.get("a", "")),
                    ),
                    evidence=tuple(str(entry) for entry in evidence_list),
                    loss_estimate=loss_obj,
                    immediate_actions=tuple(str(entry) for entry in actions_list),
                    page_owner=str(item.get("pageOwner", "forensics")),
                )
            )
        problems = tuple(parsed_problems)

    try:
        return DiagnosticNarrative(
            tenant_id=tenant_id,
            store_id=store_id,
            scqa=scqa,
            problems=problems,
            loss_ranking=base.loss_ranking,
            causal_chain=base.causal_chain,
            roi_matrix=base.roi_matrix,
            data_reliability=base.data_reliability,
        )
    except Exception as exc:
        raise ContractViolationError(f"Invalid live diagnosticNarrative: {exc}") from exc


def _require_float(value: Any, *, field_name: str) -> float:
    parsed = _optional_float(value, field_name=field_name)
    if parsed is None:
        raise ContractViolationError(f"Field '{field_name}' must be a non-null number")
    return parsed


def _require_int(value: Any, *, field_name: str) -> int:
    parsed = _optional_int(value, field_name=field_name)
    if parsed is None:
        raise ContractViolationError(f"Field '{field_name}' must be a non-null integer")
    return parsed


def _overlay_forensics(
    raw_audit: dict[str, Any],
    tenant_id: str,
    store_id: str,
) -> ForensicsSummary:
    base = build_golden_forensics(tenant_id, store_id)
    ext = raw_audit.get("external")
    if not isinstance(ext, dict):
        raise ContractViolationError("public-cross-audit.json must contain object 'external'")

    try:
        updated_external = ExternalForensics(
            latest_session=str(ext.get("latestSession") or base.external.latest_session),
            homepage_ttfb_desktop_ms=_optional_float(
                ext.get("homepageTtfbDesktopMs", base.external.homepage_ttfb_desktop_ms),
                field_name="external.homepageTtfbDesktopMs",
            ),
            homepage_ttfb_mobile_ms=_optional_float(
                ext.get("homepageTtfbMobileMs", base.external.homepage_ttfb_mobile_ms),
                field_name="external.homepageTtfbMobileMs",
            ),
            homepage_js_kb=_require_float(
                ext.get("homepageJsKb", base.external.homepage_js_kb),
                field_name="external.homepageJsKb",
            ),
            pdp_js_kb=_require_float(
                ext.get("pdpJsKb", base.external.pdp_js_kb),
                field_name="external.pdpJsKb",
            ),
            max_third_party_failures=_require_int(
                ext.get("maxThirdPartyFailures", base.external.max_third_party_failures),
                field_name="external.maxThirdPartyFailures",
            ),
            max_dom_nodes=_require_int(
                ext.get("maxDomNodes", base.external.max_dom_nodes),
                field_name="external.maxDomNodes",
            ),
            lcp_observed_samples=_require_int(
                ext.get("lcpObservedSamples", base.external.lcp_observed_samples),
                field_name="external.lcpObservedSamples",
            ),
            lcp_total_samples=_require_int(
                ext.get("lcpTotalSamples", base.external.lcp_total_samples),
                field_name="external.lcpTotalSamples",
            ),
            csp_headers_present=base.external.csp_headers_present,
            csp_headers_total=base.external.csp_headers_total,
            external_scripts_no_sri=base.external.external_scripts_no_sri,
        )
    except ContractViolationError:
        raise
    except Exception as exc:
        raise ContractViolationError(f"Invalid live external forensics: {exc}") from exc
    return ForensicsSummary(
        tenant_id=tenant_id,
        store_id=store_id,
        external=updated_external,
        attack_surface_priority=base.attack_surface_priority,
        seo_technical=base.seo_technical,
        homepage_diagnosis=base.homepage_diagnosis,
    )


def _overlay_trends(
    history: CollectionSessionHistory,
    tenant_id: str,
    store_id: str,
) -> TrendsSummary:
    base = build_golden_trends(tenant_id, store_id)
    months = sorted(
        {
            record.observed_at[:7]
            for record in history.sessions
            if len(record.observed_at) >= 7 and record.observed_at[4] == "-"
        }
    )
    return TrendsSummary(
        tenant_id=tenant_id,
        store_id=store_id,
        lcp_methodology_note=base.lcp_methodology_note,
        public_pilot=base.public_pilot,
        observed_months=tuple(months) if months else base.observed_months,
    )


def _resolve_effective_brand_id(
    tenant_id: str,
    store_id: str,
    brand_id: str | None,
) -> str:
    if brand_id is not None:
        return _require_non_blank("brand_id", brand_id)
    reg = get_default_pack_registry()
    found = reg.resolve_by_tenant_store(tenant_id, store_id)
    if found is not None:
        return found[0].primary_legacy_brand_id
    for bp in reg.list_brand_packs():
        if bp.vertical_id == "maternal-baby":
            return bp.primary_legacy_brand_id
    return reg.list_brand_packs()[0].primary_legacy_brand_id


def load_brand_diagnostic_bundle(
    tenant_id: str,
    store_id: str,
    *,
    audit_data_dir: str | Path | None = None,
    brand_id: str | None = None,
) -> BrandDiagnosticBundle:
    """加载品牌站群 10 视图诊断包。

    - 若显式传入非空 `audit_data_dir` 或环境变量 `ENV_AUDIT_DATA_DIR` 非空：
      读取 `public-cross-audit.json` 与 `sessions/*.json`，返回 `data_source_mode="live_audit_dir"`，
      目录缺失、文件缺失或 JSON/契约损坏时严格 fail-closed 抛出异常。
    - 否则按活跃 BrandPack 返回脱敏基准包 `data_source_mode="golden_fixture"`。
    """
    clean_tenant = _require_non_blank("tenant_id", tenant_id)
    clean_store = _require_non_blank("store_id", store_id)
    clean_brand = _resolve_effective_brand_id(clean_tenant, clean_store, brand_id)

    raw_dir = str(audit_data_dir).strip() if audit_data_dir is not None else ""
    if not raw_dir:
        raw_dir = os.environ.get(ENV_AUDIT_DATA_DIR, "").strip()

    if not raw_dir:
        return build_golden_bundle(clean_tenant, clean_store, brand_id=clean_brand)

    audit_path = Path(raw_dir)
    if not audit_path.is_dir():
        raise FileNotFoundError(f"Audit data directory not found: {audit_path}")

    raw_audit = _read_json_object(audit_path / "public-cross-audit.json")
    generated_at = raw_audit.get("generatedAt")
    if not isinstance(generated_at, str) or not generated_at.strip():
        raise ContractViolationError("public-cross-audit.json must contain non-blank string 'generatedAt'")

    history = _parse_sessions(audit_path / "sessions", clean_tenant, clean_store)
    narrative = _overlay_narrative(raw_audit, clean_tenant, clean_store)
    forensics = _overlay_forensics(raw_audit, clean_tenant, clean_store)
    trends = _overlay_trends(history, clean_tenant, clean_store)

    try:
        return BrandDiagnosticBundle(
            tenant_id=clean_tenant,
            store_id=clean_store,
            brand_id=clean_brand,
            data_source_mode="live_audit_dir",
            generated_at=generated_at.strip(),
            audit_data_dir=str(audit_path),
            narrative=narrative,
            cross_audit=build_golden_cross_audit(clean_tenant, clean_store, brand_id=clean_brand),
            forensics=forensics,
            trends=trends,
            geo_competitors=build_golden_geo_competitors(clean_tenant, clean_store, brand_id=clean_brand),
            metric_dictionary=build_golden_metric_dictionary(clean_tenant, clean_store, brand_id=clean_brand),
            gaps_360=build_golden_gaps_360(clean_tenant, clean_store, brand_id=clean_brand),
            collection_history=history,
            execution_plan=build_golden_execution_plan(clean_tenant, clean_store, brand_id=clean_brand),
            decision_ledgers=build_golden_decision_ledgers(clean_tenant, clean_store, brand_id=clean_brand),
        )
    except Exception as exc:
        if isinstance(exc, ContractViolationError):
            raise
        raise ContractViolationError(f"Invalid live audit bundle: {exc}") from exc


# Backward-compatible export alias
load_momcozy_diagnostic_bundle = load_brand_diagnostic_bundle
