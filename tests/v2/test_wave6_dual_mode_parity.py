"""Wave 6 tests: Screen 14 STANDALONE vs LIVE_PROXY 0.0pp / $0.00 dual-mode parity, dark portal, and DL-08."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
WORKBENCH_DIR = REPO_ROOT / "apps" / "workbench"
PORTAL_INDEX = REPO_ROOT / "apps" / "public-portal" / "index.html"
PORTAL_BUILDER = REPO_ROOT / "scripts" / "v2" / "build_public_portal.py"
TENANT_ID = "tnt_momcozy"

PY_SUBPATHS = (
    "", "src", "packages/control-plane", "packages/operators",
    "packages/sandbox", "packages/orchestrator", "packages/connectors", "packages/mcp-gateway",
)
for _rel in PY_SUBPATHS:
    _path = str((REPO_ROOT / _rel).resolve()) if _rel else str(REPO_ROOT)
    if _path not in sys.path:
        sys.path.insert(0, _path)

from orchestrator.scheduler import _build_default_sample_payload, get_routine_definition  # noqa: E402

ALL_STORES: tuple[tuple[str, str, str], ...] = (
    ("str_momcozy_us", "USD", "$"),
    ("str_momcozy_eu", "EUR", "€"),
    ("str_momcozy_uk", "GBP", "£"),
    ("str_momcozy_ca", "CAD", "CA$"),
)


def _alloc_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        return int(sock.getsockname()[1])


def _wait_ready(
    url: str,
    proc: subprocess.Popen[str],
    *,
    headers: dict[str, str] | None = None,
    timeout_sec: float = 30.0,
) -> None:
    deadline = time.monotonic() + timeout_sec
    last_err = ""
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            out = proc.stdout.read() if proc.stdout else ""
            raise RuntimeError(f"Server exited early (rc={proc.returncode}) for {url}:\n{out}")
        try:
            resp = httpx.get(url, headers=headers, timeout=2.0)
            if resp.status_code < 500:
                return
            last_err = f"HTTP {resp.status_code}: {resp.text[:200]}"
        except Exception as exc:
            last_err = repr(exc)
        time.sleep(0.25)
    raise TimeoutError(f"Timed out waiting for {url} (last_err={last_err})")


def _stop_proc(proc: subprocess.Popen[str] | None) -> None:
    if proc is None:
        return
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=8.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5.0)
    if proc.stdout is not None:
        proc.stdout.close()


def _pythonpath_value() -> str:
    return os.pathsep.join(
        str((REPO_ROOT / rel).resolve()) if rel else str(REPO_ROOT)
        for rel in PY_SUBPATHS
    )


class TestWave6DualModeParity(unittest.TestCase):
    def test_dl08_sample_cm3_aligned_and_portal_dark_mode(self) -> None:
        sample = _build_default_sample_payload(
            get_routine_definition("DL-08"),
            TENANT_ID,
            "str_momcozy_us",
            datetime(2026, 12, 30, 15, 0, tzinfo=timezone.utc),
        )
        self.assertEqual(sample["cm3_pct"], 29.4)
        self.assertEqual(sample["cm3_floor_pct"], 28.0)

        proc = subprocess.run(
            [sys.executable, str(PORTAL_BUILDER), "--check"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"stdout={proc.stdout} stderr={proc.stderr}")
        portal_html = PORTAL_INDEX.read_text(encoding="utf-8")
        self.assertIn('[data-theme="dark"]', portal_html)
        self.assertIn("@media (prefers-color-scheme: dark)", portal_html)
        for token in ("#04201A", "#1E3932", "#27473F", "#F2F0EB", "#87D7AD", "#CBA258", "#2A4A41", "#94B1A8"):
            with self.subTest(dark_token=token):
                self.assertIn(token, portal_html)

    def test_screen14_standalone_vs_live_proxy_zero_drift_all_four_stores(self) -> None:
        build_id = WORKBENCH_DIR / ".next" / "BUILD_ID"
        self.assertTrue(build_id.is_file(), f"Missing {build_id}. Run `cd apps/workbench && npm run build` first.")
        next_bin = WORKBENCH_DIR / "node_modules" / ".bin" / "next"
        self.assertTrue(next_bin.is_file(), f"Missing Next CLI at {next_bin}")

        cp_port, sa_port, lp_port = _alloc_free_port(), _alloc_free_port(), _alloc_free_port()
        cp_proc: subprocess.Popen[str] | None = None
        sa_proc: subprocess.Popen[str] | None = None
        lp_proc: subprocess.Popen[str] | None = None

        try:
            cp_env = {**os.environ, "PYTHONPATH": _pythonpath_value()}
            cp_env.pop("DATABASE_URL", None)
            cp_proc = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "control_plane.app:app", "--host", "127.0.0.1", "--port", str(cp_port), "--log-level", "warning"],
                cwd=str(REPO_ROOT), env=cp_env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            )

            sa_env = {**os.environ, "PORT": str(sa_port), "HOSTNAME": "127.0.0.1"}
            sa_env.pop("CONTROL_PLANE_URL", None)
            sa_proc = subprocess.Popen(
                [str(next_bin), "start", "-H", "127.0.0.1", "-p", str(sa_port)],
                cwd=str(WORKBENCH_DIR), env=sa_env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            )

            lp_env = {**os.environ, "CONTROL_PLANE_URL": f"http://127.0.0.1:{cp_port}", "PORT": str(lp_port), "HOSTNAME": "127.0.0.1"}
            lp_proc = subprocess.Popen(
                [str(next_bin), "start", "-H", "127.0.0.1", "-p", str(lp_port)],
                cwd=str(WORKBENCH_DIR), env=lp_env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            )

            probe = {"x-tenant-id": TENANT_ID, "x-store-id": "str_momcozy_us"}
            _wait_ready(f"http://127.0.0.1:{cp_port}/healthz", cp_proc)
            _wait_ready(f"http://127.0.0.1:{sa_port}/api/v2/catalog/strategy-media", sa_proc, headers=probe)
            _wait_ready(f"http://127.0.0.1:{lp_port}/api/v2/catalog/strategy-media", lp_proc, headers=probe)

            with httpx.Client(timeout=15.0) as client:
                for store_id, currency_code, currency_symbol in ALL_STORES:
                    hdrs = {"x-tenant-id": TENANT_ID, "x-store-id": store_id}
                    sa_r = client.get(f"http://127.0.0.1:{sa_port}/api/v2/catalog/strategy-media", headers=hdrs)
                    lp_r = client.get(f"http://127.0.0.1:{lp_port}/api/v2/catalog/strategy-media", headers=hdrs)
                    self.assertEqual(sa_r.status_code, 200, f"STANDALONE {store_id}: {sa_r.text}")
                    self.assertEqual(lp_r.status_code, 200, f"LIVE_PROXY {store_id}: {lp_r.text}")
                    sa: dict[str, Any] = sa_r.json()
                    lp: dict[str, Any] = lp_r.json()

                    with self.subTest(store_id=store_id):
                        self.assertEqual(sa["context"]["currency_code"], currency_code)
                        self.assertEqual(lp["context"]["currency_code"], currency_code)
                        self.assertEqual(sa["context"]["currency_symbol"], currency_symbol)
                        self.assertEqual(lp["context"]["currency_symbol"], currency_symbol)

                        for k in ("opportunity_band_display", "breakeven_and_target_display", "breakeven_price", "target_price", "cm3_floor_pct"):
                            self.assertEqual(sa["decision_cards"][k], lp["decision_cards"][k], f"{store_id} decision_cards.{k}")

                        for k in ("sample_count", "top_band_share_pct", "hhi_index", "opportunity_band_label", "opportunity_band_min", "opportunity_band_max", "recommended_price", "summary"):
                            self.assertEqual(sa["valley_analysis"][k], lp["valley_analysis"][k], f"{store_id} valley_analysis.{k}")
                        self.assertEqual(sa["valley_analysis"]["bands"], lp["valley_analysis"]["bands"])
                        self.assertEqual(len(sa["valley_analysis"]["bands"]), 5)

                        self.assertEqual(len(sa["pricing_matrix"]), 4)
                        self.assertEqual(len(lp["pricing_matrix"]), 4)
                        for idx, (sa_row, lp_row) in enumerate(zip(sa["pricing_matrix"], lp["pricing_matrix"])):
                            for rk in (
                                "role", "sku", "cost_and_fulfillment_display", "breakeven_display",
                                "target_price_display", "after_coupon_price_display",
                                "net_margin_pct", "net_margin_display", "below_floor",
                            ):
                                self.assertEqual(sa_row[rk], lp_row[rk], f"{store_id} pricing_matrix[{idx}].{rk}")

                        if store_id == "str_momcozy_us":
                            self.assertEqual(sa["pricing_matrix"][0]["net_margin_pct"], 29.4)
                            self.assertEqual(lp["pricing_matrix"][0]["net_margin_pct"], 29.4)
                            self.assertEqual(sa["pricing_matrix"][0]["net_margin_display"], "29.4%")
                            self.assertEqual(lp["pricing_matrix"][0]["net_margin_display"], "29.4%")

                        self.assertEqual(len(lp["short_videos"]), 3)
                        for vid in lp["short_videos"]:
                            self.assertEqual([seg["stage_label"] for seg in vid["segments"]], ["痛点钩子", "实测对比", "行动引导"])
                            self.assertTrue(all(seg["window_label"] and seg["script"] for seg in vid["segments"]))

                for bad_body in (
                    {"core_selling_point": "42dB轻音; 零拉扯"},
                    {"target_price": 109.99},
                    {"video_durations_sec": [16.5, 15.0, 15.0]},
                    {"video_scripts": ["可以治疗乳腺炎"]},
                ):
                    for mode_name, port in (("STANDALONE", sa_port), ("LIVE_PROXY", lp_port)):
                        r = client.post(f"http://127.0.0.1:{port}/api/v2/catalog/strategy-media/package-draft", headers=probe, json=bad_body)
                        self.assertEqual(r.status_code, 422, f"{mode_name} {bad_body}: {r.text}")

                for mode_name, port in (("STANDALONE", sa_port), ("LIVE_PROXY", lp_port)):
                    ok = client.post(f"http://127.0.0.1:{port}/api/v2/catalog/strategy-media/package-draft", headers=probe, json={})
                    self.assertEqual(ok.status_code, 200, f"{mode_name}: {ok.text}")
                    self.assertEqual(ok.json()["draft_status"], "DRAFT")
        finally:
            _stop_proc(lp_proc)
            _stop_proc(sa_proc)
            _stop_proc(cp_proc)


if __name__ == "__main__":
    unittest.main()
