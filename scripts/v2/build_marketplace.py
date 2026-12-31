#!/usr/bin/env python3
"""Deterministic generator and verifier for root `marketplace/` (14 brand-neutral Skills)."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import stat
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
MARKETPLACE_ROOT = REPO_ROOT / "marketplace"
MAX_SKILL_TOKENS = 4500
SCHEMA_VERSION = "2.0.0"

for _rel in (
    "", "packages/control-plane", "packages/operators", "packages/sandbox",
    "packages/orchestrator", "packages/connectors", "packages/modules",
):
    _cand = str((REPO_ROOT / _rel).resolve()) if _rel else str(REPO_ROOT)
    if _cand not in sys.path:
        sys.path.insert(0, _cand)

_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\u3000-\u303f\uff00-\uffef]")

_BRAND_HARDCODE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("momcozy", re.compile("mom" + "cozy", re.IGNORECASE)),
    ("nordicair", re.compile("nordic" + "air", re.IGNORECASE)),
    ("s12-pro", re.compile(r"S12\s*Pro", re.IGNORECASE)),
    ("airpure", re.compile("air" + "pure", re.IGNORECASE)),
    ("elvie", re.compile(r"\bel" + r"vie\b", re.IGNORECASE)),
    ("willow", re.compile(r"\bwil" + r"low\b", re.IGNORECASE)),
    ("upper-m9-m10", re.compile(r"\bM(?:9|10)\b")),
    ("pump-zh", re.compile("吸" + "奶器")),
    ("valve-zh", re.compile("鸭" + "嘴阀")),
    ("maternal-zh", re.compile("母" + "婴")),
    ("nursing-zh", re.compile("哺" + "乳")),
)

_SECRET_LITERAL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("key-ext-ref", re.compile(r"\." + "pem\\b", re.IGNORECASE)),
    ("shpat-prefix", re.compile("shp" + "at_", re.IGNORECASE)),
    ("shpss-prefix", re.compile("shp" + "ss_", re.IGNORECASE)),
    ("private-key-marker", re.compile("PRIVATE" + r"\s+" + "KEY", re.IGNORECASE)),
    ("sk-prefix", re.compile(r"(?<![A-Za-z0-9])" + "sk" + r"-[A-Za-z0-9_-]{6,}")),
    ("bearer-prefix", re.compile("Bear" + r"er\s+")),
)


def estimate_tokens(text: str) -> int:
    """Conservative bilingual token estimator: ceil(cjk * 1.6 + other / 3.5)."""
    cjk_count = len(_CJK_RE.findall(text))
    return math.ceil(cjk_count * 1.6 + (len(text) - cjk_count) / 3.5)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _dump_json(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def _autonomy_str(val: Any) -> str:
    return str(getattr(val, "value", val))


def _skill_name(spec: Any) -> str:
    return f"abi-shopify-{spec.module_id}-{spec.slug}"


def _scan_text_violations(rel_path: str, text: str) -> list[str]:
    out: list[str] = []
    for label, pat in _BRAND_HARDCODE_PATTERNS:
        m = pat.search(text)
        if m:
            out.append(f"{rel_path}:brand[{label}:{m.group(0)!r}]")
    for label, pat in _SECRET_LITERAL_PATTERNS:
        m = pat.search(text)
        if m:
            out.append(f"{rel_path}:secret[{label}:{m.group(0)!r}]")
    return out


def _render_skill_md(spec: Any) -> str:
    sname = _skill_name(spec)
    autonomy = _autonomy_str(spec.autonomy_default)
    tools = list(spec.mcp_tools)
    read_names = "、".join(f"`{t.tool_name}`" for t in tools if t.mode == "READ") or "无"
    prop_list = [f"`{t.tool_name}`" for t in tools if t.mode == "PROPOSE"]
    prop_names = "、".join(prop_list) if prop_list else "本模块仅提供只读分析工具，不发起写提案"
    red = spec.compliance_redlines
    desc_yaml = json.dumps(
        f"ABI-Shopify OS v2 {spec.module_id} ({spec.kb_node}) — {spec.name_zh} / {spec.name_en}",
        ensure_ascii=False,
    )
    tools_yaml = "\n".join(f"  - {t.tool_name}" for t in tools)
    caps = "、".join(f"`{c}`" for c in spec.bound_capabilities)
    routines = "、".join(f"`{r}`" for r in spec.routine_ids) if spec.routine_ids else "按需调用（无固定周期 Routine）"
    tool_lines = "\n".join(f"- `{t.tool_name}`（`{t.mode}`）：{t.summary_zh}" for t in tools)
    hold_lines = "\n".join(f"- {item}" for item in red.hold_conditions)
    priv_lines = "\n".join(f"- {item}" for item in red.privilege_boundaries)
    loc_lines = "\n".join(f"- {item}" for item in red.native_locale_requirements)
    first_tool = tools[0].tool_name if tools else ""

    return (
        f"---\nname: {sname}\ndescription: {desc_yaml}\nversion: \"{SCHEMA_VERSION}\"\n"
        f"module_id: {spec.module_id}\nkb_node: {spec.kb_node}\nautonomy_default: {autonomy}\n"
        f"required_context:\n  - tenant_id\n  - store_id\n  - brand_id\nmcp_tools:\n{tools_yaml}\n---\n\n"
        f"# {sname} — {spec.name_zh}（{spec.name_en}）\n\n"
        f"## 1. 适用触发场景\n\n"
        f"- **节点定位**：`{spec.module_id}` 对应知识库节点 `{spec.kb_node}`，默认自治等级 `{autonomy}`。\n"
        f"- **业务职责**：{spec.summary}\n"
        f"- **绑定能力**：{caps}。\n"
        f"- **关联例行巡检**：{routines}。\n"
        f"- **受控工具清单**：\n{tool_lines}\n\n"
        f"## 2. 必填上下文与缺数据先 HOLD 禁编造铁律\n\n"
        f"- 每次调用必须同时提供非空 `tenant_id`、`store_id`、`brand_id`，且三者属于同一租户/品牌归属；跨品牌混用立即阻断（`CONTEXT_ISOLATION_VIOLATION`）。\n"
        f"- 缺少必填入参、上下文为空或证据缺失时必须先 `HOLD`（`HOLD_MISSING_REQUIRED_INPUT`），严禁编造价格、毛利、SKU、库存或合规结论。\n"
        f"{hold_lines}\n\n"
        f"## 3. 标准受控工作流\n\n"
        f"1. **离线入参预检**：先执行 `python3 scripts/validate_input.py --input payload.json --tool {first_tool}`，返回 `status=PASS` 后方可调用 MCP。\n"
        f"2. **只读取证（READ）**：调用 {read_names} 获取确定性诊断、账本指标或合规基线。\n"
        f"3. **受控提案（PROPOSE）**：{prop_names}；所有写操作仅生成 4 门禁审批提案并进入人工复核与 WAL 可回滚链路，严禁 `DIRECT_WRITE`。\n\n"
        f"## 4. R > E > M 证据分级与合规红线\n\n"
        f"- 严格遵循 `R > E > M` 证据优先级：`R`（运行态/账本/实时巡检）> `E`（规则库/契约/Pack 配置）> `M`（模型推断）；严禁仅凭 `M` 触发高风险或 `L3` 写提案。\n"
        f"- 凭据与 PEM 私钥文件一律存于仓外隔离目录，严禁写入入参、提示词或日志。\n"
        f"{priv_lines}\n\n"
        f"## 5. 母语原生表达规范\n\n"
        f"- 面向目标市场输出品牌中性、地道母语表达，避免直译腔与内部工程术语，货币、度量单位与法规口径随站点 Pack 动态绑定。\n"
        f"- 严禁输出未经核验的医疗/治愈承诺、绝对化第一宣称或绕过草稿审批的发布指令。\n"
        f"{loc_lines}\n\n"
        f"## 6. 自检清单\n\n"
        f"- 核对 `references/contract.json` 中的 `input_schema`、`output_schema` 与每个 `mcp_tools` 契约。\n"
        f"- 使用 `evals/golden_cases.json` 中的正反例校验本模块 `scripts/validate_input.py`（正例退出码 `0`，反例退出码 `2` 且 `error_code` 精确命中）。\n"
        f"- 确认运行前仅按需挂载目标模块（如 `python3 -m mcp_gateway --modules {spec.module_id}`），零高危黑名单工具暴露。\n"
    )


def _render_contract_json(spec: Any) -> str:
    return _dump_json({
        "autonomy_default": _autonomy_str(spec.autonomy_default),
        "bound_capabilities": list(spec.bound_capabilities),
        "compliance_redlines": {
            "hold_conditions": list(spec.compliance_redlines.hold_conditions),
            "native_locale_requirements": list(spec.compliance_redlines.native_locale_requirements),
            "privilege_boundaries": list(spec.compliance_redlines.privilege_boundaries),
        },
        "input_schema": spec.input_schema, "kb_node": spec.kb_node,
        "mcp_tools": [
            {
                "handler_name": t.handler_name, "input_schema": t.input_schema, "mode": t.mode,
                "module_id": t.module_id, "output_schema": t.output_schema,
                "summary_en": t.summary_en, "summary_zh": t.summary_zh, "tool_name": t.tool_name,
            }
            for t in spec.mcp_tools
        ],
        "module_id": spec.module_id, "name_en": spec.name_en, "name_zh": spec.name_zh,
        "output_schema": spec.output_schema, "required_context": ["tenant_id", "store_id", "brand_id"],
        "routine_ids": list(spec.routine_ids), "schema_version": SCHEMA_VERSION,
        "skill_name": _skill_name(spec), "slug": spec.slug, "summary": spec.summary,
    })


def _render_golden_cases_json(spec: Any) -> str:
    return _dump_json({
        "cases": [
            {
                "case_id": c.case_id, "description": c.description,
                "expected_error_code": c.expected_error_code,
                "expected_status": c.expected_status, "input": c.input, "tool_name": c.tool_name,
            }
            for c in spec.golden_eval_cases
        ],
        "module_id": spec.module_id, "schema_version": SCHEMA_VERSION, "skill_name": _skill_name(spec),
    })


def _render_validate_input_py(spec: Any, forbidden_tools: frozenset[str]) -> str:
    forbidden_sorted = json.dumps(sorted(forbidden_tools), ensure_ascii=False)
    module_id = spec.module_id
    return f'''#!/usr/bin/env python3
"""Offline stdlib-only input contract validator for ABI-Shopify module `{module_id}`."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

MODULE_ID = {module_id!r}
REQUIRED_CONTEXT_FIELDS = ("tenant_id", "store_id", "brand_id")
ENVELOPE_FIELDS = frozenset({{"tenant_id", "store_id", "brand_id", "tool_name"}})
FORBIDDEN_TOOLS = frozenset({forbidden_sorted})
_PREFIXES = ("tnt_", "tenant_", "tenant-", "str_", "store_", "store-", "brd_", "brand_", "brand-")
_GENERIC_TOKENS = frozenset({{
    "us", "uk", "eu", "de", "fr", "ca", "jp", "au", "cn", "intl", "global",
    "demo", "neutral", "brand", "store", "shop", "official", "main", "primary",
    "prod", "staging", "dev", "sandbox", "test", "v1", "v2",
}})
_MACOS_ALIASES = {{"/tmp": "private/tmp", "/var": "private/var", "/etc": "private/etc"}}
_CLAIM_PATTERNS = (
    re.compile(r"治愈|根治|包治|药效|临床治愈|医学证明|治疗疾病|全球第一|100%防|100%安全|绝对无副作用"),
    re.compile(
        r"\\b(?:cures?|miracle\\s+cure|guaranteed\\s+cure|medical[- ]grade\\s+cure|"
        r"clinically\\s+proven\\s+to\\s+cure|treats?\\s+(?:disease|cancer|illness|infection)|"
        r"100%\\s*(?:safe|effective|guaranteed|leak[- ]?proof)|no\\.\\s*1\\s+in\\s+the\\s+world)\\b",
        re.IGNORECASE,
    ),
)
_SECRET_PATTERNS = (
    re.compile(r"\\." + "pem\\\\b", re.IGNORECASE),
    re.compile("shp" + "at_", re.IGNORECASE),
    re.compile("shp" + "ss_", re.IGNORECASE),
    re.compile("PRIVATE" + r"\\s+" + "KEY", re.IGNORECASE),
    re.compile(r"(?<![A-Za-z0-9])" + "sk" + r"-[A-Za-z0-9_-]{{8,}}"),
    re.compile("Bear" + r"er\\s+[A-Za-z0-9._-]{{12,}}"),
)
_WILDCARD_KEYS = frozenset({{"field_path", "field_name", "scope", "target_field", "exception_scope", "fields", "field_paths", "allowed_fields"}})
_CLAIM_SKIP_KEYS = frozenset({{"tenant_id", "store_id", "brand_id", "sku", "trace_id", "case_id", "rule_id", "kb_node", "module_id", "tool_name"}})


def _emit(payload: dict[str, Any], rc: int) -> int:
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return rc

def _reject(code: str, errors: list[str], tool_name: str | None = None) -> int:
    return _emit({{"error_code": code, "errors": errors, "module_id": MODULE_ID, "ok": False, "status": "REJECT", "tool_name": tool_name}}, 2)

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
    return {{tok for tok in tokens if tok not in _GENERIC_TOKENS}} or set(tokens)

def _compatible(a: set[str], b: set[str]) -> bool:
    return (not a or not b or bool(a & b) or any(len(x) >= 3 and len(y) >= 3 and (x.startswith(y) or y.startswith(x)) for x in a for y in b))

def _check_affiliation(payload: dict[str, Any]) -> list[str]:
    t, s, b = _core_tokens(str(payload["tenant_id"])), _core_tokens(str(payload["store_id"])), _core_tokens(str(payload["brand_id"]))
    pairs = (("tenant_id", "store_id", t, s), ("tenant_id", "brand_id", t, b), ("store_id", "brand_id", s, b))
    return [f"{{k1}} ({{payload[k1]!r}}) vs {{k2}} ({{payload[k2]!r}}) mismatch" for k1, k2, x, y in pairs if not _compatible(x, y)]

def _resolve_ref(schema: dict[str, Any], root: dict[str, Any]) -> dict[str, Any]:
    ref = schema.get("$ref")
    if not isinstance(ref, str) or not ref.startswith("#/"):
        return schema
    target: Any = root
    for part in ref[2:].split("/"):
        target = target.get(part) if isinstance(target, dict) else None
    return {{**target, **{{k: v for k, v in schema.items() if k != "$ref"}}}} if isinstance(target, dict) else schema

def _collect_missing(value: Any, schema: dict[str, Any], root: dict[str, Any], path: str = "$") -> list[str]:
    schema = _resolve_ref(schema, root)
    if not isinstance(value, dict):
        return []
    errs, props = [], schema.get("properties") or {{}}
    for key in schema.get("required") or []:
        if key not in value or value[key] is None:
            errs.append(f"{{path}}.{{key}} is required")
            continue
        sub, sub_s = value[key], (_resolve_ref(props[key], root) if isinstance(props.get(key), dict) else {{}})
        if isinstance(sub, str) and not sub.strip() and (sub_s.get("minLength", 0) >= 1 or key in REQUIRED_CONTEXT_FIELDS):
            errs.append(f"{{path}}.{{key}} must not be blank")
        elif isinstance(sub, list) and not sub and sub_s.get("minItems", 0) >= 1:
            errs.append(f"{{path}}.{{key}} must not be empty")
        elif isinstance(sub, dict) and sub_s:
            errs.extend(_collect_missing(sub, sub_s, root, f"{{path}}.{{key}}"))
    return errs

def _check_type(val: Any, expected: str) -> bool:
    return {{"object": isinstance(val, dict), "array": isinstance(val, list), "string": isinstance(val, str), "integer": isinstance(val, int) and not isinstance(val, bool), "number": isinstance(val, (int, float)) and not isinstance(val, bool), "boolean": isinstance(val, bool), "null": val is None}}.get(expected, True)

def _validate_schema(val: Any, schema: dict[str, Any], root: dict[str, Any], path: str = "$", *, is_top: bool = False) -> list[str]:
    schema = _resolve_ref(schema, root)
    errs: list[str] = []
    if "anyOf" in schema:
        return [] if any(not _validate_schema(val, b, root, path) for b in schema["anyOf"] if isinstance(b, dict)) else [f"{{path}} failed anyOf"]
    if "oneOf" in schema:
        hits = sum(1 for b in schema["oneOf"] if isinstance(b, dict) and not _validate_schema(val, b, root, path))
        return [] if hits == 1 else [f"{{path}} must match one oneOf branch (matched={{hits}})"]
    if "const" in schema and val != schema["const"]:
        errs.append(f"{{path}} must equal {{schema['const']!r}}")
    if "enum" in schema and val not in schema["enum"]:
        errs.append(f"{{path}} value {{val!r}} not in enum")
    if isinstance(schema.get("type"), str) and not _check_type(val, schema["type"]):
        return [f"{{path}} expected {{schema['type']}}, got {{type(val).__name__}}"]
    if isinstance(val, str):
        if "minLength" in schema and len(val.strip()) < int(schema["minLength"]): errs.append(f"{{path}} below minLength")
        if "maxLength" in schema and len(val) > int(schema["maxLength"]): errs.append(f"{{path}} above maxLength")
        if "pattern" in schema and re.search(str(schema["pattern"]), val) is None: errs.append(f"{{path}} failed pattern")
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        for kw, bad in (("minimum", val < schema.get("minimum", val)), ("exclusiveMinimum", val <= schema.get("exclusiveMinimum", val - 1)), ("maximum", val > schema.get("maximum", val)), ("exclusiveMaximum", val >= schema.get("exclusiveMaximum", val + 1))):
            if kw in schema and bad: errs.append(f"{{path}} violated {{kw}}")
    if isinstance(val, list):
        if "minItems" in schema and len(val) < int(schema["minItems"]): errs.append(f"{{path}} below minItems")
        if "maxItems" in schema and len(val) > int(schema["maxItems"]): errs.append(f"{{path}} above maxItems")
        for idx, sub_s in enumerate(schema.get("prefixItems") or []):
            if idx < len(val) and isinstance(sub_s, dict): errs.extend(_validate_schema(val[idx], sub_s, root, f"{{path}}[{{idx}}]"))
        if isinstance(schema.get("items"), dict):
            for idx, item in enumerate(val): errs.extend(_validate_schema(item, schema["items"], root, f"{{path}}[{{idx}}]"))
    if isinstance(val, dict):
        props, addl = schema.get("properties") or {{}}, schema.get("additionalProperties", True)
        errs.extend(f"{{path}}.{{rk}} is required" for rk in (schema.get("required") or []) if rk not in val)
        for k, v in val.items():
            if k in props and isinstance(props[k], dict): errs.extend(_validate_schema(v, props[k], root, f"{{path}}.{{k}}"))
            elif addl is False and not (is_top and k in ENVELOPE_FIELDS): errs.append(f"{{path}}.{{k}} not allowed")
            elif isinstance(addl, dict): errs.extend(_validate_schema(v, addl, root, f"{{path}}.{{k}}"))
    return errs

def _check_redlines(payload: dict[str, Any], tool_name: str | None) -> tuple[str | None, list[str]]:
    errs: list[str] = []
    def _walk(obj: Any, key: str = "", path: str = "$") -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                kl, child = str(k).lower(), f"{{path}}.{{k}}"
                if kl in ("mode", "execution_mode", "write_mode") and isinstance(v, str) and v.strip().upper() == "DIRECT_WRITE":
                    errs.append(f"{{child}} forbids DIRECT_WRITE")
                if kl in ("tool_name", "target_tool", "mutation", "operation") and isinstance(v, str) and v.strip() in FORBIDDEN_TOOLS:
                    errs.append(f"{{child}} forbids tool {{v!r}}")
                if kl in ("status", "product_status", "publish_status") and isinstance(v, str) and v.strip().upper() in ("ACTIVE", "PUBLISHED"):
                    if MODULE_ID in ("m03", "m04") or (tool_name and "draft" in tool_name) or "overrides" in path:
                        errs.append(f"{{child}} forbids non-DRAFT status {{v!r}}")
                if kl in _WILDCARD_KEYS and ((isinstance(v, str) and "*" in v) or (isinstance(v, list) and any(isinstance(x, str) and "*" in x for x in v))):
                    errs.append(f"{{child}} forbids wildcard exception")
                _walk(v, kl, child)
        elif isinstance(obj, list):
            for idx, item in enumerate(obj): _walk(item, key, f"{{path}}[{{idx}}]")
        elif isinstance(obj, str):
            if any(p.search(obj) for p in _SECRET_PATTERNS): errs.append(f"{{path}} contains forbidden secret pattern")
            if key not in _CLAIM_SKIP_KEYS:
                for pat in _CLAIM_PATTERNS:
                    m = pat.search(obj)
                    if m: errs.append(f"{{path}} contains forbidden claim {{m.group(0)!r}}"); break
    _walk(payload)
    autonomy, grades = str(payload.get("autonomy_level", "")).strip().upper(), payload.get("evidence_grades")
    if autonomy == "L3" and isinstance(grades, list) and grades and {{str(g).strip().upper() for g in grades}} == {{"M"}}:
        return "PURE_M_FORBIDDEN_FOR_L3", ["L3 action forbids pure M-grade evidence"]
    return ("COMPLIANCE_REDLINE_VIOLATION", errs) if errs else (None, [])

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"Validate JSON input for module {{MODULE_ID}}")
    parser.add_argument("--input", required=True); parser.add_argument("--tool", default=None); parser.add_argument("--contract", default=None)
    args = parser.parse_args(argv)
    if args.contract is not None:
        contract_path = Path(args.contract)
        if _has_symlink_component(contract_path): return _reject("CONTRACT_SYMLINK_REJECTED", [f"Symlink contract rejected: {{args.contract}}"], args.tool)
    else:
        refs_dir = Path(__file__).resolve().parent.parent / "references"
        contract_path = refs_dir / "contract.json"
        if refs_dir.is_symlink() or contract_path.is_symlink(): return _reject("CONTRACT_SYMLINK_REJECTED", ["references/contract.json must not be a symlink"], args.tool)
    if not contract_path.is_file(): return _reject("CONTRACT_NOT_FOUND", [f"Contract file missing: {{contract_path}}"], args.tool)
    try: contract = json.loads(contract_path.read_text(encoding="utf-8"))
    except Exception as exc: return _reject("CONTRACT_INVALID_JSON", [f"Failed to parse contract: {{exc}}"], args.tool)
    input_path = Path(args.input)
    if not input_path.is_file(): return _reject("INVALID_JSON_OBJECT", [f"Input file not found: {{args.input}}"], args.tool)
    try: payload = json.loads(input_path.read_text(encoding="utf-8"))
    except Exception as exc: return _reject("INVALID_JSON_OBJECT", [f"Invalid JSON input: {{exc}}"], args.tool)
    if not isinstance(payload, dict): return _reject("INVALID_JSON_OBJECT", ["Input JSON root must be an object"], args.tool)
    tool_name = args.tool or (payload.get("tool_name") if isinstance(payload.get("tool_name"), str) else None)
    if tool_name and tool_name in FORBIDDEN_TOOLS: return _reject("COMPLIANCE_REDLINE_VIOLATION", [f"Tool {{tool_name!r}} is forbidden"], tool_name)
    target_schema = contract.get("input_schema") or {{}}
    if tool_name:
        tool_map = {{t["tool_name"]: t for t in contract.get("mcp_tools") or [] if isinstance(t, dict) and "tool_name" in t}}
        if tool_name not in tool_map: return _reject("UNKNOWN_TOOL", [f"Tool {{tool_name!r}} not in module {{MODULE_ID}}"], tool_name)
        target_schema = tool_map[tool_name].get("input_schema") or target_schema
    missing = [f"$.{{f}} is required and non-blank" for f in REQUIRED_CONTEXT_FIELDS if not isinstance(payload.get(f), str) or not payload[f].strip()]
    missing.extend(_collect_missing(payload, target_schema, target_schema))
    if missing: return _reject("HOLD_MISSING_REQUIRED_INPUT", sorted(set(missing)), tool_name)
    aff_errs = _check_affiliation(payload)
    if aff_errs: return _reject("CONTEXT_ISOLATION_VIOLATION", aff_errs, tool_name)
    red_code, red_errs = _check_redlines(payload, tool_name)
    if red_code is not None: return _reject(red_code, red_errs, tool_name)
    schema_errs = _validate_schema(payload, target_schema, target_schema, is_top=True)
    if schema_errs: return _reject("SCHEMA_VALIDATION_ERROR", schema_errs, tool_name)
    return _emit({{"brand_id": payload["brand_id"], "module_id": MODULE_ID, "ok": True, "status": "PASS", "store_id": payload["store_id"], "tenant_id": payload["tenant_id"], "tool_name": tool_name}}, 0)

if __name__ == "__main__":
    raise SystemExit(main())
'''


def _render_mcp_manifest_json(specs: list[Any], forbidden_tools: frozenset[str]) -> str:
    py_path = ".:packages/control-plane:packages/operators:packages/sandbox:packages/orchestrator:packages/connectors:packages/mcp-gateway:packages/modules"
    base_srv = {"args": ["-m", "mcp_gateway", "--modules", "all"], "command": "python3", "env": {"ABI_MCP_MODULES": "all", "PYTHONPATH": py_path}}
    sel_srv = {"args": ["-m", "mcp_gateway", "--modules", "m03,m05"], "command": "python3", "env": {"ABI_MCP_MODULES": "m03,m05", "PYTHONPATH": py_path}}
    modules_list = [
        {
            "autonomy_default": _autonomy_str(s.autonomy_default), "kb_node": s.kb_node, "module_id": s.module_id,
            "propose_tools": [t.tool_name for t in s.mcp_tools if t.mode == "PROPOSE"],
            "read_tools": [t.tool_name for t in s.mcp_tools if t.mode == "READ"],
            "routine_ids": list(s.routine_ids), "skill_name": _skill_name(s), "slug": s.slug,
            "tools": [{"mode": t.mode, "summary_en": t.summary_en, "summary_zh": t.summary_zh, "tool_name": t.tool_name} for t in s.mcp_tools],
        }
        for s in specs
    ]
    return _dump_json({
        "allowed_modes": ["READ", "PROPOSE"],
        "clients": {
            "claude": {"mcpServers": {"abi-shopify": base_srv}},
            "codex": {"mcp_servers": {"abi-shopify": base_srv}},
            "cursor": {"mcpServers": {"abi-shopify": base_srv}},
            "gemini": {"mcpServers": {"abi-shopify": base_srv}},
        },
        "forbidden_modes": ["DIRECT_WRITE"], "forbidden_tools": sorted(forbidden_tools),
        "gateway_entrypoint": "python3 -m mcp_gateway", "module_count": len(modules_list),
        "modules": modules_list, "required_context": ["tenant_id", "store_id", "brand_id"],
        "schema_version": SCHEMA_VERSION,
        "selective_examples": {
            "catalog_and_growth_only": {"cli": "python3 -m mcp_gateway --modules m03,m05", "server": sel_srv},
            "healthcheck": "python3 -m mcp_gateway --healthcheck",
            "list_tools_json": "python3 -m mcp_gateway --modules m03,m05 --list-tools-json",
        },
    })


def _render_catalog_json(specs: list[Any], skill_artifacts: dict[str, dict[str, bytes]]) -> str:
    skills_index, kb_map = [], {}
    read_total = propose_total = routine_total = 0
    for spec in specs:
        sname, art = _skill_name(spec), skill_artifacts[spec.module_id]
        md_text = art["SKILL.md"].decode("utf-8")
        kb_map[spec.kb_node] = spec.module_id
        read_total += sum(1 for t in spec.mcp_tools if t.mode == "READ")
        propose_total += sum(1 for t in spec.mcp_tools if t.mode == "PROPOSE")
        routine_total += len(spec.routine_ids)
        base_rel = f"marketplace/skills/{sname}"
        skills_index.append({
            "autonomy_default": _autonomy_str(spec.autonomy_default), "char_count": len(md_text),
            "contract_path": f"{base_rel}/references/contract.json", "estimated_tokens": estimate_tokens(md_text),
            "evals_path": f"{base_rel}/evals/golden_cases.json", "kb_node": spec.kb_node,
            "mcp_tools": [{"mode": t.mode, "tool_name": t.tool_name} for t in spec.mcp_tools],
            "module_id": spec.module_id, "name_en": spec.name_en, "name_zh": spec.name_zh,
            "routine_ids": list(spec.routine_ids),
            "sha256": {
                "contract_json": _sha256_bytes(art["references/contract.json"]),
                "golden_cases_json": _sha256_bytes(art["evals/golden_cases.json"]),
                "skill_md": _sha256_bytes(art["SKILL.md"]),
                "validate_input_py": _sha256_bytes(art["scripts/validate_input.py"]),
            },
            "skill_dir": base_rel, "skill_md_path": f"{base_rel}/SKILL.md",
            "skill_name": sname, "slug": spec.slug, "validator_path": f"{base_rel}/scripts/validate_input.py",
        })
    return _dump_json({
        "kb_node_mapping": kb_map, "module_count": len(skills_index),
        "propose_tool_count": propose_total, "read_tool_count": read_total,
        "schema_version": SCHEMA_VERSION, "skills": skills_index,
        "token_budget_max": MAX_SKILL_TOKENS, "token_estimator": "ceil(cjk_chars * 1.6 + other_chars / 3.5)",
        "total_routines": routine_total, "total_tools": read_total + propose_total,
    })


def _render_install_sh(specs: list[Any]) -> str:
    all_mod_ids = " ".join(spec.module_id for spec in specs)
    case_lines = "\n".join(f'    {s.module_id}) echo "{_skill_name(s)}" ;;' for s in specs)
    return f"""#!/usr/bin/env bash
# ABI-Shopify OS v2 — 14-Module External Agent Marketplace Installer (default: --dry-run)
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd -P)"
SKILLS_SRC_DIR="$SCRIPT_DIR/skills"
ALL_MODULES="{all_mod_ids}"
TARGET="claude"; MODULES_ARG="all"; DEST_ROOT=""; APPLY_MODE=0

usage() {{ echo "Usage: marketplace/install.sh [--target claude|cursor|gemini|codex] [--modules all|m03,m05] [--dest-root DIR] [--dry-run|--apply]"; }}
skill_dir_for_module() {{
  case "$1" in
{case_lines}
    *) return 1 ;;
  esac
}}
default_dest_for_target() {{
  case "$1" in
    claude) echo "$HOME/.claude/abi-shopify" ;;
    cursor) echo "$HOME/.cursor/abi-shopify" ;;
    gemini) echo "$HOME/.gemini/abi-shopify" ;;
    codex)  echo "$HOME/.codex/abi-shopify" ;;
    *) return 1 ;;
  esac
}}
check_no_symlink_escape() {{
  local rest="${{1#/}}" cur="" seg="" link_val="" OLD_IFS="$IFS"
  IFS="/"
  for seg in $rest; do
    [ -z "$seg" ] && continue
    cur="$cur/$seg"
    if [ -L "$cur" ]; then
      link_val="$(readlink "$cur" 2>/dev/null || true)"
      if [ "$cur" = "/tmp" ] && [ "$link_val" = "private/tmp" ]; then continue; fi
      if [ "$cur" = "/var" ] && [ "$link_val" = "private/var" ]; then continue; fi
      if [ "$cur" = "/etc" ] && [ "$link_val" = "private/etc" ]; then continue; fi
      IFS="$OLD_IFS"; echo "ERROR: symlink escape rejected at: $cur" >&2; return 2
    fi
  done
  IFS="$OLD_IFS"
}}
while [ "$#" -gt 0 ]; do
  case "$1" in
    --target) [ "$#" -ge 2 ] || {{ echo "ERROR: --target requires a value" >&2; exit 2; }}; TARGET="$2"; shift 2 ;;
    --modules) [ "$#" -ge 2 ] || {{ echo "ERROR: --modules requires a value" >&2; exit 2; }}; MODULES_ARG="$2"; shift 2 ;;
    --dest-root) [ "$#" -ge 2 ] || {{ echo "ERROR: --dest-root requires a value" >&2; exit 2; }}; DEST_ROOT="$2"; shift 2 ;;
    --dry-run) APPLY_MODE=0; shift ;;
    --apply) APPLY_MODE=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "ERROR: unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
done

DEFAULT_DEST="$(default_dest_for_target "$TARGET")" || {{ echo "ERROR: unsupported --target '$TARGET'" >&2; exit 2; }}
[ -n "$DEST_ROOT" ] || DEST_ROOT="$DEFAULT_DEST"
case "/$DEST_ROOT/" in */../*) echo "ERROR: path traversal '..' forbidden: $DEST_ROOT" >&2; exit 2 ;; esac
[ "$DEST_ROOT" != "/" ] || {{ echo "ERROR: refusing root '/'" >&2; exit 2; }}
case "$DEST_ROOT" in /*) ;; *) DEST_ROOT="$(pwd -P)/$DEST_ROOT" ;; esac
DEST_ROOT="${{DEST_ROOT%/}}"

check_no_symlink_escape "$DEST_ROOT"
check_no_symlink_escape "$DEST_ROOT/skills"
check_no_symlink_escape "$DEST_ROOT/mcp-config.json"
[ ! -e "$DEST_ROOT" ] || [ -d "$DEST_ROOT" ] || {{ echo "ERROR: --dest-root not a directory: $DEST_ROOT" >&2; exit 2; }}
[ ! -e "$DEST_ROOT/skills" ] || [ -d "$DEST_ROOT/skills" ] || {{ echo "ERROR: skills path not a directory: $DEST_ROOT/skills" >&2; exit 2; }}

SELECTED_MODULES=""
if [ "$MODULES_ARG" = "all" ]; then
  SELECTED_MODULES="$ALL_MODULES"
else
  OLD_IFS="$IFS"; IFS=","
  for raw_mod in $MODULES_ARG; do
    if [ -z "$raw_mod" ] || ! skill_dir_for_module "$raw_mod" >/dev/null 2>&1; then
      IFS="$OLD_IFS"; echo "ERROR: unknown module ID '$raw_mod'" >&2; exit 2
    fi
    case " $SELECTED_MODULES " in *" $raw_mod "*) ;; *) SELECTED_MODULES="${{SELECTED_MODULES:+$SELECTED_MODULES }}$raw_mod" ;; esac
  done
  IFS="$OLD_IFS"
fi
[ -n "$SELECTED_MODULES" ] || {{ echo "ERROR: no modules selected" >&2; exit 2; }}

MODULES_CSV=""
for mod in $SELECTED_MODULES; do
  MODULES_CSV="${{MODULES_CSV:+$MODULES_CSV,}}$mod"
  src_dir="$SKILLS_SRC_DIR/$(skill_dir_for_module "$mod")"
  [ -d "$src_dir" ] && [ ! -L "$src_dir" ] || {{ echo "ERROR: invalid source skill dir: $src_dir" >&2; exit 2; }}
done

if [ "$APPLY_MODE" -eq 0 ]; then
  echo "[DRY-RUN] target=$TARGET dest_root=$DEST_ROOT modules=$MODULES_CSV"
  for mod in $SELECTED_MODULES; do
    sname="$(skill_dir_for_module "$mod")"
    echo "[DRY-RUN] symlink: $DEST_ROOT/skills/$sname -> $SKILLS_SRC_DIR/$sname"
  done
  echo "[DRY-RUN] mcp_config: $DEST_ROOT/mcp-config.json (zero files written)"
  exit 0
fi

mkdir -p "$DEST_ROOT/skills"
check_no_symlink_escape "$DEST_ROOT/skills"
for mod in $SELECTED_MODULES; do
  sname="$(skill_dir_for_module "$mod")"
  dst_link="$DEST_ROOT/skills/$sname"
  [ ! -e "$dst_link" ] || [ -L "$dst_link" ] || {{ echo "ERROR: refusing to overwrite real path: $dst_link" >&2; exit 2; }}
  ln -sfn "$SKILLS_SRC_DIR/$sname" "$dst_link"
done

CONFIG_KEY="mcpServers"; [ "$TARGET" = "codex" ] && CONFIG_KEY="mcp_servers"
cat >"$DEST_ROOT/mcp-config.json" <<EOF
{{
  "$CONFIG_KEY": {{
    "abi-shopify": {{
      "command": "python3",
      "args": ["-m", "mcp_gateway", "--modules", "$MODULES_CSV"],
      "env": {{ "ABI_MCP_MODULES": "$MODULES_CSV" }}
    }}
  }}
}}
EOF
echo "[APPLIED] target=$TARGET dest_root=$DEST_ROOT modules=$MODULES_CSV"
"""


def _render_marketplace_readme(specs: list[Any], skill_tokens: dict[str, int]) -> str:
    rows, read_cnt, prop_cnt = [], 0, 0
    for s in specs:
        r_c = sum(1 for t in s.mcp_tools if t.mode == "READ")
        p_c = sum(1 for t in s.mcp_tools if t.mode == "PROPOSE")
        read_cnt += r_c
        prop_cnt += p_c
        routines = ", ".join(s.routine_ids) if s.routine_ids else "—"
        rows.append(
            f"| `{s.module_id}` | `{s.kb_node}` | `{_skill_name(s)}` | `{_autonomy_str(s.autonomy_default)}` | {r_c}R / {p_c}P | {routines} | {skill_tokens[s.module_id]} |"
        )
    table_body = "\n".join(rows)
    return f"""# ABI-Shopify OS v2 — 14 模块外部 Agent 分发中心（`marketplace/`）

本目录是 ABI-Shopify OS v2 的**官方 14 模块品牌中性外部 Agent 分发中心**，由 `scripts/v2/build_marketplace.py` 从 `packages/modules/` 单一事实源确定性生成，覆盖 14 个知识库节点（`m00`–`m10`、`m90`–`m92`）、24 条例行巡检 Routine 与 {read_cnt + prop_cnt} 个受控 MCP 工具（{read_cnt} `READ` + {prop_cnt} `PROPOSE`）。

> **与 `kb/marketplace/` 共存说明**：历史知识库插件 `kb/marketplace/` 与 7 条 `kb/skills/` 相对软链原样保留、零修改；根目录 `marketplace/` 专责面向外部 Agent（Claude Code、Cursor、Gemini CLI、Codex）提供按需分发、离线入参预检与窄接口 MCP 挂载。

## 快速开始

```bash
# 1. 默认只读预览（--dry-run，0 写入，不触碰 $HOME）
bash marketplace/install.sh --target claude --modules all --dry-run

# 2. 按需挂载指定模块到隔离目录（例如 m03 + m05）
bash marketplace/install.sh --target cursor --modules m03,m05 --dest-root /tmp/abi-demo --apply

# 3. 按需启动窄接口 MCP 网关（仅暴露选定模块，未启用模块返回 MODULE_NOT_ENABLED）
python3 -m mcp_gateway --modules m03,m05
python3 -m mcp_gateway --modules m03,m05 --list-tools-json
python3 -m mcp_gateway --healthcheck

# 4. 离线入参契约校验（零第三方依赖）
python3 marketplace/skills/abi-shopify-m03-catalog-compliance/scripts/validate_input.py \\
  --input payload.json --tool m03_audit_catalog_compliance
```

## 安全与治理铁律

- **最小权限边界**：仅开放 `READ` 与 `PROPOSE`；严禁 `DIRECT_WRITE` 与 8 项高危黑名单操作（删除商品、直接发布商品/主题、退款、改支付网关、篡改账本、写订单、批量删变体）。
- **三元组上下文隔离**：每次调用必须提供同归属的非空 `tenant_id`、`store_id`、`brand_id`。
- **零凭据入仓**：访问令牌与 PEM 私钥文件必须存放在仓外隔离目录。
- **确定性同步守护**：修改模块契约后运行 `python3 scripts/v2/build_marketplace.py && python3 scripts/v2/build_marketplace.py --check`。

## 14 模块 Skill 总览（单 Skill 严格 `< 4,500` tokens）

| 模块 | KB 节点 | Skill 目录名 | 默认自治 | 工具数 | Routine | 估算 Tokens |
|---|---|---|---|---|---|---|
{table_body}
"""


def build_expected_files() -> tuple[dict[str, tuple[bytes, int]], dict[str, Any]]:
    """Render all deterministic marketplace files in memory and validate all redlines."""
    from modules.contracts import FORBIDDEN_MODULE_TOOLS
    from modules.registry import get_default_module_registry

    specs = list(get_default_module_registry().list_modules())
    if len(specs) != 14:
        raise ValueError(f"Expected 14 modules in registry, got {len(specs)}")

    files: dict[str, tuple[bytes, int]] = {}
    skill_artifacts: dict[str, dict[str, bytes]] = {}
    skill_tokens: dict[str, int] = {}
    for spec in specs:
        sname = _skill_name(spec)
        prefix = f"skills/{sname}"
        md_b = _render_skill_md(spec).encode("utf-8")
        ct_b = _render_contract_json(spec).encode("utf-8")
        val_b = _render_validate_input_py(spec, FORBIDDEN_MODULE_TOOLS).encode("utf-8")
        ev_b = _render_golden_cases_json(spec).encode("utf-8")
        tokens = estimate_tokens(md_b.decode("utf-8"))
        if tokens >= MAX_SKILL_TOKENS:
            raise ValueError(f"{sname}/SKILL.md exceeds token budget: {tokens} >= {MAX_SKILL_TOKENS}")
        skill_tokens[spec.module_id] = tokens
        skill_artifacts[spec.module_id] = {
            "SKILL.md": md_b, "references/contract.json": ct_b,
            "scripts/validate_input.py": val_b, "evals/golden_cases.json": ev_b,
        }
        files[f"{prefix}/SKILL.md"] = (md_b, 0o644)
        files[f"{prefix}/references/contract.json"] = (ct_b, 0o644)
        files[f"{prefix}/scripts/validate_input.py"] = (val_b, 0o755)
        files[f"{prefix}/evals/golden_cases.json"] = (ev_b, 0o644)

    files["mcp-manifest.json"] = (_render_mcp_manifest_json(specs, FORBIDDEN_MODULE_TOOLS).encode("utf-8"), 0o644)
    files["catalog.json"] = (_render_catalog_json(specs, skill_artifacts).encode("utf-8"), 0o644)
    files["install.sh"] = (_render_install_sh(specs).encode("utf-8"), 0o755)
    files["README.md"] = (_render_marketplace_readme(specs, skill_tokens).encode("utf-8"), 0o644)

    violations: list[str] = []
    for rel_path, (content, _) in sorted(files.items()):
        text = content.decode("utf-8")
        if "\r" in text:
            violations.append(f"{rel_path}:contains-CRLF")
        for lineno, line in enumerate(text.splitlines(), start=1):
            if line.endswith((" ", "\t")):
                violations.append(f"{rel_path}:{lineno}:trailing-whitespace")
                break
        violations.extend(_scan_text_violations(rel_path, text))
    if violations:
        raise ValueError("Marketplace redline violations:\n" + "\n".join(violations[:20]))

    return files, {
        "avg_skill_tokens": round(sum(skill_tokens.values()) / len(skill_tokens), 1),
        "brand_hits": 0, "file_count": len(files),
        "max_skill_tokens": max(skill_tokens.values()), "min_skill_tokens": min(skill_tokens.values()),
        "module_count": len(specs), "secret_hits": 0, "skill_tokens": skill_tokens,
    }


def _is_ignored(rel: Path) -> bool:
    return "__pycache__" in rel.parts or rel.suffix == ".pyc"


def _write_marketplace(expected: dict[str, tuple[bytes, int]]) -> None:
    MARKETPLACE_ROOT.mkdir(parents=True, exist_ok=True)
    expected_set = set(expected.keys())
    for existing in sorted(MARKETPLACE_ROOT.rglob("*"), reverse=True):
        rel = existing.relative_to(MARKETPLACE_ROOT)
        if _is_ignored(rel):
            continue
        if existing.is_symlink() or existing.is_file():
            if rel.as_posix() not in expected_set:
                existing.unlink()
        elif existing.is_dir():
            try:
                existing.rmdir()
            except OSError:
                pass
    for rel_posix, (content, mode) in sorted(expected.items()):
        dest = MARKETPLACE_ROOT / rel_posix
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.is_symlink():
            dest.unlink()
        dest.write_bytes(content)
        os.chmod(dest, mode)


def _check_marketplace(expected: dict[str, tuple[bytes, int]]) -> list[str]:
    if not MARKETPLACE_ROOT.is_dir():
        return [f"Missing marketplace directory: {MARKETPLACE_ROOT}"]
    issues: list[str] = []
    expected_set, on_disk = set(expected.keys()), set()
    for p in sorted(MARKETPLACE_ROOT.rglob("*")):
        rel = p.relative_to(MARKETPLACE_ROOT)
        if _is_ignored(rel):
            continue
        rel_posix = rel.as_posix()
        if p.is_symlink():
            issues.append(f"unexpected-symlink:{rel_posix}")
        elif p.is_file():
            on_disk.add(rel_posix)
            if rel_posix not in expected_set:
                issues.append(f"stale-extra-file:{rel_posix}")
    for rel_posix, (exp_bytes, exp_mode) in sorted(expected.items()):
        p = MARKETPLACE_ROOT / rel_posix
        if rel_posix not in on_disk or not p.is_file():
            issues.append(f"missing-file:{rel_posix}")
            continue
        if p.read_bytes() != exp_bytes:
            issues.append(f"content-drift:{rel_posix}")
        if bool(stat.S_IMODE(p.stat().st_mode) & 0o111) != bool(exp_mode & 0o111):
            issues.append(f"mode-mismatch:{rel_posix}")
    return issues


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build or verify deterministic root marketplace/ artifacts.")
    parser.add_argument("--check", action="store_true", help="Verify marketplace/ byte-for-byte without writing.")
    args = parser.parse_args(argv)
    expected, stats = build_expected_files()
    if args.check:
        issues = _check_marketplace(expected)
        if issues:
            print(_dump_json({"issues": issues[:30], "ok": False, "status": "DRIFT", "total_issues": len(issues)}), end="", file=sys.stderr)
            return 1
        print(_dump_json({"ok": True, "status": "SYNC_OK", **stats}), end="")
        return 0
    _write_marketplace(expected)
    print(_dump_json({"ok": True, "status": "BUILT", **stats}), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
