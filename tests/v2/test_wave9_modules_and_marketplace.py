"""Wave 9 tests: 14-module standard layer, control-plane catalog API, and root marketplace/."""

from __future__ import annotations

import ast
import asyncio
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

import httpx
import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
MARKETPLACE_ROOT = REPO_ROOT / "marketplace"
BUILD_SCRIPT = REPO_ROOT / "scripts" / "v2" / "build_marketplace.py"
INSTALL_SH = MARKETPLACE_ROOT / "install.sh"

PY_SUBPATHS = (
    "",
    "packages/control-plane",
    "packages/operators",
    "packages/sandbox",
    "packages/orchestrator",
    "packages/connectors",
    "packages/mcp-gateway",
    "packages/modules",
)
for _rel in PY_SUBPATHS:
    _path = str((REPO_ROOT / _rel).resolve()) if _rel else str(REPO_ROOT)
    if _path not in sys.path:
        sys.path.insert(0, _path)

EXPECTED_KB_NODES: tuple[str, ...] = (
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

EXPECTED_MODULE_IDS: tuple[str, ...] = (
    "m00",
    "m01",
    "m02",
    "m03",
    "m04",
    "m05",
    "m06",
    "m07",
    "m08",
    "m09",
    "m10",
    "m90",
    "m91",
    "m92",
)

REQUIRED_FRONTMATTER_KEYS: tuple[str, ...] = (
    "name",
    "description",
    "version",
    "module_id",
    "kb_node",
    "autonomy_default",
    "required_context",
    "mcp_tools",
)

REQUIRED_SECTIONS: tuple[str, ...] = (
    "## 1. 适用触发场景",
    "## 2. 必填上下文与缺数据先 HOLD 禁编造铁律",
    "## 3. 标准受控工作流",
    "## 4. R > E > M 证据分级与合规红线",
    "## 5. 母语原生表达规范",
    "## 6. 自检清单",
)

BRAND_LEAK_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("Momcozy", re.compile("Mom" + "cozy", re.IGNORECASE)),
    ("NordicAir", re.compile("Nordic" + "Air", re.IGNORECASE)),
    ("S12 Pro", re.compile(r"S12\s*Pro", re.IGNORECASE)),
    ("AirPure", re.compile("Air" + "Pure", re.IGNORECASE)),
    ("Elvie", re.compile(r"\bEl" + r"vie\b", re.IGNORECASE)),
    ("Willow", re.compile(r"\bWil" + r"low\b", re.IGNORECASE)),
    ("M9/M10", re.compile(r"\bM(?:9|10)\b")),
    ("pump-zh", re.compile("吸" + "奶器")),
    ("valve-zh", re.compile("鸭" + "嘴阀")),
)

SECRET_SCAN_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("key-ext", re.compile(r"\." + "pem\\b", re.IGNORECASE)),
    ("shpat", re.compile("shp" + "at_", re.IGNORECASE)),
    ("shpss", re.compile("shp" + "ss_", re.IGNORECASE)),
    ("private-key", re.compile("PRIVATE" + r"\s+" + "KEY", re.IGNORECASE)),
    ("sk-token", re.compile(r"(?<![A-Za-z0-9])" + "sk" + r"-[A-Za-z0-9_-]{8,}")),
    ("bearer", re.compile("Bear" + r"er\s+")),
)


async def _asgi_get(app: Any, path: str, *, headers: dict[str, str]) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.get(path, headers=headers)


def _extract_frontmatter(md_text: str) -> tuple[dict[str, Any], str]:
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", md_text, flags=re.DOTALL)
    if not match:
        raise AssertionError("SKILL.md missing valid YAML frontmatter block")
    fm = yaml.safe_load(match.group(1))
    if not isinstance(fm, dict):
        raise AssertionError("SKILL.md frontmatter must parse as a mapping")
    return fm, match.group(2)


def _pythonpath_env() -> dict[str, str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        str((REPO_ROOT / rel).resolve()) if rel else str(REPO_ROOT)
        for rel in PY_SUBPATHS
    )
    return env


class TestWave9ModulesAndControlPlaneCatalog(unittest.TestCase):
    """Verify 14-node ModuleSpec registry, 24-routine coverage, and catalog HTTP endpoint."""

    def test_14_modules_cover_14_kb_nodes_24_routines_and_6_part_spec(self) -> None:
        from modules.contracts import FORBIDDEN_MODULE_TOOLS
        from modules.registry import MODULE_IDS, get_default_module_registry
        from orchestrator.registry import ROUTINE_DEFINITIONS

        registry = get_default_module_registry()
        specs = list(registry.list_modules())

        self.assertEqual(tuple(MODULE_IDS), EXPECTED_MODULE_IDS)
        self.assertEqual(len(specs), 14)
        self.assertEqual(tuple(s.module_id for s in specs), EXPECTED_MODULE_IDS)

        kb_nodes = tuple(s.kb_node for s in specs)
        self.assertEqual(kb_nodes, EXPECTED_KB_NODES)
        self.assertEqual(len(set(kb_nodes)), 14)
        for node in kb_nodes:
            self.assertTrue((REPO_ROOT / "kb" / node).is_dir(), f"Missing KB node dir: kb/{node}")

        expected_routines = {r.routine_id for r in ROUTINE_DEFINITIONS}
        self.assertEqual(len(expected_routines), 24)
        seen_routines: list[str] = []
        for spec in specs:
            # 6-part ModuleSpec completeness check
            self.assertTrue(spec.slug and spec.name_zh and spec.name_en and spec.summary)
            self.assertGreaterEqual(len(spec.bound_capabilities), 1)
            self.assertIsInstance(spec.input_schema, dict)
            self.assertIsInstance(spec.output_schema, dict)
            self.assertIn("properties", spec.input_schema)
            self.assertIn("properties", spec.output_schema)
            self.assertGreaterEqual(len(spec.mcp_tools), 2)
            for tool in spec.mcp_tools:
                self.assertIn(tool.mode, ("READ", "PROPOSE"))
                self.assertNotIn(tool.tool_name, FORBIDDEN_MODULE_TOOLS)
                self.assertTrue(callable(tool.handler))
                self.assertIsInstance(tool.input_schema, dict)
                self.assertIsInstance(tool.output_schema, dict)
            self.assertGreaterEqual(len(spec.compliance_redlines.hold_conditions), 1)
            self.assertGreaterEqual(len(spec.compliance_redlines.native_locale_requirements), 1)
            self.assertGreaterEqual(len(spec.compliance_redlines.privilege_boundaries), 1)
            self.assertGreaterEqual(len(spec.golden_eval_cases), 3)
            statuses = {c.expected_status for c in spec.golden_eval_cases}
            self.assertEqual(statuses, {"PASS", "REJECT"})
            seen_routines.extend(spec.routine_ids)

        self.assertEqual(len(seen_routines), len(set(seen_routines)), "Duplicate routine IDs across modules")
        self.assertEqual(set(seen_routines), expected_routines)

    def test_packages_modules_has_zero_mcp_or_flask_imports(self) -> None:
        modules_root = REPO_ROOT / "packages" / "modules"
        self.assertTrue(modules_root.is_dir())
        violations: list[str] = []
        for py_file in sorted(modules_root.rglob("*.py")):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0].lower()
                        if top in {"mcp", "mcp_gateway", "flask"}:
                            violations.append(f"{py_file.name}:{node.lineno}:{alias.name}")
                elif isinstance(node, ast.ImportFrom):
                    top = (node.module or "").split(".")[0].lower()
                    if top in {"mcp", "mcp_gateway", "flask"}:
                        violations.append(f"{py_file.name}:{node.lineno}:{node.module}")
        self.assertEqual(violations, [])

    def test_control_plane_modules_catalog_route_isolation(self) -> None:
        from control_plane.app import create_app

        app = create_app()

        # 1. momcozy-demo -> 200
        resp_mc = asyncio.run(
            _asgi_get(
                app,
                "/api/v2/modules/catalog",
                headers={
                    "x-tenant-id": "tnt_momcozy",
                    "x-store-id": "str_momcozy_us",
                    "x-brand-id": "momcozy-demo",
                },
            )
        )
        self.assertEqual(resp_mc.status_code, 200, resp_mc.text)
        body_mc = resp_mc.json()
        self.assertEqual(body_mc["module_count"], 14)
        self.assertEqual(len(body_mc["modules"]), 14)
        self.assertEqual(body_mc["context"]["brand_id"], "momcozy-demo")
        self.assertEqual(body_mc["context"]["cm3_floor_pct"], 28.0)

        # 2. nordic-home-demo -> 200
        resp_na = asyncio.run(
            _asgi_get(
                app,
                "/api/v2/modules/catalog",
                headers={
                    "x-tenant-id": "tnt_nordic_home",
                    "x-store-id": "str_nordic_us",
                    "x-brand-id": "nordic-home-demo",
                },
            )
        )
        self.assertEqual(resp_na.status_code, 200, resp_na.text)
        body_na = resp_na.json()
        self.assertEqual(body_na["module_count"], 14)
        self.assertEqual(len(body_na["modules"]), 14)
        self.assertEqual(body_na["context"]["brand_id"], "nordic-home-demo")
        self.assertEqual(body_na["context"]["cm3_floor_pct"], 32.0)
        self.assertNotIn("momcozy", resp_na.text.lower())

        # 3. missing headers -> 400
        resp_missing = asyncio.run(_asgi_get(app, "/api/v2/modules/catalog", headers={}))
        self.assertEqual(resp_missing.status_code, 400)

        # 4. mixed cross-brand headers -> 403
        resp_mixed_a = asyncio.run(
            _asgi_get(
                app,
                "/api/v2/modules/catalog",
                headers={
                    "x-tenant-id": "tnt_momcozy",
                    "x-store-id": "str_nordic_us",
                },
            )
        )
        self.assertEqual(resp_mixed_a.status_code, 403)

        resp_mixed_b = asyncio.run(
            _asgi_get(
                app,
                "/api/v2/modules/catalog",
                headers={
                    "x-tenant-id": "tnt_momcozy",
                    "x-store-id": "str_momcozy_us",
                    "x-brand-id": "nordic-home-demo",
                },
            )
        )
        self.assertEqual(resp_mixed_b.status_code, 403)


class TestWave9MarketplaceSyncSkillsAndValidators(unittest.TestCase):
    """Verify deterministic build --check, SKILL.md quality/tokens/brand-neutrality, and validators."""

    def test_build_marketplace_check_exits_zero(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(BUILD_SCRIPT), "--check"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, f"stdout={proc.stdout}\nstderr={proc.stderr}")
        payload = json.loads(proc.stdout)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["status"], "SYNC_OK")
        self.assertEqual(payload["module_count"], 14)
        self.assertEqual(payload["brand_hits"], 0)
        self.assertEqual(payload["secret_hits"], 0)
        self.assertLess(payload["max_skill_tokens"], 4500)

    def test_all_14_skills_tokens_structure_zero_brand_and_zero_secrets(self) -> None:
        from scripts.v2.build_marketplace import estimate_tokens

        catalog_path = MARKETPLACE_ROOT / "catalog.json"
        manifest_path = MARKETPLACE_ROOT / "mcp-manifest.json"
        readme_path = MARKETPLACE_ROOT / "README.md"
        for required in (catalog_path, manifest_path, readme_path, INSTALL_SH):
            self.assertTrue(required.is_file(), f"Missing generated file: {required}")

        catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(catalog["module_count"], 14)
        self.assertEqual(catalog["total_routines"], 24)
        self.assertEqual(manifest["module_count"], 14)
        self.assertEqual(set(manifest["clients"].keys()), {"claude", "cursor", "gemini", "codex"})
        self.assertEqual(len(manifest["forbidden_tools"]), 8)

        seen_modules: list[str] = []
        for entry in catalog["skills"]:
            mod_id = entry["module_id"]
            seen_modules.append(mod_id)
            skill_md = REPO_ROOT / entry["skill_md_path"]
            contract_json = REPO_ROOT / entry["contract_path"]
            validator_py = REPO_ROOT / entry["validator_path"]
            evals_json = REPO_ROOT / entry["evals_path"]

            for path in (skill_md, contract_json, validator_py, evals_json):
                self.assertTrue(path.is_file(), f"Missing skill artifact: {path}")
            self.assertTrue(bool(stat.S_IMODE(validator_py.stat().st_mode) & 0o111))

            md_text = skill_md.read_text(encoding="utf-8")
            tokens = estimate_tokens(md_text)
            self.assertLess(tokens, 4500, f"{skill_md} tokens={tokens} >= 4500")
            self.assertLess(len(md_text), 3500, f"{skill_md} chars={len(md_text)} >= 3500")
            self.assertEqual(tokens, entry["estimated_tokens"])

            fm, body = _extract_frontmatter(md_text)
            for key in REQUIRED_FRONTMATTER_KEYS:
                self.assertIn(key, fm, f"{skill_md} missing frontmatter key {key}")
            self.assertEqual(fm["module_id"], mod_id)
            self.assertEqual(fm["required_context"], ["tenant_id", "store_id", "brand_id"])
            for sec in REQUIRED_SECTIONS:
                self.assertIn(sec, body, f"{skill_md} missing section {sec}")

        self.assertEqual(tuple(seen_modules), EXPECTED_MODULE_IDS)

        # Scan 100% of generated files under marketplace/ for brand hardcoding & secrets
        brand_hits: list[str] = []
        secret_hits: list[str] = []
        for p in sorted(MARKETPLACE_ROOT.rglob("*")):
            if not p.is_file() or "__pycache__" in p.parts or p.suffix == ".pyc":
                continue
            rel = p.relative_to(REPO_ROOT).as_posix()
            text = p.read_text(encoding="utf-8")
            for label, pat in BRAND_LEAK_PATTERNS:
                m = pat.search(text)
                if m:
                    brand_hits.append(f"{rel}[{label}:{m.group(0)!r}]")
            for label, pat in SECRET_SCAN_PATTERNS:
                m = pat.search(text)
                if m:
                    secret_hits.append(f"{rel}[{label}:{m.group(0)!r}]")

        self.assertEqual(brand_hits, [], f"Brand hardcode hits in marketplace/: {brand_hits}")
        self.assertEqual(secret_hits, [], f"Secret/key-ext hits in marketplace/: {secret_hits}")

    def test_all_14_validators_subprocess_against_all_golden_cases_and_symlinks(self) -> None:
        catalog = json.loads((MARKETPLACE_ROOT / "catalog.json").read_text(encoding="utf-8"))
        total_cases = 0
        pass_cases = 0
        reject_cases = 0

        with tempfile.TemporaryDirectory(prefix="abi_w9_val_") as td:
            tmp_dir = Path(td)
            for entry in catalog["skills"]:
                validator_py = REPO_ROOT / entry["validator_path"]
                evals_data = json.loads((REPO_ROOT / entry["evals_path"]).read_text(encoding="utf-8"))
                cases = evals_data["cases"]
                self.assertGreaterEqual(len(cases), 3, f"{entry['module_id']} has <3 golden cases")

                for idx, case in enumerate(cases):
                    total_cases += 1
                    payload_file = tmp_dir / f"{entry['module_id']}_{idx}.json"
                    payload_file.write_text(
                        json.dumps(case["input"], ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )
                    # Run with stripped PYTHONPATH to prove zero third-party / repo-import dependencies
                    clean_env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin")}
                    proc = subprocess.run(
                        [
                            sys.executable,
                            str(validator_py),
                            "--input",
                            str(payload_file),
                            "--tool",
                            case["tool_name"],
                        ],
                        capture_output=True,
                        text=True,
                        env=clean_env,
                        timeout=30,
                    )
                    out = json.loads(proc.stdout)
                    if case["expected_status"] == "PASS":
                        pass_cases += 1
                        self.assertEqual(
                            proc.returncode,
                            0,
                            f"{entry['module_id']}/{case['case_id']} expected PASS, got rc={proc.returncode} out={out}",
                        )
                        self.assertTrue(out["ok"])
                        self.assertEqual(out["status"], "PASS")
                    else:
                        reject_cases += 1
                        self.assertNotEqual(
                            proc.returncode,
                            0,
                            f"{entry['module_id']}/{case['case_id']} expected REJECT, got rc=0 out={out}",
                        )
                        self.assertFalse(out["ok"])
                        self.assertEqual(out["status"], "REJECT")
                        self.assertEqual(
                            out["error_code"],
                            case["expected_error_code"],
                            f"{entry['module_id']}/{case['case_id']} error_code mismatch: got {out}",
                        )

            # Verify symlink contract rejection, invalid JSON rejection, and unknown tool rejection
            first_entry = catalog["skills"][0]
            first_validator = REPO_ROOT / first_entry["validator_path"]
            real_contract = REPO_ROOT / first_entry["contract_path"]
            symlink_contract = tmp_dir / "linked_contract.json"
            os.symlink(real_contract, symlink_contract)
            valid_payload = tmp_dir / "sample_ok.json"
            valid_payload.write_text('{"tenant_id":"tnt_acme","store_id":"str_acme_us","brand_id":"acme-demo"}', encoding="utf-8")

            r_sym = subprocess.run(
                [sys.executable, str(first_validator), "--input", str(valid_payload), "--contract", str(symlink_contract)],
                capture_output=True,
                text=True,
                timeout=20,
            )
            self.assertEqual(r_sym.returncode, 2)
            self.assertEqual(json.loads(r_sym.stdout)["error_code"], "CONTRACT_SYMLINK_REJECTED")

            bad_json = tmp_dir / "not_object.json"
            bad_json.write_text("[1, 2, 3]", encoding="utf-8")
            r_bad = subprocess.run(
                [sys.executable, str(first_validator), "--input", str(bad_json)],
                capture_output=True,
                text=True,
                timeout=20,
            )
            self.assertEqual(r_bad.returncode, 2)
            self.assertEqual(json.loads(r_bad.stdout)["error_code"], "INVALID_JSON_OBJECT")

            r_unk = subprocess.run(
                [sys.executable, str(first_validator), "--input", str(valid_payload), "--tool", "nonexistent_tool_xyz"],
                capture_output=True,
                text=True,
                timeout=20,
            )
            self.assertEqual(r_unk.returncode, 2)
            self.assertEqual(json.loads(r_unk.stdout)["error_code"], "UNKNOWN_TOOL")

        self.assertGreaterEqual(total_cases, 42)
        self.assertGreaterEqual(pass_cases, 14)
        self.assertGreaterEqual(reject_cases, 28)


class TestWave9MarketplaceInstallerAndKbCoexistence(unittest.TestCase):
    """Verify POSIX install.sh dry-run, isolated --apply, symlink-escape rejection, and kb/ integrity."""

    def test_install_sh_dry_run_all_4_targets_and_selective_modules_zero_writes(self) -> None:
        self.assertTrue(INSTALL_SH.is_file())
        self.assertTrue(bool(stat.S_IMODE(INSTALL_SH.stat().st_mode) & 0o111))

        base_tmp = Path(f"/tmp/abi_w9_install_test_{os.getpid()}")
        try:
            if base_tmp.exists():
                shutil.rmtree(base_tmp)
            fake_home = base_tmp / "home"
            fake_home.mkdir(parents=True, exist_ok=True)
            env = os.environ.copy()
            env["HOME"] = str(fake_home)

            for target in ("claude", "cursor", "gemini", "codex"):
                # Default mode (no --apply) MUST be dry-run and write ZERO files
                proc = subprocess.run(
                    ["bash", str(INSTALL_SH), "--target", target, "--modules", "m03,m05"],
                    capture_output=True,
                    text=True,
                    env=env,
                    timeout=30,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertIn("[DRY-RUN]", proc.stdout)
                self.assertIn("abi-shopify-m03-catalog-compliance", proc.stdout)
                self.assertIn("abi-shopify-m05-growth-ad-stop-loss", proc.stdout)
                self.assertNotIn("abi-shopify-m07-", proc.stdout)
                self.assertEqual(list(fake_home.iterdir()), [], f"dry-run wrote into HOME for {target}")

            # Explicit --dry-run with custom --dest-root also writes 0 files
            custom_dest = base_tmp / "dry_dest"
            proc_dr = subprocess.run(
                [
                    "bash",
                    str(INSTALL_SH),
                    "--target",
                    "claude",
                    "--modules",
                    "all",
                    "--dest-root",
                    str(custom_dest),
                    "--dry-run",
                ],
                capture_output=True,
                text=True,
                env=env,
                timeout=30,
            )
            self.assertEqual(proc_dr.returncode, 0, proc_dr.stderr)
            self.assertFalse(custom_dest.exists())

            # Unknown target and unknown module MUST fail
            r_bad_target = subprocess.run(
                ["bash", str(INSTALL_SH), "--target", "unknown-ide", "--dry-run"],
                capture_output=True,
                text=True,
                env=env,
                timeout=20,
            )
            self.assertNotEqual(r_bad_target.returncode, 0)

            r_bad_mod = subprocess.run(
                ["bash", str(INSTALL_SH), "--target", "claude", "--modules", "m03,m99", "--dry-run"],
                capture_output=True,
                text=True,
                env=env,
                timeout=20,
            )
            self.assertNotEqual(r_bad_mod.returncode, 0)
        finally:
            shutil.rmtree(base_tmp, ignore_errors=True)

    def test_install_sh_isolated_apply_and_symlink_escape_rejection(self) -> None:
        base_tmp = Path(f"/tmp/abi_w9_install_test_{os.getpid()}")
        try:
            if base_tmp.exists():
                shutil.rmtree(base_tmp)
            base_tmp.mkdir(parents=True, exist_ok=True)

            # 1. Real isolated --apply install for m03,m05
            dest_root = base_tmp / "applied_cursor"
            proc = subprocess.run(
                [
                    "bash",
                    str(INSTALL_SH),
                    "--target",
                    "cursor",
                    "--modules",
                    "m03,m05",
                    "--dest-root",
                    str(dest_root),
                    "--apply",
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(proc.returncode, 0, f"stdout={proc.stdout}\nstderr={proc.stderr}")
            self.assertIn("[APPLIED]", proc.stdout)

            skills_dir = dest_root / "skills"
            self.assertTrue(skills_dir.is_dir() and not skills_dir.is_symlink())
            installed = sorted(p.name for p in skills_dir.iterdir())
            self.assertEqual(
                installed,
                [
                    "abi-shopify-m03-catalog-compliance",
                    "abi-shopify-m05-growth-ad-stop-loss",
                ],
            )
            for name in installed:
                link_p = skills_dir / name
                self.assertTrue(link_p.is_symlink())
                self.assertEqual(link_p.resolve(), (MARKETPLACE_ROOT / "skills" / name).resolve())
                self.assertTrue((link_p / "SKILL.md").is_file())

            mcp_cfg = json.loads((dest_root / "mcp-config.json").read_text(encoding="utf-8"))
            self.assertIn("mcpServers", mcp_cfg)
            srv = mcp_cfg["mcpServers"]["abi-shopify"]
            self.assertEqual(srv["command"], "python3")
            self.assertEqual(srv["args"], ["-m", "mcp_gateway", "--modules", "m03,m05"])

            # 2. Reject '..' path traversal
            r_trav = subprocess.run(
                [
                    "bash",
                    str(INSTALL_SH),
                    "--target",
                    "claude",
                    "--modules",
                    "m03",
                    "--dest-root",
                    f"{base_tmp}/sub/../escape",
                    "--apply",
                ],
                capture_output=True,
                text=True,
                timeout=20,
            )
            self.assertNotEqual(r_trav.returncode, 0)
            self.assertIn("traversal", r_trav.stderr.lower())

            # 3. Reject symlinked dest-root
            outside_dir = base_tmp / "outside_real"
            outside_dir.mkdir(parents=True, exist_ok=True)
            sym_dest = base_tmp / "symlink_dest"
            os.symlink(outside_dir, sym_dest)
            r_sym_dest = subprocess.run(
                [
                    "bash",
                    str(INSTALL_SH),
                    "--target",
                    "claude",
                    "--modules",
                    "m03",
                    "--dest-root",
                    str(sym_dest),
                    "--apply",
                ],
                capture_output=True,
                text=True,
                timeout=20,
            )
            self.assertNotEqual(r_sym_dest.returncode, 0)
            self.assertIn("symlink", r_sym_dest.stderr.lower())

            # 4. Reject symlinked parent directory
            r_sym_parent = subprocess.run(
                [
                    "bash",
                    str(INSTALL_SH),
                    "--target",
                    "claude",
                    "--modules",
                    "m03",
                    "--dest-root",
                    str(sym_dest / "nested"),
                    "--apply",
                ],
                capture_output=True,
                text=True,
                timeout=20,
            )
            self.assertNotEqual(r_sym_parent.returncode, 0)
            self.assertIn("symlink", r_sym_parent.stderr.lower())

            # 5. Reject symlinked skills subdirectory inside real dest-root
            real_dest_with_sym_skills = base_tmp / "dest_sym_skills"
            real_dest_with_sym_skills.mkdir(parents=True, exist_ok=True)
            os.symlink(outside_dir, real_dest_with_sym_skills / "skills")
            r_sym_skills = subprocess.run(
                [
                    "bash",
                    str(INSTALL_SH),
                    "--target",
                    "claude",
                    "--modules",
                    "m03",
                    "--dest-root",
                    str(real_dest_with_sym_skills),
                    "--apply",
                ],
                capture_output=True,
                text=True,
                timeout=20,
            )
            self.assertNotEqual(r_sym_skills.returncode, 0)
            self.assertIn("symlink", r_sym_skills.stderr.lower())
        finally:
            shutil.rmtree(base_tmp, ignore_errors=True)
            self.assertFalse(base_tmp.exists(), f"Failed to clean up {base_tmp}")

    def test_kb_marketplace_and_7_kb_skills_symlinks_untouched(self) -> None:
        kb_skills = REPO_ROOT / "kb" / "skills"
        kb_mp_skills = REPO_ROOT / "kb" / "marketplace" / "plugins" / "shopify-ai-kb" / "skills"
        self.assertTrue(kb_skills.is_dir() and kb_mp_skills.is_dir())
        links = sorted(
            p for p in kb_skills.iterdir()
            if not p.name.startswith(".") and p.name != "README.md"
        )
        self.assertEqual(len(links), 7)
        for link in links:
            self.assertTrue(link.is_symlink(), f"{link} must remain a symlink")
            self.assertEqual(link.resolve().parent, kb_mp_skills.resolve())


if __name__ == "__main__":
    unittest.main()
