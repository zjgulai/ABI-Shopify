"""Wave 6 preflight validator, .env.v2.example hygiene, and secret non-echo tests."""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_EXAMPLE = REPO_ROOT / "deploy" / "v2" / ".env.v2.example"
PREFLIGHT_SCRIPT = REPO_ROOT / "scripts" / "v2" / "shadow_preflight.py"

for _rel in (".", "scripts/v2", "packages/control-plane", "packages/operators"):
    _abs = str(REPO_ROOT / _rel)
    if _abs not in sys.path:
        sys.path.insert(0, _abs)

from scripts.v2 import shadow_preflight  # noqa: E402


def _make_valid_env() -> tuple[dict[str, str], list[str]]:
    pg_pw = "a9f3c7e1b5d84209f1c3e5a7b9d20468"
    rd_pw = "7c4e9a1b3d5f802468ace013579bdf24"
    svc_tok = "m9q2w4e6r8t1y3u5i7o9p2a4s6d8f0g2"
    sess_key = "z1x3c5v7b9n2m4k6j8h0g2f4d6s8a1q3"
    envelope_b64 = base64.b64encode(
        b"kms-envelope-v1:cipher-9f8e7d6c5b4a3210fedcba9876543210"
    ).decode("ascii")
    secrets_list = [pg_pw, rd_pw, svc_tok, sess_key, envelope_b64]
    env_map = {
        "POSTGRES_DB": "abi_control_plane",
        "POSTGRES_USER": "abi_app",
        "POSTGRES_PASSWORD": pg_pw,
        "DATABASE_URL": f"postgresql://abi_app:{pg_pw}@pg16:5432/abi_control_plane",
        "REDIS_PASSWORD": rd_pw,
        "CONTROL_PLANE_SERVICE_TOKEN": svc_tok,
        "SESSION_SIGNING_KEY": sess_key,
        "CREDENTIAL_KEK_ID": "kms-momcozy-us-kek-v1",
        "CREDENTIAL_KEK_REF": "vault://abi-shopify/kms/momcozy-us-kek-v1",
        "CREDENTIAL_ENVELOPE_B64": envelope_b64,
        "TENANT_ID": "tnt_momcozy",
        "BRAND_ID": "brd_momcozy",
        "STORE_ID": "str_momcozy_us",
        "EXPECTED_MYSHOPIFY_DOMAIN": "momcozy-us.myshopify.com",
        "SHADOW_READONLY_MODE": "true",
        "STOREFRONT_PUBLIC_DOMAIN": "momcozy.com",
        "LARK_WEBHOOK_URL": "https://open.feishu.cn/open-apis/bot/v2/hook/mock-live-hook-01",
        "LARK_SIGNING_SECRET_REF": "vault://abi-shopify/lark/signing-ref-v1",
        "LUTE_MOMCOZY_AUDIT_DATA_DIR": "",
        "ALLOWED_L3_ACTIONS": "",
    }
    return env_map, secrets_list


def _write_valid_audit_dir(root: Path) -> None:
    (root / "sessions").mkdir(parents=True, exist_ok=True)
    cross_audit = {
        "generatedAt": "2026-12-30T18:00:00Z",
        "diagnosticNarrative": {
            "scqa": {
                "situation": "Momcozy US shadow audit baseline loaded.",
                "complication": "Bundle JS and third-party scripts require trimming.",
                "question": "Which fixes protect checkout stability first?",
                "answer": "Enforce read-only preflight and L2 approval gating.",
            }
        },
        "external": {
            "latestSession": "s1",
            "homepageTtfbDesktopMs": 410.0,
            "homepageTtfbMobileMs": 530.0,
            "homepageJsKb": 612.5,
            "pdpJsKb": 745.0,
            "maxThirdPartyFailures": 2,
            "maxDomNodes": 1680,
            "lcpObservedSamples": 2,
            "lcpTotalSamples": 2,
        },
    }
    session_one = {
        "sessionId": "s1",
        "observedAt": "2026-12-30T17:50:00Z",
        "methodologyVersion": "v2.6",
        "confidence": "high",
        "metrics": {
            "jsKb": 612.5,
            "pdpJsKb": 745.0,
            "thirdPartyFailures": 2,
            "lcp": 2180.0,
        },
        "routes": ["/", "/products/s12-pro"],
    }
    (root / "public-cross-audit.json").write_text(
        json.dumps(cross_audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (root / "sessions" / "s1.json").write_text(
        json.dumps(session_one, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        str(REPO_ROOT / p)
        for p in (".", "src", "packages/control-plane", "packages/operators", "packages/sandbox")
    )
    return subprocess.run(
        [sys.executable, str(PREFLIGHT_SCRIPT), *args],
        cwd=str(REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )


class TestWave6EnvTemplateAndPreflight(unittest.TestCase):
    def test_env_v2_example_exists_parses_clean_and_zero_forbidden_literals(self) -> None:
        self.assertTrue(ENV_EXAMPLE.is_file(), f"Missing {ENV_EXAMPLE}")
        raw = ENV_EXAMPLE.read_text(encoding="utf-8")

        # Dynamically constructed patterns matching Gate 3 secret scanner rules.
        forbidden = (
            ("pem", re.compile(r"\." + r"pem\b", re.IGNORECASE)),
            ("admin-tok", re.compile("shp" + "at_", re.IGNORECASE)),
            ("shared-tok", re.compile("shp" + "ss_", re.IGNORECASE)),
            ("priv-key", re.compile("PRIVATE" + r"\s+" + "KEY", re.IGNORECASE)),
            ("api-key-tok", re.compile(r"\b" + "sk" + r"-", re.IGNORECASE)),
            ("bearer-tok", re.compile("Bear" + r"er\s+", re.IGNORECASE)),
        )
        for label, pat in forbidden:
            self.assertIsNone(pat.search(raw), f"Forbidden literal [{label}] found in .env.v2.example")

        parsed = shadow_preflight.parse_env_file(ENV_EXAMPLE)
        for key in shadow_preflight.TEMPLATE_REQUIRED_KEYS:
            self.assertIn(key, parsed, f"Missing required template key: {key}")
        self.assertEqual(parsed["TENANT_ID"], "tnt_momcozy")
        self.assertEqual(parsed["BRAND_ID"], "brd_momcozy")
        self.assertEqual(parsed["STORE_ID"], "str_momcozy_us")
        self.assertEqual(parsed["EXPECTED_MYSHOPIFY_DOMAIN"], "momcozy-us.myshopify.com")
        self.assertEqual(parsed["SHADOW_READONLY_MODE"], "true")
        self.assertEqual(parsed["STOREFRONT_PUBLIC_DOMAIN"], "momcozy.com")
        self.assertEqual(parsed["ALLOWED_L3_ACTIONS"], "")
        self.assertEqual(parsed["LUTE_MOMCOZY_AUDIT_DATA_DIR"], "")

        # Template MUST be rejected as NO-GO when passed directly as --env-file.
        res = _run_cli("--env-file", str(ENV_EXAMPLE), "--json")
        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
        payload = json.loads(res.stdout)
        self.assertEqual(payload["verdict"], "NO-GO")

    def test_offline_dry_run_self_check_cli_passes(self) -> None:
        res = _run_cli("--offline-dry-run")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("VERDICT: GO (OFFLINE_DRY_RUN_SELF_CHECK_PASSED)", res.stdout)

        with tempfile.TemporaryDirectory(prefix="abi_w6_rep_") as td:
            rep_path = Path(td) / "preflight_report.json"
            res_json = _run_cli("--offline-dry-run", "--json", "--report-json", str(rep_path))
            self.assertEqual(res_json.returncode, 0, res_json.stdout + res_json.stderr)
            data = json.loads(res_json.stdout)
            self.assertEqual(data["verdict"], "GO")
            self.assertTrue(rep_path.is_file())
            self.assertEqual(json.loads(rep_path.read_text(encoding="utf-8"))["verdict"], "GO")

    def test_evaluate_go_and_zero_secret_echo(self) -> None:
        env_map, secrets_list = _make_valid_env()
        report = shadow_preflight.evaluate_shadow_preflight(env_map)
        self.assertEqual(report["verdict"], "GO", report)
        self.assertTrue(report["store_lock"]["passed"])
        self.assertEqual(report["audit_data_status"]["mode"], "golden_fixture")

        dumped_json = json.dumps(report, ensure_ascii=False)
        human_text = shadow_preflight._render_human_summary(report)
        for sec in secrets_list:
            self.assertNotIn(sec, dumped_json)
            self.assertNotIn(sec, human_text)
        for item in report["secret_inventory"]:
            self.assertEqual(set(item.keys()), {"name", "present", "length", "status", "reason"})
            self.assertTrue(item["present"])
            self.assertGreaterEqual(item["length"], 24)
            self.assertEqual(item["status"], "PASS")

    def test_negative_guards_reject_weak_placeholder_raw_token_mismatch_and_l3(self) -> None:
        # 1. Weak secret (< 24 chars)
        env_weak, _ = _make_valid_env()
        env_weak["REDIS_PASSWORD"] = "short_val_12345"
        rep_weak = shadow_preflight.evaluate_shadow_preflight(env_weak)
        self.assertEqual(rep_weak["verdict"], "NO-GO")

        # 2. Placeholder secret
        env_ph, _ = _make_valid_env()
        env_ph["SESSION_SIGNING_KEY"] = "CHANGE_ME_32B_SESSION_KEY_VALUE"
        rep_ph = shadow_preflight.evaluate_shadow_preflight(env_ph)
        self.assertEqual(rep_ph["verdict"], "NO-GO")

        # 3. Raw unencrypted Shopify admin token prefix in CREDENTIAL_ENVELOPE_B64
        env_raw_tok, _ = _make_valid_env()
        raw_tok = "shp" + "at_" + "weak00001234567890abcdef1234"
        env_raw_tok["CREDENTIAL_ENVELOPE_B64"] = raw_tok
        rep_raw = shadow_preflight.evaluate_shadow_preflight(env_raw_tok)
        self.assertEqual(rep_raw["verdict"], "NO-GO")
        self.assertNotIn(raw_tok, json.dumps(rep_raw))

        # 4. Cross-store domain mismatch
        env_dom, _ = _make_valid_env()
        env_dom["EXPECTED_MYSHOPIFY_DOMAIN"] = "momcozy-eu.myshopify.com"
        rep_dom = shadow_preflight.evaluate_shadow_preflight(env_dom)
        self.assertEqual(rep_dom["verdict"], "NO-GO")
        self.assertFalse(rep_dom["store_lock"]["passed"])

        # 5. Non-empty ALLOWED_L3_ACTIONS blocked for shadow canary
        env_l3, _ = _make_valid_env()
        env_l3["ALLOWED_L3_ACTIONS"] = "ORDER_RISK_TAG"
        rep_l3 = shadow_preflight.evaluate_shadow_preflight(env_l3)
        self.assertEqual(rep_l3["verdict"], "NO-GO")

        # 6. SHADOW_READONLY_MODE != "true"
        env_ro, _ = _make_valid_env()
        env_ro["SHADOW_READONLY_MODE"] = "false"
        rep_ro = shadow_preflight.evaluate_shadow_preflight(env_ro)
        self.assertEqual(rep_ro["verdict"], "NO-GO")

    def test_live_audit_data_dir_valid_go_and_missing_or_corrupt_nogo(self) -> None:
        with tempfile.TemporaryDirectory(prefix="abi_w6_audit_") as td:
            audit_root = Path(td)
            _write_valid_audit_dir(audit_root)

            env_map, secrets_list = _make_valid_env()
            env_map["LUTE_MOMCOZY_AUDIT_DATA_DIR"] = str(audit_root)
            rep_ok = shadow_preflight.evaluate_shadow_preflight(env_map)
            self.assertEqual(rep_ok["verdict"], "GO", rep_ok)
            self.assertEqual(rep_ok["audit_data_status"]["mode"], "live_audit_dir")
            self.assertEqual(rep_ok["audit_data_status"]["session_count"], 1)
            for sec in secrets_list:
                self.assertNotIn(sec, json.dumps(rep_ok))

            # Missing audit directory -> NO-GO
            env_missing, _ = _make_valid_env()
            env_missing["LUTE_MOMCOZY_AUDIT_DATA_DIR"] = str(audit_root / "does_not_exist")
            rep_missing = shadow_preflight.evaluate_shadow_preflight(env_missing)
            self.assertEqual(rep_missing["verdict"], "NO-GO")
            self.assertFalse(rep_missing["audit_data_status"]["passed"])

            # Corrupt JSON in audit directory -> NO-GO
            (audit_root / "public-cross-audit.json").write_text("{not-valid-json", encoding="utf-8")
            rep_corrupt = shadow_preflight.evaluate_shadow_preflight(env_map)
            self.assertEqual(rep_corrupt["verdict"], "NO-GO")
            self.assertFalse(rep_corrupt["audit_data_status"]["passed"])


if __name__ == "__main__":
    unittest.main()
