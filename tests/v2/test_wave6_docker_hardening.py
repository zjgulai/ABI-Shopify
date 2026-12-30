"""Wave 6 Docker hardening, compose contract, egress proxy, and service daemon tests."""

from __future__ import annotations

import http.client
import importlib.util
import json
import re
import sys
import threading
import unittest
import urllib.request
from pathlib import Path
from typing import Any

import yaml

REPO_ROOT = Path(__file__).resolve().parents[2]
DEPLOY_V2 = REPO_ROOT / "deploy" / "v2"
DOCKERFILES_DIR = DEPLOY_V2 / "dockerfiles"
COMPOSE_V2 = DEPLOY_V2 / "docker-compose.v2.yml"
ALLOWLIST_CONF = DEPLOY_V2 / "egress-allowlist.conf"
EGRESS_PROXY_PY = DEPLOY_V2 / "egress_proxy.py"
DOCKERIGNORE = REPO_ROOT / ".dockerignore"

APP_SERVICES = ("workbench", "control-plane", "orchestrator", "sandbox", "egress")
PYTHON_SERVICES = ("control-plane", "orchestrator", "sandbox", "egress")

for _p in (
    str(REPO_ROOT),
    str(REPO_ROOT / "packages" / "orchestrator"),
    str(REPO_ROOT / "packages" / "sandbox"),
    str(REPO_ROOT / "packages" / "connectors"),
    str(REPO_ROOT / "packages" / "operators"),
):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from orchestrator.daemon import build_healthz_payload as build_orchestrator_healthz  # noqa: E402
from orchestrator.daemon import create_health_server  # noqa: E402
from sandbox.checkout_e2e import RUNNER_LOCAL_HTTP, RUNNER_PLAYWRIGHT  # noqa: E402
from sandbox.liquid_sandbox import ENGINE_PYTHON_FALLBACK, ENGINE_RUBY_STRICT2  # noqa: E402
from sandbox.server import (  # noqa: E402
    build_healthz_payload as build_sandbox_healthz,
    create_sandbox_server,
)

# Assemble secret-scan regexes dynamically so this test file stays Gate-3 clean.
_SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("pem-marker", re.compile(r"\." + "pem\\b", re.IGNORECASE)),
    ("shpat-marker", re.compile("sh" + "pat_", re.IGNORECASE)),
    ("shpss-marker", re.compile("sh" + "pss_", re.IGNORECASE)),
    ("private-key-marker", re.compile("PRIVATE" + r"\s+" + "KEY", re.IGNORECASE)),
    ("api-sk-marker", re.compile(r"\b" + "sk" + r"-[A-Za-z0-9_-]{8,}")),
    ("bearer-marker", re.compile("Bear" + r"er\s+")),
)


def _load_egress_proxy_module() -> Any:
    spec = importlib.util.spec_from_file_location("abi_wave6_egress_proxy", EGRESS_PROXY_PY)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _parse_from_instructions(text: str) -> list[tuple[str, str | None]]:
    stages: list[tuple[str, str | None]] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        match = re.match(
            r"^FROM\s+(?:--platform=\S+\s+)?(\S+)(?:\s+AS\s+([A-Za-z0-9._-]+))?",
            line,
            flags=re.IGNORECASE,
        )
        if match:
            stages.append((match.group(1), match.group(2)))
    return stages


def _no_proxy_opener() -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(urllib.request.ProxyHandler({}))


class TestWave6DockerfilesAndCompose(unittest.TestCase):
    def test_root_dockerignore_excludes_bloat_and_keeps_kb_sop_assets(self) -> None:
        self.assertTrue(DOCKERIGNORE.is_file(), f"Missing {DOCKERIGNORE}")
        text = DOCKERIGNORE.read_text(encoding="utf-8")
        lines = {line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith("#")}
        for required in (
            ".git",
            ".venv",
            ".venv-v2",
            "venv",
            "**/node_modules",
            "apps/workbench/.next",
            "**/__pycache__",
            "*.pyc",
            ".env",
            ".env.*",
            "archive/",
            "drafts/",
            "ref/",
            "reports/",
            "tmp/",
            "kb/_rag/kb_index/index_store/",
            "kb/_sources/",
            ".DS_Store",
        ):
            with self.subTest(ignore_rule=required):
                self.assertIn(required, lines)
        self.assertNotIn("kb/", lines, "Must keep kb/ business SOP markdown folders")
        self.assertIn("!graphify-out/GRAPH_REPORT.md", lines)

    def test_all_five_dockerfiles_are_multistage_pinned_nonroot_and_secret_free(self) -> None:
        for svc in APP_SERVICES:
            df_path = DOCKERFILES_DIR / f"{svc}.Dockerfile"
            with self.subTest(dockerfile=df_path.name):
                self.assertTrue(df_path.is_file(), f"Missing Dockerfile: {df_path}")
                text = df_path.read_text(encoding="utf-8")

                stages = _parse_from_instructions(text)
                self.assertGreaterEqual(len(stages), 2, f"{svc} must be multi-stage (>=2 FROM)")
                self.assertTrue(
                    any(alias is not None for _, alias in stages),
                    f"{svc} must use named multi-stage FROM ... AS ...",
                )
                for image_ref, _ in stages:
                    self.assertIn(":", image_ref, f"{svc} base image must pin explicit tag: {image_ref}")
                    tag = image_ref.rsplit(":", 1)[1].lower()
                    self.assertNotEqual(tag, "latest", f"{svc} must not use :latest tag")
                    self.assertTrue(bool(tag.strip()), f"{svc} base tag must be non-empty")

                user_lines = [
                    line.strip()
                    for line in text.splitlines()
                    if re.match(r"^USER\s+", line.strip(), flags=re.IGNORECASE)
                ]
                self.assertTrue(user_lines, f"{svc} missing USER directive")
                self.assertEqual(
                    user_lines[-1].split(None, 1)[1].strip(),
                    "10001:10001",
                    f"{svc} final USER must be 10001:10001",
                )

                self.assertRegex(
                    text,
                    re.compile(r"^HEALTHCHECK\s+", re.MULTILINE | re.IGNORECASE),
                    f"{svc} missing HEALTHCHECK directive",
                )
                self.assertIn("HOME=/tmp", text)
                self.assertIn("TMPDIR=/tmp", text)
                if svc in PYTHON_SERVICES:
                    self.assertIn("PYTHONDONTWRITEBYTECODE=1", text)

                for label, pattern in _SECRET_PATTERNS:
                    self.assertIsNone(
                        pattern.search(text),
                        f"Forbidden secret literal [{label}] found in {df_path.name}",
                    )

    def test_compose_v2_build_tmpfs_healthcheck_and_zero_secrets(self) -> None:
        raw = COMPOSE_V2.read_text(encoding="utf-8")
        for label, pattern in _SECRET_PATTERNS:
            self.assertIsNone(pattern.search(raw), f"Forbidden secret literal [{label}] in compose")

        data = yaml.safe_load(raw)
        services = data["services"]
        for svc in APP_SERVICES:
            cfg = services[svc]
            with self.subTest(service=svc):
                build = cfg.get("build")
                self.assertIsInstance(build, dict, f"{svc} missing build stanza")
                self.assertEqual(build.get("context"), "../..")
                expected_df = f"deploy/v2/dockerfiles/{svc}.Dockerfile"
                self.assertEqual(build.get("dockerfile"), expected_df)
                self.assertTrue((REPO_ROOT / expected_df).is_file())

                self.assertEqual(str(cfg.get("user")), "10001:10001")
                self.assertIs(cfg.get("read_only"), True)
                self.assertIn("ALL", [str(c).upper() for c in (cfg.get("cap_drop") or [])])
                self.assertIn("no-new-privileges:true", [str(s) for s in (cfg.get("security_opt") or [])])

                tmpfs = [str(item) for item in (cfg.get("tmpfs") or [])]
                self.assertTrue(any(item.startswith("/tmp:") for item in tmpfs), f"{svc} missing /tmp tmpfs")
                if svc == "workbench":
                    self.assertTrue(
                        any(item.startswith("/app/.next/cache:") for item in tmpfs),
                        "workbench missing /app/.next/cache tmpfs",
                    )

                hc = cfg.get("healthcheck")
                self.assertIsInstance(hc, dict, f"{svc} missing healthcheck block")
                self.assertTrue(hc.get("test"), f"{svc} healthcheck missing test command")

        wb_ports = [str(p) for p in (services["workbench"].get("ports") or [])]
        self.assertIn("127.0.0.1:${WORKBENCH_HOST_PORT:-3000}:3000", wb_ports)

        # Gate 3 scan over deploy/v2 non-.sh text files (excluding __pycache__ bytecode).
        for path in sorted(DEPLOY_V2.rglob("*")):
            if not path.is_file() or path.suffix in {".sh", ".pyc", ".pyo"}:
                continue
            if "__pycache__" in path.parts or path.name == ".DS_Store":
                continue
            content = path.read_text(encoding="utf-8")
            for label, pattern in _SECRET_PATTERNS:
                with self.subTest(file=str(path.relative_to(REPO_ROOT)), pattern=label):
                    self.assertIsNone(pattern.search(content))


class TestWave6EgressProxyPolicyAndServer(unittest.TestCase):
    def test_egress_allowlist_policy_fail_closed_matrix(self) -> None:
        mod = _load_egress_proxy_module()
        policy = mod.load_allowlist_policy(ALLOWLIST_CONF)

        self.assertEqual(policy.default_policy, "DENY")
        self.assertEqual(policy.allowed_methods, frozenset({"CONNECT"}))
        self.assertEqual(policy.allowed_ports, frozenset({443}))
        self.assertFalse(policy.allow_raw_ip_literals)

        # Allowed targets on port 443
        for host in (
            "momcozy-us.myshopify.com",
            "graph.facebook.com",
            "googleads.googleapis.com",
            "analyticsdata.googleapis.com",
            "business-api.tiktok.com",
            "open.feishu.cn",
            "open.larksuite.com",
        ):
            ok, reason = mod.evaluate_target(policy, "CONNECT", host, 443, resolved_ips=["23.227.38.65"])
            with self.subTest(allowed_host=host):
                self.assertTrue(ok, f"Expected {host}:443 allowed, got {reason}")

        # Denied targets (non-allowlisted, bare suffix, raw IP, private CIDRs, DNS rebind, wrong port/method)
        denied_cases = [
            ("CONNECT", "evil.example.com", 443, None, "HOST_NOT_ALLOWLISTED"),
            ("CONNECT", "myshopify.com", 443, None, "HOST_NOT_ALLOWLISTED"),
            ("CONNECT", "evilmyshopify.com", 443, None, "HOST_NOT_ALLOWLISTED"),
            ("CONNECT", "1.2.3.4", 443, None, "RAW_IP_DENIED"),
            ("CONNECT", "127.0.0.1", 443, None, "DENY_CIDR"),
            ("CONNECT", "169.254.169.254", 443, None, "DENY_CIDR"),
            ("CONNECT", "10.0.0.5", 443, None, "DENY_CIDR"),
            ("CONNECT", "[::1]", 443, None, "DENY_CIDR"),
            ("CONNECT", "momcozy-us.myshopify.com", 80, None, "PORT_NOT_ALLOWED"),
            ("GET", "momcozy-us.myshopify.com", 443, None, "METHOD_NOT_ALLOWED"),
            ("CONNECT", "momcozy-us.myshopify.com", 443, ["169.254.169.254"], "RESOLVED_IP_DENIED_CIDR"),
            ("CONNECT", "momcozy-us.myshopify.com", 443, ["::ffff:127.0.0.1"], "RESOLVED_IP_DENIED_CIDR"),
        ]
        for method, host, port, resolved, expected_reason in denied_cases:
            ok, reason = mod.evaluate_target(policy, method, host, port, resolved_ips=resolved)
            with self.subTest(method=method, host=host, port=port, resolved=resolved):
                self.assertFalse(ok)
                self.assertEqual(reason, expected_reason)

    def test_egress_http_server_healthz_and_403_enforcement(self) -> None:
        mod = _load_egress_proxy_module()
        policy = mod.load_allowlist_policy(ALLOWLIST_CONF)
        server = mod.create_egress_server(policy, host="127.0.0.1", port=0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        thread.start()
        try:
            with _no_proxy_opener().open(f"http://127.0.0.1:{port}/healthz", timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                body = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(body["status"], "ok")
                self.assertEqual(body["default_policy"], "DENY")
                self.assertGreaterEqual(body["allow_hosts_count"], 7)

            for method, target in (
                ("CONNECT", "evil.example.com:443"),
                ("CONNECT", "169.254.169.254:443"),
                ("CONNECT", "momcozy-us.myshopify.com:80"),
                ("GET", "http://evil.example.com/"),
            ):
                conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
                try:
                    conn.request(method, target)
                    resp = conn.getresponse()
                    raw = resp.read().decode("utf-8")
                    with self.subTest(method=method, target=target):
                        self.assertEqual(resp.status, 403, f"Expected 403, got {resp.status}: {raw}")
                        self.assertEqual(json.loads(raw)["error"], "EGRESS_DENIED")
                finally:
                    conn.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


class TestWave6ServiceDaemons(unittest.TestCase):
    def test_orchestrator_daemon_healthz_payload_and_http_endpoint(self) -> None:
        payload = build_orchestrator_healthz()
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(payload["routines_count"], 24)
        self.assertIn(payload["lake_engine"], {"duckdb_parquet", "stdlib_jsonl_archive"})
        self.assertIn(payload["image_engine"], {"pillow", "stdlib_png"})

        server = create_health_server(host="127.0.0.1", port=0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        thread.start()
        try:
            with _no_proxy_opener().open(f"http://127.0.0.1:{port}/healthz", timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                data = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(data["status"], "ok")
                self.assertEqual(data["routines_count"], 24)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)

    def test_sandbox_server_healthz_liquid_and_checkout_endpoints(self) -> None:
        payload = build_sandbox_healthz()
        self.assertEqual(payload["status"], "ok")
        self.assertIn(payload["liquid_engine"], {ENGINE_RUBY_STRICT2, ENGINE_PYTHON_FALLBACK})
        self.assertIn(payload["checkout_runner"], {RUNNER_PLAYWRIGHT, RUNNER_LOCAL_HTTP})
        self.assertIsInstance(payload["strict_offline"], bool)

        server = create_sandbox_server(host="127.0.0.1", port=0)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
        thread.start()
        try:
            opener = _no_proxy_opener()
            with opener.open(f"http://127.0.0.1:{port}/healthz", timeout=3) as resp:
                self.assertEqual(resp.status, 200)
                hc = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(hc["status"], "ok")

            req_ok = urllib.request.Request(
                f"http://127.0.0.1:{port}/v1/liquid/audit",
                data=json.dumps({"template": "{{ product.title | escape }}"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with opener.open(req_ok, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                res_ok = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(res_ok["passed"])

            req_bad = urllib.request.Request(
                f"http://127.0.0.1:{port}/v1/liquid/audit",
                data=json.dumps({"template": "{{ product.featured_image | img_url: '300x' }}"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with opener.open(req_bad, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                res_bad = json.loads(resp.read().decode("utf-8"))
                self.assertFalse(res_bad["passed"])

            req_e2e = urllib.request.Request(
                f"http://127.0.0.1:{port}/v1/checkout/e2e",
                data=json.dumps({"force_runner": RUNNER_LOCAL_HTTP}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with opener.open(req_e2e, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                res_e2e = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(res_e2e["passed"])
                self.assertEqual(res_e2e["runner"], RUNNER_LOCAL_HTTP)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
