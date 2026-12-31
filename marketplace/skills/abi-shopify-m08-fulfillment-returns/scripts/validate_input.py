#!/usr/bin/env python3
"""Offline stdlib-only input contract validator for ABI-Shopify module `m08`."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

MODULE_ID = 'm08'
REQUIRED_CONTEXT_FIELDS = ("tenant_id", "store_id", "brand_id")
ENVELOPE_FIELDS = frozenset({"tenant_id", "store_id", "brand_id", "tool_name"})
FORBIDDEN_TOOLS = frozenset(["bulk_delete_variants", "create_refund", "delete_product", "modify_payment_gateway", "publish_product", "publish_theme", "update_ledger", "write_orders"])
_PREFIXES = ("tnt_", "tenant_", "tenant-", "str_", "store_", "store-", "brd_", "brand_", "brand-")
_GENERIC_TOKENS = frozenset({
    "us", "uk", "eu", "de", "fr", "ca", "jp", "au", "cn", "intl", "global",
    "demo", "neutral", "brand", "store", "shop", "official", "main", "primary",
    "prod", "staging", "dev", "sandbox", "test", "v1", "v2",
})
_MACOS_ALIASES = {"/tmp": "private/tmp", "/var": "private/var", "/etc": "private/etc"}
_CLAIM_PATTERNS = (
    re.compile(r"治愈|根治|包治|药效|临床治愈|医学证明|治疗疾病|全球第一|100%防|100%安全|绝对无副作用"),
    re.compile(
        r"\b(?:cures?|miracle\s+cure|guaranteed\s+cure|medical[- ]grade\s+cure|"
        r"clinically\s+proven\s+to\s+cure|treats?\s+(?:disease|cancer|illness|infection)|"
        r"100%\s*(?:safe|effective|guaranteed|leak[- ]?proof)|no\.\s*1\s+in\s+the\s+world)\b",
        re.IGNORECASE,
    ),
)
_SECRET_PATTERNS = (
    re.compile(r"\." + "pem\\b", re.IGNORECASE),
    re.compile("shp" + "at_", re.IGNORECASE),
    re.compile("shp" + "ss_", re.IGNORECASE),
    re.compile("PRIVATE" + r"\s+" + "KEY", re.IGNORECASE),
    re.compile(r"(?<![A-Za-z0-9])" + "sk" + r"-[A-Za-z0-9_-]{8,}"),
    re.compile("Bear" + r"er\s+[A-Za-z0-9._-]{12,}"),
)
_WILDCARD_KEYS = frozenset({"field_path", "field_name", "scope", "target_field", "exception_scope", "fields", "field_paths", "allowed_fields"})
_CLAIM_SKIP_KEYS = frozenset({"tenant_id", "store_id", "brand_id", "sku", "trace_id", "case_id", "rule_id", "kb_node", "module_id", "tool_name"})


def _emit(payload: dict[str, Any], rc: int) -> int:
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return rc

def _reject(code: str, errors: list[str], tool_name: str | None = None) -> int:
    return _emit({"error_code": code, "errors": errors, "module_id": MODULE_ID, "ok": False, "status": "REJECT", "tool_name": tool_name}, 2)

def _has_symlink_component(path: Path) -> bool:
    raw = Path(os.path.abspath(str(path))) if not path.is_absolute() else path
    if not raw.parts:
        return False
    cur = Path(raw.parts[0])
    for part in raw.parts[1:]:
        cur = cur / part
        if cur.is_symlink() and _MACOS_ALIASES.get(str(cur)) != os.readlink(str(cur)):
            return True
    return False

def _core_tokens(raw_id: str) -> set[str]:
    text = raw_id.strip().lower()
    for pref in _PREFIXES:
        if text.startswith(pref):
            text = text[len(pref):]
            break
    tokens = [tok for tok in re.split(r"[^a-z0-9]+", text) if tok]
    return {tok for tok in tokens if tok not in _GENERIC_TOKENS} or set(tokens)

def _compatible(a: set[str], b: set[str]) -> bool:
    return (not a or not b or bool(a & b) or any(len(x) >= 3 and len(y) >= 3 and (x.startswith(y) or y.startswith(x)) for x in a for y in b))

def _check_affiliation(payload: dict[str, Any]) -> list[str]:
    t, s, b = _core_tokens(str(payload["tenant_id"])), _core_tokens(str(payload["store_id"])), _core_tokens(str(payload["brand_id"]))
    pairs = (("tenant_id", "store_id", t, s), ("tenant_id", "brand_id", t, b), ("store_id", "brand_id", s, b))
    return [f"{k1} ({payload[k1]!r}) vs {k2} ({payload[k2]!r}) mismatch" for k1, k2, x, y in pairs if not _compatible(x, y)]

def _resolve_ref(schema: dict[str, Any], root: dict[str, Any]) -> dict[str, Any]:
    ref = schema.get("$ref")
    if not isinstance(ref, str) or not ref.startswith("#/"):
        return schema
    target: Any = root
    for part in ref[2:].split("/"):
        target = target.get(part) if isinstance(target, dict) else None
    return {**target, **{k: v for k, v in schema.items() if k != "$ref"}} if isinstance(target, dict) else schema

def _collect_missing(value: Any, schema: dict[str, Any], root: dict[str, Any], path: str = "$") -> list[str]:
    schema = _resolve_ref(schema, root)
    if not isinstance(value, dict):
        return []
    errs, props = [], schema.get("properties") or {}
    for key in schema.get("required") or []:
        if key not in value or value[key] is None:
            errs.append(f"{path}.{key} is required")
            continue
        sub, sub_s = value[key], (_resolve_ref(props[key], root) if isinstance(props.get(key), dict) else {})
        if isinstance(sub, str) and not sub.strip() and (sub_s.get("minLength", 0) >= 1 or key in REQUIRED_CONTEXT_FIELDS):
            errs.append(f"{path}.{key} must not be blank")
        elif isinstance(sub, list) and not sub and sub_s.get("minItems", 0) >= 1:
            errs.append(f"{path}.{key} must not be empty")
        elif isinstance(sub, dict) and sub_s:
            errs.extend(_collect_missing(sub, sub_s, root, f"{path}.{key}"))
    return errs

def _check_type(val: Any, expected: str) -> bool:
    return {"object": isinstance(val, dict), "array": isinstance(val, list), "string": isinstance(val, str), "integer": isinstance(val, int) and not isinstance(val, bool), "number": isinstance(val, (int, float)) and not isinstance(val, bool), "boolean": isinstance(val, bool), "null": val is None}.get(expected, True)

def _validate_schema(val: Any, schema: dict[str, Any], root: dict[str, Any], path: str = "$", *, is_top: bool = False) -> list[str]:
    schema = _resolve_ref(schema, root)
    errs: list[str] = []
    if "anyOf" in schema:
        return [] if any(not _validate_schema(val, b, root, path) for b in schema["anyOf"] if isinstance(b, dict)) else [f"{path} failed anyOf"]
    if "oneOf" in schema:
        hits = sum(1 for b in schema["oneOf"] if isinstance(b, dict) and not _validate_schema(val, b, root, path))
        return [] if hits == 1 else [f"{path} must match one oneOf branch (matched={hits})"]
    if "const" in schema and val != schema["const"]:
        errs.append(f"{path} must equal {schema['const']!r}")
    if "enum" in schema and val not in schema["enum"]:
        errs.append(f"{path} value {val!r} not in enum")
    if isinstance(schema.get("type"), str) and not _check_type(val, schema["type"]):
        return [f"{path} expected {schema['type']}, got {type(val).__name__}"]
    if isinstance(val, str):
        if "minLength" in schema and len(val.strip()) < int(schema["minLength"]): errs.append(f"{path} below minLength")
        if "maxLength" in schema and len(val) > int(schema["maxLength"]): errs.append(f"{path} above maxLength")
        if "pattern" in schema and re.search(str(schema["pattern"]), val) is None: errs.append(f"{path} failed pattern")
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        for kw, bad in (("minimum", val < schema.get("minimum", val)), ("exclusiveMinimum", val <= schema.get("exclusiveMinimum", val - 1)), ("maximum", val > schema.get("maximum", val)), ("exclusiveMaximum", val >= schema.get("exclusiveMaximum", val + 1))):
            if kw in schema and bad: errs.append(f"{path} violated {kw}")
    if isinstance(val, list):
        if "minItems" in schema and len(val) < int(schema["minItems"]): errs.append(f"{path} below minItems")
        if "maxItems" in schema and len(val) > int(schema["maxItems"]): errs.append(f"{path} above maxItems")
        for idx, sub_s in enumerate(schema.get("prefixItems") or []):
            if idx < len(val) and isinstance(sub_s, dict): errs.extend(_validate_schema(val[idx], sub_s, root, f"{path}[{idx}]"))
        if isinstance(schema.get("items"), dict):
            for idx, item in enumerate(val): errs.extend(_validate_schema(item, schema["items"], root, f"{path}[{idx}]"))
    if isinstance(val, dict):
        props, addl = schema.get("properties") or {}, schema.get("additionalProperties", True)
        errs.extend(f"{path}.{rk} is required" for rk in (schema.get("required") or []) if rk not in val)
        for k, v in val.items():
            if k in props and isinstance(props[k], dict): errs.extend(_validate_schema(v, props[k], root, f"{path}.{k}"))
            elif addl is False and not (is_top and k in ENVELOPE_FIELDS): errs.append(f"{path}.{k} not allowed")
            elif isinstance(addl, dict): errs.extend(_validate_schema(v, addl, root, f"{path}.{k}"))
    return errs

def _check_redlines(payload: dict[str, Any], tool_name: str | None) -> tuple[str | None, list[str]]:
    errs: list[str] = []
    def _walk(obj: Any, key: str = "", path: str = "$") -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                kl, child = str(k).lower(), f"{path}.{k}"
                if kl in ("mode", "execution_mode", "write_mode") and isinstance(v, str) and v.strip().upper() == "DIRECT_WRITE":
                    errs.append(f"{child} forbids DIRECT_WRITE")
                if kl in ("tool_name", "target_tool", "mutation", "operation") and isinstance(v, str) and v.strip() in FORBIDDEN_TOOLS:
                    errs.append(f"{child} forbids tool {v!r}")
                if kl in ("status", "product_status", "publish_status") and isinstance(v, str) and v.strip().upper() in ("ACTIVE", "PUBLISHED"):
                    if MODULE_ID in ("m03", "m04") or (tool_name and "draft" in tool_name) or "overrides" in path:
                        errs.append(f"{child} forbids non-DRAFT status {v!r}")
                if kl in _WILDCARD_KEYS and ((isinstance(v, str) and "*" in v) or (isinstance(v, list) and any(isinstance(x, str) and "*" in x for x in v))):
                    errs.append(f"{child} forbids wildcard exception")
                _walk(v, kl, child)
        elif isinstance(obj, list):
            for idx, item in enumerate(obj): _walk(item, key, f"{path}[{idx}]")
        elif isinstance(obj, str):
            if any(p.search(obj) for p in _SECRET_PATTERNS): errs.append(f"{path} contains forbidden secret pattern")
            if key not in _CLAIM_SKIP_KEYS:
                for pat in _CLAIM_PATTERNS:
                    m = pat.search(obj)
                    if m: errs.append(f"{path} contains forbidden claim {m.group(0)!r}"); break
    _walk(payload)
    autonomy, grades = str(payload.get("autonomy_level", "")).strip().upper(), payload.get("evidence_grades")
    if autonomy == "L3" and isinstance(grades, list) and grades and {str(g).strip().upper() for g in grades} == {"M"}:
        return "PURE_M_FORBIDDEN_FOR_L3", ["L3 action forbids pure M-grade evidence"]
    return ("COMPLIANCE_REDLINE_VIOLATION", errs) if errs else (None, [])

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"Validate JSON input for module {MODULE_ID}")
    parser.add_argument("--input", required=True); parser.add_argument("--tool", default=None); parser.add_argument("--contract", default=None)
    args = parser.parse_args(argv)
    if args.contract is not None:
        contract_path = Path(args.contract)
        if _has_symlink_component(contract_path): return _reject("CONTRACT_SYMLINK_REJECTED", [f"Symlink contract rejected: {args.contract}"], args.tool)
    else:
        refs_dir = Path(__file__).resolve().parent.parent / "references"
        contract_path = refs_dir / "contract.json"
        if refs_dir.is_symlink() or contract_path.is_symlink(): return _reject("CONTRACT_SYMLINK_REJECTED", ["references/contract.json must not be a symlink"], args.tool)
    if not contract_path.is_file(): return _reject("CONTRACT_NOT_FOUND", [f"Contract file missing: {contract_path}"], args.tool)
    try: contract = json.loads(contract_path.read_text(encoding="utf-8"))
    except Exception as exc: return _reject("CONTRACT_INVALID_JSON", [f"Failed to parse contract: {exc}"], args.tool)
    input_path = Path(args.input)
    if not input_path.is_file(): return _reject("INVALID_JSON_OBJECT", [f"Input file not found: {args.input}"], args.tool)
    try: payload = json.loads(input_path.read_text(encoding="utf-8"))
    except Exception as exc: return _reject("INVALID_JSON_OBJECT", [f"Invalid JSON input: {exc}"], args.tool)
    if not isinstance(payload, dict): return _reject("INVALID_JSON_OBJECT", ["Input JSON root must be an object"], args.tool)
    tool_name = args.tool or (payload.get("tool_name") if isinstance(payload.get("tool_name"), str) else None)
    if tool_name and tool_name in FORBIDDEN_TOOLS: return _reject("COMPLIANCE_REDLINE_VIOLATION", [f"Tool {tool_name!r} is forbidden"], tool_name)
    target_schema = contract.get("input_schema") or {}
    if tool_name:
        tool_map = {t["tool_name"]: t for t in contract.get("mcp_tools") or [] if isinstance(t, dict) and "tool_name" in t}
        if tool_name not in tool_map: return _reject("UNKNOWN_TOOL", [f"Tool {tool_name!r} not in module {MODULE_ID}"], tool_name)
        target_schema = tool_map[tool_name].get("input_schema") or target_schema
    missing = [f"$.{f} is required and non-blank" for f in REQUIRED_CONTEXT_FIELDS if not isinstance(payload.get(f), str) or not payload[f].strip()]
    missing.extend(_collect_missing(payload, target_schema, target_schema))
    if missing: return _reject("HOLD_MISSING_REQUIRED_INPUT", sorted(set(missing)), tool_name)
    aff_errs = _check_affiliation(payload)
    if aff_errs: return _reject("CONTEXT_ISOLATION_VIOLATION", aff_errs, tool_name)
    red_code, red_errs = _check_redlines(payload, tool_name)
    if red_code is not None: return _reject(red_code, red_errs, tool_name)
    schema_errs = _validate_schema(payload, target_schema, target_schema, is_top=True)
    if schema_errs: return _reject("SCHEMA_VALIDATION_ERROR", schema_errs, tool_name)
    return _emit({"brand_id": payload["brand_id"], "module_id": MODULE_ID, "ok": True, "status": "PASS", "store_id": payload["store_id"], "tenant_id": payload["tenant_id"], "tool_name": tool_name}, 0)

if __name__ == "__main__":
    raise SystemExit(main())
