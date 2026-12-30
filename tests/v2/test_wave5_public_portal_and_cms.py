"""Wave 5 tests: Screen 07 public portal generator, OpenSSL CMS atomic deploy/rollback, and deploy/v2 hardening."""

from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
BUILDER_PATH = REPO_ROOT / "scripts" / "v2" / "build_public_portal.py"
PORTAL_DIR = REPO_ROOT / "apps" / "public-portal"
PORTAL_INDEX = PORTAL_DIR / "index.html"
PORTAL_GITIGNORE = PORTAL_DIR / ".gitignore"
CMS_SCRIPT = REPO_ROOT / "deploy" / "v2" / "publish_public_portal_cms.sh"
COMPOSE_PATH = REPO_ROOT / "deploy" / "v2" / "docker-compose.v2.yml"
NGINX_PATH = REPO_ROOT / "deploy" / "v2" / "nginx-workbench-sse.conf"
EGRESS_PATH = REPO_ROOT / "deploy" / "v2" / "egress-allowlist.conf"

APP_SERVICES = ("workbench", "control-plane", "orchestrator", "sandbox", "egress")


def _load_builder() -> Any:
    spec = importlib.util.spec_from_file_location("wave5_portal_builder", BUILDER_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _resolve_openssl() -> str:
    preferred = Path("/opt/homebrew/opt/openssl@3/bin/openssl")
    if preferred.is_file() and os.access(preferred, os.X_OK):
        return str(preferred)
    found = shutil.which("openssl")
    if found:
        return found
    raise AssertionError("No openssl binary found on system")


def _compute_tree_sha256(site_dir: Path) -> str:
    entries: list[str] = []
    for path in sorted(p for p in site_dir.rglob("*") if p.is_file()):
        rel = path.relative_to(site_dir).as_posix()
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        entries.append(f"{digest}  {len(data)}  {rel}")
    return hashlib.sha256(("\n".join(entries) + "\n").encode("utf-8")).hexdigest()


def _parse_kv_stdout(stdout: str) -> dict[str, str]:
    parsed: dict[str, str] = {}
    for token in stdout.strip().split():
        if "=" in token:
            k, v = token.split("=", 1)
            parsed[k] = v
    return parsed


class TestWave5PublicPortalGenerator(unittest.TestCase):
    def test_gitignore_and_deterministic_check_pass(self) -> None:
        self.assertTrue(PORTAL_GITIGNORE.is_file())
        self.assertIn("dist/", PORTAL_GITIGNORE.read_text(encoding="utf-8"))

        self.assertTrue(PORTAL_INDEX.is_file(), "Run build_public_portal.py to generate index.html")
        proc = subprocess.run(
            [sys.executable, str(BUILDER_PATH), "--check"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"stderr={proc.stderr} stdout={proc.stdout}")
        self.assertIn("PORTAL_CHECK_OK", proc.stdout)

    def test_screen_07_content_and_strict_read_only_compliance(self) -> None:
        html = PORTAL_INDEX.read_text(encoding="utf-8")
        html_lower = html.lower()

        required_snippets = (
            '<meta name="robots" content="noindex, nofollow" />',
            "Momcozy 独立站经营简报 · 只读分享版",
            "核心结论",
            "健康趋势",
            "竞品对比",
            "数据截至 2026-12-30",
            "#1E3932",
            "84/100 (+6)",
            "76/100 (+11)",
            "99.2%",
            "<svg",
            'viewBox="0 0 760 276"',
            "页面打开速度 1.8 秒 · 体验流畅",
            "Elvie",
            "26.8%",
            "Momcozy",
            "24.1%",
            "Willow",
            "19.4%",
            "Medela",
            "16.2%",
            "Spectra",
            "13.5%",
            "@media (max-width: 760px)",
            "overflow-x: hidden",
            "禁止搜索引擎抓取",
        )
        for snippet in required_snippets:
            with self.subTest(snippet=snippet):
                self.assertIn(snippet, html)

        forbidden_patterns = (
            r"#ffffff",
            r"#fff(?![0-9a-fA-F])",
            r"rgb\(\s*255",
            r"rgba\(\s*255",
            r"linear-gradient",
            r"radial-gradient",
            r"conic-gradient",
            r"\bas\s+any\b",
            r"<\s*aside\b",
            r"sidebar",
            r"<\s*button\b",
            r"<\s*form\b",
            r"<\s*input\b",
            r"<\s*select\b",
            r"<\s*textarea\b",
            r"<\s*script\b",
            r"<\s*link\b",
            r"fetch\s*\(",
            r"XMLHttpRequest",
            r"https?://",
            r"Waitpoint",
            r"SCQA",
            r"幂等写入",
            r"OpenRefine",
            r"Key Collision",
            r"Levenshtein",
            r"PG16 RLS",
            r"policy_field_exceptions",
            r"KEK\+DEK",
            r"pgvector",
            r"Cron:",
            r"GraphQL",
            r"\bWAL\b",
            r"Webhook",
        )
        for pat in forbidden_patterns:
            with self.subTest(forbidden=pat):
                self.assertIsNone(re.search(pat, html, flags=re.IGNORECASE), f"Matched forbidden {pat}")

        self.assertNotIn("myshopify.com", html_lower)

    def test_dist_dir_build_and_tamper_check_fail(self) -> None:
        with tempfile.TemporaryDirectory(prefix="abi_portal_dist_") as tmp:
            dist_dir = Path(tmp) / "dist"
            out_file = Path(tmp) / "index.html"
            build_proc = subprocess.run(
                [sys.executable, str(BUILDER_PATH), "--output", str(out_file), "--dist-dir", str(dist_dir)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(build_proc.returncode, 0, build_proc.stderr)
            self.assertEqual(out_file.read_bytes(), (dist_dir / "index.html").read_bytes())

            check_ok = subprocess.run(
                [sys.executable, str(BUILDER_PATH), "--output", str(out_file), "--dist-dir", str(dist_dir), "--check"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(check_ok.returncode, 0, check_ok.stderr)

            (dist_dir / "index.html").write_text(
                (dist_dir / "index.html").read_text(encoding="utf-8") + " ",
                encoding="utf-8",
            )
            check_fail = subprocess.run(
                [sys.executable, str(BUILDER_PATH), "--output", str(out_file), "--dist-dir", str(dist_dir), "--check"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(check_fail.returncode, 0)

    def test_fail_closed_rejects_tokens_internal_hosts_white_gradients_jargon(self) -> None:
        builder = _load_builder()
        # Assemble synthetic secret-like markers dynamically so no literal token shape lives in repo.
        bad_payloads = [
            "sh" + "pat_" + "SYNTHETIC0123456789",
            "sh" + "pss_" + "SYNTHETIC0123456789",
            "s" + "k-" + "synthetic-test-value",
            "Bear" + "er " + "synthetic-value",
            "demo-store." + "myshopify" + ".com",
            "PRIVATE " + "KEY",
            "control-plane.internal",
            "#ff" + "ffff",
            "#f" + "ff",
            "linear-" + "gradient(90deg, #1E3932, #006241)",
            "Wait" + "point",
            "Graph" + "QL",
            "W" + "AL",
        ]
        with tempfile.TemporaryDirectory(prefix="abi_portal_neg_") as tmp:
            for idx, poison in enumerate(bad_payloads):
                snap = copy.deepcopy(builder.DEFAULT_SNAPSHOT)
                snap["hero_summary"] = f"测试注入 {poison}"
                snap_path = Path(tmp) / f"bad_{idx}.json"
                snap_path.write_text(json.dumps(snap, ensure_ascii=False), encoding="utf-8")
                out_path = Path(tmp) / f"out_{idx}.html"
                proc = subprocess.run(
                    [sys.executable, str(BUILDER_PATH), "--snapshot-json", str(snap_path), "--output", str(out_path)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                with self.subTest(poison_idx=idx):
                    self.assertEqual(proc.returncode, 2, f"Expected fail-closed rc=2 for payload #{idx}: {proc.stdout}")
                    self.assertFalse(out_path.exists())


class TestWave5OpenSslCmsDrill(unittest.TestCase):
    def test_cms_encrypt_deploy_guardrails_corrupt_reject_and_rollback(self) -> None:
        self.assertTrue(os.access(CMS_SCRIPT, os.X_OK), "publish_public_portal_cms.sh must be executable")
        openssl_bin = _resolve_openssl()
        builder = _load_builder()

        work_root = Path(f"/tmp/abi_cms_test_{os.getpid()}")
        if work_root.exists():
            shutil.rmtree(work_root)
        work_root.mkdir(parents=True, mode=0o700)

        try:
            cert_path = work_root / "recipient.crt"
            key_path = work_root / "recipient.key"
            keygen = subprocess.run(
                [
                    openssl_bin,
                    "req",
                    "-x509",
                    "-newkey",
                    "rsa:2048",
                    "-nodes",
                    "-keyout",
                    str(key_path),
                    "-out",
                    str(cert_path),
                    "-days",
                    "1",
                    "-subj",
                    "/CN=abi-portal-cms-test",
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(keygen.returncode, 0, keygen.stderr)

            bundle_v1 = work_root / "portal_v1.cms"
            bundle_v2 = work_root / "portal_v2.cms"
            bundle_corrupt = work_root / "portal_corrupt.cms"
            target_root = work_root / "portal_live_root"
            target_root.mkdir(mode=0o755)
            marker_path = target_root / ".abi-portal-root"
            marker_path.write_bytes(b"abi-shopify-public-portal\n")

            env = dict(os.environ)
            env["OPENSSL_BIN"] = openssl_bin

            # 1. Package v1 and deploy v1.
            pkg_v1 = subprocess.run(
                [str(CMS_SCRIPT), "--package", "--cert", str(cert_path), "--bundle", str(bundle_v1)],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(pkg_v1.returncode, 0, pkg_v1.stderr)
            self.assertIn("PACKAGE_OK", pkg_v1.stdout)
            v1_meta = _parse_kv_stdout(pkg_v1.stdout)

            dep_v1 = subprocess.run(
                [
                    str(CMS_SCRIPT),
                    "--deploy",
                    "--key",
                    str(key_path),
                    "--bundle",
                    str(bundle_v1),
                    "--target-root",
                    str(target_root),
                ],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(dep_v1.returncode, 0, dep_v1.stderr)
            live_html = target_root / "html" / "index.html"
            self.assertTrue(live_html.is_file())
            self.assertIn("84/100 (+6)", live_html.read_text(encoding="utf-8"))
            v1_tree_hash = _compute_tree_sha256(target_root / "html")
            self.assertEqual(v1_tree_hash, v1_meta["tree_sha256"])

            # 2. Reject symlink TARGET_ROOT (exit 21), including trailing slash.
            symlink_root = work_root / "symlink_root"
            symlink_root.symlink_to(target_root)
            for sym_arg in (str(symlink_root), f"{symlink_root}/"):
                rej_sym = subprocess.run(
                    [
                        str(CMS_SCRIPT),
                        "deploy",
                        "--key",
                        str(key_path),
                        "--bundle",
                        str(bundle_v1),
                        "--target-root",
                        sym_arg,
                    ],
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(rej_sym.returncode, 21, f"Expected rc=21 for {sym_arg}: {rej_sym.stderr}")

            # 3. Reject missing, wrong, no-newline, and symlink marker (exit 22).
            bad_missing = work_root / "bad_missing_marker"
            bad_missing.mkdir()
            r_missing = subprocess.run(
                [str(CMS_SCRIPT), "--deploy", "--key", str(key_path), "--bundle", str(bundle_v1), "--target-root", str(bad_missing)],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(r_missing.returncode, 22)

            bad_wrong = work_root / "bad_wrong_marker"
            bad_wrong.mkdir()
            (bad_wrong / ".abi-portal-root").write_bytes(b"wrong-portal-marker\n")
            r_wrong = subprocess.run(
                [str(CMS_SCRIPT), "--deploy", "--key", str(key_path), "--bundle", str(bundle_v1), "--target-root", str(bad_wrong)],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(r_wrong.returncode, 22)

            bad_nonl = work_root / "bad_nonl_marker"
            bad_nonl.mkdir()
            (bad_nonl / ".abi-portal-root").write_bytes(b"abi-shopify-public-portal")
            r_nonl = subprocess.run(
                [str(CMS_SCRIPT), "--deploy", "--key", str(key_path), "--bundle", str(bundle_v1), "--target-root", str(bad_nonl)],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(r_nonl.returncode, 22)

            bad_sym_marker = work_root / "bad_sym_marker"
            bad_sym_marker.mkdir()
            (bad_sym_marker / ".abi-portal-root").symlink_to(marker_path)
            r_sym_m = subprocess.run(
                [str(CMS_SCRIPT), "--deploy", "--key", str(key_path), "--bundle", str(bundle_v1), "--target-root", str(bad_sym_marker)],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(r_sym_m.returncode, 22)

            # 4. Package v2 and atomically deploy v2.
            snap_v2 = copy.deepcopy(builder.DEFAULT_SNAPSHOT)
            snap_v2["as_of_date"] = "2026-12-31"
            snap_v2["cards"][0]["value"] = "87/100 (+9)"
            snap_v2["trend_points"][-1] = {"date": "12-31", "score": 87}
            snap_v2_path = work_root / "snap_v2.json"
            snap_v2_path.write_text(json.dumps(snap_v2, ensure_ascii=False), encoding="utf-8")

            pkg_v2 = subprocess.run(
                [
                    str(CMS_SCRIPT),
                    "package",
                    "--cert",
                    str(cert_path),
                    "--bundle",
                    str(bundle_v2),
                    "--snapshot-json",
                    str(snap_v2_path),
                ],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(pkg_v2.returncode, 0, pkg_v2.stderr)
            v2_meta = _parse_kv_stdout(pkg_v2.stdout)
            self.assertNotEqual(v2_meta["tree_sha256"], v1_tree_hash)

            dep_v2 = subprocess.run(
                [
                    str(CMS_SCRIPT),
                    "deploy",
                    "--key",
                    str(key_path),
                    "--bundle",
                    str(bundle_v2),
                    "--target-root",
                    str(target_root),
                ],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(dep_v2.returncode, 0, dep_v2.stderr)
            self.assertIn("87/100 (+9)", live_html.read_text(encoding="utf-8"))
            self.assertIn("84/100 (+6)", (target_root / "previous_backup" / "index.html").read_text(encoding="utf-8"))
            v2_tree_hash = _compute_tree_sha256(target_root / "html")
            self.assertEqual(v2_tree_hash, v2_meta["tree_sha256"])

            # 5. Corrupt bundle rejected without clobbering v2.
            corrupted = bytearray(bundle_v2.read_bytes())
            flip_idx = len(corrupted) // 2
            corrupted[flip_idx] ^= 0xFF
            corrupted[flip_idx + 1] ^= 0xAA
            bundle_corrupt.write_bytes(bytes(corrupted))

            dep_bad = subprocess.run(
                [
                    str(CMS_SCRIPT),
                    "--deploy",
                    "--key",
                    str(key_path),
                    "--bundle",
                    str(bundle_corrupt),
                    "--target-root",
                    str(target_root),
                ],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(dep_bad.returncode, 0)
            self.assertEqual(_compute_tree_sha256(target_root / "html"), v2_tree_hash)
            self.assertIn("87/100 (+9)", live_html.read_text(encoding="utf-8"))

            # 6. Rollback restores v1 with exact matching SHA-256.
            rb = subprocess.run(
                [str(CMS_SCRIPT), "--rollback", "--target-root", str(target_root)],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(rb.returncode, 0, rb.stderr)
            self.assertIn("ROLLBACK_OK", rb.stdout)
            self.assertIn("84/100 (+6)", live_html.read_text(encoding="utf-8"))
            self.assertEqual(_compute_tree_sha256(target_root / "html"), v1_tree_hash)
        finally:
            if work_root.exists():
                shutil.rmtree(work_root)

        self.assertFalse(work_root.exists())


class TestWave5DeployV2SecurityBaseline(unittest.TestCase):
    def test_compose_five_app_services_hardening_and_network_isolation(self) -> None:
        compose = yaml.safe_load(COMPOSE_PATH.read_text(encoding="utf-8"))
        services = compose["services"]
        networks = compose["networks"]

        expected_services = set(APP_SERVICES) | {"pg16", "redis7"}
        self.assertEqual(set(services.keys()), expected_services)
        self.assertEqual(set(networks.keys()), {"edge_net", "internal_net", "egress_net"})
        self.assertTrue(networks["internal_net"].get("internal") is True)

        for name in APP_SERVICES:
            svc = services[name]
            with self.subTest(service=name):
                self.assertEqual(str(svc.get("user")), "10001:10001")
                self.assertTrue(svc.get("read_only") is True)
                tmpfs = svc.get("tmpfs") or []
                self.assertTrue(any(str(entry).startswith("/tmp") for entry in tmpfs))
                self.assertIn("ALL", svc.get("cap_drop") or [])
                self.assertIn("no-new-privileges:true", svc.get("security_opt") or [])

        egress_members = [
            name for name, svc in services.items() if "egress_net" in (svc.get("networks") or [])
        ]
        self.assertEqual(egress_members, ["egress"])

        for biz in ("workbench", "control-plane", "orchestrator", "sandbox"):
            env = services[biz].get("environment") or {}
            self.assertEqual(env.get("HTTP_PROXY"), "http://egress:3128")

        compose_text = COMPOSE_PATH.read_text(encoding="utf-8")
        self.assertIn("${POSTGRES_PASSWORD:?required}", compose_text)
        self.assertIn("${REDIS_PASSWORD:?required}", compose_text)

    def test_nginx_sse_and_egress_allowlist_contracts(self) -> None:
        nginx = NGINX_PATH.read_text(encoding="utf-8")
        for directive in (
            "proxy_buffering off;",
            "proxy_cache off;",
            'add_header X-Accel-Buffering "no" always;',
            "proxy_http_version 1.1;",
            "chunked_transfer_encoding off;",
        ):
            with self.subTest(directive=directive):
                self.assertIn(directive, nginx)

        egress = EGRESS_PATH.read_text(encoding="utf-8")
        for rule in (
            "DEFAULT_POLICY=DENY",
            ".myshopify.com",
            "graph.facebook.com",
            "googleads.googleapis.com",
            "analyticsdata.googleapis.com",
            "business-api.tiktok.com",
            "open.feishu.cn",
            "open.larksuite.com",
        ):
            with self.subTest(rule=rule):
                self.assertIn(rule, egress)


if __name__ == "__main__":
    unittest.main()
