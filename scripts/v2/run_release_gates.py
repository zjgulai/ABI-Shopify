#!/usr/bin/env python3
"""ABI-Shopify OS Wave 12 (v2.0.0-rc1) unified 5-gate single-brain release verifier (honest engines, JSON output)."""

from __future__ import annotations

import argparse
import ast
import atexit
import hashlib
import importlib.util
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
BASE_COMMIT = "b27734c"
WORKBENCH_ROOT = REPO_ROOT / "apps" / "workbench"
WORKBENCH_COMPONENTS_ROOT = WORKBENCH_ROOT / "src" / "components"
APPS_ROOT = REPO_ROOT / "apps"
PACKS_ROOT = REPO_ROOT / "packs"
PUBLIC_PORTAL_INDEX = APPS_ROOT / "public-portal" / "index.html"
CONTROL_PLANE_ROOT = REPO_ROOT / "packages" / "control-plane"
OPERATORS_ROOT = REPO_ROOT / "packages" / "operators"
MODULES_ROOT = REPO_ROOT / "packages" / "modules"
DEPLOY_V2_ROOT = REPO_ROOT / "deploy" / "v2"
CMS_SCRIPT = DEPLOY_V2_ROOT / "publish_public_portal_cms.sh"
MIGRATION_0001 = REPO_ROOT / "migrations" / "pg16" / "0001_core_control_plane.sql"
MIGRATION_0002 = REPO_ROOT / "migrations" / "pg16" / "0002_wave2_control_plane_proposals_and_wal.sql"
MIGRATION_0003 = REPO_ROOT / "migrations" / "pg16" / "0003_wave11_ai_traces_and_empirical_kb.sql"
GRAPHIFY_OUT_ROOT = REPO_ROOT / "graphify-out"

IMMUTABLE_MIGRATION_PATHSPECS = (
    "migrations/pg16/0001_core_control_plane.sql",
    "migrations/pg16/0002_wave2_control_plane_proposals_and_wal.sql",
)

FORBIDDEN_LEGACY_PATHS = (
    "src/mas",
    "src",
    "kb/site",
    "deploy/mas",
    "deploy/nginx",
    "deploy/scripts",
    "deploy/kb",
    "archive",
    "drafts",
)

REQUIRED_KB_NUMERIC_DIRS = (
    "00-战略与定位",
    "01-选品与市场调研",
    "02-建站与基础设施",
    "03-商品上架与Listing",
    "04-内容与素材生产",
    "05-营销与引流",
    "06-转化优化CRO",
    "07-数据与归因",
    "08-订单履约与供应链",
    "09-客户与会员运营",
    "10-自动化编排",
    "90-AI能力地图",
    "91-合规与风控",
    "92-组织与SOP",
)
EXPECTED_KB_NUMERIC_MD_COUNT = 73
EXPECTED_KB_SKILL_SYMLINKS = 7

GRAPHIFY_REQUIRED_FILES = ("GRAPH_REPORT.md", "graph.json", "graph.html")
GRAPHIFY_FORBIDDEN_TOKENS = ("src/mas", "src_mas", "kb/site", "kb_site")
GRAPHIFY_REQUIRED_LOOPS = ("Loop A", "Loop F", "Loop M")

SINGLE_BRAIN_PYTHONPATH = os.pathsep.join(
    str(REPO_ROOT / p)
    for p in (
        ".",
        "packages/control-plane",
        "packages/operators",
        "packages/sandbox",
        "packages/orchestrator",
        "packages/connectors",
        "packages/mcp-gateway",
        "packages/modules",
    )
)

REQUIRED_RLS_TABLES = (
    "tenants",
    "brands",
    "stores",
    "ledger_mutations",
    "waitpoints",
    "policy_field_exceptions",
    "audit_denominator_ledger",
    "proposals",
    "proposal_review_notes",
    "ai_call_traces",
    "empirical_knowledge_entries",
)

SEVEN_ROUTES = (
    "/cockpit",
    "/approvals",
    "/catalog",
    "/growth",
    "/routines",
    "/governance",
    "/launchpad",
)

FORBIDDEN_STYLE_AND_TYPE = (
    ("hex-white-6", re.compile(r"#ffffff", re.IGNORECASE)),
    ("hex-white-3", re.compile(r"#fff(?![0-9a-fA-F])", re.IGNORECASE)),
    ("rgb-255", re.compile(r"rgb\(\s*255", re.IGNORECASE)),
    ("rgba-255", re.compile(r"rgba\(\s*255", re.IGNORECASE)),
    ("linear-gradient", re.compile(r"linear-gradient", re.IGNORECASE)),
    ("radial-gradient", re.compile(r"radial-gradient", re.IGNORECASE)),
    ("conic-gradient", re.compile(r"conic-gradient", re.IGNORECASE)),
    ("as-any", re.compile(r"\bas\s+any\b")),
)

FORBIDDEN_JARGON = (
    ("Waitpoint", re.compile(r"Waitpoint", re.IGNORECASE)),
    ("SCQA", re.compile(r"SCQA", re.IGNORECASE)),
    ("幂等写入", re.compile(r"幂等写入")),
    ("OpenRefine", re.compile(r"OpenRefine")),
    ("Key Collision", re.compile(r"Key Collision")),
    ("Levenshtein", re.compile(r"Levenshtein")),
    ("PG16 RLS", re.compile(r"PG16 RLS")),
    ("policy_field_exceptions", re.compile(r"policy_field_exceptions")),
    ("KEK+DEK", re.compile(r"KEK\+DEK")),
    ("pgvector", re.compile(r"pgvector")),
    ("Cron:", re.compile(r"Cron:")),
)

WAVE8_NORDIC_PACK_LEAK_RE = re.compile(
    r"Momcozy|momcozy|吸奶器|S12\s*Pro|\bM9\b|\bM10\b|鸭嘴阀|母婴|哺乳|Elvie|Willow|FDA|CPC|漏奶|断奶|delta_vs_momcozy"
)
WAVE8_PORTAL_LEAK_RE = re.compile(
    r"Momcozy|momcozy|S12\s*Pro|吸奶器|鸭嘴阀|母婴|哺乳|Elvie|Willow"
)
WAVE8_COMPONENT_BRAND_HARDCODE_PATTERNS = (
    ("momcozy", re.compile(r"momcozy", re.IGNORECASE)),
    ("s12-pro", re.compile(r"S12\s*Pro", re.IGNORECASE)),
    ("m9-m10", re.compile(r"\bM(?:9|10)\b")),
    ("pump", re.compile(r"吸奶器")),
    ("valve", re.compile(r"鸭嘴阀")),
    ("maternal", re.compile(r"母婴|哺乳")),
    ("competitors", re.compile(r"\b(?:Elvie|Willow)\b", re.IGNORECASE)),
    ("operator-email", re.compile(r"l\.chen@momcozy\.ops", re.IGNORECASE)),
    ("hardcoded-28pct", re.compile(r"(?<![0-9.])28(?:\.0)?%")),
)

KEY_EXT = "." + "pem"
KEY_EXT_GLOB = "*." + "pem"
KEY_EXT_REF_RE = re.compile(r"\." + r"pem\b", re.IGNORECASE)
FLASK_IMPORT_RE = re.compile(
    r"^\s*(?:from\s+fl" + r"ask(?:\.[\w.]+)?\s+import|import\s+fl" + r"ask(?:\.[\w.]+)?\b)",
    re.MULTILINE,
)
DOCKERFILE_FORBIDDEN_COPY_RE = re.compile(
    r"^\s*COPY\s+(?:--[^\s]+\s+)*(?:\./)?(?:src(?:\b|/)|kb/site(?:\b|/))",
    re.MULTILINE | re.IGNORECASE,
)

REAL_SECRET_PATTERNS = (
    ("shopify-token", re.compile(r"(?:shp" + r"at_|shp" + r"ss_|shp" + r"ua_|shp" + r"ca_)[A-Za-z0-9]{8,}")),
    ("github-token", re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}")),
    ("api-sk-token", re.compile(r"\b" + "sk" + r"-[A-Za-z0-9_-]{16,}")),
    ("private-key-block", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE " + r"KEY-----")),
    ("bearer-token", re.compile(r"Bear" + r"er\s+[A-Za-z0-9._-]{20,}")),
    (
        "hardcoded-db-uri",
        re.compile(
            r"(?:postgres|postgresql|mysql|redis|mongodb)://[^/\s:@${}<>]+:"
            r"(?!(?:CHANGE_ME|REPLACE_WITH|PLACEHOLDER|YOUR_)[^@\s]*@)"
            r"[^/\s@${}<>]{4,}@"
        ),
    ),
)

LITERAL_APP_SECRET_PATTERNS = (
    ("key-ext-ref", KEY_EXT_REF_RE),
    ("shpat-prefix", re.compile("shp" + "at_", re.IGNORECASE)),
    ("shpss-prefix", re.compile("shp" + "ss_", re.IGNORECASE)),
    ("private-key-marker", re.compile("PRIVATE" + r"\s+" + "KEY", re.IGNORECASE)),
    ("sk-prefix", re.compile(r"\b" + "sk" + r"-", re.IGNORECASE)),
    ("bearer-prefix", re.compile("Bear" + r"er\s+")),
)

EXCLUDED_DIRS = {"node_modules", ".next", "out", "coverage", "__pycache__", ".git", ".venv", ".venv-v2", "venv"}
TEXT_SUFFIXES = {
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".mjs",
    ".cjs",
    ".css",
    ".html",
    ".json",
    ".md",
    ".svg",
    ".py",
    ".sh",
    ".sql",
    ".yml",
    ".yaml",
    ".conf",
    ".toml",
    ".txt",
    ".dockerfile",
    ".example",
}


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str
    duration_ms: float = 0.0


@dataclass
class GateResult:
    gate_id: str
    title: str
    passed: bool
    duration_ms: float
    checks: list[CheckResult] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)


def _run(
    cmd: list[str],
    *,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
    timeout: int = 300,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(cwd or REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _env_with_pythonpath(pp: str) -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = pp
    return env


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _find_openssl() -> str:
    brew_ssl = Path("/opt/homebrew/opt/openssl@3/bin/openssl")
    if brew_ssl.is_file() and os.access(brew_ssl, os.X_OK):
        return str(brew_ssl)
    found = shutil.which("openssl")
    if found:
        return found
    raise FileNotFoundError("openssl binary not found")


def _tree_sha256(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(root).as_posix()
        h.update(rel.encode("utf-8"))
        h.update(b"\0")
        h.update(hashlib.sha256(p.read_bytes()).digest())
        h.update(b"\n")
    return h.hexdigest()


def _detect_engines() -> dict[str, str]:
    for p in (
        str(REPO_ROOT),
        str(REPO_ROOT / "packages" / "sandbox"),
        str(REPO_ROOT / "packages" / "connectors"),
    ):
        if p not in sys.path:
            sys.path.insert(0, p)

    lake_engine = "unknown"
    try:
        from connectors.order_lakehouse import OrderLakehouse  # type: ignore[import-not-found]
        import tempfile

        with tempfile.TemporaryDirectory(prefix="abi_eng_") as td:
            lake_engine = str(OrderLakehouse(Path(td)).lake_engine)
    except Exception:
        lake_engine = "duckdb_parquet" if importlib.util.find_spec("duckdb") else "stdlib_jsonl_archive"

    liquid_engine = "python_fallback"
    checkout_runner = "local_http_replay"
    try:
        from sandbox import detect_checkout_runner, detect_liquid_engine  # type: ignore[import-not-found]

        liquid_engine = str(detect_liquid_engine())
        checkout_runner = str(detect_checkout_runner())
    except Exception:
        pass

    image_engine = "pillow" if importlib.util.find_spec("PIL") else "stdlib_png"
    ui_verifier_engine = (
        "playwright_headless" if importlib.util.find_spec("playwright") else "static_ssr_contract_verifier"
    )
    return {
        "lake_engine": lake_engine,
        "image_engine": image_engine,
        "liquid_engine": liquid_engine,
        "checkout_runner": checkout_runner,
        "ui_verifier_engine": ui_verifier_engine,
    }


def _http_request(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: dict[str, Any] | None = None,
    timeout: float = 15.0,
) -> tuple[int, str]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req_headers = dict(headers or {})
    if body is not None:
        req_headers.setdefault("content-type", "application/json")
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return int(resp.status), resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return int(exc.code), exc.read().decode("utf-8", errors="replace")


def _wait_http(url: str, *, headers: dict[str, str] | None = None, timeout_sec: float = 25.0) -> bool:
    deadline = time.monotonic() + timeout_sec
    while time.monotonic() < deadline:
        try:
            code, _ = _http_request(url, headers=headers, timeout=2.0)
            if 200 <= code < 500:
                return True
        except Exception:
            pass
        time.sleep(0.25)
    return False


def _stop_proc(proc: subprocess.Popen[str] | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        proc.wait(timeout=6)
    except Exception:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            proc.wait(timeout=3)
        except Exception:
            pass


def _parse_ran_count(output: str) -> int:
    matches = re.findall(r"Ran\s+(\d+)\s+tests?\s+in\s+", output)
    return sum(int(m) for m in matches)


def _check_untracked_whitespace() -> CheckResult:
    t0 = time.monotonic()
    res = _run(["git", "-c", "core.quotepath=false", "ls-files", "--others", "--exclude-standard", "-z"])
    if res.returncode != 0:
        return CheckResult("untracked_whitespace", False, res.stderr.strip(), (time.monotonic() - t0) * 1000)
    bad: list[str] = []
    for rel in res.stdout.split("\0"):
        if not rel or rel.startswith(("kb/", "graphify-out/")):
            continue
        p = REPO_ROOT / rel
        if not p.is_file() or p.name in {".DS_Store", "package-lock.json"}:
            continue
        if p.suffix.lower() not in TEXT_SUFFIXES:
            continue
        raw = p.read_bytes()
        if b"\0" in raw:
            continue
        if b"\r\n" in raw:
            bad.append(f"{rel}:CRLF")
            continue
        for idx, line in enumerate(raw.decode("utf-8", errors="replace").splitlines(), 1):
            if line.endswith((" ", "\t")):
                bad.append(f"{rel}:{idx}:trailing-ws")
                break
    ok = len(bad) == 0
    detail = "0 issues" if ok else f"{len(bad)} issues: {bad[:5]}"
    return CheckResult("untracked_whitespace", ok, detail, (time.monotonic() - t0) * 1000)


def _check_single_brain_cleanliness() -> CheckResult:
    t0 = time.monotonic()
    issues: list[str] = []

    present_legacy = [rel for rel in FORBIDDEN_LEGACY_PATHS if (REPO_ROOT / rel).exists()]
    if present_legacy:
        issues.append(f"legacy_present={present_legacy}")

    kb_root = REPO_ROOT / "kb"
    missing_kb_dirs = [d for d in REQUIRED_KB_NUMERIC_DIRS if not (kb_root / d).is_dir()]
    if missing_kb_dirs:
        issues.append(f"missing_kb_dirs={missing_kb_dirs}")

    numeric_md_count = 0
    for d in REQUIRED_KB_NUMERIC_DIRS:
        dir_path = kb_root / d
        if dir_path.is_dir():
            numeric_md_count += sum(1 for p in dir_path.rglob("*.md") if p.is_file())
    if numeric_md_count != EXPECTED_KB_NUMERIC_MD_COUNT:
        issues.append(f"kb_numeric_md={numeric_md_count}!={EXPECTED_KB_NUMERIC_MD_COUNT}")

    required_files = (
        "kb/_rag/chunks.jsonl",
        "kb/_kg/graph.json",
        "kb/rules/rules.json",
        "kb/rules/rules.id.lock.json",
    )
    missing_files = [rel for rel in required_files if not (REPO_ROOT / rel).is_file()]
    if missing_files:
        issues.append(f"missing_kb_files={missing_files}")

    required_dirs = ("kb/tools", "kb/marketplace", "kb/skills")
    missing_dirs = [rel for rel in required_dirs if not (REPO_ROOT / rel).is_dir()]
    if missing_dirs:
        issues.append(f"missing_kb_asset_dirs={missing_dirs}")

    skills_dir = kb_root / "skills"
    valid_symlinks = 0
    broken_symlinks: list[str] = []
    if skills_dir.is_dir():
        for entry in sorted(skills_dir.iterdir()):
            if entry.is_symlink():
                if entry.exists() and (entry / "SKILL.md").is_file():
                    valid_symlinks += 1
                else:
                    broken_symlinks.append(entry.name)
    if broken_symlinks:
        issues.append(f"broken_skill_symlinks={broken_symlinks}")
    if valid_symlinks != EXPECTED_KB_SKILL_SYMLINKS:
        issues.append(f"valid_skill_symlinks={valid_symlinks}!={EXPECTED_KB_SKILL_SYMLINKS}")

    ok = len(issues) == 0
    detail = (
        f"0 legacy paths + {len(REQUIRED_KB_NUMERIC_DIRS)} KB dirs ({numeric_md_count} md) "
        f"+ rules/rag/kg/tools/marketplace + {valid_symlinks} valid skill symlinks"
        if ok
        else "; ".join(issues)[:320]
    )
    return CheckResult("single_brain_cleanliness", ok, detail, (time.monotonic() - t0) * 1000)


def _check_zero_flask_imports() -> CheckResult:
    t0 = time.monotonic()
    hits: list[str] = []
    seen: set[tuple[str, int]] = set()
    target_mod = "fl" + "ask"

    for py_file in sorted(REPO_ROOT.rglob("*.py")):
        if py_file.is_symlink() or not py_file.is_file():
            continue
        if any(part in EXCLUDED_DIRS for part in py_file.parts):
            continue
        rel = py_file.relative_to(REPO_ROOT).as_posix()
        text = py_file.read_text(encoding="utf-8", errors="replace")
        try:
            tree = ast.parse(text, filename=str(py_file))
        except SyntaxError as exc:
            hits.append(f"{rel}:{exc.lineno or 0}:SyntaxError")
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == target_mod or alias.name.startswith(f"{target_mod}."):
                        key = (rel, node.lineno)
                        if key not in seen:
                            seen.add(key)
                            hits.append(f"{rel}:{node.lineno}:import {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if mod == target_mod or mod.startswith(f"{target_mod}."):
                    key = (rel, node.lineno)
                    if key not in seen:
                        seen.add(key)
                        hits.append(f"{rel}:{node.lineno}:from {mod}")
        for match in FLASK_IMPORT_RE.finditer(text):
            line_no = text.count("\n", 0, match.start()) + 1
            key = (rel, line_no)
            if key not in seen:
                seen.add(key)
                hits.append(f"{rel}:{line_no}:regex")

    ok = len(hits) == 0
    detail = f"FLASK_IMPORTS={len(hits)}" + ("" if ok else f" ({hits[:8]})")
    return CheckResult("zero_flask_imports", ok, detail, (time.monotonic() - t0) * 1000)


def _check_graphify_single_brain_sync() -> CheckResult:
    t0 = time.monotonic()
    issues: list[str] = []

    for fname in GRAPHIFY_REQUIRED_FILES:
        fpath = GRAPHIFY_OUT_ROOT / fname
        if not fpath.is_file():
            issues.append(f"missing:{fname}")
            continue
        text = fpath.read_text(encoding="utf-8", errors="replace")
        for token in GRAPHIFY_FORBIDDEN_TOKENS:
            if token in text:
                issues.append(f"{fname}:stale({token})")
        if fname == "GRAPH_REPORT.md":
            missing_loops = [lp for lp in GRAPHIFY_REQUIRED_LOOPS if lp not in text]
            if missing_loops:
                issues.append(f"GRAPH_REPORT.md:missing({missing_loops})")

    ok = len(issues) == 0
    detail = (
        "3/3 graphify-out files synced (0 legacy refs, Loop A/F/M present)"
        if ok
        else "; ".join(issues)[:320]
    )
    return CheckResult("graphify_single_brain_sync", ok, detail, (time.monotonic() - t0) * 1000)


def _check_wave8_packs_contract_and_zero_leak() -> CheckResult:
    t0 = time.monotonic()
    issues: list[str] = []
    if not PACKS_ROOT.is_dir():
        return CheckResult("wave8_packs_contract_zero_leak", False, "missing packs/ dir", (time.monotonic() - t0) * 1000)

    symlinks = [str(p.relative_to(REPO_ROOT)) for p in PACKS_ROOT.rglob("*") if p.is_symlink()]
    if symlinks:
        issues.append(f"symlinks={symlinks[:5]}")

    leak_files = (
        PACKS_ROOT / "verticals" / "home-appliances" / "vertical.json",
        PACKS_ROOT / "brands" / "nordic-home-demo" / "brand.json",
    )
    leak_hits: list[str] = []
    for path in leak_files:
        if not path.is_file():
            issues.append(f"missing:{path.relative_to(REPO_ROOT)}")
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        found = WAVE8_NORDIC_PACK_LEAK_RE.findall(text)
        if found:
            leak_hits.append(f"{path.name}:{len(found)}({sorted(set(found))[:4]})")
    if leak_hits:
        issues.append(f"leaks={leak_hits}")

    code = (
        "from decimal import Decimal\n"
        "from pack_registry import PackRegistry\n"
        "reg = PackRegistry()\n"
        "vids = sorted(v.vertical_id for v in reg.list_vertical_packs())\n"
        "bids = sorted(b.brand_id for b in reg.list_brand_packs())\n"
        "assert 'maternal-baby' in vids and 'home-appliances' in vids, vids\n"
        "assert 'momcozy-demo' in bids and 'nordic-home-demo' in bids, bids\n"
        "mc = reg.get_brand_pack('momcozy-demo')\n"
        "na = reg.get_brand_pack('nordic-home-demo')\n"
        "assert mc.tenant_id == 'tnt_momcozy' and mc.cm3_floor_pct == Decimal('28.0') and len(mc.stores) == 4\n"
        "assert na.tenant_id == 'tnt_nordic_home' and na.cm3_floor_pct == Decimal('32.0') and len(na.stores) == 2\n"
        "print(f'PACKS_OK v={len(vids)} b={len(bids)} mc={len(mc.stores)} na={len(na.stores)}')\n"
    )
    r = _run([sys.executable, "-c", code], env=_env_with_pythonpath(SINGLE_BRAIN_PYTHONPATH))
    if r.returncode != 0 or "PACKS_OK" not in r.stdout:
        issues.append(f"contract_err={(r.stdout + r.stderr).strip()[:200]}")

    ok = len(issues) == 0
    detail = (
        f"{r.stdout.strip().splitlines()[-1]} symlinks=0 nordic_pack_leaks=0"
        if ok
        else "; ".join(issues)[:320]
    )
    return CheckResult("wave8_packs_contract_zero_leak", ok, detail, (time.monotonic() - t0) * 1000)


def _check_wave8_cm3_and_onboarding() -> list[CheckResult]:
    out: list[CheckResult] = []
    t0 = time.monotonic()
    cm3_code = (
        "from decimal import Decimal\n"
        "from base import ContractViolationError\n"
        "from finance_ops.engine import compute_cm_waterfall, simulate_promo_stacking\n"
        "from strategy_media_ops.engine import build_strategy_and_pricing_matrix\n"
        "wf_payload = {'tenant_id': 'tnt_test', 'store_id': 'str_test', 'net_revenue': '1000.00', "
        "'cogs': '350.00', 'fulfillment_and_packaging_cost': '120.00', 'payment_fee_cost': '30.00', 'ad_spend_total': '200.00'}\n"
        "wf_mc = compute_cm_waterfall(wf_payload, brand_pack='momcozy-demo')\n"
        "wf_na = compute_cm_waterfall(wf_payload, brand_pack='nordic-home-demo')\n"
        "assert wf_mc.cm3_pct == Decimal('30.0') and wf_mc.is_above_floor is True\n"
        "assert wf_na.cm3_pct == Decimal('30.0') and wf_na.is_above_floor is False\n"
        "promo_payload = {'tenant_id': 'tnt_test', 'store_id': 'str_test', 'order_subtotal': '100.00', "
        "'order_cogs': '40.00', 'order_fulfillment_cost': '10.00', 'payment_fee_rate': '0.05', "
        "'payment_fee_fixed': '0.00', 'ad_cost_allocated': '15.00'}\n"
        "pr_mc = simulate_promo_stacking(promo_payload, brand_pack='momcozy-demo')\n"
        "pr_na = simulate_promo_stacking(promo_payload, brand_pack='nordic-home-demo')\n"
        "assert pr_mc.passed is True and 'CM3_FLOOR_BREACH' not in pr_mc.block_codes\n"
        "assert pr_na.passed is False and 'CM3_FLOOR_BREACH' in pr_na.block_codes\n"
        "roles = [\n"
        "  {'role': 'MAIN', 'role_label': '主品', 'sku': 'SKU-M', 'title': 'Main', 'unit_cogs': '45.00', 'fulfillment_cost': '15.00', 'payment_fee_rate': '0.05', 'ad_cost_rate': '0.05', 'target_price': '100.00', 'coupon_discount_pct': '0.0'},\n"
        "  {'role': 'BUNDLE', 'role_label': '套装', 'sku': 'SKU-B', 'title': 'Bundle', 'unit_cogs': '45.00', 'fulfillment_cost': '15.00', 'payment_fee_rate': '0.05', 'ad_cost_rate': '0.05', 'target_price': '100.00', 'coupon_discount_pct': '0.0'},\n"
        "  {'role': 'GIFT', 'role_label': '赠品', 'sku': 'SKU-G', 'title': 'Gift', 'unit_cogs': '3.00', 'fulfillment_cost': '1.00', 'payment_fee_rate': '0.05', 'ad_cost_rate': '0.05', 'target_price': '0.00', 'coupon_discount_pct': '0.0'},\n"
        "  {'role': 'ACCESSORY', 'role_label': '配件', 'sku': 'SKU-A', 'title': 'Acc', 'unit_cogs': '45.00', 'fulfillment_cost': '15.00', 'payment_fee_rate': '0.05', 'ad_cost_rate': '0.05', 'target_price': '100.00', 'coupon_discount_pct': '0.0'},\n"
        "]\n"
        "sm_req = {'tenant_id': 'tnt_test', 'store_id': 'str_test', 'sku': 'SKU-M', 'product_name': 'Unit', 'core_selling_point': 'Quiet daily operation', 'sku_roles': roles, 'enforce_floor': True}\n"
        "sm_mc = build_strategy_and_pricing_matrix(sm_req, brand_pack='momcozy-demo')\n"
        "assert sm_mc.any_below_floor is False and sm_mc.cm3_floor_pct == Decimal('28.0')\n"
        "blocked = False\n"
        "try:\n"
        "    build_strategy_and_pricing_matrix(sm_req, brand_pack='nordic-home-demo')\n"
        "except ContractViolationError as exc:\n"
        "    blocked = 'CM3_FLOOR_BREACH' in str(exc)\n"
        "assert blocked is True\n"
        "print('W8_CM3_30PCT_DUAL_BRAND_OK')\n"
    )
    r = _run([sys.executable, "-c", cm3_code], env=_env_with_pythonpath(SINGLE_BRAIN_PYTHONPATH))
    out.append(
        CheckResult(
            "wave8_cm3_floor_30pct_dual_brand",
            r.returncode == 0 and "W8_CM3_30PCT_DUAL_BRAND_OK" in r.stdout,
            "30.0% CM3: momcozy(28%) PASS vs nordic(32%) CM3_FLOOR_BREACH" if r.returncode == 0 else (r.stdout + r.stderr).strip()[:280],
            (time.monotonic() - t0) * 1000,
        )
    )

    t0 = time.monotonic()
    m00_code = (
        "from decimal import Decimal\n"
        "from base import ContractViolationError\n"
        "from onboarding_ops import compute_onboarding_activation_plan\n"
        "missing_rejected = False\n"
        "try:\n"
        "    compute_onboarding_activation_plan({'store_stage': 'LAUNCHING_0_TO_1', 'business_model': 'CONSUMABLE_REPEAT'})\n"
        "except ContractViolationError:\n"
        "    missing_rejected = True\n"
        "assert missing_rejected is True\n"
        "p_launch = compute_onboarding_activation_plan({'store_stage': 'LAUNCHING_0_TO_1', 'business_model': 'CONSUMABLE_REPEAT', 'autonomy_preference': 'OBSERVE_ONLY', 'brand_id': 'nordic-home-demo'})\n"
        "assert p_launch.enabled_routine_count == 9 and p_launch.paused_routine_count == 15\n"
        "assert {'MQ-01', 'MQ-02', 'MQ-03'}.issubset(set(p_launch.paused_routine_ids))\n"
        "assert p_launch.allowed_l3_actions == () and p_launch.cm3_floor_pct == Decimal('32.0')\n"
        "p_grow = compute_onboarding_activation_plan({'store_stage': 'GROWING_SINGLE_STORE', 'business_model': 'SEASONAL_CATALOG', 'autonomy_preference': 'HUMAN_APPROVAL_FIRST', 'brand_id': 'momcozy-demo'})\n"
        "assert p_grow.enabled_routine_count == 19 and p_grow.allowed_l3_actions == () and p_grow.cm3_floor_pct == Decimal('28.0')\n"
        "p_scale = compute_onboarding_activation_plan({'store_stage': 'MULTI_MARKET_SCALE', 'business_model': 'HIGH_TICKET_DURABLE', 'autonomy_preference': 'GUARDRAILED_L3', 'brand_id': 'nordic-home-demo'})\n"
        "assert p_scale.enabled_routine_count == 24 and p_scale.allowed_l3_actions == ('ORDER_RISK_TAG', 'LINK_HYGIENE')\n"
        "print('W8_M00_ONBOARDING_OK')\n"
    )
    r = _run([sys.executable, "-c", m00_code], env=_env_with_pythonpath(SINGLE_BRAIN_PYTHONPATH))
    out.append(
        CheckResult(
            "wave8_m00_smart_onboarding",
            r.returncode == 0 and "W8_M00_ONBOARDING_OK" in r.stdout,
            "missing-field rejected + 9/19/24 routines + L3 allowlist verified" if r.returncode == 0 else (r.stdout + r.stderr).strip()[:280],
            (time.monotonic() - t0) * 1000,
        )
    )
    return out


def _check_workbench_components_zero_brand_hardcode() -> CheckResult:
    t0 = time.monotonic()
    hits: list[str] = []
    files_scanned = 0
    if WORKBENCH_COMPONENTS_ROOT.is_dir():
        for p in sorted(WORKBENCH_COMPONENTS_ROOT.rglob("*")):
            if not p.is_file() or p.suffix.lower() not in {".ts", ".tsx"}:
                continue
            files_scanned += 1
            text = p.read_text(encoding="utf-8", errors="replace")
            rel = p.relative_to(REPO_ROOT).as_posix()
            for label, pat in WAVE8_COMPONENT_BRAND_HARDCODE_PATTERNS:
                m = pat.search(text)
                if m:
                    line_no = text.count("\n", 0, m.start()) + 1
                    hits.append(f"{rel}:{line_no}[{label}:{m.group(0)!r}]")
    ok = files_scanned > 0 and len(hits) == 0
    detail = f"scanned={files_scanned} brand_hardcode_hits={len(hits)}" + ("" if ok else f" ({hits[:6]})")
    return CheckResult("workbench_components_zero_brand", ok, detail, (time.monotonic() - t0) * 1000)


def _check_public_portal_nordic_zero_leak() -> CheckResult:
    t0 = time.monotonic()
    script = REPO_ROOT / "scripts" / "v2" / "build_public_portal.py"
    issues: list[str] = []
    leak_count = -1
    with tempfile.TemporaryDirectory(prefix="abi_portal_w8_") as td:
        out_html = Path(td) / "index.html"
        r = _run([sys.executable, str(script), "--brand-pack", "nordic-home-demo", "--output", str(out_html)], timeout=60)
        if r.returncode != 0 or not out_html.is_file():
            issues.append(f"build_rc={r.returncode}:{(r.stdout + r.stderr).strip()[:200]}")
        else:
            html_text = out_html.read_text(encoding="utf-8")
            if not re.search(r'name=["\']robots["\']\s+content=["\']noindex,\s*nofollow["\']', html_text, re.IGNORECASE):
                issues.append("missing_noindex")
            if re.search(r"https?://", html_text, re.IGNORECASE):
                issues.append("external_url")
            if "NordicAir" not in html_text:
                issues.append("missing_NordicAir")
            for label, pat in LITERAL_APP_SECRET_PATTERNS:
                if pat.search(html_text):
                    issues.append(f"secret:{label}")
            leaks = WAVE8_PORTAL_LEAK_RE.findall(html_text)
            leak_count = len(leaks)
            if leak_count != 0:
                issues.append(f"momcozy_leaks={leak_count}({sorted(set(leaks))[:5]})")
    ok = len(issues) == 0
    detail = f"nordic-home-demo static HTML PASS (noindex + offline + leaks={leak_count})" if ok else "; ".join(issues)[:300]
    return CheckResult("public_portal_nordic_zero_leak", ok, detail, (time.monotonic() - t0) * 1000)


def _check_wave9_marketplace_sync_and_skills() -> CheckResult:
    t0 = time.monotonic()
    script = REPO_ROOT / "scripts" / "v2" / "build_marketplace.py"
    if not script.is_file():
        return CheckResult(
            "wave9_marketplace_sync_and_skills",
            False,
            f"missing {script.relative_to(REPO_ROOT)}",
            (time.monotonic() - t0) * 1000,
        )
    r = _run(
        [sys.executable, str(script), "--check"],
        env=_env_with_pythonpath(SINGLE_BRAIN_PYTHONPATH),
        timeout=120,
    )
    out = (r.stdout or "").strip()
    err = (r.stderr or "").strip()
    ok = r.returncode == 0
    if ok:
        detail = "build_marketplace --check PASS"
        if out:
            try:
                parsed = json.loads(out)
                if isinstance(parsed, dict):
                    detail = (
                        f"{parsed.get('status', 'SYNC_OK')} "
                        f"(modules={parsed.get('module_count')}, files={parsed.get('file_count')}, "
                        f"max_tokens={parsed.get('max_skill_tokens')}, "
                        f"brand_hits={parsed.get('brand_hits')}, secret_hits={parsed.get('secret_hits')})"
                    )
                else:
                    detail = out.splitlines()[-1][:240]
            except json.JSONDecodeError:
                detail = out.splitlines()[-1][:240]
    else:
        detail = (out + (" " + err if err else "")).strip()[:300] or f"rc={r.returncode}"
    return CheckResult("wave9_marketplace_sync_and_skills", ok, detail, (time.monotonic() - t0) * 1000)


def _scan_dir_for_mcp_imports(root: Path) -> list[str]:
    if not root.is_dir():
        return [f"missing:{root.relative_to(REPO_ROOT).as_posix()}"]
    hits: list[str] = []
    for py_file in sorted(root.rglob("*.py")):
        if py_file.is_symlink() or not py_file.is_file():
            continue
        if any(part in EXCLUDED_DIRS for part in py_file.parts):
            continue
        rel = py_file.relative_to(REPO_ROOT).as_posix()
        try:
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        except SyntaxError as exc:
            hits.append(f"{rel}:{exc.lineno or 0}:SyntaxError")
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "mcp" or alias.name.startswith(("mcp.", "mcp_gateway")):
                        hits.append(f"{rel}:{node.lineno}:{alias.name}")
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if mod == "mcp" or mod.startswith(("mcp.", "mcp_gateway")):
                    hits.append(f"{rel}:{node.lineno}:{mod}")
    return hits


def _run_gate1() -> GateResult:
    t_gate = time.monotonic()
    checks: list[CheckResult] = []

    # 1. git diff --check
    t0 = time.monotonic()
    r = _run(["git", "diff", "--check"])
    checks.append(
        CheckResult(
            "git_diff_check",
            r.returncode == 0,
            "clean" if r.returncode == 0 else (r.stdout + r.stderr).strip()[:300],
            (time.monotonic() - t0) * 1000,
        )
    )

    # 2. untracked text whitespace / CRLF
    checks.append(_check_untracked_whitespace())

    # 3. immutable PG16 migrations 0-diff vs BASE_COMMIT
    t0 = time.monotonic()
    r = _run(["git", "diff", "--name-only", BASE_COMMIT, "--", *IMMUTABLE_MIGRATION_PATHSPECS])
    changed_migrations = [line for line in r.stdout.splitlines() if line.strip()]
    checks.append(
        CheckResult(
            "migrations_sql_0_diff",
            r.returncode == 0 and len(changed_migrations) == 0,
            f"0 diffs vs {BASE_COMMIT}" if not changed_migrations else f"modified: {changed_migrations[:10]}",
            (time.monotonic() - t0) * 1000,
        )
    )

    # 4. single-brain directory cleanliness & preserved KB truth sources
    checks.append(_check_single_brain_cleanliness())

    # 5. zero flask imports across repo
    checks.append(_check_zero_flask_imports())

    # 6. graphify-out single-brain sync
    checks.append(_check_graphify_single_brain_sync())

    # 7. DS_STORE_LEFT=0
    t0 = time.monotonic()
    ds_files = [
        str(p.relative_to(REPO_ROOT))
        for p in REPO_ROOT.rglob(".DS_Store")
        if not any(part in EXCLUDED_DIRS for part in p.parts)
    ]
    checks.append(
        CheckResult(
            "ds_store_clean",
            len(ds_files) == 0,
            f"DS_STORE_LEFT={len(ds_files)}" + ("" if not ds_files else f" ({ds_files[:5]})"),
            (time.monotonic() - t0) * 1000,
        )
    )

    # 8. compileall
    t0 = time.monotonic()
    targets = [d for d in ("packages", "schemas", "scripts", "marketplace", "tests/v2") if (REPO_ROOT / d).exists()]
    r = _run([sys.executable, "-m", "compileall", "-q", *targets])
    checks.append(
        CheckResult(
            "python_compileall",
            r.returncode == 0,
            f"compiled {targets}" if r.returncode == 0 else (r.stdout + r.stderr).strip()[:300],
            (time.monotonic() - t0) * 1000,
        )
    )

    # 9. npm run build (apps/workbench)
    t0 = time.monotonic()
    r = _run(["npm", "run", "build"], cwd=WORKBENCH_ROOT, timeout=240)
    checks.append(
        CheckResult(
            "workbench_npm_build",
            r.returncode == 0,
            "next build rc=0" if r.returncode == 0 else (r.stdout + r.stderr)[-350:],
            (time.monotonic() - t0) * 1000,
        )
    )

    # 10. offline GraphQL & Pydantic self-check
    t0 = time.monotonic()
    code = (
        "from pydantic import ValidationError\n"
        "from schemas.contracts.core import DenominatorAuditRecord\n"
        "from sandbox.graphql_validator import validate_graphql_operation\n"
        "ok_q = validate_graphql_operation('query { shop { name } }')\n"
        "bad_m = validate_graphql_operation('mutation { productDelete(input: {id: \"gid://shopify/Product/1\"}) { deletedProductId } }')\n"
        "assert ok_q.valid is True, ok_q\n"
        "assert bad_m.valid is False, bad_m\n"
        "rec = DenominatorAuditRecord(tenant_id='t', store_id='s', baseline_count=10, scope_excluded_count=1, true_remediated_count=2, newly_introduced_count=1, current_open_count=8)\n"
        "assert rec.is_balanced is True\n"
        "failed = False\n"
        "try:\n"
        "    DenominatorAuditRecord(tenant_id='t', store_id='s', baseline_count=10, scope_excluded_count=0, true_remediated_count=0, newly_introduced_count=0, current_open_count=9)\n"
        "except ValidationError:\n"
        "    failed = True\n"
        "assert failed is True\n"
        "print('GRAPHQL_PYDANTIC_SELFCHECK_OK')\n"
    )
    r = _run([sys.executable, "-c", code], env=_env_with_pythonpath(SINGLE_BRAIN_PYTHONPATH))
    checks.append(
        CheckResult(
            "graphql_pydantic_selfcheck",
            r.returncode == 0 and "GRAPHQL_PYDANTIC_SELFCHECK_OK" in r.stdout,
            "PASS" if r.returncode == 0 else (r.stdout + r.stderr).strip()[:300],
            (time.monotonic() - t0) * 1000,
        )
    )

    # 11. Wave 8 packs/ 2 verticals + 2 brands contract & zero leak
    checks.append(_check_wave8_packs_contract_and_zero_leak())

    # 12. Wave 9 marketplace/ 14-skill sync, token budget & zero brand hardcode
    checks.append(_check_wave9_marketplace_sync_and_skills())

    return GateResult(
        gate_id="Gate 1",
        title="Single-Brain Cleanliness & Static Contracts",
        passed=all(c.passed for c in checks),
        duration_ms=(time.monotonic() - t_gate) * 1000,
        checks=checks,
    )


def _run_gate2(engines: dict[str, str]) -> GateResult:
    t_gate = time.monotonic()
    checks: list[CheckResult] = []
    counts: dict[str, int] = {}

    # tests/v2 grouped by wave (Wave 1-12 single-brain suite)
    wave_groups = ("wave1", "wave2", "wave3", "wave4", "wave5", "wave6", "wave7", "wave8", "wave9", "wave10", "wave11", "wave12")
    for wave in wave_groups:
        t0 = time.monotonic()
        mods = [
            f"tests.v2.{p.stem}"
            for p in sorted((REPO_ROOT / "tests" / "v2").glob(f"test_{wave}_*.py"))
        ]
        if not mods:
            counts[wave] = 0
            checks.append(CheckResult(f"unittest_{wave}", False, "no test files found", 0.0))
            continue
        r = _run(
            [sys.executable, "-m", "unittest", *mods],
            env=_env_with_pythonpath(SINGLE_BRAIN_PYTHONPATH),
            timeout=300,
        )
        n = _parse_ran_count(r.stdout + "\n" + r.stderr)
        counts[wave] = n
        checks.append(
            CheckResult(
                f"unittest_{wave}",
                r.returncode == 0 and n > 0,
                f"{n} tests ({len(mods)} files)" if r.returncode == 0 else f"rc={r.returncode} ({n}): {(r.stderr)[-300:]}",
                (time.monotonic() - t0) * 1000,
            )
        )

    counts["total"] = sum(counts.values())

    # TMP_PG16_EMPTY check
    t0 = time.monotonic()
    left_pg = sorted(str(p) for p in Path("/tmp").glob("abi_pg16_*"))
    checks.append(
        CheckResult(
            "tmp_pg16_empty",
            len(left_pg) == 0,
            "TMP_PG16_EMPTY" if not left_pg else f"leftover: {left_pg}",
            (time.monotonic() - t0) * 1000,
        )
    )

    # kb_baseline.py --check
    t0 = time.monotonic()
    r = _run([sys.executable, "scripts/kb_baseline.py", "--check"])
    checks.append(
        CheckResult(
            "kb_baseline_check",
            r.returncode == 0,
            r.stdout.strip()[:120] if r.returncode == 0 else (r.stdout + r.stderr).strip()[:250],
            (time.monotonic() - t0) * 1000,
        )
    )

    # scripts/v2/lark_daily_report.py --selftest (single-brain PYTHONPATH, zero src)
    t0 = time.monotonic()
    r = _run(
        [sys.executable, "scripts/v2/lark_daily_report.py", "--selftest"],
        env=_env_with_pythonpath(SINGLE_BRAIN_PYTHONPATH),
    )
    lark_out = (r.stdout + "\n" + r.stderr).strip()
    lark_ok = r.returncode == 0 and "15/15 绿" in lark_out
    checks.append(
        CheckResult(
            "lark_daily_report_selftest",
            lark_ok,
            f"{r.stdout.strip().splitlines()[-1] if r.stdout.strip() else 'ok'}" if lark_ok else lark_out[:250],
            (time.monotonic() - t0) * 1000,
        )
    )

    # Wave 8 dynamic CM3 floor (30.0% Momcozy PASS vs NordicAir BREACH) + m00 onboarding
    checks.extend(_check_wave8_cm3_and_onboarding())

    return GateResult(
        gate_id="Gate 2",
        title="Single-Brain Unit Suites, PG16 RLS & Baselines",
        passed=all(c.passed for c in checks),
        duration_ms=(time.monotonic() - t_gate) * 1000,
        checks=checks,
        metrics={"test_counts": counts, "engines": engines},
    )


def _run_gate3() -> GateResult:
    t_gate = time.monotonic()
    checks: list[CheckResult] = []

    # 1. 100% tracked + untracked secret scan (ZERO historical exemptions)
    t0 = time.monotonic()
    ls_tracked = _run(["git", "-c", "core.quotepath=false", "ls-files", "-z"])
    ls_untracked = _run(["git", "-c", "core.quotepath=false", "ls-files", "--others", "--exclude-standard", "-z"])
    tracked_files = sorted(f for f in ls_tracked.stdout.split("\0") if f.strip())
    untracked_files = sorted(f for f in ls_untracked.stdout.split("\0") if f.strip())
    tracked_files_scanned = len(tracked_files)
    all_scan_files = sorted(set(tracked_files) | set(untracked_files))
    secret_hits: list[str] = []
    pem_hits = 0

    if ls_tracked.returncode != 0 or ls_untracked.returncode != 0:
        secret_hits.append("git-ls-files-failed")

    seen_key_files: set[str] = set()
    for p in REPO_ROOT.rglob(KEY_EXT_GLOB):
        if any(part in EXCLUDED_DIRS for part in p.parts):
            continue
        rel = p.relative_to(REPO_ROOT).as_posix()
        seen_key_files.add(rel)
        pem_hits += 1
        secret_hits.append(f"KEY_FILE:{rel}")

    for rel in all_scan_files:
        if rel.lower().endswith(KEY_EXT) and rel not in seen_key_files:
            seen_key_files.add(rel)
            pem_hits += 1
            secret_hits.append(f"KEY_FILE:{rel}")
        p = REPO_ROOT / rel
        if p.is_symlink() or not p.is_file() or p.name in {".DS_Store", "package-lock.json"}:
            continue
        if any(part in EXCLUDED_DIRS for part in p.parts):
            continue
        with p.open("rb") as fh:
            head = fh.read(8192)
        if b"\0" in head:
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        if KEY_EXT_REF_RE.search(text):
            pem_hits += 1
            secret_hits.append(f"{rel} [key-ext-ref]")
        for label, pat in REAL_SECRET_PATTERNS:
            if pat.search(text):
                secret_hits.append(f"{rel} [{label}]")
        if rel.startswith("apps/") or (rel.startswith("deploy/v2/") and not rel.endswith(".sh")):
            for label, pat in LITERAL_APP_SECRET_PATTERNS:
                if label == "key-ext-ref":
                    continue
                if pat.search(text):
                    secret_hits.append(f"{rel} [{label}]")

    checks.append(
        CheckResult(
            "secret_scan_clean",
            len(secret_hits) == 0,
            (
                f"SECRET_SCAN_CLEAN (tracked={tracked_files_scanned}, pem_hits={pem_hits})"
                if not secret_hits
                else f"tracked={tracked_files_scanned} pem_hits={pem_hits} hits={secret_hits[:8]}"
            ),
            (time.monotonic() - t0) * 1000,
        )
    )

    # 2. control-plane AST zero mcp imports
    t0 = time.monotonic()
    mcp_hits = _scan_dir_for_mcp_imports(CONTROL_PLANE_ROOT)
    checks.append(
        CheckResult(
            "control_plane_zero_mcp",
            len(mcp_hits) == 0,
            "0 mcp imports" if not mcp_hits else f"violations: {mcp_hits}",
            (time.monotonic() - t0) * 1000,
        )
    )

    # 2b. operators + modules AST zero mcp/mcp_gateway imports
    t0 = time.monotonic()
    op_mod_mcp_hits = _scan_dir_for_mcp_imports(OPERATORS_ROOT) + _scan_dir_for_mcp_imports(MODULES_ROOT)
    checks.append(
        CheckResult(
            "operators_and_modules_zero_mcp",
            len(op_mod_mcp_hits) == 0,
            "0 mcp/mcp_gateway imports across packages/operators + packages/modules"
            if not op_mod_mcp_hits
            else f"violations: {op_mod_mcp_hits[:8]}",
            (time.monotonic() - t0) * 1000,
        )
    )

    # 3. public-portal tokens & noindex, nofollow
    t0 = time.monotonic()
    portal_ok = PUBLIC_PORTAL_INDEX.is_file()
    portal_issues: list[str] = []
    if not portal_ok:
        portal_issues.append("missing index.html")
    else:
        html = PUBLIC_PORTAL_INDEX.read_text(encoding="utf-8")
        if not re.search(r'name=["\']robots["\']\s+content=["\']noindex,\s*nofollow["\']', html, re.IGNORECASE):
            portal_issues.append("missing noindex, nofollow")
        for label, pat in LITERAL_APP_SECRET_PATTERNS:
            if pat.search(html):
                portal_issues.append(label)
        if re.search(r"https?://", html, re.IGNORECASE):
            portal_issues.append("external URL detected")
    checks.append(
        CheckResult(
            "public_portal_baseline",
            len(portal_issues) == 0,
            "noindex,nofollow + 0 tokens + offline" if not portal_issues else str(portal_issues),
            (time.monotonic() - t0) * 1000,
        )
    )

    # 4. deploy/v2 container hardening
    t0 = time.monotonic()
    compose_path = DEPLOY_V2_ROOT / "docker-compose.v2.yml"
    nginx_path = DEPLOY_V2_ROOT / "nginx-workbench-sse.conf"
    egress_path = DEPLOY_V2_ROOT / "egress-allowlist.conf"
    dep_issues: list[str] = []
    if not (compose_path.is_file() and nginx_path.is_file() and egress_path.is_file()):
        dep_issues.append("missing deploy/v2 config files")
    else:
        data = yaml.safe_load(compose_path.read_text(encoding="utf-8")) or {}
        svcs = data.get("services") or {}
        nets = data.get("networks") or {}
        for svc in ("workbench", "control-plane", "orchestrator", "sandbox", "egress"):
            cfg = svcs.get(svc) or {}
            if not cfg.get("user") or str(cfg.get("user")).startswith(("0", "root")):
                dep_issues.append(f"{svc}:root")
            if cfg.get("read_only") is not True:
                dep_issues.append(f"{svc}:rw")
            if "ALL" not in [str(x).upper() for x in (cfg.get("cap_drop") or [])]:
                dep_issues.append(f"{svc}:no-cap-drop")
            if not any("no-new-privileges:true" in str(x) for x in (cfg.get("security_opt") or [])):
                dep_issues.append(f"{svc}:no-nnp")
        if (nets.get("internal_net") or {}).get("internal") is not True:
            dep_issues.append("internal_net_not_internal")
        egress_attached = [
            name
            for name, cfg in svcs.items()
            if isinstance(cfg, dict) and "egress_net" in (cfg.get("networks") or [])
        ]
        if egress_attached != ["egress"]:
            dep_issues.append(f"egress_net:{egress_attached}")
        nt = nginx_path.read_text(encoding="utf-8")
        if not re.search(r"proxy_buffering\s+off\s*;", nt) or not re.search(r"X-Accel-Buffering[\"']?\s+[\"']?no[\"']?", nt):
            dep_issues.append("nginx_sse_headers")
        et = egress_path.read_text(encoding="utf-8")
        if ".myshopify.com" not in et or not re.search(r"(DEFAULT_POLICY\s*=\s*DENY|deny\s+all)", et, re.IGNORECASE):
            dep_issues.append("egress_allowlist")
    checks.append(
        CheckResult(
            "deploy_v2_hardening",
            len(dep_issues) == 0,
            "5 hardened services + 3 isolated nets + SSE + allowlist" if not dep_issues else str(dep_issues),
            (time.monotonic() - t0) * 1000,
        )
    )

    # 4b. 5 hardened Dockerfiles check
    t0 = time.monotonic()
    df_dir = DEPLOY_V2_ROOT / "dockerfiles"
    df_services = ("workbench", "control-plane", "orchestrator", "sandbox", "egress")
    df_issues: list[str] = []
    for svc in df_services:
        df_path = df_dir / f"{svc}.Dockerfile"
        if not df_path.is_file():
            df_issues.append(f"{svc}:missing")
            continue
        df_text = df_path.read_text(encoding="utf-8")
        from_lines = [
            re.match(r"^FROM\s+(?:--platform=\S+\s+)?(\S+)", line.strip(), flags=re.IGNORECASE)
            for line in df_text.splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        bases = [m.group(1) for m in from_lines if m is not None]
        if len(bases) < 2:
            df_issues.append(f"{svc}:not-multistage")
        for ref in bases:
            if ":" not in ref or ref.rsplit(":", 1)[1].strip().lower() in ("", "latest"):
                df_issues.append(f"{svc}:unpinned-base:{ref}")
        user_lines = [
            line.strip()
            for line in df_text.splitlines()
            if re.match(r"^USER\s+", line.strip(), flags=re.IGNORECASE)
        ]
        if not user_lines or user_lines[-1].split(None, 1)[1].strip() != "10001:10001":
            df_issues.append(f"{svc}:non-10001-user")
        if not re.search(r"^HEALTHCHECK\s+", df_text, flags=re.MULTILINE | re.IGNORECASE):
            df_issues.append(f"{svc}:missing-healthcheck")
        if DOCKERFILE_FORBIDDEN_COPY_RE.search(df_text):
            df_issues.append(f"{svc}:forbidden-legacy-copy")
        for label, pat in (*REAL_SECRET_PATTERNS, *LITERAL_APP_SECRET_PATTERNS):
            if pat.search(df_text):
                df_issues.append(f"{svc}:secret-literal:{label}")
    checks.append(
        CheckResult(
            "dockerfiles_5_hardening",
            len(df_issues) == 0,
            "5/5 Dockerfiles pinned + USER 10001:10001 + HEALTHCHECK + 0 secrets + 0 legacy COPY" if not df_issues else str(df_issues[:8]),
            (time.monotonic() - t0) * 1000,
        )
    )

    # 4c. Shadow preflight offline dry-run
    t0 = time.monotonic()
    preflight_script = REPO_ROOT / "scripts" / "v2" / "shadow_preflight.py"
    if not preflight_script.is_file():
        checks.append(CheckResult("shadow_preflight_dry_run", False, f"Missing {preflight_script}", (time.monotonic() - t0) * 1000))
    else:
        pr = _run([sys.executable, str(preflight_script), "--offline-dry-run"], timeout=60)
        pr_out = pr.stdout.strip()
        pf_ok = pr.returncode == 0 and "GO" in pr_out
        verdict_lines = [ln.strip() for ln in pr_out.splitlines() if "VERDICT:" in ln]
        summary_line = verdict_lines[-1] if verdict_lines else (pr_out.splitlines()[-1] if pr_out else pr.stderr.strip()[:200])
        checks.append(
            CheckResult(
                "shadow_preflight_dry_run",
                pf_ok,
                summary_line if pf_ok else f"rc={pr.returncode} out={summary_line}",
                (time.monotonic() - t0) * 1000,
            )
        )

    # 5. apps/ zero pure white / gradients / as any / jargon
    t0 = time.monotonic()
    style_hits: list[str] = []
    jargon_hits: list[str] = []
    for p in sorted(APPS_ROOT.rglob("*")):
        if not p.is_file() or any(part in EXCLUDED_DIRS for part in p.parts):
            continue
        if p.name in {"package-lock.json", ".DS_Store"} or p.suffix.lower() not in TEXT_SUFFIXES:
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        rel = p.relative_to(REPO_ROOT)
        for label, pat in FORBIDDEN_STYLE_AND_TYPE:
            if pat.search(text):
                style_hits.append(f"{rel}[{label}]")
        if "apps/workbench/src/components/" in rel.as_posix() or p == PUBLIC_PORTAL_INDEX:
            for label, pat in FORBIDDEN_JARGON:
                if pat.search(text):
                    jargon_hits.append(f"{rel}[{label}]")
    checks.append(
        CheckResult(
            "apps_visual_and_anti_jargon",
            len(style_hits) == 0 and len(jargon_hits) == 0,
            "0 white/gradient/as-any/jargon" if not (style_hits or jargon_hits) else f"style={style_hits[:5]} jargon={jargon_hits[:5]}",
            (time.monotonic() - t0) * 1000,
        )
    )

    # 6. Wave 8 workbench components zero brand hardcoding
    checks.append(_check_workbench_components_zero_brand_hardcode())

    # 7. Wave 8 nordic-home-demo static public portal build & zero leak
    checks.append(_check_public_portal_nordic_zero_leak())

    return GateResult(
        gate_id="Gate 3",
        title="100% Tracked-File Secret Scan, Container Hardening & Visual/Anti-Jargon",
        passed=all(c.passed for c in checks),
        duration_ms=(time.monotonic() - t_gate) * 1000,
        checks=checks,
        metrics={
            "tracked_files_scanned": tracked_files_scanned,
            "untracked_files_scanned": len(untracked_files),
            "pem_hits": pem_hits,
        },
    )


def _smoke_next_mode(base_url: str, mode_name: str) -> tuple[list[CheckResult], dict[str, Any]]:
    checks: list[CheckResult] = []
    evidence: dict[str, Any] = {}
    hdrs = {"x-tenant-id": "tnt_momcozy", "x-store-id": "str_momcozy_us"}

    # 7 page routes -> HTTP 200
    t0 = time.monotonic()
    bad_pages: list[str] = []
    for route in SEVEN_ROUTES:
        code, _ = _http_request(f"{base_url}{route}", timeout=15.0)
        if code != 200:
            bad_pages.append(f"{route}:{code}")
    checks.append(
        CheckResult(
            f"{mode_name}_7_pages",
            len(bad_pages) == 0,
            "7/7 HTTP 200" if not bad_pages else str(bad_pages),
            (time.monotonic() - t0) * 1000,
        )
    )

    # Screen 14 strategy-media GET + package-draft valid (200) & invalid (422)
    t0 = time.monotonic()
    code_get, body_get = _http_request(f"{base_url}/api/v2/catalog/strategy-media", headers=hdrs)
    code_ok, body_ok = _http_request(
        f"{base_url}/api/v2/catalog/strategy-media/package-draft",
        method="POST",
        headers=hdrs,
        body={},
    )
    code_bad, _ = _http_request(
        f"{base_url}/api/v2/catalog/strategy-media/package-draft",
        method="POST",
        headers=hdrs,
        body={
            "core_selling_point": "极速治愈; 全球第一; 100%防漏",
            "video_durations_sec": [20.0],
        },
    )
    s14_ok = False
    s14_detail = f"get={code_get} draft_ok={code_ok} draft_bad={code_bad}"
    if code_get == 200 and code_ok == 200 and code_bad == 422:
        sm = json.loads(body_get)
        dr = json.loads(body_ok)
        dc = sm.get("decision_cards") or {}
        pm_raw = sm.get("pricing_matrix") or []
        pm_norm = [
            {
                "role": row.get("role"),
                "sku": row.get("sku"),
                "cost_and_fulfillment_display": row.get("cost_and_fulfillment_display"),
                "breakeven_display": row.get("breakeven_display"),
                "target_price_display": row.get("target_price_display"),
                "after_coupon_price_display": row.get("after_coupon_price_display"),
                "net_margin_pct": row.get("net_margin_pct"),
                "net_margin_display": row.get("net_margin_display"),
                "below_floor": row.get("below_floor"),
            }
            for row in pm_raw
            if isinstance(row, dict)
        ]
        main_row = next((r for r in pm_norm if r.get("role") == "MAIN"), pm_norm[0] if pm_norm else {})
        evidence["strategy_media"] = {
            "opportunity_band": dc.get("opportunity_band_display"),
            "breakeven_and_target": dc.get("breakeven_and_target_display"),
            "breakeven_price": dc.get("breakeven_price"),
            "target_price": dc.get("target_price"),
            "cm3_floor_pct": dc.get("cm3_floor_pct"),
            "main_net_margin": main_row.get("net_margin_pct"),
            "main_net_margin_display": main_row.get("net_margin_display"),
            "pricing_matrix": pm_norm,
            "draft_status": dr.get("draft_status"),
            "pending_count_after": dr.get("pending_count"),
        }
        s14_ok = (
            len(pm_raw) == 4
            and len(sm.get("main_images", [])) == 9
            and len(sm.get("short_videos", [])) == 3
            and dr.get("draft_status") == "DRAFT"
            and dr.get("status") == "DRAFT_PROPOSAL_CREATED"
        )
    checks.append(
        CheckResult(
            f"{mode_name}_screen14_api",
            s14_ok,
            f"{s14_detail} main_cm3={evidence.get('strategy_media', {}).get('main_net_margin_display')}",
            (time.monotonic() - t0) * 1000,
        )
    )

    # sop-search?q=CE
    t0 = time.monotonic()
    code_ce, body_ce = _http_request(f"{base_url}/api/v2/governance/sop-search?q=CE", headers=hdrs)
    ce_ok = False
    if code_ce == 200:
        ce_data = json.loads(body_ce)
        sop_items = ce_data.get("sop_items")
        comp_rules = ce_data.get("compliance_rules")
        item_count = ce_data.get("item_count") if isinstance(ce_data.get("item_count"), int) else (
            len(sop_items) if isinstance(sop_items, list) else 0
        )
        basis_count = ce_data.get("basis_card_count") if isinstance(ce_data.get("basis_card_count"), int) else (
            len(comp_rules) if isinstance(comp_rules, list) else 0
        )
        total_matches = ce_data.get("total_matches") if isinstance(ce_data.get("total_matches"), int) else (
            item_count + basis_count
        )
        evidence["sop_ce"] = {
            "item_count": item_count,
            "basis_card_count": basis_count,
            "total_matches": total_matches,
            "sop_ids": [i.get("sop_id") or i.get("id") for i in (sop_items or [])] if isinstance(sop_items, list) else [],
            "rule_ids": [r.get("rule_id") or r.get("card_id") for r in (comp_rules or [])] if isinstance(comp_rules, list) else [],
        }
        ce_ok = item_count > 0 and basis_count > 0
    checks.append(
        CheckResult(
            f"{mode_name}_sop_search_ce",
            ce_ok,
            f"code={code_ce} {evidence.get('sop_ce', {})}",
            (time.monotonic() - t0) * 1000,
        )
    )

    # #MC-98421 in fulfillment/overview + order action
    t0 = time.monotonic()
    code_ff, body_ff = _http_request(f"{base_url}/api/v2/fulfillment/overview", headers=hdrs)
    has_mc = code_ff == 200 and "#MC-98421" in body_ff
    encoded_oid = urllib.parse.quote("#MC-98421", safe="")
    code_act, body_act = _http_request(
        f"{base_url}/api/v2/fulfillment/orders/{encoded_oid}/action",
        method="POST",
        headers=hdrs,
        body={"action": "HOLD", "note": "wave5 gate4 smoke"},
    )
    act_oid = None
    if code_act == 200:
        act_oid = json.loads(body_act).get("order_id")
    evidence["order_action"] = {"has_mc98421": has_mc, "status": code_act, "order_id": act_oid}
    checks.append(
        CheckResult(
            f"{mode_name}_order_mc98421",
            has_mc and code_act == 200 and act_oid == "#MC-98421",
            f"overview_has={has_mc} act_code={code_act} order_id={act_oid!r}",
            (time.monotonic() - t0) * 1000,
        )
    )

    # Wave 8: nordic-home-demo Screen 14 (32.0% floor, 0 Momcozy leak) + cross-brand 403
    t0 = time.monotonic()
    na_hdrs = {
        "x-tenant-id": "tnt_nordic_home",
        "x-brand-id": "nordic-home-demo",
        "x-store-id": "str_nordic_us",
    }
    code_na, body_na = _http_request(f"{base_url}/api/v2/catalog/strategy-media", headers=na_hdrs)
    code_403_a, _ = _http_request(
        f"{base_url}/api/v2/stores",
        headers={"x-tenant-id": "tnt_momcozy", "x-store-id": "str_nordic_us"},
    )
    code_403_b, _ = _http_request(
        f"{base_url}/api/v2/stores",
        headers={"x-brand-id": "nordic-home-demo", "x-tenant-id": "tnt_momcozy", "x-store-id": "str_momcozy_us"},
    )
    na_ok = False
    na_leak = -1
    if code_na == 200:
        na_sm = json.loads(body_na)
        na_dc = na_sm.get("decision_cards") or {}
        na_pm = na_sm.get("pricing_matrix") or []
        na_main = next((r for r in na_pm if isinstance(r, dict) and r.get("role") == "MAIN"), {})
        na_leak = len(WAVE8_PORTAL_LEAK_RE.findall(body_na))
        evidence["nordic_strategy_media"] = {
            "cm3_floor_pct": na_dc.get("cm3_floor_pct"),
            "main_net_margin": na_main.get("net_margin_pct"),
            "leak_hits": na_leak,
            "cross_brand_403": [code_403_a, code_403_b],
        }
        na_ok = (
            na_dc.get("cm3_floor_pct") == 32.0
            and na_main.get("net_margin_pct") == 37.1
            and na_leak == 0
            and code_403_a == 403
            and code_403_b == 403
        )
    checks.append(
        CheckResult(
            f"{mode_name}_nordic_and_403",
            na_ok,
            f"na_sm={code_na} floor={evidence.get('nordic_strategy_media', {}).get('cm3_floor_pct')} "
            f"cm3={evidence.get('nordic_strategy_media', {}).get('main_net_margin')} "
            f"leak={na_leak} cross_403={code_403_a}/{code_403_b}",
            (time.monotonic() - t0) * 1000,
        )
    )
    return checks, evidence


def _run_gate4(
    engines: dict[str, str],
    *,
    native_browser: bool = False,
    nordic_screenshot: Path | None = None,
) -> GateResult:
    t_gate = time.monotonic()
    checks: list[CheckResult] = []
    next_bin = WORKBENCH_ROOT / "node_modules" / ".bin" / "next"
    if not next_bin.is_file():
        return GateResult(
            gate_id="Gate 4",
            title="Dual-Endpoint 4-Mode & E2E",
            passed=False,
            duration_ms=(time.monotonic() - t_gate) * 1000,
            checks=[CheckResult("next_bin", False, f"Missing {next_bin}")],
        )

    sa_ev: dict[str, Any] = {}
    lp_ev: dict[str, Any] = {}
    procs: list[subprocess.Popen[str]] = []

    def _cleanup_all() -> None:
        for p in procs:
            _stop_proc(p)

    atexit.register(_cleanup_all)

    # 1. STANDALONE mode
    try:
        sa_port = _find_free_port()
        sa_env = os.environ.copy()
        sa_env.pop("CONTROL_PLANE_URL", None)
        sa_proc = subprocess.Popen(
            [str(next_bin), "start", "-H", "127.0.0.1", "-p", str(sa_port)],
            cwd=str(WORKBENCH_ROOT),
            env=sa_env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        procs.append(sa_proc)
        sa_url = f"http://127.0.0.1:{sa_port}"
        if not _wait_http(f"{sa_url}/cockpit", timeout_sec=30.0):
            checks.append(CheckResult("standalone_boot", False, "next start standalone failed to bind"))
        else:
            sa_checks, sa_ev = _smoke_next_mode(sa_url, "standalone")
            checks.extend(sa_checks)
    finally:
        for p in procs:
            _stop_proc(p)
        procs.clear()

    # 2. LIVE_PROXY mode with real FastAPI control-plane subprocess
    try:
        cp_port = _find_free_port()
        lp_port = _find_free_port()
        cp_env = _env_with_pythonpath(SINGLE_BRAIN_PYTHONPATH)
        cp_env.pop("DATABASE_URL", None)
        cp_proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "control_plane.app:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(cp_port),
            ],
            cwd=str(REPO_ROOT),
            env=cp_env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            start_new_session=True,
        )
        procs.append(cp_proc)
        cp_url = f"http://127.0.0.1:{cp_port}"
        if not _wait_http(f"{cp_url}/healthz", timeout_sec=20.0):
            checks.append(CheckResult("live_proxy_cp_boot", False, "uvicorn control_plane.app:app failed to bind"))
        else:
            lp_env = os.environ.copy()
            lp_env["CONTROL_PLANE_URL"] = cp_url
            lp_proc = subprocess.Popen(
                [str(next_bin), "start", "-H", "127.0.0.1", "-p", str(lp_port)],
                cwd=str(WORKBENCH_ROOT),
                env=lp_env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                start_new_session=True,
            )
            procs.append(lp_proc)
            lp_url = f"http://127.0.0.1:{lp_port}"
            if not _wait_http(f"{lp_url}/cockpit", timeout_sec=30.0):
                checks.append(CheckResult("live_proxy_next_boot", False, "next start live_proxy failed to bind"))
            else:
                lp_checks, lp_ev = _smoke_next_mode(lp_url, "live_proxy")
                checks.extend(lp_checks)
    finally:
        for p in procs:
            _stop_proc(p)
        procs.clear()

    # 3. Cross-mode parity assertions
    t0 = time.monotonic()
    sa_ce = sa_ev.get("sop_ce", {})
    lp_ce = lp_ev.get("sop_ce", {})
    sa_ord = sa_ev.get("order_action", {})
    lp_ord = lp_ev.get("order_action", {})
    sa_sm = sa_ev.get("strategy_media", {})
    lp_sm = lp_ev.get("strategy_media", {})
    ce_parity = (
        isinstance(sa_ce.get("item_count"), int)
        and sa_ce.get("item_count", 0) > 0
        and sa_ce.get("item_count") == lp_ce.get("item_count")
    )
    ord_parity = (
        sa_ord.get("has_mc98421") is True
        and lp_ord.get("has_mc98421") is True
        and sa_ord.get("order_id") == "#MC-98421"
        and lp_ord.get("order_id") == "#MC-98421"
    )
    sa_cm3 = sa_sm.get("main_net_margin")
    lp_cm3 = lp_sm.get("main_net_margin")
    cm3_parity = (
        sa_cm3 == 29.4
        and lp_cm3 == 29.4
        and sa_sm.get("opportunity_band") == lp_sm.get("opportunity_band")
        and sa_sm.get("breakeven_and_target") == lp_sm.get("breakeven_and_target")
        and len(sa_sm.get("pricing_matrix") or []) == 4
        and sa_sm.get("pricing_matrix") == lp_sm.get("pricing_matrix")
    )
    cm3_diff = round(abs(float(sa_cm3 or 0.0) - float(lp_cm3 or 0.0)), 2)
    checks.append(
        CheckResult(
            "dual_mode_parity",
            ce_parity and ord_parity and cm3_parity,
            f"main_cm3={sa_cm3}/{lp_cm3} (diff={cm3_diff}pp) matrix_match={sa_sm.get('pricing_matrix') == lp_sm.get('pricing_matrix')} | sop_ce={sa_ce.get('item_count')}/{lp_ce.get('item_count')} | order={sa_ord.get('order_id')}/{lp_ord.get('order_id')}",
            (time.monotonic() - t0) * 1000,
        )
    )

    # 4. Checkout E2E delta <= 0.01
    t0 = time.monotonic()
    e2e_code = (
        "import json\n"
        "from sandbox import CheckoutE2EScenario, run_checkout_e2e_verification\n"
        "rep = run_checkout_e2e_verification(CheckoutE2EScenario())\n"
        "ps = rep.pricing_summary\n"
        "delta = abs(float(ps.get('total_error', ps.get('delta', 0.0))))\n"
        "print(json.dumps({'passed': rep.passed, 'runner': rep.runner, 'delta': delta, 'summary': ps}))\n"
    )
    r = _run([sys.executable, "-c", e2e_code], env=_env_with_pythonpath(SINGLE_BRAIN_PYTHONPATH))
    e2e_ok = False
    e2e_detail = (r.stdout + r.stderr).strip()[:250]
    if r.returncode == 0 and r.stdout.strip():
        data = json.loads(r.stdout.strip().splitlines()[-1])
        e2e_ok = bool(data.get("passed")) and float(data.get("delta", 99.0)) <= 0.01
        e2e_detail = f"runner={data.get('runner')} passed={data.get('passed')} delta={data.get('delta')}"
    checks.append(CheckResult("checkout_e2e_delta", e2e_ok, e2e_detail, (time.monotonic() - t0) * 1000))

    # 5. 4-mode UI verifier engine (Light/Dark + 1440x900/390x844)
    t0 = time.monotonic()
    r = _run(
        [
            sys.executable,
            "-m",
            "unittest",
            "tests.v2.test_wave5_release_gates_and_containers.TestWave5DualEndpoint4ModeAndCompliance.test_four_mode_contract_verifier",
        ],
        env=_env_with_pythonpath(SINGLE_BRAIN_PYTHONPATH),
    )
    checks.append(
        CheckResult(
            "four_mode_ui_check",
            r.returncode == 0,
            f"engine={engines['ui_verifier_engine']} rc={r.returncode}",
            (time.monotonic() - t0) * 1000,
        )
    )

    native_browser_ev: dict[str, Any] = {"enabled": native_browser}
    if native_browser:
        t0 = time.monotonic()
        nb_report_path = Path("/tmp/abi_w6_artifacts/browser_e2e_report.json")
        nb_script = REPO_ROOT / "scripts" / "v2" / "verify_browser_e2e.py"
        nb_cmd = [
            sys.executable,
            str(nb_script),
            "--artifacts-dir",
            "/tmp/abi_w6_artifacts",
            "--report-json",
            str(nb_report_path),
        ]
        if nordic_screenshot is not None:
            nb_cmd.extend(["--nordic-screenshot", str(nordic_screenshot)])
        r = _run(
            nb_cmd,
            env=_env_with_pythonpath(SINGLE_BRAIN_PYTHONPATH),
            timeout=240,
        )
        nb_ok = False
        nb_detail = (r.stdout + r.stderr).strip()[-300:]
        if r.returncode == 0 and nb_report_path.is_file():
            rep = json.loads(nb_report_path.read_text(encoding="utf-8"))
            renders = rep.get("renders") or []
            flows = rep.get("interactive_flows") or []
            ck = rep.get("checkout_e2e") or {}
            ck_ps = ck.get("pricing_summary") or {}
            renders_passed = sum(1 for item in renders if item.get("passed"))
            flows_passed = sum(1 for item in flows if item.get("passed"))
            brand_flow = next(
                (f for f in flows if f.get("name") == "brand_switch_momcozy_to_nordic_zero_leak"),
                {},
            )
            brand_metrics = brand_flow.get("metrics") or {}
            brand_flow_ok = (
                bool(brand_flow.get("passed"))
                and int(brand_metrics.get("cockpit_momcozy_hits", -1)) == 0
                and int(brand_metrics.get("cockpit_pump_hits", -1)) == 0
                and int(brand_metrics.get("catalog_momcozy_hits", -1)) == 0
                and int(brand_metrics.get("catalog_pump_hits", -1)) == 0
                and int(brand_metrics.get("overflow", -1)) == 0
                and int(brand_metrics.get("asideWidth", -1)) == 232
                and int(brand_metrics.get("navCount", -1)) == 6
                and int(brand_metrics.get("sidebar_wrap", -1)) == 0
                and int(brand_metrics.get("console_err", -1)) == 0
            )
            overflow_count = sum(
                1
                for item in renders
                if int((item.get("metrics") or {}).get("scrollWidth", 0))
                > int((item.get("metrics") or {}).get("innerWidth", 0))
                or any(str(f).startswith("horizontal_overflow:") for f in (item.get("failures") or []))
            )
            console_err_count = sum(int(item.get("console_error_count", 0)) for item in renders)
            page_err_count = sum(int(item.get("page_error_count", 0)) for item in renders)
            sidebar_wrap_count = sum(
                sum(
                    1
                    for link in ((item.get("metrics") or {}).get("navHeights") or [])
                    if int(link.get("clientHeight", 0)) > 44
                )
                for item in renders
                if str(item.get("mode", "")).startswith("desktop_")
            )
            ck_ok = (
                ck.get("runner") == "playwright_chromium"
                and ck.get("passed") is True
                and float(ck_ps.get("total_error", 99.0)) == 0.0
                and int(ck_ps.get("js_error_count", -1)) == 0
            )
            nb_ok = (
                bool(rep.get("passed"))
                and len(renders) == 32
                and renders_passed == 32
                and overflow_count == 0
                and console_err_count == 0
                and page_err_count == 0
                and sidebar_wrap_count == 0
                and len(flows) == 5
                and flows_passed == 5
                and brand_flow_ok
                and ck_ok
            )
            native_browser_ev = {
                "enabled": True,
                "passed": nb_ok,
                "renders_passed": renders_passed,
                "renders_total": len(renders),
                "horizontal_overflow_count": overflow_count,
                "console_error_count": console_err_count,
                "page_error_count": page_err_count,
                "desktop_sidebar_wrap_count": sidebar_wrap_count,
                "interactive_flows_passed": flows_passed,
                "interactive_flows_total": len(flows),
                "brand_switch_flow": brand_metrics,
                "nordic_screenshot": (rep.get("summary") or {}).get("nordic_screenshot"),
                "checkout_e2e_runner": ck.get("runner"),
                "checkout_e2e_passed": ck.get("passed"),
                "checkout_e2e_total_error": ck_ps.get("total_error"),
                "checkout_e2e_js_error_count": ck_ps.get("js_error_count"),
                "checkout_e2e_duration_ms": ck.get("duration_ms"),
                "duration_ms": rep.get("duration_ms"),
            }
            nb_detail = (
                f"renders={renders_passed}/{len(renders)} overflow={overflow_count} "
                f"console_err={console_err_count} page_err={page_err_count} "
                f"sidebar_wrap={sidebar_wrap_count} flows={flows_passed}/{len(flows)} "
                f"nordic_leak={brand_metrics.get('cockpit_momcozy_hits')}/{brand_metrics.get('cockpit_pump_hits')}/"
                f"{brand_metrics.get('catalog_momcozy_hits')}/{brand_metrics.get('catalog_pump_hits')} "
                f"checkout={ck.get('runner')}(passed={ck.get('passed')},err={ck_ps.get('total_error')},js={ck_ps.get('js_error_count')})"
            )
        checks.append(CheckResult("native_browser_4mode_e2e", nb_ok, nb_detail, (time.monotonic() - t0) * 1000))

    return GateResult(
        gate_id="Gate 4",
        title="Dual-Endpoint 4-Mode & E2E",
        passed=all(c.passed for c in checks),
        duration_ms=(time.monotonic() - t_gate) * 1000,
        checks=checks,
        metrics={"engines": engines, "standalone": sa_ev, "live_proxy": lp_ev, "native_browser": native_browser_ev},
    )


def _run_gate5() -> GateResult:
    t_gate = time.monotonic()
    checks: list[CheckResult] = []
    pid = os.getpid()

    # 1. PG16 Reversible WAL (L2 + L3 ORDER_RISK_TAG) + denominator conservation + dual idempotent migration
    pg_dir = Path(f"/tmp/abi_pg16_w5_gate5_{pid}")
    pg_data = pg_dir / "data"
    pg_started = False
    pg_ctl_bin = ""
    t0 = time.monotonic()
    try:
        for p in SINGLE_BRAIN_PYTHONPATH.split(os.pathsep):
            if p not in sys.path:
                sys.path.insert(0, p)
        from fastapi.testclient import TestClient  # type: ignore[import-not-found]
        from control_plane.app import create_app  # type: ignore[import-not-found]
        from control_plane.context import RequestTenantStoreContext  # type: ignore[import-not-found]
        from control_plane.db import canonical_state_hash, connect_pg, find_pg16_binary  # type: ignore[import-not-found]
        from control_plane.repository import PostgresControlPlaneRepository  # type: ignore[import-not-found]

        initdb_bin = find_pg16_binary("initdb")
        pg_ctl_bin = find_pg16_binary("pg_ctl")
        psql_bin = find_pg16_binary("psql")

        shutil.rmtree(pg_dir, ignore_errors=True)
        pg_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(pg_dir, 0o700)
        _run([initdb_bin, "-D", str(pg_data), "-U", "postgres", "--auth=trust", "--encoding=UTF8", "--locale=C"])
        with (pg_data / "postgresql.conf").open("a", encoding="utf-8") as fh:
            fh.write(f"\nlisten_addresses = ''\nunix_socket_directories = '{pg_dir}'\nfsync = off\nfull_page_writes = off\nsynchronous_commit = off\n")
        _run([pg_ctl_bin, "-D", str(pg_data), "-l", str(pg_dir / "pg.log"), "-w", "start"])
        pg_started = True
        db_name = "abi_w5_gate5"
        _run([psql_bin, "-h", str(pg_dir), "-U", "postgres", "-d", "postgres", "-v", "ON_ERROR_STOP=1", "-c", f"CREATE DATABASE {db_name};"])
        # Dual migration pass (0001 + 0002 + 0003 idempotency)
        for mig in (MIGRATION_0001, MIGRATION_0002, MIGRATION_0003) * 2:
            res = _run([psql_bin, "-h", str(pg_dir), "-U", "postgres", "-d", db_name, "-v", "ON_ERROR_STOP=1", "-f", str(mig)])
            if res.returncode != 0:
                raise RuntimeError(f"Migration failed on {mig.name}: {res.stderr}")

        admin_dsn = f"host={pg_dir} dbname={db_name} user=postgres"
        rt_dsn = f"host={pg_dir} dbname={db_name} user=abi_app_runtime"
        conn = connect_pg(admin_dsn)
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE ROLE abi_app_runtime LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
                    GRANT USAGE ON SCHEMA public TO abi_app_runtime;
                    GRANT SELECT, INSERT, UPDATE ON tenants, brands, stores, waitpoints, policy_field_exceptions, proposals TO abi_app_runtime;
                    GRANT SELECT, INSERT ON ledger_mutations, proposal_review_notes, audit_denominator_ledger TO abi_app_runtime;
                    GRANT SELECT, INSERT, UPDATE ON ai_call_traces, empirical_knowledge_entries TO abi_app_runtime;
                    """
                )
            conn.commit()
        finally:
            conn.close()

        repo = PostgresControlPlaneRepository(rt_dsn)
        repo.seed_benchmark()
        ctx = RequestTenantStoreContext(
            tenant_id="tnt_momcozy",
            store_id="str_momcozy_us",
            brand_id="brd_momcozy",
            myshopify_domain="momcozy-us.myshopify.com",
        )
        gates = [
            {"gate_code": gc, "passed": True, "detail": "gate5"}
            for gc in ("INTAKE_COMPLIANCE", "FINANCE_BOUNDARY", "SANDBOX_DIFF", "E2E_READBACK")
        ]
        evidences = [{"evidence_id": "ev-g5-r", "grade": "R", "source": "gate5", "summary": "verified"}]
        before_l2 = {"order_id": "#MC-98421", "risk_tag": "none"}
        after_l2 = {"order_id": "#MC-98421", "risk_tag": "HIGH_RISK_HOLD"}
        l2_prop = repo.create_proposal(
            ctx,
            {
                "proposal_id": "PROP-G5-L2",
                "entity_gid": "gid://shopify/Order/9842100",
                "title": "Gate 5 L2 ORDER_RISK_TAG WAL test",
                "autonomy_level": "L2",
                "dry_run_diff_json": {"op": "replace", "field": "risk_tag", "before": "none", "after": "HIGH_RISK_HOLD"},
                "gate_results_json": gates,
                "evidences_json": evidences,
                "before_snapshot_json": before_l2,
                "after_snapshot_json": after_l2,
            },
        )
        l2_res = repo.approve_proposal(ctx, l2_prop["proposal_id"], idempotency_key="g5-l2-approve", actor_id="gate5")
        l2_mut = l2_res.get("mutation") or {}
        l2_mut_id = str(l2_mut.get("mutation_id") or l2_res.get("readback_mutation_id") or l2_res.get("mutation_id"))
        l2_rb = repo.rollback_mutation(ctx, l2_mut_id, idempotency_key="g5-l2-rollback", actor_id="gate5", reason="gate5 check")
        l2_expected_hash = canonical_state_hash(before_l2)
        l2_rb_hash = str((l2_rb.get("rollback_mutation") or {}).get("after_state_hash") or l2_rb.get("after_state_hash") or "")
        l2_ok = bool(l2_rb.get("hash_verified")) and l2_rb_hash == l2_expected_hash

        # L3 ORDER_RISK_TAG write -> readback -> rollback
        before_l3 = {"order_id": "#MC-98422", "risk_tag": "none"}
        after_l3 = {"order_id": "#MC-98422", "risk_tag": "ORDER_RISK_TAG_AUTO"}
        l3_res = repo.l3_auto_execute(
            ctx,
            idempotency_key="g5-l3-exec",
            action_type="ORDER_RISK_TAG",
            proposal_id="PROP-G5-L3",
            entity_gid="gid://shopify/Order/9842200",
            title="Gate 5 L3 ORDER_RISK_TAG routine test",
            dry_run_diff={"op": "add", "field": "risk_tag", "value": "ORDER_RISK_TAG_AUTO"},
            gate_results=gates,
            evidences=evidences,
            before_snapshot=before_l3,
            after_snapshot=after_l3,
            cm3_impact={"after_cm3_pct": 31.5},
            actor_id="routine_l3_gate5",
        )
        l3_mut = l3_res.get("mutation") or {}
        l3_mut_id = str(l3_mut.get("mutation_id") or l3_res.get("readback_mutation_id") or l3_res.get("mutation_id"))
        l3_rb = repo.rollback_mutation(ctx, l3_mut_id, idempotency_key="g5-l3-rollback", actor_id="gate5", reason="gate5 l3 rb")
        l3_expected_hash = canonical_state_hash(before_l3)
        l3_rb_hash = str((l3_rb.get("rollback_mutation") or {}).get("after_state_hash") or l3_rb.get("after_state_hash") or "")
        l3_ok = bool(l3_rb.get("hash_verified")) and l3_rb_hash == l3_expected_hash

        # Denominator conservation, 11/11 FORCE RLS & ai_call_traces DELETE 55000 check
        del_55000_blocked = False
        admin_conn = connect_pg(admin_dsn)
        try:
            with admin_conn.cursor() as cur:
                cur.execute(
                    "SELECT count(*) FROM audit_denominator_ledger "
                    "WHERE current_open_count <> (baseline_count - scope_excluded_count - true_remediated_count + newly_introduced_count)"
                )
                drift_rows = int(cur.fetchone()[0])
                cur.execute(
                    "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'public' AND relname = ANY(%s) AND relrowsecurity AND relforcerowsecurity",
                    (list(REQUIRED_RLS_TABLES),),
                )
                rls_count = int(cur.fetchone()[0])
                try:
                    cur.execute("DELETE FROM ai_call_traces WHERE trace_id = 'gate5-probe'")
                except Exception as del_exc:
                    code = getattr(del_exc, "pgcode", None) or getattr(del_exc, "sqlstate", None)
                    del_55000_blocked = code == "55000"
                    admin_conn.rollback()
        finally:
            admin_conn.close()

        checks.append(
            CheckResult(
                "wal_l2_l3_rollback_and_pg16_mig",
                l2_ok and l3_ok and drift_rows == 0 and rls_count == len(REQUIRED_RLS_TABLES) and del_55000_blocked,
                f"l2_hash_match={l2_ok} l3_hash_match={l3_ok} drift={drift_rows} force_rls={rls_count}/{len(REQUIRED_RLS_TABLES)} del_55000={del_55000_blocked}",
                (time.monotonic() - t0) * 1000,
            )
        )

        # Wave 8: PG16 dual-brand FORCE RLS isolation (tnt_momcozy vs tnt_nordic_home) + mixed-header 403
        t_rls = time.monotonic()
        ctx_nordic = RequestTenantStoreContext(
            tenant_id="tnt_nordic_home",
            store_id="str_nordic_us",
            brand_id="nordic-home-demo",
            myshopify_domain="nordicair-us.myshopify.com",
        )
        mc_stores = repo.list_stores(ctx)
        na_stores = repo.list_stores(ctx_nordic)
        repo.create_proposal(
            ctx_nordic,
            {
                "proposal_id": "PROP-G5-NORDIC",
                "entity_gid": "gid://shopify/Product/7731001",
                "title": "Gate 5 NordicAir RLS isolation probe",
                "autonomy_level": "L2",
                "dry_run_diff_json": {"op": "replace", "field": "price", "before": "239.99", "after": "249.99"},
                "gate_results_json": gates,
                "evidences_json": evidences,
                "before_snapshot_json": {"sku": "SKU-NA-H13", "price": "239.99"},
                "after_snapshot_json": {"sku": "SKU-NA-H13", "price": "249.99"},
            },
        )
        mc_prop_ids = {p.get("proposal_id") for p in repo.list_proposals(ctx)}
        na_prop_ids = {p.get("proposal_id") for p in repo.list_proposals(ctx_nordic)}
        rls_isolated = (
            len(mc_stores) == 4
            and all(s.get("tenant_id") == "tnt_momcozy" for s in mc_stores)
            and len(na_stores) == 2
            and all(s.get("tenant_id") == "tnt_nordic_home" for s in na_stores)
            and "PROP-G5-NORDIC" in na_prop_ids
            and "PROP-G5-NORDIC" not in mc_prop_ids
            and "PROP-G5-L2" in mc_prop_ids
            and "PROP-G5-L2" not in na_prop_ids
        )
        client = TestClient(create_app(repository=repo))
        r_mc = client.get("/api/v2/stores", headers={"x-tenant-id": "tnt_momcozy", "x-store-id": "str_momcozy_us"})
        r_na = client.get("/api/v2/stores", headers={"x-tenant-id": "tnt_nordic_home", "x-store-id": "str_nordic_us"})
        r_mix1 = client.get("/api/v2/stores", headers={"x-tenant-id": "tnt_momcozy", "x-store-id": "str_nordic_us"})
        r_mix2 = client.get("/api/v2/stores", headers={"x-tenant-id": "tnt_nordic_home", "x-store-id": "str_momcozy_us"})
        r_mix3 = client.get(
            "/api/v2/stores",
            headers={"x-brand-id": "nordic-home-demo", "x-tenant-id": "tnt_momcozy", "x-store-id": "str_momcozy_us"},
        )
        http_403_ok = (
            r_mc.status_code == 200 and r_mc.json().get("total") == 4
            and r_na.status_code == 200 and r_na.json().get("total") == 2
            and r_mix1.status_code == 403
            and r_mix2.status_code == 403
            and r_mix3.status_code == 403
        )
        checks.append(
            CheckResult(
                "pg16_dual_brand_rls_and_403",
                rls_isolated and http_403_ok,
                f"mc_stores={len(mc_stores)} na_stores={len(na_stores)} prop_isolated={rls_isolated} "
                f"http_200={r_mc.status_code}/{r_na.status_code} mix_403={r_mix1.status_code}/{r_mix2.status_code}/{r_mix3.status_code}",
                (time.monotonic() - t_rls) * 1000,
            )
        )
    except Exception as exc:
        checks.append(CheckResult("wal_l2_l3_rollback_and_pg16_mig", False, f"{type(exc).__name__}: {exc}", (time.monotonic() - t0) * 1000))
    finally:
        if pg_started and pg_data.exists() and pg_ctl_bin:
            _run([pg_ctl_bin, "-D", str(pg_data), "-m", "fast", "-w", "stop"])
        shutil.rmtree(pg_dir, ignore_errors=True)

    # 2. OpenSSL CMS encrypt / reject-symlink / reject-missing-marker / atomic publish / rollback
    cms_dir = Path(f"/tmp/abi_cms_gate5_{pid}")
    t0 = time.monotonic()
    try:
        if not CMS_SCRIPT.is_file():
            raise FileNotFoundError(f"Missing {CMS_SCRIPT}")
        openssl_bin = _find_openssl()
        shutil.rmtree(cms_dir, ignore_errors=True)
        cms_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(cms_dir, 0o700)

        cert = cms_dir / "portal.crt"
        key = cms_dir / "portal.key"
        _run(
            [
                openssl_bin, "req", "-x509", "-newkey", "rsa:2048",
                "-keyout", str(key), "-out", str(cert),
                "-days", "1", "-nodes", "-subj", "/CN=abi-portal-gate5",
            ]
        )
        import copy

        if str(REPO_ROOT / "scripts" / "v2") not in sys.path:
            sys.path.insert(0, str(REPO_ROOT / "scripts" / "v2"))
        from build_public_portal import DEFAULT_SNAPSHOT  # type: ignore[import-not-found]

        b1 = cms_dir / "portal-v1.cms"
        b2 = cms_dir / "portal-v2.cms"
        snap1 = cms_dir / "snap-v1.json"
        snap2 = cms_dir / "snap-v2.json"
        s1_data = copy.deepcopy(DEFAULT_SNAPSHOT)
        s1_data["as_of_date"] = "2026-12-29"
        s1_data["cards"][0]["value"] = "82/100 (+4)"
        s1_data["trend_points"][-1]["score"] = 82
        s2_data = copy.deepcopy(DEFAULT_SNAPSHOT)
        s2_data["as_of_date"] = "2026-12-30"
        snap1.write_text(json.dumps(s1_data, ensure_ascii=False), encoding="utf-8")
        snap2.write_text(json.dumps(s2_data, ensure_ascii=False), encoding="utf-8")

        live_root = cms_dir / "live_root"
        live_root.mkdir()
        (live_root / ".abi-portal-root").write_text("abi-shopify-public-portal\n", encoding="utf-8")
        symlink_root = cms_dir / "symlink_root"
        os.symlink(live_root, symlink_root)
        nomarker_root = cms_dir / "nomarker_root"
        nomarker_root.mkdir()

        p1 = _run(["bash", str(CMS_SCRIPT), "--package", "--cert", str(cert), "--bundle", str(b1), "--snapshot-json", str(snap1)])
        p2 = _run(["bash", str(CMS_SCRIPT), "--package", "--cert", str(cert), "--bundle", str(b2), "--snapshot-json", str(snap2)])
        d1 = _run(["bash", str(CMS_SCRIPT), "--deploy", "--bundle", str(b1), "--key", str(key), "--target-root", str(live_root)])
        v1_hash = _tree_sha256(live_root / "html") if (live_root / "html").is_dir() else ""
        rsym = _run(["bash", str(CMS_SCRIPT), "--deploy", "--bundle", str(b2), "--key", str(key), "--target-root", str(symlink_root)])
        rmark = _run(["bash", str(CMS_SCRIPT), "--deploy", "--bundle", str(b2), "--key", str(key), "--target-root", str(nomarker_root)])
        d2 = _run(["bash", str(CMS_SCRIPT), "--deploy", "--bundle", str(b2), "--key", str(key), "--target-root", str(live_root)])
        v2_hash = _tree_sha256(live_root / "html") if (live_root / "html").is_dir() else ""
        rb = _run(["bash", str(CMS_SCRIPT), "--rollback", "--target-root", str(live_root)])
        post_rb_hash = _tree_sha256(live_root / "html") if (live_root / "html").is_dir() else ""

        cms_ok = (
            p1.returncode == 0
            and p2.returncode == 0
            and d1.returncode == 0
            and rsym.returncode == 21
            and rmark.returncode == 22
            and d2.returncode == 0
            and rb.returncode == 0
            and bool(v1_hash)
            and v1_hash != v2_hash
            and post_rb_hash == v1_hash
        )
        checks.append(
            CheckResult(
                "openssl_cms_atomic_and_rollback",
                cms_ok,
                f"pkg={p1.returncode}/{p2.returncode} d1={d1.returncode} sym={rsym.returncode} mark={rmark.returncode} d2={d2.returncode} rb={rb.returncode} hash_match={post_rb_hash == v1_hash}",
                (time.monotonic() - t0) * 1000,
            )
        )
    except Exception as exc:
        checks.append(CheckResult("openssl_cms_atomic_and_rollback", False, f"{type(exc).__name__}: {exc}", (time.monotonic() - t0) * 1000))
    finally:
        shutil.rmtree(cms_dir, ignore_errors=True)

    # 3. Cleanliness assertions
    left_cms = sorted(str(p) for p in Path("/tmp").glob("abi_cms_*"))
    left_pg = sorted(str(p) for p in Path("/tmp").glob("abi_pg16_*"))
    checks.append(
        CheckResult(
            "tmp_cms_and_pg16_empty",
            len(left_cms) == 0 and len(left_pg) == 0,
            f"TMP_CMS_EMPTY={len(left_cms) == 0} TMP_PG16_EMPTY={len(left_pg) == 0}",
            0.0,
        )
    )

    return GateResult(
        gate_id="Gate 5",
        title="Reversible WAL, Migration & CMS Rollback",
        passed=all(c.passed for c in checks),
        duration_ms=(time.monotonic() - t_gate) * 1000,
        checks=checks,
    )


def _print_summary(gates: list[GateResult], engines: dict[str, str], total_ms: float) -> None:
    print("=" * 84)
    print("ABI-Shopify OS Wave 12 (v2.0.0-rc1) Release Gates Summary")
    print("=" * 84)
    print(f"{'Gate':<10} {'Title':<42} {'Status':<8} {'Time':>10}")
    print("-" * 84)
    for g in gates:
        st = "PASS" if g.passed else "FAIL"
        print(f"{g.gate_id:<10} {g.title:<42} {st:<8} {g.duration_ms / 1000.0:>9.2f}s")
    print("-" * 84)
    print(f"Total time: {total_ms / 1000.0:.2f}s | Engines: {json.dumps(engines, ensure_ascii=False)}")
    print("-" * 84)
    for g in gates:
        print(f"[{g.gate_id}] {g.title}: {'PASS' if g.passed else 'FAIL'}")
        for c in g.checks:
            mark = "PASS" if c.passed else "FAIL"
            print(f"  - {mark:<4} {c.name:<34} {c.detail}")
    print("=" * 84)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run ABI-Shopify OS Wave 12 (v2.0.0-rc1) single-brain release gates (1-5).")
    parser.add_argument("--json", action="store_true", help="Emit JSON report to stdout.")
    parser.add_argument("--report-json", type=Path, default=None, help="Optionally write JSON report to a file.")
    parser.add_argument(
        "--native-browser",
        action="store_true",
        default=False,
        help="Run real headless Chromium 4-mode + 5 interactive flows + checkout E2E in Gate 4.",
    )
    parser.add_argument(
        "--nordic-screenshot",
        type=Path,
        default=None,
        help="Optional path to save the NordicAir brand-switch full-window screenshot.",
    )
    args = parser.parse_args(argv)

    t_all = time.monotonic()
    engines = _detect_engines()
    gates = [
        _run_gate1(),
        _run_gate2(engines),
        _run_gate3(),
        _run_gate4(engines, native_browser=args.native_browser, nordic_screenshot=args.nordic_screenshot),
        _run_gate5(),
    ]
    total_ms = (time.monotonic() - t_all) * 1000
    all_passed = all(g.passed for g in gates)

    payload = {
        "passed": all_passed,
        "base_commit": BASE_COMMIT,
        "total_duration_ms": round(total_ms, 2),
        "engines": engines,
        "gates": [asdict(g) for g in gates],
    }

    if args.report_json is not None:
        args.report_json.parent.mkdir(parents=True, exist_ok=True)
        args.report_json.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(payload, indent=2, ensure_ascii=False))
    else:
        _print_summary(gates, engines, total_ms)

    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
