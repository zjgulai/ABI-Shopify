"""Wave 5 tests: Task 0 parity, strategy_media_ops + Screen 14 API, and L3 guardrail (InMemory + PG16 RLS)."""

from __future__ import annotations

import asyncio
import atexit
import os
import shutil
import struct
import subprocess
import sys
import unittest
import zlib
from decimal import Decimal
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
for _rel in (
    "",
    "packages/control-plane",
    "packages/operators",
    "packages/sandbox",
    "packages/orchestrator",
    "packages/connectors",
    "packages/mcp-gateway",
):
    _path = str((REPO_ROOT / _rel).resolve()) if _rel else str(REPO_ROOT)
    if _path not in sys.path:
        sys.path.insert(0, _path)

from control_plane.app import create_app  # noqa: E402
from control_plane.context import RequestTenantStoreContext  # noqa: E402
from control_plane.db import canonical_state_hash, connect_pg, find_pg16_binary  # noqa: E402
from control_plane.repository import (  # noqa: E402
    ALLOWED_L3_ACTIONS,
    FORBIDDEN_HIGH_RISK_L3_ACTIONS,
    InMemoryControlPlaneRepository,
    PostgresControlPlaneRepository,
)
from control_plane.seed_data import (  # noqa: E402
    MOMCOZY_BRAND_ID,
    MOMCOZY_CA_STORE_ID,
    MOMCOZY_DOMAIN,
    MOMCOZY_EU_STORE_ID,
    MOMCOZY_STORE_ID,
    MOMCOZY_TENANT_ID,
    MOMCOZY_UK_STORE_ID,
)
from packages.operators import OPERATOR_DOMAINS  # noqa: E402
from packages.operators.base import ContractViolationError, OperatorContext  # noqa: E402
from packages.operators.sop_catalog import load_kb_sop_inventory, search_sop_and_compliance_basis  # noqa: E402
from packages.operators.strategy_media_ops import (  # noqa: E402
    StrategyMediaOperator,
    analyze_price_band_valleys,
    build_launch_media_pack,
    build_strategy_and_pricing_matrix,
    validate_video_storyboard_and_timing,
)

MIGRATION_0001 = REPO_ROOT / "migrations" / "pg16" / "0001_core_control_plane.sql"
MIGRATION_0002 = REPO_ROOT / "migrations" / "pg16" / "0002_wave2_control_plane_proposals_and_wal.sql"
RUNTIME_ROLE = "abi_app_runtime"
DB_NAME = "abi_w5_l3_test"

H_US = {"x-tenant-id": MOMCOZY_TENANT_ID, "x-store-id": MOMCOZY_STORE_ID}
H_EU = {"x-tenant-id": MOMCOZY_TENANT_ID, "x-store-id": MOMCOZY_EU_STORE_ID}
H_UK = {"x-tenant-id": MOMCOZY_TENANT_ID, "x-store-id": MOMCOZY_UK_STORE_ID}
H_CA = {"x-tenant-id": MOMCOZY_TENANT_ID, "x-store-id": MOMCOZY_CA_STORE_ID}

OP_CTX = OperatorContext(tenant_id=MOMCOZY_TENANT_ID, store_id=MOMCOZY_STORE_ID, dry_run=True)


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I4s", len(data), chunk_type) + data + struct.pack(">I", crc)


def _make_png(width: int, height: int, border_rgb: tuple[int, int, int], center_rgb: tuple[int, int, int], border_px: int = 16) -> bytes:
    full_border = bytes(border_rgb) * width
    if width > border_px * 2:
        mid_row = bytes(border_rgb) * border_px + bytes(center_rgb) * (width - border_px * 2) + bytes(border_rgb) * border_px
    else:
        mid_row = full_border
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        raw.extend(full_border if (y < border_px or y >= height - border_px) else mid_row)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw), level=1))
        + _png_chunk(b"IEND", b"")
    )


def _default_sku_roles(target_price: str = "139.99", coupon_pct: str = "15.0") -> list[dict[str, Any]]:
    return [
        {
            "role": "MAIN",
            "role_label": "主推单品",
            "sku": "SKU-MC-M10",
            "title": "M10 静音无痛吸奶器（单机）",
            "unit_cogs": "53.86",
            "fulfillment_cost": "18.20",
            "payment_fee_rate": "0.029",
            "ad_cost_rate": "0.071",
            "target_price": target_price,
            "coupon_discount_pct": coupon_pct,
        },
        {
            "role": "BUNDLE",
            "role_label": "双边套装",
            "sku": "SKU-MC-M10-BND",
            "title": "M10 双边套装",
            "unit_cogs": "82.50",
            "fulfillment_cost": "21.50",
            "payment_fee_rate": "0.029",
            "ad_cost_rate": "0.071",
            "target_price": "209.99",
            "coupon_discount_pct": "15.0",
        },
        {
            "role": "GIFT",
            "role_label": "随单赠品",
            "sku": "SKU-MC-G04",
            "title": "24mm 喇叭罩随单礼",
            "unit_cogs": "6.50",
            "fulfillment_cost": "3.20",
            "payment_fee_rate": "0.029",
            "ad_cost_rate": "0.071",
            "target_price": "0.00",
            "coupon_discount_pct": "0.0",
        },
        {
            "role": "ACCESSORY",
            "role_label": "高毛利配件",
            "sku": "SKU-MC-V24",
            "title": "硅胶鸭嘴阀 4 只装",
            "unit_cogs": "7.80",
            "fulfillment_cost": "4.20",
            "payment_fee_rate": "0.029",
            "ad_cost_rate": "0.071",
            "target_price": "29.99",
            "coupon_discount_pct": "10.0",
        },
    ]


def _default_valley_request() -> dict[str, Any]:
    return {
        "competitor_prices": [
            69, 75, 79, 82, 85, 88,
            95, 99, 105, 109, 112, 115,
            129,
            155, 159, 165, 169,
            179, 189, 199,
        ],
        "breakeven_price": "94.20",
        "currency_symbol": "$",
        "bands": [
            {"low": "59", "high": "89"},
            {"low": "89", "high": "119"},
            {"low": "119", "high": "149"},
            {"low": "149", "high": "179"},
            {"low": "179", "high": "209"},
        ],
    }


def _default_video(
    *,
    video_id: str = "VID-01",
    aspect_ratio: str = "9:16",
    hook_duration: float = 3.0,
    mid_duration: float = 7.0,
    cta_duration: float = 5.0,
    hook_script: str = "半夜吸奶怕吵醒宝宝？",
    mid_script: str = "轻音运行，微震贴合减少拉扯感。",
    cta_script: str = "点击查看五档尺码表。",
    strict: bool = False,
) -> dict[str, Any]:
    return {
        "video_id": video_id,
        "title": "夜间静音吸乳对比",
        "aspect_ratio": aspect_ratio,
        "strict": strict,
        "segments": [
            {
                "phase": "hook",
                "time_range_label": "0–3s",
                "duration_sec": hook_duration,
                "visual_note": "分贝仪特写 42dB",
                "voiceover_script": hook_script,
            },
            {
                "phase": "comparison",
                "time_range_label": "4–10s",
                "duration_sec": mid_duration,
                "visual_note": "噪音曲线对比",
                "voiceover_script": mid_script,
            },
            {
                "phase": "cta",
                "time_range_label": "11–15s",
                "duration_sec": cta_duration,
                "visual_note": "尺码卡引导画面",
                "voiceover_script": cta_script,
            },
        ],
    }


def _all_gates_json(*, fail_code: str | None = None) -> list[dict[str, Any]]:
    codes = ("INTAKE_COMPLIANCE", "FINANCE_BOUNDARY", "SANDBOX_DIFF", "E2E_READBACK")
    return [
        {"gate_code": code, "passed": (code != fail_code), "detail": "wave5-l3-test"}
        for code in codes
    ]


async def _req(
    app: Any,
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    json_body: dict[str, Any] | None = None,
) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.request(method, path, headers=headers, json=json_body)


class _IsolatedPG16Cluster:
    def __init__(self) -> None:
        self.base_dir = Path(f"/tmp/abi_pg16_w5_l3_{os.getpid()}")
        self.data_dir = self.base_dir / "data"
        self.log_file = self.base_dir / "postgres.log"
        self.started = False
        self._cleaned = False

    def _run(self, args: list[str], *, check: bool = True) -> subprocess.CompletedProcess[str]:
        return subprocess.run(args, check=check, capture_output=True, text=True)

    def start(self) -> None:
        if self.base_dir.exists():
            shutil.rmtree(self.base_dir, ignore_errors=True)
        self.base_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self.base_dir, 0o700)
        atexit.register(self.cleanup)

        initdb_bin = find_pg16_binary("initdb")
        pg_ctl_bin = find_pg16_binary("pg_ctl")
        psql_bin = find_pg16_binary("psql")

        self._run([initdb_bin, "-D", str(self.data_dir), "-U", "postgres", "--auth=trust", "--encoding=UTF8", "--locale=C"])
        conf = self.data_dir / "postgresql.conf"
        with conf.open("a", encoding="utf-8") as fh:
            fh.write(
                f"\nlisten_addresses = ''\n"
                f"unix_socket_directories = '{self.base_dir}'\n"
                f"fsync = off\nfull_page_writes = off\nsynchronous_commit = off\n"
            )
        self._run([pg_ctl_bin, "-D", str(self.data_dir), "-l", str(self.log_file), "-w", "start"])
        self.started = True
        self._run(
            [psql_bin, "-h", str(self.base_dir), "-U", "postgres", "-d", "postgres", "-v", "ON_ERROR_STOP=1", "-c", f"CREATE DATABASE {DB_NAME};"]
        )

    def apply_sql_file(self, path: Path) -> None:
        psql_bin = find_pg16_binary("psql")
        self._run(
            [psql_bin, "-h", str(self.base_dir), "-U", "postgres", "-d", DB_NAME, "-v", "ON_ERROR_STOP=1", "-f", str(path)]
        )

    def dsn(self, user: str) -> str:
        return f"host={self.base_dir} dbname={DB_NAME} user={user}"

    def cleanup(self) -> None:
        if self._cleaned:
            return
        self._cleaned = True
        if self.started and self.data_dir.exists():
            try:
                pg_ctl_bin = find_pg16_binary("pg_ctl")
                res = self._run([pg_ctl_bin, "-D", str(self.data_dir), "-m", "fast", "-w", "stop"], check=False)
                if res.returncode != 0:
                    self._run([pg_ctl_bin, "-D", str(self.data_dir), "-m", "immediate", "-w", "stop"], check=False)
            except Exception:
                pass
            self.started = False
        shutil.rmtree(self.base_dir, ignore_errors=True)


class TestWave5Task0AndOperators(unittest.TestCase):
    def test_task0_ce_word_boundary_exact_parity(self) -> None:
        inv = load_kb_sop_inventory(REPO_ROOT)
        self.assertEqual(inv.node_count, 14)
        self.assertEqual(inv.total_markdown_files, 73)
        self.assertEqual(inv.loop_count, 13)
        self.assertEqual(inv.total_sop_items, 27)
        self.assertEqual(inv.basis_summary.total_basis_count, 265)

        res = search_sop_and_compliance_basis(inv, query="CE")
        self.assertEqual(res["item_count"], 2)
        self.assertEqual([item["item_id"] for item in res["items"]], ["KB-03", "KB-91"])
        self.assertEqual(res["basis_card_count"], 2)
        self.assertEqual(
            [card["card_id"] for card in res["featured_basis_cards"]],
            ["BASIS-FDA-CE-V26", "BASIS-EU-VAT-IOSS"],
        )

    def test_operator_registration_and_descriptor(self) -> None:
        self.assertIn("strategy_media_ops", OPERATOR_DOMAINS)
        op = StrategyMediaOperator()
        desc = op.describe()
        self.assertEqual(desc.operator_id, "op.strategy_media_ops.factory")
        self.assertEqual(desc.domain, "strategy_media_ops")
        self.assertEqual(desc.default_autonomy_level, "L2")

        with self.assertRaises(ContractViolationError):
            op.execute(OP_CTX, {"action": "analyze_price_band_valleys", "unknown": 1})

    def test_price_band_valley_golden_and_strict_validation(self) -> None:
        valley = analyze_price_band_valleys(_default_valley_request())
        self.assertEqual(valley.opportunity_band_label, "$119–$149")
        self.assertEqual(valley.recommended_price, Decimal("139.99"))
        self.assertEqual(valley.opportunity_band_competitor_count, 1)
        self.assertEqual(valley.top_band_share_pct, Decimal("30.0"))
        self.assertEqual(valley.hhi_index, Decimal("2450.0"))
        self.assertEqual(valley.concentration_level, "MODERATE")

        bad = _default_valley_request()
        bad["extra_key"] = "nope"
        with self.assertRaises(ContractViolationError):
            analyze_price_band_valleys(bad)

    def test_strategy_pricing_matrix_and_rejections(self) -> None:
        ok = build_strategy_and_pricing_matrix(
            {
                "tenant_id": MOMCOZY_TENANT_ID,
                "store_id": MOMCOZY_STORE_ID,
                "sku": "SKU-MC-M10",
                "product_name": "M10 静音无痛吸奶器",
                "core_selling_point": "42dB 图书馆级轻音 · 微震贴合零拉扯吸乳",
                "sku_roles": _default_sku_roles(),
                "enforce_floor": True,
            }
        )
        self.assertTrue(ok.selling_point_converged)
        self.assertFalse(ok.any_below_floor)
        main_row = next(r for r in ok.rows if r.role == "MAIN")
        gift_row = next(r for r in ok.rows if r.role == "GIFT")
        self.assertEqual(main_row.breakeven_price, Decimal("94.20"))
        self.assertEqual(main_row.target_price, Decimal("139.99"))
        self.assertGreaterEqual(main_row.after_coupon_cm3_pct, Decimal("28.0"))
        self.assertFalse(gift_row.below_cm3_floor)

        # Reject multi selling points / concatenated delimiters / claims
        for bad_sp, bad_list in (
            ("   ", ()),
            ("轻音; 无痛", ()),
            ("轻音；无痛", ()),
            ("轻音|无痛", ()),
            ("轻音 + 无痛", ()),
            ("轻音 / 无痛", ()),
            ("轻音 & 无痛", ()),
            ("轻音、无痛、长续航", ()),
            ("42dB 轻音", ("42dB 轻音", "超长续航")),
            ("可治疗乳腺炎的吸奶器", ()),
            ("100% painless cure pump", ()),
        ):
            with self.assertRaises(ContractViolationError, msg=f"Should reject {bad_sp!r} / {bad_list!r}"):
                build_strategy_and_pricing_matrix(
                    {
                        "tenant_id": MOMCOZY_TENANT_ID,
                        "store_id": MOMCOZY_STORE_ID,
                        "sku": "SKU-MC-M10",
                        "product_name": "M10",
                        "core_selling_point": bad_sp,
                        "selling_points": bad_list,
                        "sku_roles": _default_sku_roles(),
                    }
                )

        # Below CM3 floor flagged when enforce_floor=False and raises when True
        low_req = {
            "tenant_id": MOMCOZY_TENANT_ID,
            "store_id": MOMCOZY_STORE_ID,
            "sku": "SKU-MC-M10",
            "product_name": "M10",
            "core_selling_point": "42dB 图书馆级轻音",
            "sku_roles": _default_sku_roles(target_price="109.99", coupon_pct="15.0"),
            "enforce_floor": False,
        }
        flagged = build_strategy_and_pricing_matrix(low_req)
        self.assertTrue(flagged.any_below_floor)
        low_req["enforce_floor"] = True
        with self.assertRaises(ContractViolationError):
            build_strategy_and_pricing_matrix(low_req)

    def test_video_storyboard_timing_rate_and_claims(self) -> None:
        passed = validate_video_storyboard_and_timing(_default_video(strict=True))
        self.assertTrue(passed.passed)
        self.assertEqual(passed.total_duration_sec, 15.0)

        # Non-strict duration > 15s returns failed with VIDEO_DURATION_EXCEEDED_15S
        over = validate_video_storyboard_and_timing(_default_video(cta_duration=6.5, strict=False))
        self.assertFalse(over.passed)
        self.assertIn("VIDEO_DURATION_EXCEEDED_15S", over.violations)

        # Strict duration > 15s raises
        with self.assertRaises(ContractViolationError):
            validate_video_storyboard_and_timing(_default_video(cta_duration=6.5, strict=True))

        # Wrong aspect ratio
        ar = validate_video_storyboard_and_timing(_default_video(aspect_ratio="16:9", strict=False))
        self.assertFalse(ar.passed)
        self.assertIn("VIDEO_ASPECT_RATIO_INVALID", ar.violations)

        # Speech rate exceeded (CN)
        fast = validate_video_storyboard_and_timing(
            _default_video(hook_script="这是一段非常非常非常非常长到严重超速的中文口播台词", strict=False)
        )
        self.assertFalse(fast.passed)
        self.assertIn("VIDEO_SPEECH_RATE_EXCEEDED_CN", fast.violations)

        # Speech rate exceeded (EN)
        fast_en = validate_video_storyboard_and_timing(
            _default_video(
                hook_script="one two three four five six seven eight nine ten eleven twelve",
                strict=False,
            )
        )
        self.assertFalse(fast_en.passed)
        self.assertIn("VIDEO_SPEECH_RATE_EXCEEDED_EN", fast_en.violations)

        # Forbidden claims (CN & EN)
        for claim in ("cure mastitis", "prevent sids", "治疗乳腺炎", "第一品牌", "彻底治愈堵奶", "100% 无痛治愈"):
            res = validate_video_storyboard_and_timing(_default_video(hook_script=claim, strict=False))
            self.assertFalse(res.passed, f"Should block claim: {claim}")
            self.assertIn("VIDEO_MEDICAL_OR_EXAGGERATED_CLAIM", res.violations)

    def test_build_launch_media_pack_rejects_bad_image(self) -> None:
        good_png = _make_png(1000, 1000, (255, 255, 255), (30, 57, 50), border_px=16)
        bad_png = _make_png(640, 480, (210, 205, 195), (110, 96, 80), border_px=10)
        images = [
            {"slot": i, "title": f"主图 {i}", "scene_label": "场景", "image_bytes": good_png}
            for i in range(1, 10)
        ]
        ok_pack = build_launch_media_pack(
            {
                "tenant_id": MOMCOZY_TENANT_ID,
                "store_id": MOMCOZY_STORE_ID,
                "sku": "SKU-MC-M10",
                "product_name": "M10 静音无痛吸奶器",
                "core_selling_point": "42dB 图书馆级轻音",
                "valley_request": _default_valley_request(),
                "sku_roles": _default_sku_roles(),
                "main_images": images,
                "videos": [_default_video(video_id=f"VID-{i}") for i in range(1, 4)],
            }
        )
        self.assertEqual(ok_pack.draft_status, "DRAFT")
        self.assertTrue(ok_pack.ready_for_approval)
        self.assertEqual(len(ok_pack.main_images), 9)
        self.assertEqual(len(ok_pack.short_videos), 3)

        images[4]["image_bytes"] = bad_png
        with self.assertRaises(ContractViolationError):
            build_launch_media_pack(
                {
                    "tenant_id": MOMCOZY_TENANT_ID,
                    "store_id": MOMCOZY_STORE_ID,
                    "sku": "SKU-MC-M10",
                    "product_name": "M10 静音无痛吸奶器",
                    "core_selling_point": "42dB 图书馆级轻音",
                    "valley_request": _default_valley_request(),
                    "sku_roles": _default_sku_roles(),
                    "main_images": images,
                    "videos": [_default_video(video_id=f"VID-{i}") for i in range(1, 4)],
                }
            )


class TestWave5ControlPlaneEndpoints(unittest.TestCase):
    def test_strategy_media_api_and_draft_approve_rollback_and_task0(self) -> None:
        async def _run() -> None:
            repo = InMemoryControlPlaneRepository()
            app = create_app(repository=repo)

            # Task 0: SOP q=CE parity
            sop = await _req(app, "GET", "/api/v2/governance/sop-search?q=CE", headers=H_US)
            self.assertEqual(sop.status_code, 200)
            sop_data = sop.json()
            self.assertEqual(sop_data["item_count"], 2)
            self.assertEqual(sop_data["basis_card_count"], 2)

            # Task 0: #MC-98421 in fulfillment & aliases work
            ff = await _req(app, "GET", "/api/v2/fulfillment/overview", headers=H_US)
            self.assertEqual(ff.status_code, 200)
            fraud_ids = [item["order_id"] for item in ff.json()["fraud"]["scores"]]
            self.assertEqual(fraud_ids, ["#MC-98421", "#MC-98422"])

            for candidate in ("#MC-98421", "MC-98421", "#US-98421", "US-98421"):
                act = await _req(
                    app,
                    "POST",
                    f"/api/v2/fulfillment/orders/{quote(candidate, safe='')}/action",
                    headers=H_US,
                    json_body={"action": "HOLD", "note": f"alias-{candidate}"},
                )
                self.assertEqual(act.status_code, 200, candidate)
                self.assertEqual(act.json()["order_id"], "#MC-98421")

            # Screen 14 GET /api/v2/catalog/strategy-media across US/EU/UK/CA
            sm_us = await _req(app, "GET", "/api/v2/catalog/strategy-media", headers=H_US)
            self.assertEqual(sm_us.status_code, 200)
            data = sm_us.json()
            self.assertEqual(data["hero_product"]["sku"], "SKU-MC-M10")
            self.assertEqual(data["hero_product"]["target_status"], "DRAFT")
            self.assertTrue(data["hero_product"]["selling_point_converged"])
            self.assertEqual(data["decision_cards"]["opportunity_band_display"], "$119–$149")
            self.assertEqual(data["decision_cards"]["breakeven_and_target_display"], "$94.20 / $139.99")
            self.assertEqual(data["decision_cards"]["media_pack_display"], "9 张主图 + 3 条短视频")
            self.assertEqual(len(data["pricing_matrix"]), 4)
            self.assertEqual([r["role"] for r in data["pricing_matrix"]], ["MAIN", "BUNDLE", "GIFT", "ACCESSORY"])
            self.assertEqual(len(data["main_images"]), 9)
            self.assertTrue(all(img["passed"] and img["resolution"] == "1600x1600" for img in data["main_images"]))
            self.assertEqual(len(data["short_videos"]), 3)
            self.assertTrue(all(v["aspect_ratio"] == "9:16" and v["total_duration_sec"] <= 15.0 for v in data["short_videos"]))

            for hdrs, sym in ((H_EU, "€"), (H_UK, "£"), (H_CA, "CA$")):
                r = await _req(app, "GET", "/api/v2/catalog/strategy-media", headers=hdrs)
                self.assertEqual(r.status_code, 200)
                self.assertEqual(r.json()["context"]["currency_symbol"], sym)
                self.assertIn(sym, r.json()["decision_cards"]["opportunity_band_display"])

            # Invalid package-draft payloads -> 422
            for bad_body in (
                {"core_selling_point": "   "},
                {"core_selling_point": "42dB轻音; 零拉扯"},
                {"selling_points": ["卖点一", "卖点二"]},
                {"target_price": 109.99},
                {"coupon_discount_pct": 35.0},
                {"video_durations_sec": [16.5, 15.0, 15.0]},
                {"video_scripts": ["可以治疗乳腺炎"]},
            ):
                rej = await _req(
                    app,
                    "POST",
                    "/api/v2/catalog/strategy-media/package-draft",
                    headers=H_US,
                    json_body=bad_body,
                )
                self.assertEqual(rej.status_code, 422, f"Expected 422 for {bad_body}: {rej.text}")

            # Valid empty {} package-draft -> 200 DRAFT proposal -> approve -> rollback
            before_pending = data["pending_count"]
            pkg = await _req(
                app,
                "POST",
                "/api/v2/catalog/strategy-media/package-draft",
                headers=H_US,
                json_body={},
            )
            self.assertEqual(pkg.status_code, 200, pkg.text)
            pkg_data = pkg.json()
            self.assertEqual(pkg_data["status"], "DRAFT_PROPOSAL_CREATED")
            self.assertEqual(pkg_data["draft_status"], "DRAFT")
            self.assertEqual(pkg_data["pending_count"], before_pending + 1)
            prop = pkg_data["proposal"]
            self.assertEqual(prop["autonomy_level"], "L2")
            self.assertEqual(prop["status"], "WAITING_APPROVAL")
            self.assertEqual(prop["after_snapshot_json"]["status"], "DRAFT")
            self.assertEqual(prop["dry_run_diff_json"]["status"]["after"], "DRAFT")

            prop_id = prop["proposal_id"]
            approved = await _req(
                app,
                "POST",
                f"/api/v2/proposals/{prop_id}/approve",
                headers=H_US,
                json_body={"idempotency_key": f"idem-sm-approve-{prop_id}", "actor_id": "ops_lead"},
            )
            self.assertEqual(approved.status_code, 200, approved.text)
            mut_id = approved.json()["mutation"]["mutation_id"]

            rolled = await _req(
                app,
                "POST",
                f"/api/v2/ledger/{mut_id}/rollback",
                headers=H_US,
                json_body={"idempotency_key": f"idem-sm-rb-{prop_id}", "actor_id": "ops_lead", "reason": "wave5-test"},
            )
            self.assertEqual(rolled.status_code, 200, rolled.text)
            self.assertTrue(rolled.json()["hash_verified"])
            self.assertEqual(rolled.json()["rollback_mutation"]["verify_status"], "ROLLED_BACK")

        asyncio.run(_run())

    def test_l3_guardrail_in_memory(self) -> None:
        async def _run() -> None:
            repo = InMemoryControlPlaneRepository()
            app = create_app(repository=repo)

            # All forbidden actions rejected with 422
            for idx, act in enumerate(sorted(FORBIDDEN_HIGH_RISK_L3_ACTIONS)):
                resp = await _req(
                    app,
                    "POST",
                    "/api/v2/proposals/l3-auto-execute",
                    headers=H_US,
                    json_body={"idempotency_key": f"idem-forb-{idx}", "action_type": act},
                )
                self.assertEqual(resp.status_code, 422, f"{act}: {resp.text}")

            # Pure M-grade evidence rejected with 422
            m_only = await _req(
                app,
                "POST",
                "/api/v2/proposals/l3-auto-execute",
                headers=H_US,
                json_body={
                    "idempotency_key": "idem-m-only",
                    "action_type": "ORDER_RISK_TAG",
                    "evidences": [{"evidence_id": "ev-m-1", "grade": "M", "source": "llm", "summary": "guess"}],
                },
            )
            self.assertEqual(m_only.status_code, 422, m_only.text)

            # CM3 below 28.0% rejected with 422
            low_cm3 = await _req(
                app,
                "POST",
                "/api/v2/proposals/l3-auto-execute",
                headers=H_US,
                json_body={
                    "idempotency_key": "idem-low-cm3",
                    "action_type": "ORDER_RISK_TAG",
                    "cm3_impact": {"after_cm3_pct": 27.9},
                },
            )
            self.assertEqual(low_cm3.status_code, 422, low_cm3.text)

            # Failed gate rejected with 409
            bad_gate = await _req(
                app,
                "POST",
                "/api/v2/proposals/l3-auto-execute",
                headers=H_US,
                json_body={
                    "idempotency_key": "idem-bad-gate",
                    "action_type": "LINK_HYGIENE",
                    "gate_results": _all_gates_json(fail_code="FINANCE_BOUNDARY"),
                },
            )
            self.assertEqual(bad_gate.status_code, 409, bad_gate.text)

            # Valid L3 actions execute with immutable ROUTINE WAL chain + idempotent replay + rollback
            for act in sorted(ALLOWED_L3_ACTIONS):
                idem = f"idem-l3-mem-{act.lower()}"
                r1 = await _req(
                    app,
                    "POST",
                    "/api/v2/proposals/l3-auto-execute",
                    headers=H_US,
                    json_body={
                        "idempotency_key": idem,
                        "action_type": act,
                        "cm3_impact": {"after_cm3_pct": 29.4},
                        "evidences": [
                            {"evidence_id": f"ev-r-{act.lower()}", "grade": "R", "source": "rule_engine", "summary": "verified"}
                        ],
                    },
                )
                self.assertEqual(r1.status_code, 200, r1.text)
                b1 = r1.json()
                self.assertFalse(b1["idempotent_replay"])
                self.assertEqual(b1["proposal"]["autonomy_level"], "L3")
                self.assertEqual(b1["proposal"]["status"], "APPROVED_COMMITTED")
                self.assertEqual(b1["pre_commit_mutation"]["actor_type"], "ROUTINE")
                self.assertEqual(b1["pre_commit_mutation"]["verify_status"], "PRE_COMMIT")
                self.assertEqual(b1["mutation"]["actor_type"], "ROUTINE")
                self.assertEqual(b1["mutation"]["verify_status"], "READBACK_PASSED")
                self.assertEqual(b1["mutation"]["parent_mutation_id"], b1["pre_commit_mutation"]["mutation_id"])
                self.assertEqual(b1["delay_reverify_waitpoint"]["waitpoint_type"], "DELAY_REVERIFY")
                self.assertEqual(b1["delay_reverify_waitpoint"]["status"], "WAITING")

                r2 = await _req(
                    app,
                    "POST",
                    "/api/v2/proposals/l3-auto-execute",
                    headers=H_US,
                    json_body={"idempotency_key": idem, "action_type": act},
                )
                self.assertEqual(r2.status_code, 200, r2.text)
                self.assertTrue(r2.json()["idempotent_replay"])
                self.assertEqual(r2.json()["mutation"]["mutation_id"], b1["mutation"]["mutation_id"])

                rb = await _req(
                    app,
                    "POST",
                    f"/api/v2/ledger/{b1['mutation']['mutation_id']}/rollback",
                    headers=H_US,
                    json_body={"idempotency_key": f"{idem}-rb", "actor_id": "ops_lead", "reason": "l3-undo"},
                )
                self.assertEqual(rb.status_code, 200, rb.text)
                self.assertTrue(rb.json()["hash_verified"])
                self.assertEqual(
                    rb.json()["rollback_mutation"]["after_state_hash"],
                    canonical_state_hash(b1["mutation"]["before_snapshot_json"]),
                )

        asyncio.run(_run())


class TestWave5L3GuardrailPg16Rls(unittest.TestCase):
    cluster: _IsolatedPG16Cluster
    admin_dsn: str
    runtime_dsn: str
    pg_repo: PostgresControlPlaneRepository
    pg_app: Any

    @classmethod
    def setUpClass(cls) -> None:
        cls.cluster = _IsolatedPG16Cluster()
        cls.cluster.start()
        try:
            cls.cluster.apply_sql_file(MIGRATION_0001)
            cls.cluster.apply_sql_file(MIGRATION_0002)
            cls.admin_dsn = cls.cluster.dsn("postgres")
            cls.runtime_dsn = cls.cluster.dsn(RUNTIME_ROLE)

            conn = connect_pg(cls.admin_dsn)
            try:
                with conn.cursor() as cur:
                    cur.execute(
                        f"""
                        DO $$
                        BEGIN
                            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{RUNTIME_ROLE}') THEN
                                CREATE ROLE {RUNTIME_ROLE} LOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
                            END IF;
                        END;
                        $$;
                        """
                    )
                    cur.execute(f"GRANT USAGE ON SCHEMA public TO {RUNTIME_ROLE};")
                    cur.execute(
                        f"GRANT SELECT, INSERT, UPDATE ON "
                        f"tenants, brands, stores, waitpoints, policy_field_exceptions, proposals "
                        f"TO {RUNTIME_ROLE};"
                    )
                    cur.execute(
                        f"GRANT SELECT, INSERT ON "
                        f"ledger_mutations, proposal_review_notes, audit_denominator_ledger "
                        f"TO {RUNTIME_ROLE};"
                    )
                conn.commit()
            finally:
                conn.close()

            cls.pg_repo = PostgresControlPlaneRepository(cls.runtime_dsn)
            cls.pg_repo.seed_benchmark_store(include_regional_stores=True)
            cls.pg_app = create_app(repository=cls.pg_repo)
        except Exception:
            cls.cluster.cleanup()
            raise

    @classmethod
    def tearDownClass(cls) -> None:
        cls.cluster.cleanup()

    def test_l3_auto_execute_pg16_rls_wal_replay_and_rollback(self) -> None:
        async def _run() -> None:
            # Guardrail rejections against PG16 app
            rej = await _req(
                self.pg_app,
                "POST",
                "/api/v2/proposals/l3-auto-execute",
                headers=H_US,
                json_body={"idempotency_key": "pg-l3-forb", "action_type": "DELETE_PRODUCT"},
            )
            self.assertEqual(rej.status_code, 422)

            m_rej = await _req(
                self.pg_app,
                "POST",
                "/api/v2/proposals/l3-auto-execute",
                headers=H_US,
                json_body={
                    "idempotency_key": "pg-l3-m-only",
                    "action_type": "ORDER_RISK_TAG",
                    "evidences": [{"evidence_id": "ev-m", "grade": "M", "source": "llm", "summary": "guess"}],
                },
            )
            self.assertEqual(m_rej.status_code, 422)

            # Valid L3 execute in US store
            r1 = await _req(
                self.pg_app,
                "POST",
                "/api/v2/proposals/l3-auto-execute",
                headers=H_US,
                json_body={
                    "idempotency_key": "pg-l3-us-001",
                    "action_type": "ORDER_RISK_TAG",
                    "entity_gid": "gid://shopify/Order/98421",
                    "cm3_impact": {"after_cm3_pct": 29.4},
                    "evidences": [
                        {"evidence_id": "ev-r-pg", "grade": "R", "source": "fraud_scorer", "summary": "score=92"}
                    ],
                },
            )
            self.assertEqual(r1.status_code, 200, r1.text)
            body = r1.json()
            self.assertFalse(body["idempotent_replay"])
            self.assertEqual(body["proposal"]["autonomy_level"], "L3")
            self.assertEqual(body["proposal"]["status"], "APPROVED_COMMITTED")
            self.assertEqual(body["pre_commit_mutation"]["actor_type"], "ROUTINE")
            self.assertEqual(body["pre_commit_mutation"]["verify_status"], "PRE_COMMIT")
            self.assertEqual(body["mutation"]["actor_type"], "ROUTINE")
            self.assertEqual(body["mutation"]["verify_status"], "READBACK_PASSED")
            self.assertEqual(body["delay_reverify_waitpoint"]["waitpoint_type"], "DELAY_REVERIFY")
            self.assertEqual(body["delay_reverify_waitpoint"]["status"], "WAITING")

            # Idempotent replay
            r2 = await _req(
                self.pg_app,
                "POST",
                "/api/v2/proposals/l3-auto-execute",
                headers=H_US,
                json_body={"idempotency_key": "pg-l3-us-001", "action_type": "ORDER_RISK_TAG"},
            )
            self.assertEqual(r2.status_code, 200, r2.text)
            self.assertTrue(r2.json()["idempotent_replay"])
            self.assertEqual(r2.json()["mutation"]["mutation_id"], body["mutation"]["mutation_id"])

            # Cross-store RLS isolation: EU store cannot see US L3 proposal or mutation
            eu_prop = await _req(
                self.pg_app,
                "GET",
                f"/api/v2/proposals/{body['proposal']['proposal_id']}",
                headers=H_EU,
            )
            self.assertEqual(eu_prop.status_code, 404)
            eu_ledger = await _req(self.pg_app, "GET", "/api/v2/ledger", headers=H_EU)
            self.assertEqual(eu_ledger.status_code, 200)
            self.assertEqual(eu_ledger.json()["total"], 0)

            # Verify US proposal has APPROVE review note persisted
            us_prop = await _req(
                self.pg_app,
                "GET",
                f"/api/v2/proposals/{body['proposal']['proposal_id']}",
                headers=H_US,
            )
            self.assertEqual(us_prop.status_code, 200)
            self.assertTrue(any(n["action"] == "APPROVE" for n in us_prop.json()["review_notes"]))

            # Rollback with exact hash verification
            rb = await _req(
                self.pg_app,
                "POST",
                f"/api/v2/ledger/{body['mutation']['mutation_id']}/rollback",
                headers=H_US,
                json_body={"idempotency_key": "pg-l3-us-001-rb", "actor_id": "ops_lead", "reason": "pg-rollback-check"},
            )
            self.assertEqual(rb.status_code, 200, rb.text)
            self.assertTrue(rb.json()["hash_verified"])
            self.assertEqual(rb.json()["rollback_mutation"]["verify_status"], "ROLLED_BACK")
            self.assertEqual(
                rb.json()["rollback_mutation"]["after_state_hash"],
                body["mutation"]["before_state_hash"],
            )

            # Confirm proposal moved to ROLLED_BACK
            us_prop_after = await _req(
                self.pg_app,
                "GET",
                f"/api/v2/proposals/{body['proposal']['proposal_id']}",
                headers=H_US,
            )
            self.assertEqual(us_prop_after.json()["status"], "ROLLED_BACK")

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
