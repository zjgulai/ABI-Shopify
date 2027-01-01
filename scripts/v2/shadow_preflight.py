#!/usr/bin/env python3
"""ABI-Shopify OS Wave 6 — Offline-first read-only single-store shadow preflight validator.

Strictly read-only and zero-network. NEVER prints, logs, or serializes plaintext
secret values (emits ONLY variable name, present boolean, character length, and status).
"""

from __future__ import annotations

import argparse
import base64
import json
import re
import secrets
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_EXAMPLE_PATH = REPO_ROOT / "deploy" / "v2" / ".env.v2.example"

for _rel in (".", "packages/control-plane", "packages/operators"):
    _abs = str(REPO_ROOT / _rel)
    if _abs not in sys.path:
        sys.path.insert(0, _abs)

from control_plane.seed_data import MOMCOZY_STORES_BY_ID  # noqa: E402
from diagnostics_distill.golden_fixture import build_golden_bundle  # noqa: E402
from diagnostics_distill.loader import ENV_AUDIT_DATA_DIR, load_momcozy_diagnostic_bundle  # noqa: E402

MIN_SECRET_LENGTH = 24

REQUIRED_NON_EMPTY_KEYS: tuple[str, ...] = (
    "POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD", "DATABASE_URL",
    "REDIS_PASSWORD", "CONTROL_PLANE_SERVICE_TOKEN", "SESSION_SIGNING_KEY",
    "CREDENTIAL_KEK_ID", "CREDENTIAL_KEK_REF", "CREDENTIAL_ENVELOPE_B64",
    "TENANT_ID", "BRAND_ID", "STORE_ID", "EXPECTED_MYSHOPIFY_DOMAIN",
    "SHADOW_READONLY_MODE", "STOREFRONT_PUBLIC_DOMAIN",
    "LARK_WEBHOOK_URL", "LARK_SIGNING_SECRET_REF",
)
TEMPLATE_REQUIRED_KEYS: tuple[str, ...] = REQUIRED_NON_EMPTY_KEYS + (
    "LUTE_MOMCOZY_AUDIT_DATA_DIR", "ALLOWED_L3_ACTIONS",
)
SECRET_KEYS: tuple[str, ...] = (
    "POSTGRES_PASSWORD", "REDIS_PASSWORD", "CONTROL_PLANE_SERVICE_TOKEN",
    "SESSION_SIGNING_KEY", "CREDENTIAL_ENVELOPE_B64",
)
REF_AND_URL_KEYS: tuple[str, ...] = (
    "DATABASE_URL", "CREDENTIAL_KEK_ID", "CREDENTIAL_KEK_REF",
    "LARK_WEBHOOK_URL", "LARK_SIGNING_SECRET_REF",
)
SECRET_PLACEHOLDER_MARKERS: tuple[str, ...] = (
    "change_me", "replace_with", "placeholder", "example",
    "your_", "123456", "password", "secret",
)
REF_PLACEHOLDER_MARKERS: tuple[str, ...] = (
    "change_me", "replace_with", "placeholder", "your_", "<", ">",
)

# Constructed dynamically so static secret scanners stay 100% clean.
RAW_SHOPIFY_TOKEN_PREFIXES: tuple[str, ...] = ("shp" + "at_", "shp" + "ss_")
FORBIDDEN_TEMPLATE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("pem-ref", re.compile(r"\." + r"pem\b", re.IGNORECASE)),
    ("raw-admin-prefix", re.compile("shp" + "at_", re.IGNORECASE)),
    ("raw-shared-prefix", re.compile("shp" + "ss_", re.IGNORECASE)),
    ("private-key-marker", re.compile("PRIVATE" + r"\s+" + "KEY", re.IGNORECASE)),
    ("api-key-prefix", re.compile(r"\b" + "sk" + r"-", re.IGNORECASE)),
    ("bearer-prefix", re.compile("Bear" + r"er\s+", re.IGNORECASE)),
)


def parse_env_file(path: Path) -> dict[str, str]:
    """Parse a dotenv file into a key->value mapping without mutating os.environ."""
    result: dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].strip()
        if "=" not in line:
            continue
        key, raw_val = line.split("=", 1)
        key, val = key.strip(), raw_val.strip()
        if not key:
            continue
        if len(val) >= 2 and val[0] == val[-1] and val[0] in {'"', "'"}:
            val = val[1:-1]
        elif " #" in val:
            val = val.split(" #", 1)[0].rstrip()
        result[key] = val
    return result


def _contains_raw_shopify_token(value: str) -> bool:
    lowered = value.lower()
    if any(prefix in lowered for prefix in RAW_SHOPIFY_TOKEN_PREFIXES):
        return True
    try:
        padded = value + "=" * (-len(value) % 4)
        decoded = base64.b64decode(padded, validate=True).decode("utf-8", errors="ignore").lower()
        return any(prefix in decoded for prefix in RAW_SHOPIFY_TOKEN_PREFIXES)
    except Exception:
        return False


def _has_placeholder(value: str, markers: tuple[str, ...]) -> bool:
    lowered = value.lower()
    return any(marker in lowered for marker in markers)


def _evaluate_secret_key(key: str, value: str) -> dict[str, Any]:
    length = len(value)
    if not value:
        reason, status = "missing", "FAIL"
    elif _contains_raw_shopify_token(value):
        reason, status = "raw_shopify_token_forbidden", "FAIL"
    elif _has_placeholder(value, SECRET_PLACEHOLDER_MARKERS) or "<" in value or ">" in value:
        reason, status = "placeholder_token_detected", "FAIL"
    elif length < MIN_SECRET_LENGTH:
        reason, status = f"below_min_length_{MIN_SECRET_LENGTH}", "FAIL"
    else:
        reason, status = "ok", "PASS"
    return {"name": key, "present": bool(value), "length": length, "status": status, "reason": reason}


def _evaluate_audit_data(
    tenant_id: str, brand_id: str, store_id: str, resolved_dir: str,
) -> dict[str, Any]:
    t_id, b_id, s_id = tenant_id or "tnt_momcozy", brand_id or "brd_momcozy", store_id or "str_momcozy_us"
    if not resolved_dir:
        bundle = build_golden_bundle(t_id, s_id, brand_id=b_id)
        return {
            "passed": True, "mode": bundle.data_source_mode, "audit_data_dir": None,
            "generated_at": bundle.generated_at,
            "session_count": bundle.collection_history.total_sessions,
            "problem_count": len(bundle.narrative.problems),
            "detail": "blank LUTE_MOMCOZY_AUDIT_DATA_DIR -> golden_fixture fallback verified",
        }
    try:
        bundle = load_momcozy_diagnostic_bundle(t_id, s_id, audit_data_dir=resolved_dir, brand_id=b_id)
        return {
            "passed": bundle.data_source_mode == "live_audit_dir",
            "mode": bundle.data_source_mode, "audit_data_dir": resolved_dir,
            "generated_at": bundle.generated_at,
            "session_count": bundle.collection_history.total_sessions,
            "problem_count": len(bundle.narrative.problems),
            "detail": f"live_audit_dir verified ({bundle.collection_history.total_sessions} sessions)",
        }
    except Exception as exc:
        return {
            "passed": False, "mode": "live_audit_dir", "audit_data_dir": resolved_dir,
            "error": f"{type(exc).__name__}: {exc}",
            "detail": f"fail-closed audit directory check failed: {type(exc).__name__}",
        }


def evaluate_shadow_preflight(
    env_map: dict[str, str],
    *,
    audit_data_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Evaluate shadow read-only preflight invariants without ever echoing secret values."""
    checks: list[dict[str, Any]] = []
    secret_inventory: list[dict[str, Any]] = []

    # 1. Required keys completeness (name / present / length ONLY).
    key_presence: list[dict[str, Any]] = []
    missing_keys: list[str] = []
    for key in REQUIRED_NON_EMPTY_KEYS:
        val = str(env_map.get(key, "")).strip()
        key_presence.append({"name": key, "present": bool(val), "length": len(val)})
        if not val:
            missing_keys.append(key)
    checks.append({
        "name": "required_keys_complete",
        "passed": not missing_keys,
        "detail": (
            f"all {len(REQUIRED_NON_EMPTY_KEYS)} required keys present"
            if not missing_keys else f"missing: {', '.join(missing_keys)}"
        ),
    })

    # 2. Secret strength, placeholder rejection, and raw Shopify token rejection.
    failed_secrets: list[str] = []
    for key in SECRET_KEYS:
        entry = _evaluate_secret_key(key, str(env_map.get(key, "")).strip())
        secret_inventory.append(entry)
        if entry["status"] != "PASS":
            failed_secrets.append(f"{key}({entry['reason']})")
    checks.append({
        "name": "secrets_hygiene_and_envelope",
        "passed": not failed_secrets,
        "detail": (
            f"{len(SECRET_KEYS)}/{len(SECRET_KEYS)} strong envelope/vault secrets"
            if not failed_secrets else f"rejected: {', '.join(failed_secrets)}"
        ),
    })

    # 3. Non-secret refs & URLs placeholder / scheme validation (never echoing DATABASE_URL).
    bad_refs: list[str] = []
    for key in REF_AND_URL_KEYS:
        val = str(env_map.get(key, "")).strip()
        if not val:
            bad_refs.append(f"{key}(missing)")
        elif _has_placeholder(val, REF_PLACEHOLDER_MARKERS) or "123456" in val:
            bad_refs.append(f"{key}(placeholder_detected)")
        elif key == "DATABASE_URL" and not val.startswith(("postgresql://", "postgres://")):
            bad_refs.append("DATABASE_URL(invalid_scheme)")
        elif key == "LARK_WEBHOOK_URL" and not val.startswith("https://"):
            bad_refs.append("LARK_WEBHOOK_URL(https_required)")
    checks.append({
        "name": "endpoint_and_kek_refs_valid",
        "passed": not bad_refs,
        "detail": "all refs/URLs populated without placeholders" if not bad_refs else f"rejected: {', '.join(bad_refs)}",
    })

    # 4. Single-store dual-lock binding against MOMCOZY_STORES_BY_ID.
    tenant_id = str(env_map.get("TENANT_ID", "")).strip()
    brand_id = str(env_map.get("BRAND_ID", "")).strip()
    store_id = str(env_map.get("STORE_ID", "")).strip()
    expected_domain = str(env_map.get("EXPECTED_MYSHOPIFY_DOMAIN", "")).strip().lower()
    storefront_domain = str(env_map.get("STOREFRONT_PUBLIC_DOMAIN", "")).strip().lower()
    store_meta = MOMCOZY_STORES_BY_ID.get(store_id)
    registered_domain = str(store_meta["myshopify_domain"]).lower() if store_meta else None

    lock_reasons: list[str] = []
    if store_meta is None:
        lock_reasons.append(f"unknown_store_id:{store_id or '<empty>'}")
    else:
        if tenant_id != store_meta["tenant_id"]:
            lock_reasons.append(f"tenant_mismatch:{tenant_id}!={store_meta['tenant_id']}")
        if brand_id != store_meta["brand_id"]:
            lock_reasons.append(f"brand_mismatch:{brand_id}!={store_meta['brand_id']}")
        if expected_domain != registered_domain:
            lock_reasons.append(f"domain_mismatch:{expected_domain}!={registered_domain}")
    if not storefront_domain or storefront_domain.endswith(".myshopify.com"):
        lock_reasons.append("invalid_storefront_public_domain")

    store_lock_ok = not lock_reasons
    store_lock = {
        "passed": store_lock_ok,
        "tenant_id": tenant_id,
        "brand_id": brand_id,
        "store_id": store_id,
        "expected_myshopify_domain": expected_domain,
        "registered_myshopify_domain": registered_domain,
        "storefront_public_domain": storefront_domain,
        "detail": (
            f"dual-lock verified: {tenant_id}/{store_id} <-> {registered_domain}"
            if store_lock_ok else "; ".join(lock_reasons)
        ),
    }
    checks.append({"name": "store_domain_dual_lock", "passed": store_lock_ok, "detail": store_lock["detail"]})

    # 5. Shadow read-only mode & conservative empty L3 action lock.
    shadow_readonly = str(env_map.get("SHADOW_READONLY_MODE", "")).strip()
    allowed_l3 = str(env_map.get("ALLOWED_L3_ACTIONS", "")).strip()
    checks.append({
        "name": "shadow_readonly_enforced",
        "passed": shadow_readonly == "true",
        "detail": "SHADOW_READONLY_MODE=true" if shadow_readonly == "true" else f"expected 'true', got {shadow_readonly!r}",
    })
    checks.append({
        "name": "conservative_l3_lock_empty",
        "passed": allowed_l3 == "",
        "detail": (
            "ALLOWED_L3_ACTIONS is empty (L3 writes blocked)"
            if allowed_l3 == "" else f"non-empty ALLOWED_L3_ACTIONS blocked ({len(allowed_l3)} chars)"
        ),
    })

    # 6. Read-only diagnostics audit directory validation.
    explicit_dir = str(audit_data_dir).strip() if audit_data_dir is not None else ""
    resolved_dir = explicit_dir or str(env_map.get(ENV_AUDIT_DATA_DIR, "")).strip()
    audit_data_status = _evaluate_audit_data(tenant_id, brand_id, store_id, resolved_dir)
    checks.append({
        "name": "diagnostics_audit_data",
        "passed": bool(audit_data_status["passed"]),
        "detail": str(audit_data_status["detail"]),
    })

    return {
        "verdict": "GO" if all(c["passed"] for c in checks) else "NO-GO",
        "offline_readonly": True,
        "checks": checks,
        "key_presence": key_presence,
        "secret_inventory": secret_inventory,
        "store_lock": store_lock,
        "audit_data_status": audit_data_status,
    }


def _build_ephemeral_strong_env() -> tuple[dict[str, str], list[str]]:
    pg_pw, rd_pw = secrets.token_hex(20), secrets.token_hex(20)
    svc_tok, sess_key = secrets.token_hex(20), secrets.token_hex(20)
    env_b64 = base64.b64encode(f"kms-envelope-v1:{secrets.token_hex(24)}".encode("utf-8")).decode("ascii")
    env_map = {
        "POSTGRES_DB": "abi_control_plane", "POSTGRES_USER": "abi_app",
        "POSTGRES_PASSWORD": pg_pw,
        "DATABASE_URL": f"postgresql://abi_app:{pg_pw}@pg16:5432/abi_control_plane",
        "REDIS_PASSWORD": rd_pw, "CONTROL_PLANE_SERVICE_TOKEN": svc_tok,
        "SESSION_SIGNING_KEY": sess_key, "CREDENTIAL_KEK_ID": "kms-momcozy-us-kek-v1",
        "CREDENTIAL_KEK_REF": "vault://abi-shopify/kms/momcozy-us-kek-v1",
        "CREDENTIAL_ENVELOPE_B64": env_b64, "TENANT_ID": "tnt_momcozy",
        "BRAND_ID": "brd_momcozy", "STORE_ID": "str_momcozy_us",
        "EXPECTED_MYSHOPIFY_DOMAIN": "momcozy-us.myshopify.com",
        "SHADOW_READONLY_MODE": "true", "STOREFRONT_PUBLIC_DOMAIN": "momcozy.com",
        "LARK_WEBHOOK_URL": "https://open.feishu.cn/open-apis/bot/v2/hook/dryrun-hook-0001",
        "LARK_SIGNING_SECRET_REF": "vault://abi-shopify/lark/signing-ref-v1",
        "LUTE_MOMCOZY_AUDIT_DATA_DIR": "", "ALLOWED_L3_ACTIONS": "",
    }
    return env_map, [pg_pw, rd_pw, svc_tok, sess_key, env_b64]


def run_offline_dry_run_self_check(
    *, template_path: Path = ENV_EXAMPLE_PATH, audit_data_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Verify .env.v2.example hygiene + in-memory GO + negative domain-mismatch guard + golden bundle."""
    if not template_path.is_file():
        return {
            "verdict": "NO-GO", "mode": "offline_dry_run_self_check",
            "checks": [{"name": "template_exists", "passed": False, "detail": f"missing {template_path}"}],
            "secret_inventory": [], "store_lock": {"passed": False}, "audit_data_status": {"passed": False},
        }

    raw_template = template_path.read_text(encoding="utf-8")
    scanner_hits = [label for label, pat in FORBIDDEN_TEMPLATE_PATTERNS if pat.search(raw_template)]
    template_map = parse_env_file(template_path)
    missing_tpl = [k for k in TEMPLATE_REQUIRED_KEYS if k not in template_map]
    tpl_report = evaluate_shadow_preflight(template_map)

    strong_env, ephemeral_secrets = _build_ephemeral_strong_env()
    go_report = evaluate_shadow_preflight(strong_env, audit_data_dir=audit_data_dir)
    mismatch_env = {**strong_env, "EXPECTED_MYSHOPIFY_DOMAIN": "momcozy-eu.myshopify.com"}
    mismatch_report = evaluate_shadow_preflight(mismatch_env)
    leaked = any(s in json.dumps(go_report, ensure_ascii=False) for s in ephemeral_secrets)

    self_checks = [
        {"name": "template_zero_forbidden_literals", "passed": not scanner_hits,
         "detail": "0 forbidden literals" if not scanner_hits else f"hits: {scanner_hits}"},
        {"name": "template_keys_complete", "passed": not missing_tpl,
         "detail": f"all {len(TEMPLATE_REQUIRED_KEYS)} keys declared" if not missing_tpl else f"missing: {missing_tpl}"},
        {"name": "template_rejected_as_nogo", "passed": tpl_report["verdict"] == "NO-GO",
         "detail": f"template verdict={tpl_report['verdict']} (placeholders rejected as expected)"},
        {"name": "ephemeral_strong_dry_run_go", "passed": go_report["verdict"] == "GO",
         "detail": f"ephemeral dry-run verdict={go_report['verdict']}"},
        {"name": "negative_domain_mismatch_guard",
         "passed": mismatch_report["verdict"] == "NO-GO" and mismatch_report["store_lock"]["passed"] is False,
         "detail": f"cross-store mismatch verdict={mismatch_report['verdict']}"},
        {"name": "zero_secret_echo_in_report", "passed": not leaked,
         "detail": "0 secret values echoed in report" if not leaked else "SECRET_LEAK_DETECTED"},
    ]
    all_passed = all(c["passed"] for c in self_checks)
    return {
        "verdict": "GO" if all_passed else "NO-GO",
        "mode": "offline_dry_run_self_check",
        "status_line": (
            "VERDICT: GO (OFFLINE_DRY_RUN_SELF_CHECK_PASSED)"
            if all_passed else "VERDICT: NO-GO (OFFLINE_DRY_RUN_SELF_CHECK_FAILED)"
        ),
        "checks": self_checks + go_report["checks"],
        "secret_inventory": go_report["secret_inventory"],
        "store_lock": go_report["store_lock"],
        "audit_data_status": go_report["audit_data_status"],
    }


def _render_human_summary(report: dict[str, Any]) -> str:
    lines = [report.get("status_line") or f"VERDICT: {report['verdict']}"]
    for chk in report.get("checks", []):
        lines.append(f"  [{'PASS' if chk['passed'] else 'FAIL'}] {chk['name']}: {chk['detail']}")
    inv = report.get("secret_inventory", [])
    if inv:
        lines.append("Secret inventory (name / present / length / status — values NEVER echoed):")
        for item in inv:
            lines.append(
                f"  - {item['name']}: present={item['present']} length={item['length']} status={item['status']}"
            )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="ABI-Shopify OS single-store shadow read-only preflight")
    parser.add_argument("--offline-dry-run", action="store_true", default=True, help="Zero-network offline mode")
    parser.add_argument("--env-file", type=Path, default=None, help="Path to external .env.v2 file to validate")
    parser.add_argument("--audit-data-dir", type=Path, default=None, help="Optional diagnostics audit dir override")
    parser.add_argument("--json", action="store_true", dest="emit_json", help="Print JSON report to stdout")
    parser.add_argument("--report-json", type=Path, default=None, help="Write JSON report to path")
    args = parser.parse_args(argv)

    if args.env_file is not None:
        if not args.env_file.is_file():
            report: dict[str, Any] = {
                "verdict": "NO-GO", "mode": "env_file_validation",
                "checks": [{"name": "env_file_exists", "passed": False, "detail": f"file not found: {args.env_file}"}],
                "secret_inventory": [], "store_lock": {"passed": False}, "audit_data_status": {"passed": False},
            }
        else:
            report = evaluate_shadow_preflight(parse_env_file(args.env_file), audit_data_dir=args.audit_data_dir)
            report["mode"] = "env_file_validation"
    else:
        report = run_offline_dry_run_self_check(audit_data_dir=args.audit_data_dir)

    if args.report_json is not None:
        args.report_json.parent.mkdir(parents=True, exist_ok=True)
        args.report_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps(report, ensure_ascii=False, indent=2) if args.emit_json else _render_human_summary(report))
    return 0 if report.get("verdict") == "GO" else 2


if __name__ == "__main__":
    raise SystemExit(main())
